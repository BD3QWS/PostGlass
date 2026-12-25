#include "vector_sink.hpp"
#include "forms.hpp"
#include <io.h>
#include <fcntl.h>
#include "barcode.hpp"
#include "qrcodegen.hpp"
#include "ocrb_glyphs.inc"

#include <algorithm>
#include <cmath>
#include <numeric>
#include <set>
#include <stdexcept>
#include <tuple>

using namespace Gdiplus;

namespace postal {
namespace {
constexpr size_t maxJson = 64 * 1024 * 1024;

void require(bool condition, const char* message) {
    if (!condition) throw std::invalid_argument(message);
}

std::wstring folderOf(const std::wstring& path) { return path.substr(0, path.find_last_of(L"\\/") + 1); }

Json parse(const std::string& bytes) {
    require(bytes.size() <= maxJson, "JSON file too large");
    return Json::parse(bytes, [](int depth, Json::parse_event_t, Json&) {
        require(depth < 32, "JSON nesting limit");
        return true;
    });
}

float number(const Json& j, float lo, float hi) {
    require(j.is_number(), "expected number");
    const auto d = j.get<double>();
    require(std::isfinite(d) && d >= lo && d <= hi, "millimetre value out of range");
    return static_cast<float>(d);
}

bool identifier(const std::string& id) {
    return !id.empty() && id.size() <= 64 && std::all_of(id.begin(), id.end(), [](unsigned char c) {
        return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
               (c >= '0' && c <= '9') || c == '_' || c == '-';
    });
}

RectF rect(const Json& n) {
    const auto& b = n.at("box");
    require(b.is_array() && b.size() == 4, "box needs four values");
    return {number(b[0], 0, 2000), number(b[1], 0, 2000), number(b[2], 0.1f, 2000), number(b[3], 0.1f, 2000)};
}

Color parseHexColor(const std::string& hex) {
    require(hex.size() == 7 && hex[0] == '#', "field color must be #RRGGBB");
    auto nibble = [](char c) -> unsigned {
        if (c >= '0' && c <= '9') return unsigned(c - '0');
        if (c >= 'a' && c <= 'f') return unsigned(c - 'a' + 10);
        if (c >= 'A' && c <= 'F') return unsigned(c - 'A' + 10);
        throw std::invalid_argument("field color must be #RRGGBB");
    };
    auto byte = [&](size_t i) -> BYTE { return static_cast<BYTE>((nibble(hex[i]) << 4) | nibble(hex[i + 1])); };
    return Color(255, byte(1), byte(3), byte(5));
}

void validate(const Json& doc) {
    require(doc.is_object() && doc.value("version", 0) == 2 && doc.value("units", "") == "mm" &&
            !doc.contains("nodes"), "旧版重绘模板已下线，请导入原件双层 CPFORM v2");
    require(identifier(doc.at("id").get<std::string>()), "invalid template id");
    require(!doc.at("name").get<std::string>().empty() && doc.at("name").get<std::string>().size() <= 512,
            "empty or too long template name");
    require(!doc.at("category").get<std::string>().empty(), "missing template category");
    if (doc.contains("catalog")) {
        const auto& catalog = doc.at("catalog");
        const auto group = catalog.at("group").get<std::string>();
        require(group == "domestic" || group == "international" || group == "special" || group == "historical",
                "unknown catalog group");
        const auto era = catalog.value("era", "");
        require(wide(era).size() <= 64, "catalog era is too long");
        if (catalog.contains("variant_set")) {
            const auto set = catalog.at("variant_set").get<std::string>();
            const auto variant = wide(catalog.at("variant").get<std::string>());
            const auto order = catalog.at("variant_order").get<int>();
            require(identifier(set) && !variant.empty() && variant.size() <= 32 && order >= 0 && order <= 99,
                    "invalid paper variant");
        }
        if (catalog.contains("number_prefixes")) {
            const auto& prefixes = catalog.at("number_prefixes");
            require(prefixes.is_array() && prefixes.size() <= 24, "invalid number prefix list");
            for (const auto& item : prefixes) {
                const auto prefix = wide(item.get<std::string>());
                require(!prefix.empty() && prefix.size() <= 32, "invalid number prefix");
            }
        }
    }
    const auto& provenance = doc.at("provenance");
    const auto status = provenance.at("status").get<std::string>();
    require(status == "official-original" || status == "user-original", "原件模板需要来源说明");
    require(provenance.at("note").is_string() && provenance.at("sources").is_array() && !provenance.at("sources").empty() &&
            provenance.at("sources").size() <= 32, "invalid template provenance");
    for (const auto& source : provenance.at("sources")) require(source.is_string(), "invalid source URL");
    const auto& p = doc.at("paper");
    const float width = number(p.at("width"), 10, 2000), height = number(p.at("height"), 10, 2000);
    const auto& recommended = doc.at("recommended_paper_size_mm");
    require(std::abs(number(recommended.at("width"), 10, 2000) - width) < 0.001f &&
            std::abs(number(recommended.at("height"), 10, 2000) - height) < 0.001f,
            "recommended paper size must match the drawing");
    for (const auto* key : {"paper_material", "printer_type_hint"}) {
        const auto label = doc.at(key).get<std::string>();
        require(!label.empty() && wide(label).size() <= 128, "invalid paper guidance text");
    }
    require(doc.at("feed_edge") == "short" || doc.at("feed_edge") == "long", "invalid feed edge");
    const auto& fields = doc.at("fields");
    require(fields.is_object() && fields.size() <= 256, "invalid field dictionary");
    for (auto field = fields.begin(); field != fields.end(); ++field) {
        require(identifier(field.key()) && field.value().is_string(), "invalid field definition");
    }
    if (doc.contains("standard")) {
        const auto& meta = doc.at("standard");
        const auto policy = meta.at("print_policy").get<std::string>();
        require(policy == "all" || policy == "overlay-only" || policy == "reference",
                "invalid standard print policy");
        meta.at("physical_verified").get<bool>();
        meta.value("separate_leaves", false);
    }
    const auto checkSide = [&](const Json& side) {
    const auto& blank = side.at("blank_layer");
    require(blank.is_object() && blank.at("format").is_string() && blank.at("content").is_string(),
            "缺少可核验的原件层");
    const auto& nodes = side.at("fill_layer");
    require(nodes.is_array() && nodes.size() <= 1000, "无效的动态套打层");
    for (const auto& n : nodes) {
        const auto type = n.at("type").get<std::string>();
        require(type == "field" || type == "check" || type == "barcode" || type == "datamatrix" || type == "qr",
                "动态层仅允许字段、勾选、条码和二维码");
        require(!n.contains("text") && fields.contains(n.at("field").get<std::string>()),
                "动态指令必须绑定已有字段，固定文字应来自原件");
        const auto b = rect(n);
        require(b.GetRight() <= width + 0.001f && b.GetBottom() <= height + 0.001f, "instruction outside paper");
        if (n.contains("rotation")) {
            const auto rotation = n.at("rotation").get<int>();
            require((type == "barcode" || type == "field") && (rotation == 90 || rotation == 270),
                    "unsupported field rotation");
        }
        if (n.contains("size")) number(n.at("size"), 0.5f, 40);
        if (n.contains("min_size")) { require(type == "field", "min_size only on field"); number(n.at("min_size"), 1.0f, 20.0f); }
        if (n.contains("font")) {
            const auto font = n.at("font").get<std::string>();
            require(type == "field" && (font == "SimSun" || font == "SimHei" || font == "KaiTi" || font=="FangSong" || font=="Arial" || font=="Times New Roman" ||
                    font=="OCR-B" || font=="OCR A Extended" || font=="Consolas" || font=="Microsoft YaHei"),
                    "unsupported field font");
        }
        if (n.contains("digit_pitch")) {
            const auto pitch = number(n.at("digit_pitch"), 1, 15);
            const int count=n.value("cell_count",6);
            require((count==6||count==8||count==18) && type=="field" && b.Width+.001f >= (count-1)*pitch+1,"分格位置超出填写区");
        }
        if (n.contains("format")) {
            const auto format = n.at("format").get<std::string>();
            require(type == "field" && (format == "cn04-s10" || format == "cn04-s10-stub" || format == "s10" || format == "domestic-reg" || format == "ibrs-licence"),
                    "unsupported field format");
        }
        if (n.contains("color")) {
            require(type == "field" && n.at("color").is_string(), "unsupported field color");
            parseHexColor(n.at("color").get<std::string>());
        }
        if (n.contains("bold")) n.at("bold").get<bool>();
        if (n.contains("spread")) n.at("spread").get<bool>();
        if (n.contains("scale_x")) { require(type == "field", "scale_x only on field"); number(n.at("scale_x"), 0.5f, 1.5f); }
        if (n.contains("space_scale")) { require(type == "field", "space_scale only on field"); number(n.at("space_scale"), 0.3f, 2.5f); }
        if (n.contains("align")) {
            const auto align = n.at("align").get<std::string>();
            require(align == "left" || align == "center" || align == "right", "invalid text alignment");
        }
        if (type == "barcode") {
                const auto kind = n.at("symbology").get<std::string>();
                require(kind == "code128" || kind == "code39" || kind == "itf14", "unknown barcode");
                const auto rule = n.value("encoding", "raw");
                require(rule == "raw" || rule == "s10" || rule == "cn04-s10" || rule == "domestic13" || rule == "domestic-mod10",
                        "unknown barcode data rule");
                if (n.contains("minModule")) number(n.at("minModule"), 0.1f, 2);
                n.value("humanReadable", true);
        }
    }
    };
    checkSide(doc);
    if (doc.contains("back")) checkSide(doc.at("back"));
}

bool drawOcrbVector(Graphics& g, const std::wstring& value, const RectF& b, const Json& n, Color color) {
    if (value.empty()) return true;
    for (wchar_t ch : value) {
        if (ch < 32 || ch > 126) return false;
    }
    float capH = (std::min)(n.value("size", 3.0f), b.Height * 0.90f);
    const float scaleX = n.value("scale_x", 1.0f);
    const float spaceScale = n.value("space_scale", 1.0f);
    float sumAdv = 0.0f;
    for (wchar_t ch : value) {
        const float a = ocrbGlyphs[ch - 32].adv;
        sumAdv += (ch == L' ') ? (a * spaceScale) : a;
    }
    if (sumAdv <= 0.0f) return false;
    if (sumAdv * capH * scaleX > b.Width) capH *= (b.Width / (sumAdv * capH * scaleX));
    float extra = 0.0f;
    if (n.value("spread", false) && value.size() >= 2) {
        extra = (b.Width - sumAdv * capH * scaleX) / float(value.size() - 1);
        extra = (std::max)(0.0f, (std::min)(extra, capH * 0.65f));
    }
    const float totalW = sumAdv * capH * scaleX + extra * (value.size() > 1 ? float(value.size() - 1) : 0.0f);
    const auto align = n.value("align", "left");
    float curX = align == "center" ? b.X + (b.Width - totalW) * 0.5f :
                 align == "right"  ? b.GetRight() - totalW : b.X;
    const float baseY = b.Y + (b.Height + capH) * 0.5f;
    GraphicsPath path(FillModeAlternate);
    for (wchar_t ch : value) {
        const auto& gl = ocrbGlyphs[ch - 32];
        float px = curX, py = baseY, sx = curX, sy = baseY;
        for (unsigned k = 0; k < gl.count; ++k) {
            const auto& c = ocrbCmds[gl.offset + k];
            if (c.op == 0) {
                path.StartFigure();
                px = sx = curX + c.x1 * capH * scaleX;
                py = sy = baseY - c.y1 * capH;
            } else if (c.op == 1) {
                const float nx = curX + c.x1 * capH * scaleX, ny = baseY - c.y1 * capH;
                path.AddLine(px, py, nx, ny);
                px = nx; py = ny;
            } else if (c.op == 2) {
                const float x1 = curX + c.x1 * capH * scaleX, y1 = baseY - c.y1 * capH;
                const float x2 = curX + c.x2 * capH * scaleX, y2 = baseY - c.y2 * capH;
                const float x3 = curX + c.x3 * capH * scaleX, y3 = baseY - c.y3 * capH;
                path.AddBezier(px, py, x1, y1, x2, y2, x3, y3);
                px = x3; py = y3;
            } else if (c.op == 3) {
                path.CloseFigure();
                px = sx; py = sy;
            }
        }
        curX += ((ch == L' ') ? gl.adv * spaceScale : gl.adv) * capH * scaleX + extra;
    }
    SolidBrush brush(color);
    if (pgvec::active) pgvec::fill(g, &brush, &path);
    else g.FillPath(&brush, &path);
    return true;
}

void text(Graphics& g, const std::wstring& value, const RectF& b, const Json& n, Color color = Color(0xff111111)) {
    if (n.value("font", "") == "OCR-B" && drawOcrbVector(g, value, b, n, color)) return;
    const auto requestedName = wide(n.value("font", "Microsoft YaHei"));
    FontFamily requested(requestedName.c_str());
    FontFamily family(L"Microsoft YaHei");
    FontFamily fallback(L"SimSun");
    const FontFamily* face = requested.GetLastStatus() == Ok ? &requested :
                             family.GetLastStatus() == Ok ? &family :
                             fallback.GetLastStatus() == Ok ? &fallback : FontFamily::GenericSansSerif();
    const auto style = n.value("bold", false) && face->IsStyleAvailable(FontStyleBold) ? FontStyleBold : FontStyleRegular;
    float size=n.value("size",2.8f);
    const bool multiline = n.value("multiline", false);
    const float minSize = multiline ? n.value("min_size", 2.12f) : 0.0f;
    StringFormat format;
    const auto align = n.value("align", "left");
    format.SetAlignment(align == "center" ? StringAlignmentCenter : align == "right" ? StringAlignmentFar : StringAlignmentNear);
    const auto valign=n.value("valign","center");
    format.SetLineAlignment(valign=="top"?StringAlignmentNear:valign=="bottom"?StringAlignmentFar:StringAlignmentCenter);
    if(!multiline)format.SetFormatFlags(StringFormatFlagsNoWrap);
    format.SetTrimming(StringTrimmingNone);
    SolidBrush brush(color);
    for (int step=0; step<32; ++step) {
        Font font(face,size,style,UnitPixel);
        RectF measured;
        INT fitted=0,lines=0;
        if (g.MeasureString(value.c_str(),int(value.size()),&font,b,&format,&measured,&fitted,&lines)!=Ok)
            throw std::invalid_argument("cannot measure field");
        if(fitted>=int(value.size()) && measured.Height<=b.Height+.01f && measured.Width<=b.Width+.01f){
            if(pgvec::active){
                GraphicsPath letters;
                require(letters.AddString(value.c_str(),int(value.size()),face,style,size,b,&format)==Ok,"无法导出文字轮廓");
                pgvec::fill(g,&brush,&letters);
            }else g.DrawString(value.c_str(), -1, &font, b, &format, &brush);
            return;
        }
        if (multiline && size * 0.90f < minSize) {
            // Respect readable floor (>=6pt) by explicit character wrapping at minSize.
            const float drawSize = (std::max)(minSize, size);
            Font wrapFont(face, drawSize, style, UnitPixel);
            StringFormat measureFmt;
            measureFmt.SetFormatFlags(StringFormatFlagsNoWrap | StringFormatFlagsMeasureTrailingSpaces);
            auto measureLine = [&](const std::wstring& s) -> float {
                RectF r{};
                g.MeasureString(s.c_str(), int(s.size()), &wrapFont, PointF{0, 0}, &measureFmt, &r);
                return r.Width;
            };
            std::vector<std::wstring> wrapped;
            std::wstring cur;
            for (wchar_t ch : value) {
                if (ch == L'\r') continue;
                if (ch == L'\n') { wrapped.push_back(cur); cur.clear(); continue; }
                std::wstring next = cur + ch;
                if (!cur.empty() && measureLine(next) > b.Width - 0.1f) {
                    wrapped.push_back(cur);
                    cur.assign(1, ch);
                } else cur = std::move(next);
            }
            if (!cur.empty()) wrapped.push_back(cur);
            const float lineStep = drawSize * 1.24f;
            float y = valign == "bottom" ? b.GetBottom() - lineStep * wrapped.size()
                    : valign == "center" ? b.Y + (b.Height - lineStep * wrapped.size()) * 0.5f
                    : b.Y;
            StringFormat lineFmt;
            lineFmt.SetAlignment(format.GetAlignment());
            lineFmt.SetLineAlignment(StringAlignmentNear);
            lineFmt.SetFormatFlags(StringFormatFlagsNoWrap);
            for (const auto& ln : wrapped) {
                if (y + drawSize > b.GetBottom() + 0.4f) break;
                RectF lr{b.X, y, b.Width, lineStep};
                if (pgvec::active) {
                    GraphicsPath letters;
                    if (letters.AddString(ln.c_str(), int(ln.size()), face, style, drawSize, lr, &lineFmt) == Ok)
                        pgvec::fill(g, &brush, &letters);
                } else {
                    g.DrawString(ln.c_str(), -1, &wrapFont, lr, &lineFmt, &brush);
                }
                y += lineStep;
            }
            return;
        }
        size*=.90f;
    }
    throw std::invalid_argument("text exceeds field capacity");
}

std::string payload(const Json& n, const Values& values) {
    const auto position = values.find(n.at("field").get<std::string>());
    return position == values.end() ? std::string{} : position->second;
}

std::string cn04Number(std::string value) {
    value.erase(std::remove(value.begin(), value.end(), ' '), value.end());
    if (value.size() == 12) value = completeS10(value.substr(0, 2), value.substr(2, 8), value.substr(10, 2));
    require(validS10(value) && value[0] == 'R' && value.substr(11) == "CN", "invalid China Post CN04 S10 code");
    return value;
}

std::string formattedField(const Json& n, std::string value) {
    const auto format = n.value("format", "");
    if (format == "cn04-s10") {
        value = cn04Number(value);
        return value.substr(0, 2) + "  " + value.substr(2, 2) + " " + value.substr(4, 3) + " " +
               value.substr(7, 3) + "  " + value.substr(10, 1) + "  " + value.substr(11);
    }
    if (format == "cn04-s10-stub") {
        value = cn04Number(value);
        return value.substr(0, 2) + "   " + value.substr(2, 2) + " " + value.substr(4, 3) + " " +
               value.substr(7, 3) + "   " + value.substr(10, 1) + "    " + value.substr(11);
    }
    if (format == "s10") {
        if (value.size() == 12) value = completeS10(value.substr(0, 2), value.substr(2, 8), value.substr(10, 2));
        require(validS10(value), "invalid S10 checksum");
        return value.substr(0,2)+" "+value.substr(2,2)+" "+value.substr(4,3)+" "+value.substr(7,3)+" "+value.substr(10,1)+" "+value.substr(11);
    }
    if (format == "domestic-reg") {
        if (value.size() == 13 &&
            value[0] >= 'A' && value[0] <= 'Z' &&
            value[1] >= 'A' && value[1] <= 'Z') {
            return value.substr(0,2)+" "+value.substr(2,4)+" "+value.substr(6,4)+" "+value.substr(10,1)+" "+value.substr(11,2);
        }
        return value;
    }
    if (format == "ibrs-licence") {
        if (value.size() == 10 && value[3] == '-') value.erase(3, 1);
        require(value.size() == 9 && value.find_first_not_of("0123456789") == std::string::npos,
                "IBRS 许可证应为 9 位数字，格式 XXX-XXXXXX");
        value.insert(3, "-");
    }
    return value;
}

RectF calibrationArea(const Form& form) {
    const float margin = (std::min)(10.0f, (std::min)(form.width(), form.height()) * 0.22f);
    return {margin, margin, form.width() - margin * 2, form.height() - margin * 2};
}

void drawCalibration(Graphics& g, const Form& form) {
    const auto a = calibrationArea(form);
    Pen pen(Color(0xff131313), 0.16f);
    for (float y : {a.Y, a.GetBottom()}) {
        for (float x : {a.X, a.GetRight()}) {
            pgvec::line(g,&pen, x - 1.6f, y, x + 1.6f, y);
            pgvec::line(g,&pen, x, y - 1.6f, x, y + 1.6f);
        }
    }
    pgvec::line(g,&pen, a.X, a.Y, a.GetRight(), a.Y);
    pgvec::line(g,&pen, a.X, a.Y, a.X, a.GetBottom());
    for (int mm = 5; mm <= a.Width; mm += 5) {
        const float x = a.X + mm;
        pgvec::line(g,&pen, x, a.Y, x, a.Y + (mm % 10 ? 1.5f : 3.0f));
        if (mm % 10 == 0) text(g, std::to_wstring(mm), {x - 4, a.Y + 3.0f, 8, 3},
                              {{"size", 1.9}, {"align", "center"}});
    }
    for (int mm = 5; mm <= a.Height; mm += 5) {
        const float y = a.Y + mm;
        pgvec::line(g,&pen, a.X, y, a.X + (mm % 10 ? 1.5f : 3.0f), y);
        if (mm % 10 == 0) text(g, std::to_wstring(mm), {a.X + 3.2f, y - 1.5f, 7, 3},
                              {{"size", 1.9}});
    }
    if (a.Width >= 30 && a.Height >= 14) {
        text(g, L"套打校准 · mm", {a.X + 7, a.Y + 7, a.Width - 14, 5}, {{"size", 2.8}, {"align", "center"}});
    }
}

void drawCode(Graphics& g, const RectF& box, const Json& n, std::string value, bool paintBackground) {
    SolidBrush ink(Color(0xff000000)), white(Color(0xffffffff));
    paintBackground=paintBackground||n.value("white_background",false);
    if(n.at("type")=="datamatrix"){
        auto rows=dataMatrix(value,n.value("rectangular",false));
        int w=int(rows[0].size()),h=int(rows.size());
        float step=(std::min)(box.Width/(w+4),box.Height/(h+4));
        require(step>=.20f,"DataMatrix module too small");
        auto saved=g.Save();
        g.SetSmoothingMode(SmoothingModeNone);
        if(paintBackground)pgvec::rect(g,&white,box);
        for(int y=0;y<h;++y)for(int x=0;x<w;++x)if(rows[y][x]=='1')
            pgvec::rect(g,&ink,box.X+box.Width*.5f+(x-w*.5f)*step,box.Y+box.Height*.5f+(y-h*.5f)*step,step,step);
        g.Restore(saved);
        return;
    }
    if (n.at("type") == "qr") {
        std::vector<qrcodegen::QrSegment> segments;
        segments.push_back(qrcodegen::QrSegment::makeEci(26));
        segments.push_back(qrcodegen::QrSegment::makeBytes({value.begin(), value.end()}));
        const auto qr = qrcodegen::QrCode::encodeSegments(segments, qrcodegen::QrCode::Ecc::MEDIUM);
        const float step = (std::min)(box.Width, box.Height) / (qr.getSize() + 8);
        require(step >= 0.2f, "QR modules are too small");
        const float side = step * (qr.getSize() + 8);
        const float left = box.X + (box.Width - side) / 2, top = box.Y + (box.Height - side) / 2;
        const auto state = g.Save();
        g.SetSmoothingMode(SmoothingModeNone);
        if (paintBackground) pgvec::rect(g,&white, left, top, side, side);
        for (int y = 0; y < qr.getSize(); ++y) {
            for (int x = 0; x < qr.getSize(); ++x) {
                if (qr.getModule(x, y)) pgvec::rect(g,&ink, left + (x + 4) * step, top + (y + 4) * step, step, step);
            }
        }
        g.Restore(state);
        return;
    }
    const auto rule = n.value("encoding", "raw");
    if (rule == "cn04-s10") {
        value = cn04Number(std::move(value));
    } else if (rule == "s10") {
        if (value.size() == 12) value = completeS10(value.substr(0, 2), value.substr(2, 8), value.substr(10, 2));
        require(validS10(value), "invalid S10 checksum");
    } else if (rule == "domestic13") {
        require(value.size() == 13 && value.find_first_not_of("0123456789") == std::string::npos, "domestic number must have 13 digits");
    } else if (rule == "domestic-mod10") {
        if (value.size() == 12) value = completeDomestic13(value, "mod10-31");
        require(validDomestic13(value, "mod10-31"), "invalid configured modulo-10 checksum");
    }
    const auto symbol = linearBarcode(n.at("symbology").get<std::string>(), value);
    const float bearer = symbol.bearer ? 1.0f : 0.0f;
    const float human = n.value("humanReadable", true) ? (box.Height <= 10.5f ? 3.2f : 4.0f) : 0.0f;
    const int modules = std::accumulate(symbol.runs.begin(), symbol.runs.end(), symbol.quiet * 2);
    const float step = box.Width / modules, bars = box.Height - human - bearer * 2;
    require(step >= n.value("minModule", 0.19f) && bars >= 3, "linear barcode box is too small");
    float x = box.X + symbol.quiet * step;
    const auto state = g.Save();
    g.SetSmoothingMode(SmoothingModeNone);
    if (paintBackground) pgvec::rect(g,&white, box);
    if (bearer > 0) {
        pgvec::rect(g,&ink, box.X, box.Y, box.Width, bearer);
        pgvec::rect(g,&ink, box.X, box.Y + bearer + bars, box.Width, bearer);
    }
    for (size_t i = 0; i < symbol.runs.size(); ++i) {
        const float span = symbol.runs[i] * step;
        if (i % 2 == 0) pgvec::rect(g,&ink, x, box.Y + bearer, span, bars);
        x += span;
    }
    g.Restore(state);
    if (human > 0) {
        std::string hri = symbol.value;
        const bool isDom13 = (rule == "domestic13" && symbol.value.size() == 13);
        if (rule == "s10" || rule == "cn04-s10") {
            hri = formattedField(Json{{"format", "s10"}}, symbol.value);
        } else if (isDom13) {
            hri = symbol.value.substr(0, 4) + " " + symbol.value.substr(4, 4) + " " +
                  symbol.value.substr(8, 4) + " " + symbol.value.substr(12, 1);
        }
        text(g, wide(hri), {box.X, box.GetBottom() - human, box.Width, human},
             isDom13 ? Json{{"size", 2.7}, {"align", "center"}, {"font", "Arial"}, {"bold", true}}
                     : Json{{"size", 2.4}, {"align", "center"}, {"font", "SimSun"}});
    }
}
} // namespace

std::wstring wide(const std::string& value) {
    if (value.empty()) return {};
    const int length = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value.data(), static_cast<int>(value.size()), nullptr, 0);
    require(length > 0, "invalid UTF-8");
    std::wstring output(length, L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value.data(), static_cast<int>(value.size()), output.data(), length);
    return output;
}

std::string utf8(const std::wstring& value) {
    if (value.empty()) return {};
    const int length = WideCharToMultiByte(CP_UTF8, 0, value.data(), static_cast<int>(value.size()), nullptr, 0, nullptr, nullptr);
    require(length > 0, "invalid Windows string");
    std::string output(length, '\0');
    WideCharToMultiByte(CP_UTF8, 0, value.data(), static_cast<int>(value.size()), output.data(), length, nullptr, nullptr);
    return output;
}

std::wstring Form::name() const { return wide(document.at("name").get<std::string>()); }
float Form::width() const { return document.at("paper").at("width").get<float>(); }
float Form::height() const { return document.at("paper").at("height").get<float>(); }
PaperGuide Form::paperGuide() const {
    ready();
    return {wide(document.at("paper_material").get<std::string>()),
            wide(document.at("printer_type_hint").get<std::string>()), document.at("feed_edge") == "short"};
}

bool Form::hasBack() const { return document.contains("back"); }
bool Form::duplexSheet() const {
    return hasBack() && !referenceBack() && (!document.contains("standard") || !document.at("standard").value("separate_leaves", false));
}
bool Form::allowsPrint(PrintMode mode) const {
    if (!document.contains("standard")) return true;
    const auto& meta = document.at("standard");
    const auto policy = meta.value("print_policy", "reference");
    return meta.value("physical_verified", false) && (policy == "all" ||
           (policy == "overlay-only" && (mode == PrintMode::Overlay || mode == PrintMode::Calibration)));
}
bool Form::previewSizeOnly() const {
    return document.contains("standard") && !document.at("standard").value("physical_verified", false);
}
const Json& Form::side(bool back) const { ready();return back ? document.at("back") : document; }
const OriginalArtwork& Form::artwork(bool back) const {
    auto& cached = back ? reverse : original;
    if (!cached) cached = loadOriginal(side(back).at("blank_layer"), width(), height());
    return *cached;
}

Form parseFormImpl(const std::string& bytes, bool loadArt) {
    auto doc = parse(bytes);
    validate(doc);
    Form form{std::move(doc), nullptr, nullptr};
    if (loadArt) {
        form.artwork(false);
        if (form.hasBack()) form.artwork(true);
    }
    return form;
}

Form counterForm(const Form& base,bool on,bool shift,bool star,bool barcode){
    auto d=base.document;
    if(on!=d.value("machine_active",false)){
        for(auto key:{"fields","fill_layer"})d.at(key).swap(d.at("counter").at(key));
    }
    d["machine_active"]=on;d["counter_shift"]=shift;d["counter_star"]=star;d["counter_barcode"]=barcode;
    return parseForm(d.dump());
}
Form parseForm(const std::string& bytes) { return parseFormImpl(bytes, true); }
Form loadForm(const std::wstring& path) { return parseForm(readAsset(path, static_cast<unsigned long>(maxJson))); }

std::wstring installedTemplateDirectory() {
    wchar_t path[MAX_PATH]{};
    const auto size = GetModuleFileNameW(nullptr, path, MAX_PATH);
    require(size && size < MAX_PATH, "无法定位程序模板目录");
    return folderOf(path) + L"templates";
}

#include "catalog_pack.inc"
FormCatalog scanForms(const std::wstring& root,bool personal) {
    FormCatalog catalog;
    std::vector<std::wstring> directories{root}, candidates;
    while (!directories.empty()) {
        auto directory = std::move(directories.back());
        directories.pop_back();
        WIN32_FIND_DATAW info{};
        const auto search = FindFirstFileW((directory + L"\\*").c_str(), &info);
        if (search == INVALID_HANDLE_VALUE) {
            const auto error = GetLastError();
            if (error != ERROR_FILE_NOT_FOUND && error != ERROR_PATH_NOT_FOUND) catalog.rejected.push_back(directory);
            continue;
        }
        struct Cursor { HANDLE handle; ~Cursor() { FindClose(handle); } } cursor{search};
        do {
            const std::wstring name(info.cFileName);
            if (name == L"." || name == L".." || (info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT)) continue;
            const auto child = directory + L"\\" + name;
            if (info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) directories.push_back(child);
            else if (name.size() >= 7 && _wcsicmp(name.c_str() + name.size() - 7, L".cpform") == 0)
                candidates.push_back(child);
        } while (FindNextFileW(search, &info));
        if (GetLastError() != ERROR_NO_MORE_FILES) catalog.rejected.push_back(directory);
    }
    std::sort(candidates.begin(), candidates.end());
    std::set<std::string> ids;
    addPack(root,catalog,ids);
    for (const auto& path : candidates) {
        try {
            auto form = parseFormImpl(readAsset(path,static_cast<unsigned long>(maxJson)), false);
            if(form.document.value("catalog",Json::object()).contains("merged_into"))continue;
            for (const bool back : {false, true}) {
                if (back && !form.hasBack()) break;
                require(personal || form.side(back).at("blank_layer").at("format") == "svg" ||
                    form.side(back).at("blank_layer").at("format")=="svg+zlib", "目录只收录 SVG 底图");
            }
            require(ids.insert(form.document.at("id").get<std::string>()).second, "模板编号重复");
            form.original.reset();
            form.reverse.reset();
            catalog.forms.push_back(std::move(form));
        } catch (const std::exception& e) {
            catalog.rejected.push_back(path + L" · " + wide(e.what()));
        }
    }
    const auto order = [](const Form& form) {
        const auto id = form.document.at("id").get<std::string>();
        const auto meta = form.document.value("catalog",Json::object());
        return std::make_tuple(meta.value("variant_set",id),meta.value("variant_order",0),id);
    };
    std::sort(catalog.forms.begin(),catalog.forms.end(),[&](const Form& a, const Form& b) { return order(a)<order(b); });
    return catalog;
}

Values numbered(const Form& form,const Values& input,unsigned offset){
    Values result=input;
    bool found=false;
    for(bool back:{false,true}){
        if(back&&!form.hasBack())break;
        for(auto& n:form.side(back).at("fill_layer")){
            auto rule=n.value("postal_rule","");
            auto key=n.at("field").get<std::string>();
            if(rule.empty()||!input.count(key)||input.at(key).empty())continue;
            if(input.count("__custom")&&rule!="s8"&&rule!="s9"&&rule!="pb10")rule="custom";
            result[key]=nextNumber(rule,input.at(key),offset);found=true;
        }
    }
    require(found,"请先填写可递增的邮件号码");
    return result;
}

Values loadValues(const std::wstring& path) {
    const auto data = parse(readAsset(path, 2 * 1024 * 1024));
    require(data.is_object() && data.size() <= 256, "data must be a field dictionary");
    Values values;
    for (auto item = data.begin(); item != data.end(); ++item) {
        require(identifier(item.key()) && item.value().is_string(), "field values must be strings");
        const auto value = item.value().get<std::string>();
        require(value.size() <= 8192, "field value is too long");
        values.emplace(item.key(), value);
    }
    return values;
}

void saveForm(const Form& form, const std::wstring& path) {
    validate(form.document);
    const auto bytes = form.document.dump(2);
    require(bytes.size() <= maxJson, "template too large");
    wchar_t temp[MAX_PATH]{};
    require(GetTempFileNameW(folderOf(path).c_str(), L"cpf", 0, temp) != 0, "cannot create temporary form");
    HANDLE file = CreateFileW(temp, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
    DWORD count = 0;
    const bool saved = file != INVALID_HANDLE_VALUE &&
        WriteFile(file, bytes.data(), static_cast<DWORD>(bytes.size()), &count, nullptr) &&
        count == bytes.size() && FlushFileBuffers(file);
    if (file != INVALID_HANDLE_VALUE) CloseHandle(file);
    if (!saved || !MoveFileExW(temp, path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(temp);
        throw std::runtime_error("cannot publish form file");
    }
}

void exportOriginalPreview(const Form& form, const std::wstring& path) {
    exportFormPreview(form, {}, PrintMode::Blank, path);
}

void exportFormPreview(const Form& form, const Values& values, PrintMode mode, const std::wstring& path, bool back) {
    const float scale = 300.0f / 25.4f;
    const auto w = static_cast<int>(std::lround(form.width() * scale));
    const auto h = static_cast<int>(std::lround(form.height() * scale));
    require(static_cast<long long>(w) * h <= 64000000, "原件预览像素数过大");
    Bitmap bitmap(w, h, PixelFormat32bppARGB);
    require(bitmap.GetLastStatus() == Ok, "无法分配原件预览");
    bitmap.SetResolution(300, 300);
    {
        Graphics g(&bitmap);
        g.Clear(Color(0xffffffff));
        g.SetSmoothingMode(SmoothingModeAntiAlias);
        g.ScaleTransform(static_cast<float>(w) / form.width(), static_cast<float>(h) / form.height());
        PageRender settings{mode};
        settings.back = back;
        require(renderForm(g, form, values, settings).empty(), "预览字段或条码渲染失败");
    }
    const CLSID png{0x557cf406, 0x1a04, 0x11d3, {0x9a, 0x73, 0, 0, 0xf8, 0x1e, 0xf3, 0x2e}};
    require(bitmap.Save(path.c_str(), &png, nullptr) == Ok, "无法保存原件预览 PNG");
}

std::vector<std::wstring> renderForm(Graphics& g, const Form& form, const Values& values, bool preview, float dx, float dy) {
    return renderForm(g, form, values, {PrintMode::Full, preview, preview, dx, dy});
}

namespace {
void renderParcelReceipt(Graphics& g, float x, float y, float w, float bottomLimit,
                         const Values& values, bool shift, std::vector<std::wstring>& issues,
                         float fontSize = 2.65f) {
    auto get = [&](const char* key) -> std::string {
        auto i = values.find(key);
        return i == values.end() ? std::string{} : i->second;
    };
    if (shift) { x += 0.35f; y += 0.30f; }
    const float lineH = fontSize * 1.26f, lineStep = fontSize * 1.34f;
    float curY = y;
    FontFamily simSun(L"SimSun");
    const FontFamily* face = simSun.GetLastStatus() == Ok ? &simSun : FontFamily::GenericSansSerif();
    Font measureFont(face, fontSize, FontStyleRegular, UnitPixel);
    StringFormat fmt(StringFormat::GenericTypographic());
    fmt.SetFormatFlags(fmt.GetFormatFlags() | StringFormatFlagsNoWrap);
    auto measureW = [&](const std::wstring& s) -> float {
        if (s.empty()) return 0.f;
        RectF r;
        g.MeasureString(s.c_str(), int(s.size()), &measureFont, PointF{0, 0}, &fmt, &r);
        return r.Width;
    };
    auto wrapLines = [&](const std::wstring& s, float maxW) -> std::vector<std::wstring> {
        std::vector<std::wstring> lines;
        std::wstring cur;
        for (wchar_t ch : s) {
            if (ch == L'\r') continue;
            if (ch == L'\n') {
                if (!cur.empty()) { lines.push_back(cur); cur.clear(); }
                continue;
            }
            std::wstring next = cur + ch;
            if (!cur.empty() && measureW(next) > maxW) {
                lines.push_back(cur);
                cur.assign(1, ch);
            } else {
                cur = std::move(next);
            }
        }
        if (!cur.empty()) lines.push_back(cur);
        return lines;
    };
    auto emitLine = [&](const std::wstring& line) {
        if (line.empty() || curY + lineH > bottomLimit) return;
        text(g, line, {x, curY, w, lineH}, {{"size", fontSize}, {"font", "SimSun"}, {"valign", "top"}});
        curY += lineStep;
    };
    auto emitWrapped = [&](const std::wstring& s) {
        if (s.empty()) return;
        for (const auto& ln : wrapLines(s, w - 0.4f)) emitLine(ln);
    };
    auto isPositiveNumber = [](const std::string& s) -> bool {
        if (s.empty()) return false;
        try {
            size_t idx = 0;
            double v = std::stod(s, &idx);
            return idx > 0 && v > 0.0001;
        } catch (...) {
            return false;
        }
    };

    std::string code = get("tracking_number");
    if (code.empty()) code = get("receipt_code");
    if (!code.empty()) emitWrapped(wide(code));

    std::string svc = get("counter_service");
    svc.erase(std::remove(svc.begin(), svc.end(), '['), svc.end());
    svc.erase(std::remove(svc.begin(), svc.end(), ']'), svc.end());
    if (!svc.empty()) emitWrapped(wide(svc));

    const auto rName = get("recipient"), rPhone = get("recipient_phone");
    if (!rName.empty() || !rPhone.empty()) {
        std::string line = "收件人:" + rName + (!rName.empty() && !rPhone.empty() ? " " : "") + rPhone;
        emitWrapped(wide(line));
    }
    const auto rAddr = get("recipient_address");
    if (!rAddr.empty()) emitWrapped(wide(rAddr));

    const auto sName = get("sender"), sPhone = get("sender_phone");
    if (!sName.empty() || !sPhone.empty()) {
        std::string line = "寄件人:" + sName + (!sName.empty() && !sPhone.empty() ? " " : "") + sPhone;
        emitWrapped(wide(line));
    }
    const auto sAddr = get("sender_address");
    if (!sAddr.empty()) emitWrapped(wide(sAddr));

    const auto contents = get("contents");
    if (!contents.empty()) emitWrapped(wide(contents));

    const auto vol = get("volume");
    if (!vol.empty()) emitLine(L"计泡重量:" + wide(vol) + L"克");

    const auto rwt = get("receipt_weight");
    if (!rwt.empty()) emitLine(L"计重重量:" + wide(rwt) + L"克(*)");

    const auto fee = get("fee");
    if (!fee.empty()) emitLine(L"资费:" + wide(fee) + L"元");

    const auto insFee = get("insured_fee"), insVal = get("insured_value");
    if (isPositiveNumber(insFee) || isPositiveNumber(insVal)) {
        if (!insFee.empty()) emitLine(L"保价费:" + wide(insFee) + L"元");
        if (!insVal.empty()) emitLine(L"保价金额:" + wide(insVal) + L"元");
    }

    const auto totFee = get("receipt_fee");
    if (!totFee.empty()) {
        std::wstring line = L"总资费:" + wide(totFee) + L"元";
        const auto pay = get("payment");
        if (!pay.empty()) line += L" " + wide(pay);
        emitWrapped(line);
    }

    const auto cDate = get("counter_date"), dist = get("district"), branch = get("branch");
    if (!cDate.empty() && !dist.empty() && !branch.empty()) {
        Postmark m;
        m.diameter = 25.0f;
        m.percent = 100;
        m.x = x + w * 0.5f;
        const float cy = (std::min)(curY + 15.5f, bottomLimit - 21.5f);
        m.y = (std::max)(curY + 13.0f, cy);
        m.date = wide(cDate);
        m.region = wide(dist);
        m.office = wide(branch);
        m.sequence = wide(get("serial_no"));
        if (validPostmark(m)) {
            drawPostmark(g, m);
            curY = m.y + 15.8f;
        } else {
            issues.push_back(L"请填写电子日戳区划、局名与时间");
        }
    } else {
        curY += 6.0f;
    }

    const auto clerk = get("accepting_clerk");
    if (!clerk.empty()) {
        if (curY + lineH > bottomLimit) curY = bottomLimit - lineH;
        emitLine(L"收寄人:" + wide(clerk));
    }
}
} // namespace

std::vector<std::wstring> renderForm(Graphics& g, const Form& form, const Values& values, const PageRender& settings) {
    std::vector<std::wstring> issues;
    const auto& grid=settings.placement;
    if(grid.anchor && (grid.rows>1||grid.cols>1||grid.cuts) && settings.mode!=PrintMode::Calibration){
        if(!(grid.rows>=1 && grid.rows<=50 && grid.cols>=1 && grid.cols<=50 && grid.rows*grid.cols<=200 && grid.gap>=0))return {L"拼版数量或间距无效"};
        const float dx=form.width()+grid.gap/10.f,dy=form.height()+grid.gap/10.f;
        if(!(settings.offsetX>=-.01f && settings.offsetY>=-.01f &&
            settings.offsetX+(grid.cols-1)*dx+form.width()<=settings.sheetWidth+.01f &&
            settings.offsetY+(grid.rows-1)*dy+form.height()<=settings.sheetHeight+.01f))return {L"拼版超出纸面"};
        if(settings.serial){
            try{numbered(form,values,grid.cols*grid.rows-1);}
            catch(const std::exception&){return {L"请检查起始号码及连号范围"};}
        }
        auto tile=settings;tile.placement.rows=tile.placement.cols=1;tile.placement.cuts=false;
        for(int i=0;i<grid.rows*grid.cols;i++){
            if(settings.rows && settings.firstRow+i>=settings.rows->size())break;
            tile.offsetX=settings.offsetX+(i%grid.cols)*dx;
            tile.offsetY=settings.offsetY+(i/grid.cols)*dy;
            auto local=renderForm(g,form,settings.rows?settings.rows->at(settings.firstRow+i):settings.serial?numbered(form,values,i):values,tile);
            if(!local.empty())return local;
            if(grid.cuts){
                Pen pen(Color(0xff333333),.1f);
                float len=(std::min)(1.8f,grid.gap/20.f);
                for(int a:{-1,1})for(int b:{-1,1}){
                    float x=tile.offsetX+(a>0?form.width():0),y=tile.offsetY+(b>0?form.height():0);
                    pgvec::line(g,&pen,x,y,x+a*len,y);pgvec::line(g,&pen,x,y,x,y+b*len);
                }
            }
        }
        return issues;
    }
    // 毫米坐标引擎入口：拼版模式下递归逐格绘制；单格模式下依次叠加纸色、SVG底图、机打/填空层与日戳/副戳。
    pgvec::Clip clip(settings.offsetX,settings.offsetY,form.width()*settings.scaleX,form.height()*settings.scaleY);
    const auto state = g.Save();
    g.SetClip(RectF{0, 0, settings.placement.anchor ? settings.sheetWidth : form.width(),
                          settings.placement.anchor ? settings.sheetHeight : form.height()}, CombineModeIntersect);
    g.TranslateTransform(settings.offsetX, settings.offsetY);
    g.ScaleTransform(settings.scaleX, settings.scaleY);
    if (settings.mode == PrintMode::Calibration) {
        drawCalibration(g, form);
        g.Restore(state);
        return issues;
    }
    if (!pgvec::transparentPage && (settings.preview ||
        (settings.mode != PrintMode::Overlay && settings.placement.paperInk))) {
        const auto& side=form.side(settings.back);
        const auto& meta=side.contains("preview_paper_rgb") || !form.document.contains("standard")
            ? side : form.document.at("standard");
        const auto tint=meta.find("preview_paper_rgb");
        if (tint!=meta.end() && tint->is_number_unsigned() && *tint<=0xffffff) {
            SolidBrush paper(Color(0xff000000u | tint->get<unsigned>()));
            if (!form.artwork(settings.back).drawPaper(g,form.width(),form.height(),paper))
                pgvec::rect(g,&paper,RectF{0,0,form.width(),form.height()});
        }
    }
    if (settings.mode != PrintMode::Overlay) {
        form.artwork(settings.back).draw(g, form.width(), form.height());
    }
    if (settings.mode == PrintMode::Blank) {
        g.Restore(state);
        return issues;
    }
    const bool machine=!settings.back&&form.document.value("machine_active",false);
    const bool shift=machine&&form.document.value("counter_shift",false);
    const auto id=form.document.value("id","");
    auto get=[&](const char* key)->std::string{auto i=values.find(key);return i==values.end()?"":i->second;};
    const bool is2102=id=="hd-248"||id=="hd-317"||id=="hd-251";
    const bool is1106=id=="hd-026"||id=="hd-321";
    if(machine && is1106){
        renderParcelReceipt(g,148.0f,17.5f,49.0f,136.0f,values,shift,issues,2.40f);
    }else if(machine && id=="hd-320"){
        renderParcelReceipt(g,5.0f,13.5f,53.5f,124.0f,values,shift,issues,2.65f);
    }
    if(machine && !get("counter_date").empty()&&(id=="hd-018"||id=="hd-020"||id=="hd-022"||id=="hd-318"||is2102)){
        if(!is2102||(!get("district").empty()&&!get("branch").empty())){
            Postmark m;
            if(is2102){m.x=35.0f+(shift?.4f:0);m.y=21.5f;m.diameter=25.0f;m.percent=100;}
            else if(id=="hd-318"){m.x=19.0f+(shift?.7f:0);m.y=24.0f;m.percent=92;}
            else if(id=="hd-020"||id=="hd-022"){m.x=15.49f+(shift?.7f:0);m.y=34.97f;m.percent=84;}
            else{m.x=15.49f+(shift?.7f:0);m.y=26.80f;m.percent=70;}
            m.date=wide(get("counter_date"));m.region=wide(get("district"));m.office=wide(get("branch"));m.sequence=wide(get("serial_no"));
            if(validPostmark(m))drawPostmark(g,m);else issues.push_back(L"请填写电子日戳区划、局名与时间");
        }
    }
    if(machine&&is2102){
        auto checkedAny=[&](const char* k1,const char* k2){auto s1=get(k1),s2=get(k2);return s1=="1"||s1=="true"||s2=="1"||s2=="true";};
        const wchar_t *cn=nullptr,*fr=nullptr;
        if(checkedAny("xin_han_248_008","xin_han_251_008")){cn=L"信  函";fr=L"Letter";}
        else if(checkedAny("yin_shua_pin_248_009","yin_shua_pin_251_009")){cn=L"印刷品";fr=L"Imprimé";}
        else if(checkedAny("xiao_bao_248_010","xiao_bao_251_010")){cn=L"小  包";fr=L"Petit paquet";}
        else if(checkedAny("mang_ren_du_wu_248_011","mang_ren_du_wu_251_011")){cn=L"盲人读物";fr=L"Cécogramme";}
        else if(checkedAny("yin_shua_pin_zhuan_dai_248_012","yin_shua_pin_zhuan_dai_251_012")){cn=L"印刷品专袋";fr=L"Sac M";}
        if(cn&&fr){
            const float x=31.0f+(shift?.25f:0),y=57.2f+(shift?.20f:0),w=36.0f,h=12.4f;
            Pen frame(Color(0xff1a1a1a),0.24f);
            pgvec::line(g,&frame,x,y,x+w,y);pgvec::line(g,&frame,x+w,y,x+w,y+h);
            pgvec::line(g,&frame,x+w,y+h,x,y+h);pgvec::line(g,&frame,x,y+h,x,y);
            text(g,cn,{x+1.0f,y+0.9f,w-2.0f,5.5f},{{"size",4.4},{"align","center"},{"font","SimSun"}});
            text(g,fr,{x+1.0f,y+6.9f,w-2.0f,4.6f},{{"size",3.4},{"align","center"},{"font","Times New Roman"}});
        }
        const auto tr=get("transport");
        if(checkedAny("hang_kong_248_013","hang_kong_251_013")&&tr!="水陆路"&&tr!="空运水陆路"){
            text(g,L"航空",{18.0f+(shift?.25f:0),84.9f+(shift?.20f:0),9.0f,2.8f},{{"size",2.1},{"valign","bottom"},{"font","SimSun"}});
        }
    }
    for (const auto& n : form.side(settings.back).at("fill_layer")) {
        if(machine&&n.value("stamp_param",false))continue;
        const auto type = n.at("type").get<std::string>();
        if(machine&&type=="barcode"&&is2102&&!form.document.value("counter_barcode",true))continue;
        auto b = rect(n);
        const bool isStub=machine&&type=="field"&&is2102&&n.value("field","")=="tracking_number"&&b.Y<40.0f;
        if(isStub&&!form.document.value("counter_barcode",true))continue;
        std::string value;
        auto rule=n.value("postal_rule","");
        const bool custom=values.count("__custom")&&!rule.empty()&&rule!="s8"&&rule!="s9"&&rule!="pb10";
        try { value=postalNumber(custom?"custom":rule,payload(n,values)); }
        catch(const std::invalid_argument&) { issues.push_back(L"邮件编号格式或校验位错误"); continue; }
        if(id=="hd-319"&&!value.empty()&&(value.size()!=13||value.find_first_not_of("0123456789")!=std::string::npos)){issues.push_back(L"请填写13位数字");continue;}
        if(machine){
            auto k=n.value("field","");
            if(shift){b.X+=is2102?.25f:.35f;b.Y+=is2102?.20f:.30f;}
            if(type=="field"&&!value.empty()){
                if(is2102&&k=="tracking_number"&&!isStub)value+=get("destination");
                if(k=="weight"&&!is2102)value+="克";
                if(k=="weight"&&is2102)value="重量:"+value;
                if(k=="insured_fee")value="保价费:"+value+"元";
                if(k=="volume")value="计泡重量:"+value+"克";
                if(k=="receipt_weight")value="计重重量:"+value+"克(*)";
                if(k=="receipt_fee")value="总资费:"+value+"元";
                if(k=="fee"&&value!="自贴票"&&id!="hd-188")value+="元";
                if(k=="date"&&id=="hd-188"&&(value.size()!=8||value.find_first_not_of("0123456789")!=std::string::npos))issues.push_back(L"汇款日期须为YYYYMMDD");
            }
        }
        if (value.empty()) continue;
        pgvec::Clip fieldClip(settings.offsetX+b.X*settings.scaleX,settings.offsetY+b.Y*settings.scaleY,
                               b.Width*settings.scaleX,b.Height*settings.scaleY);
        if(isStub){
            SolidBrush white(Color(0xffffffff));
            pgvec::rect(g,&white,b);
            Pen border(Color(0xffcfd6dc),0.16f);
            const float x0=b.X+0.08f,y0=b.Y+0.08f,x1=b.GetRight()-0.08f,y1=b.GetBottom()-0.08f;
            pgvec::line(g,&border,x0,y0,x1,y0);pgvec::line(g,&border,x1,y0,x1,y1);
            pgvec::line(g,&border,x1,y1,x0,y1);pgvec::line(g,&border,x0,y1,x0,y0);
            const std::string stubText=validS10(value)
                ?value.substr(0,2)+"  "+value.substr(2,2)+" "+value.substr(4,3)+" "+value.substr(7,3)+"  "+value.substr(10,1)+"    "+value.substr(11)
                :value;
            text(g,wide(stubText),b,{{"size",2.15},{"align","center"},{"font","Arial"},{"bold",true}});
            continue;
        }
        const auto rotation = n.value("rotation", 0);
        const auto rotated = rotation ? g.Save() : 0;
        if (rotation) {
            g.TranslateTransform(b.X + b.Width / 2, b.Y + b.Height / 2);
            g.RotateTransform(static_cast<float>(rotation));
            b = {-b.Height / 2, -b.Width / 2, b.Height, b.Width};
        }
        if (type == "barcode" || type == "datamatrix" || type == "qr") {
            try {
                auto code=n;
                if(custom)code["encoding"]="raw";
                drawCode(g,b,code,value,false);
            }
            catch (const std::exception&) {
                issues.push_back(L"条码内容、校验位或物理区域无效");
                if (settings.preview) text(g, L"条码校验失败", b, {{"align", "center"}}, Color(0xffa12a31));
            }
        } else if (type == "field") {
            try {
                if (n.contains("digit_pitch")) {
                    const auto pitch = n.at("digit_pitch").get<float>();
                    const auto count=n.value("cell_count",6u);
                    require(value.size()==count && value.substr(0,count-1).find_first_not_of("0123456789")==std::string::npos && value.find_first_not_of(count==18?"0123456789Xx":"0123456789")==std::string::npos,
                            "请核对分格长度和内容");
                    const auto cell = b.Width - (count-1) * pitch;
                    auto centered = n;
                    centered["align"] = "center";
                    for (size_t i = 0; i < value.size(); ++i)
                        text(g, wide(value.substr(i,1)), {b.X + i * pitch,b.Y,cell,b.Height}, centered);
                } else {
                    const auto format=n.value("format","");
                    const bool segmented=custom&&(format=="s10"||format=="cn04-s10"||format=="cn04-s10-stub")&&validS10(value);
                    const auto content=wide(segmented?formattedField(Json{{"format","s10"}},value):custom?value:formattedField(n,value));
                    const Color ink=n.contains("color")?parseHexColor(n.at("color").get<std::string>()):Color(0xff111111);
                    const auto group=form.document.value("catalog",Json::object()).value("group","");
                    if(!n.contains("font")&&(group=="historical"||group=="international")){
                        auto style=n;
                        const bool latin=std::all_of(content.begin(),content.end(),[](wchar_t c){return c<128;});
                        style["font"]=group=="historical"?(latin?"Times New Roman":"FangSong"):(latin?"Arial":"SimSun");
                        text(g,content,b,style,ink);
                    }else text(g,content,b,n,ink);
                }
            }
            catch (const std::exception&) {
                issues.push_back(L"填单字段格式无效");
                if (settings.preview) text(g, L"字段格式无效", b, n, Color(0xffa12a31));
            }
        } else if (value == "1" || value == "true") {
            if(machine&&is2102&&form.document.value("counter_star",true)){
                const float dy=b.Height*0.14f;
                text(g,L"*",{b.X,b.Y+dy,b.Width,b.Height-dy},{{"size",b.Height*0.92f},{"align","center"},{"font","SimHei"}});continue;
            }
            Pen pen(Color(0xff111111), machine?.34f:.26f);
            const float pad=(std::min)(b.Width,b.Height)*0.18f;
            pgvec::line(g,&pen, b.X + pad, b.Y + pad, b.GetRight() - pad, b.GetBottom() - pad);
            pgvec::line(g,&pen, b.GetRight() - pad, b.Y + pad, b.X + pad, b.GetBottom() - pad);
        }
        if (rotation) g.Restore(rotated);
    }
    for(const auto& m:settings.marks)if(m.back==settings.back && validPostmark(m))drawPostmark(g,m);
    if (settings.postmark && settings.postmark->back == settings.back && validPostmark(*settings.postmark))
        drawPostmark(g, *settings.postmark);
    g.Restore(state);
    return issues;
}

#include "export.inc"
void validatePrinterPage(HDC dc, const Form& form, const Values& values, float dx, float dy) {
    validatePrinterPage(dc, form, values, {PrintMode::Full, false, false, dx, dy});
}

bool carrierMatches(float actualWidth,float actualHeight,float width,float height){
    return std::abs(actualWidth-width)<0.1f && std::abs(actualHeight-height)<0.1f;
}

bool paperMatches(float actualWidth, float actualHeight, float targetWidth, float targetHeight) {
    return std::abs(actualWidth - targetWidth) <= 2.0f && std::abs(actualHeight - targetHeight) <= 2.0f;
}

void validatePrinterPage(HDC dc, const Form& form, const Values& values, const PageRender& settings) {
    require(!settings.back||!form.referenceBack(),"展开图仅供参考");
    require(form.allowsPrint(settings.mode), "此标准图样含示例或未核实纸张规格，当前模式仅供预览");
    if(settings.placement.anchor && (settings.placement.rows>1||settings.placement.cols>1)){
        auto last=settings;
        auto& p=last.placement;
        require(p.cols>0&&p.cols<=50&&p.rows>0&&p.rows<=50&&p.rows*p.cols<=200&&p.gap>=0,"无效拼版参数");
        last.offsetX+=(p.cols-1)*(form.width()+p.gap/10.f);
        last.offsetY+=(p.rows-1)*(form.height()+p.gap/10.f);
        p.rows=p.cols=1;
        validatePrinterPage(dc,form,values,last);
    }
    const int dpiX = GetDeviceCaps(dc, LOGPIXELSX), dpiY = GetDeviceCaps(dc, LOGPIXELSY);
    require(dpiX > 0 && dpiY > 0, "无法读取打印机 DPI");
    const float sx = dpiX / 25.4f, sy = dpiY / 25.4f;
    const float paperWidth = GetDeviceCaps(dc, PHYSICALWIDTH) / sx;
    const float paperHeight = GetDeviceCaps(dc, PHYSICALHEIGHT) / sy;
    const bool carrier=settings.placement.anchor!=0;
    if(carrier){
        require(carrierMatches(paperWidth,paperHeight,settings.sheetWidth,settings.sheetHeight),
                settings.placement.stock==5?customStockHint:"驱动纸张已改变，请重新确认原尺寸定位");
        require(settings.scaleX==1 && settings.scaleY==1,"原尺寸定位要求 100% 缩放");
        require(settings.offsetX>=-0.025f && settings.offsetY>=-0.025f &&
            settings.offsetX+form.width()<=paperWidth+0.025f && settings.offsetY+form.height()<=paperHeight+0.025f,
            "单式超出纸张，请调整偏移、方向或选择更大纸张");
    }else require(paperMatches(paperWidth, paperHeight, form.width(), form.height()),
            "请在驱动中选择和模板宽高一致的纸张及方向");
    const float left = GetDeviceCaps(dc, PHYSICALOFFSETX) / sx, top = GetDeviceCaps(dc, PHYSICALOFFSETY) / sy;
    const float right = left + GetDeviceCaps(dc, HORZRES) / sx, bottom = top + GetDeviceCaps(dc, VERTRES) / sy;
    const auto checkBounds = [&](const RectF& b) {
        require(b.X * settings.scaleX + settings.offsetX >= (std::max)(0.0f, left) - 0.025f &&
                b.Y * settings.scaleY + settings.offsetY >= (std::max)(0.0f, top) - 0.025f &&
                b.GetRight() * settings.scaleX + settings.offsetX <= (std::min)(right, carrier?paperWidth:form.width()) + 0.025f &&
                b.GetBottom() * settings.scaleY + settings.offsetY <= (std::min)(bottom, carrier?paperHeight:form.height()) + 0.025f,
                "模板或校准量超出可打印范围，请检查进纸方向、硬边距及偏移");
    };
    if (settings.mode == PrintMode::Calibration) {
        auto area = calibrationArea(form);
        area.Inflate(1.7f, 1.7f);
        checkBounds(area);
        return;
    }
    bool hasOverlayData = false;
    if (form.document.at("id")=="hd-017"){
        require(settings.mode!=PrintMode::Blank,"条码签请使用条码本体或套打");
        require(!payload(form.side(false).at("fill_layer").at(0),values).empty(),"请先填写条码号码");
    } else if (settings.mode != PrintMode::Overlay) {
        const auto ink = form.artwork(settings.back).inkBounds(form.width(), form.height());
        require(!ink.IsEmptyArea(), "原件层没有可打印内容");
        checkBounds(ink);
    }
    if (settings.mode == PrintMode::Blank) return;
    for (const auto& n : form.side(settings.back).at("fill_layer")) {
        const auto kind = n.at("type").get<std::string>();
        const auto value = payload(n, values);
        if (value.empty() || (kind == "check" && value != "1" && value != "true")) continue;
        checkBounds(rect(n));
        hasOverlayData = true;
    }
    for(const auto& m:settings.marks)if(m.back==settings.back){
        require(validPostmark(m),"印章内容无效");checkBounds(postmarkBounds(m));hasOverlayData=true;
    }
    if (settings.postmark && settings.postmark->back == settings.back) {
        require(validPostmark(*settings.postmark), "日戳规格或内容无效");
        checkBounds(postmarkBounds(*settings.postmark));
        hasOverlayData = true;
    }
    require(settings.mode != PrintMode::Overlay || hasOverlayData || settings.allowEmptyOverlay,
            "填空层没有可打印的数据，请先载入填单 JSON 或添加日戳");
    Bitmap proof(1, 1, PixelFormat32bppARGB);
    Graphics check(&proof);
    require(renderForm(check, form, values, settings).empty(), "请核对条码、填单字段格式及物理区域");
}

void renderPrinterPage(HDC dc, const Form& form, const Values& values, float dx, float dy) {
    renderPrinterPage(dc, form, values, {PrintMode::Full, false, false, dx, dy});
}

void renderPrinterPage(HDC dc, const Form& form, const Values& values, const PageRender& settings) {
    // 将设备物理硬边距归零后，按设备 X/Y DPI 与 25.4 mm/in 将毫米坐标直接映射到打印 DC。
    const float sx = GetDeviceCaps(dc, LOGPIXELSX) / 25.4f, sy = GetDeviceCaps(dc, LOGPIXELSY) / 25.4f;
    require(sx > 0 && sy > 0, "无法读取打印机 DPI");
    Graphics g(dc);
    g.SetPageUnit(UnitPixel);
    g.TranslateTransform(-static_cast<float>(GetDeviceCaps(dc, PHYSICALOFFSETX)), -static_cast<float>(GetDeviceCaps(dc, PHYSICALOFFSETY)));
    g.ScaleTransform(sx, sy);
    g.SetSmoothingMode(SmoothingModeAntiAlias);
    require(renderForm(g, form, values, settings).empty(), "图像或条码无法绘制");
}
} // namespace postal
