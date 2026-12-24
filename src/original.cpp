#include "vector_sink.hpp"
#include "original.hpp"
#define MINIZ_NO_ARCHIVE_APIS
#define MINIZ_NO_DEFLATE_APIS
#define MINIZ_NO_ZLIB_APIS
#include "../third_party/miniz/miniz_tinfl.c"

#include <objbase.h>
#include <tinyxml2.h>
#define NANOSVG_IMPLEMENTATION
#include <nanosvg.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <stdexcept>
#include <string_view>
#include <vector>

using namespace Gdiplus;

namespace postal {
namespace {
constexpr std::string_view alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

void require(bool ok, const char* message) { if (!ok) throw std::invalid_argument(message); }

std::string decode(const std::string& input) {
    require(!input.empty() && input.size() % 4 == 0 && input.size() <= 42666668, "底图 Base64 大小或长度无效");
    std::string result;
    result.reserve(input.size() * 3 / 4);
    for (size_t i = 0; i < input.size(); i += 4) {
        unsigned value = 0;
        int pads = 0;
        for (size_t j = 0; j < 4; ++j) {
            const auto ch = input[i + j];
            value <<= 6;
            if (ch == '=') {
                require(i + 4 == input.size() && j >= 2, "底图 Base64 补位无效");
                ++pads;
            } else {
                const auto pos = alphabet.find(ch);
                require(pos != std::string_view::npos && pads == 0, "底图 Base64 字符无效");
                value |= static_cast<unsigned>(pos);
            }
        }
        result.push_back(static_cast<char>((value >> 16) & 255));
        if (pads < 2) result.push_back(static_cast<char>((value >> 8) & 255));
        if (!pads) result.push_back(static_cast<char>(value & 255));
    }
    return result;
}

class RasterOriginal final : public OriginalArtwork {
public:
    bool stamp_=false;
    float aspect() const override { return float(image_->GetWidth())/image_->GetHeight(); }
    RasterOriginal(const std::string& bytes, float w, float h,int ink=-1) {
        stamp_=!w;
        auto block = GlobalAlloc(GMEM_MOVEABLE, bytes.size());
        if (!block) throw std::bad_alloc();
        auto destination = GlobalLock(block);
        if (!destination) { GlobalFree(block); throw std::bad_alloc(); }
        std::memcpy(destination, bytes.data(), bytes.size());
        GlobalUnlock(block);
        IStream* stream = nullptr;
        if (FAILED(CreateStreamOnHGlobal(block, TRUE, &stream))) {
            GlobalFree(block);
            throw std::runtime_error("无法创建嵌入底图流");
        }
        stream_.reset(stream);
        image_ = std::make_unique<Bitmap>(stream_.get());
        require(image_->GetLastStatus() == Ok, "不能解码嵌入底图");
        require(image_->GetWidth() + 0.51f >= w * 300 / 25.4f && image_->GetHeight() + 0.51f >= h * 300 / 25.4f,
                "按模板物理尺寸计算，底图在 X 或 Y 轴不足 300 DPI");
        const int width = static_cast<int>(image_->GetWidth()), height = static_cast<int>(image_->GetHeight());
        require(static_cast<long long>(width) * height <= (stamp_?8000000:128000000), "原件像素数超出限额");
        const Rect region(0, 0, width, height);
        BitmapData pixels{};
        require(image_->LockBits(&region, stamp_?(ImageLockModeRead|ImageLockModeWrite):ImageLockModeRead, PixelFormat32bppARGB, &pixels) == Ok,
                "无法核对原件图像边界");
        int left = width, top = height, right = -1, bottom = -1;
        for (int y = 0; y < height; ++y) {
            auto row = static_cast<BYTE*>(pixels.Scan0) + static_cast<std::ptrdiff_t>(y) * pixels.Stride;
            for (int x = 0; x < width; ++x) {
                const auto pixel = row + static_cast<std::ptrdiff_t>(x) * 4;
                if(ink>=0){pixel[0]=BYTE(ink);pixel[1]=BYTE(ink>>8);pixel[2]=BYTE(ink>>16);}
                if (pixel[3] && (stamp_ || pixel[0] < 255 || pixel[1] < 255 || pixel[2] < 255)) {
                    left = (std::min)(left,x); top = (std::min)(top,y);
                    right = (std::max)(right,x); bottom = (std::max)(bottom,y);
                }
            }
        }
        image_->UnlockBits(&pixels);
        require(right >= 0, "原件图像没有可打印内容");
        bounds_ = {left / static_cast<float>(width), top / static_cast<float>(height),
                   (right + 1 - left) / static_cast<float>(width), (bottom + 1 - top) / static_cast<float>(height)};
    }

    void draw(Graphics& g, float w, float h) const override {
        const auto state = g.Save();
        g.SetInterpolationMode(InterpolationModeHighQualityBicubic);
        ImageAttributes attributes;
        attributes.SetWrapMode(WrapModeTileFlipXY);
        if(stamp_&&pgvec::active){pgvec::active->bitmap(g,*image_,w,h);g.Restore(state);return;}
        if(pgvec::active)throw std::invalid_argument("位图原稿不支持纯矢量导出，请选择 PNG");
        g.DrawImage(image_.get(), RectF(0, 0, w, h), 0, 0, static_cast<float>(image_->GetWidth()),
                    static_cast<float>(image_->GetHeight()), UnitPixel, &attributes);
        g.Restore(state);
    }
    RectF inkBounds(float w, float h) const override {
        return {bounds_.X*w, bounds_.Y*h, bounds_.Width*w, bounds_.Height*h};
    }
private:
    struct Release { void operator()(IStream* value) const { value->Release(); } };
    std::unique_ptr<IStream, Release> stream_;
    std::unique_ptr<Bitmap> image_;
    RectF bounds_;
};

bool in(std::string_view key, std::initializer_list<std::string_view> choices) {
    return std::find(choices.begin(), choices.end(), key) != choices.end();
}

// Limit native SVG to explicitly supported, self-contained vector instructions.
// Font outlines and transforms are baked from the source during ingestion.
void checkSvg(const tinyxml2::XMLElement& element, bool root) {
    const std::string_view tag(element.Name());
    require(root ? tag == "svg" : in(tag, {"g","path","rect","circle","ellipse","line","polyline","polygon"}),
            "SVG 含未展平的字体、引用、位图或复杂效果，需先导入并核验矢量");
    for (auto attribute = element.FirstAttribute(); attribute; attribute = attribute->Next()) {
        const std::string_view key(attribute->Name()), value(attribute->Value());
        require(in(key, {"xmlns","version","width","height","viewBox","preserveAspectRatio","id",
                         "d","x","y","x1","x2","y1","y2","rx","ry","r","cx","cy","points",
                         "fill","stroke","stroke-width","stroke-linecap","stroke-linejoin","stroke-miterlimit",
                         "stroke-dasharray","stroke-dashoffset","fill-rule","fill-opacity","stroke-opacity",
                         "opacity","transform"}), "SVG 属性不受支持");
        require(value.find("url(") == std::string_view::npos, "SVG 底图不能引用外部或未展平资源");
        require(tag != "g" || key != "opacity" || value == "1", "SVG 的分组透明度需要预处理");
    }
    for (auto child = element.FirstChild(); child; child = child->NextSibling()) {
        if (const auto e = child->ToElement()) checkSvg(*e, false);
        else require(!child->ToText(), "SVG 文本必须使用源文件字形轮廓");
    }
}

Color shapeColor(const unsigned int color, float opacity) {
    if(pgvec::inkOverride>=0)return Color((unsigned(std::lround((color>>24)*opacity))<<24)|pgvec::inkOverride);
    return Color(static_cast<BYTE>(std::lround(((color >> 24) & 255) * opacity)),
                 static_cast<BYTE>(color & 255), static_cast<BYTE>((color >> 8) & 255),
                 static_cast<BYTE>((color >> 16) & 255));
}

class VectorOriginal final : public OriginalArtwork {
public:
    float aspect() const override {return source_->width/source_->height;}
    VectorOriginal(std::string svg, float w, float h) {
        require(svg.find('\0') == std::string::npos, "SVG 内含 NUL");
        tinyxml2::XMLDocument xml;
        require(xml.Parse(svg.c_str(), svg.size()) == tinyxml2::XML_SUCCESS && xml.RootElement(), "SVG XML 无效");
        checkSvg(*xml.RootElement(), true);
        source_.reset(nsvgParse(svg.data(), "px", 96));
        require(source_ && source_->shapes && source_->width > 0 && source_->height > 0 &&
                (!w||std::abs(source_->width / source_->height - w / h) / (w / h) <= 0.005f),
                "SVG 没有矢量图元或与单据宽高比例不一致");
        for (auto shape = source_->shapes; shape; shape = shape->next) {
            require(inPaint(shape->fill.type) && inPaint(shape->stroke.type), "SVG 底图使用未支持的渐变");
        }
    }

    static void appendContour(GraphicsPath& geometry,const NSVGshape* shape) {
            for (auto path = shape->paths; path; path = path->next) {
                geometry.StartFigure();
                for (int i = 0; i + 3 < path->npts; i += 3) {
                    const auto p = &path->pts[i * 2];
                    geometry.AddBezier(p[0],p[1],p[2],p[3],p[4],p[5],p[6],p[7]);
                }
                if (path->closed) geometry.CloseFigure();
            }
    }
    bool drawPaper(Graphics& g,float w,float h,SolidBrush& brush) const override {
        const auto shape=source_->shapes;
        if (std::string_view(shape->id)!="pg-paper") return false;
        GraphicsPath path(shape->fillRule==NSVG_FILLRULE_EVENODD ? FillModeAlternate : FillModeWinding);
        appendContour(path,shape);
        const auto state=g.Save();
        g.ScaleTransform(w/source_->width,h/source_->height);
        pgvec::fill(g,&brush,&path);
        g.Restore(state);
        return true;
    }
    void draw(Graphics& g, float w, float h) const override {
        const auto state = g.Save();
        g.ScaleTransform(w / source_->width, h / source_->height);
        for (auto shape = source_->shapes; shape; shape = shape->next) {
            if (!(shape->flags & NSVG_FLAGS_VISIBLE)) continue;
            GraphicsPath geometry(shape->fillRule == NSVG_FILLRULE_EVENODD ? FillModeAlternate : FillModeWinding);
            appendContour(geometry,shape);
            if (shape->fill.type == NSVG_PAINT_COLOR && !(pgvec::transparentPage &&
                (shape->fill.color & 0xffffff)==0xffffff &&
                shape->bounds[2]-shape->bounds[0]>=source_->width*.98f &&
                shape->bounds[3]-shape->bounds[1]>=source_->height*.98f)) {
                SolidBrush brush(shapeColor(shape->fill.color, shape->opacity));
                pgvec::fill(g,&brush, &geometry);
            }
            if (shape->stroke.type == NSVG_PAINT_COLOR && shape->strokeWidth > 0) {
                Pen pen(shapeColor(shape->stroke.color, shape->opacity), shape->strokeWidth);
                const auto cap = shape->strokeLineCap == NSVG_CAP_ROUND ? LineCapRound :
                                 shape->strokeLineCap == NSVG_CAP_SQUARE ? LineCapSquare : LineCapFlat;
                pen.SetStartCap(cap);
                pen.SetEndCap(cap);
                pen.SetLineJoin(shape->strokeLineJoin == NSVG_JOIN_ROUND ? LineJoinRound :
                                shape->strokeLineJoin == NSVG_JOIN_BEVEL ? LineJoinBevel : LineJoinMiter);
                pen.SetMiterLimit(shape->miterLimit);
                if (shape->strokeDashCount) {
                    std::vector<float> dash(shape->strokeDashCount);
                    for (size_t i = 0; i < dash.size(); ++i) dash[i] = shape->strokeDashArray[i] / shape->strokeWidth;
                    if (dash.size() % 2) {
                        const auto copy = dash;
                        dash.insert(dash.end(), copy.begin(), copy.end());
                    }
                    pen.SetDashPattern(dash.data(), static_cast<int>(dash.size()));
                    pen.SetDashOffset(shape->strokeDashOffset / shape->strokeWidth);
                }
                pgvec::stroke(g,&pen, &geometry);
            }
        }
        g.Restore(state);
    }
    RectF inkBounds(float w, float h) const override {
        float l = source_->width, t = source_->height, r = 0, b = 0;
        const auto ink = [](const NSVGpaint& color) {
            return color.type == NSVG_PAINT_COLOR && (color.color >> 24) && (color.color & 0xffffff) != 0xffffff;
        };
        for (auto s = source_->shapes; s; s = s->next) {
            if (!(s->flags & NSVG_FLAGS_VISIBLE) || s->opacity <= 0 || (!ink(s->fill) && !ink(s->stroke))) continue;
            const float pad = ink(s->stroke) ? s->strokeWidth * 0.5f : 0;
            l = (std::min)(l, s->bounds[0] - pad); t = (std::min)(t, s->bounds[1] - pad);
            r = (std::max)(r, s->bounds[2] + pad); b = (std::max)(b, s->bounds[3] + pad);
        }
        if (r < l || b < t) return {};
        l = (std::max)(0.0f,l); t = (std::max)(0.0f,t);
        r = (std::min)(source_->width,r); b = (std::min)(source_->height,b);
        return {l*w/source_->width, t*h/source_->height,
                (std::max)(0.0f,r-l)*w/source_->width, (std::max)(0.0f,b-t)*h/source_->height};
    }
private:
    static bool inPaint(int paint) { return paint == NSVG_PAINT_NONE || paint == NSVG_PAINT_COLOR; }
    struct Delete { void operator()(NSVGimage* image) const { nsvgDelete(image); } };
    std::unique_ptr<NSVGimage, Delete> source_;
};
} // namespace

std::shared_ptr<OriginalArtwork> loadOriginal(const nlohmann::json& layer, float w, float h) {
    const auto format = layer.at("format").get<std::string>();
    const auto content = decode(layer.at("content").get_ref<const std::string&>());
    if (format == "pdf") {
        require(content.compare(0, 5, "%PDF-") == 0, "嵌入的原件不是 PDF");
        return std::make_shared<VectorOriginal>(decode(layer.at("render_svg").get_ref<const std::string&>()), w, h);
    }
    if(format=="svg+zlib"){
        for(size_t size=65536;size<=32*1024*1024;size*=2){
            std::string bytes(size,'\0');
            tinfl_decompressor state;
            tinfl_init(&state);
            size_t in=content.size(),out=size;
            auto status=tinfl_decompress(&state,reinterpret_cast<const mz_uint8*>(content.data()),&in,
                reinterpret_cast<mz_uint8*>(bytes.data()),reinterpret_cast<mz_uint8*>(bytes.data()),&out,
                TINFL_FLAG_PARSE_ZLIB_HEADER|TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
            if(status==TINFL_STATUS_HAS_MORE_OUTPUT)continue;
            require(status==TINFL_STATUS_DONE && in==content.size(),"invalid compressed SVG");
            bytes.resize(out);
            return std::make_shared<VectorOriginal>(bytes,w,h);
        }
        throw std::invalid_argument("oversized compressed SVG");
    }
    if (format == "svg") return std::make_shared<VectorOriginal>(content, w, h);
    require(format == "png" || format == "jpeg" || format == "bmp", "不支持的原件格式");
    const bool png = content.compare(0, 8, "\x89PNG\r\n\x1a\n") == 0;
    const bool jpg = content.compare(0, 2, "\xff\xd8") == 0;
    const bool bmp = content.compare(0, 2, "BM") == 0;
    require((format == "png" && png) || (format == "jpeg" && jpg) || (format == "bmp" && bmp),
            "嵌入的原件图像与格式声明不符");
    return std::make_shared<RasterOriginal>(content, w, h);
}

std::shared_ptr<OriginalArtwork> stampArt(const std::string& data,int ink) {
    require(data.size()<=8500000,"图案超过大小上限");
    auto raw=decode(data);
    if(raw.compare(0,8,"\x89PNG\r\n\x1a\n",8)==0)return std::make_shared<RasterOriginal>(raw,0,0,ink);
    return std::make_shared<VectorOriginal>(raw,0,0);
}

std::string decodeAsset(const std::string& asset){ return decode(asset); }
std::string encodeAsset(const std::string& bytes) {
    std::string result;
    result.reserve((bytes.size() + 2) / 3 * 4);
    for (size_t i = 0; i < bytes.size(); i += 3) {
        const auto a = static_cast<unsigned char>(bytes[i]);
        const auto b = i + 1 < bytes.size() ? static_cast<unsigned char>(bytes[i + 1]) : 0;
        const auto c = i + 2 < bytes.size() ? static_cast<unsigned char>(bytes[i + 2]) : 0;
        result.push_back(alphabet[a >> 2]);
        result.push_back(alphabet[(a & 3) * 16 + (b >> 4)]);
        result.push_back(i + 1 < bytes.size() ? alphabet[(b & 15) * 4 + (c >> 6)] : '=');
        result.push_back(i + 2 < bytes.size() ? alphabet[c & 63] : '=');
    }
    return result;
}

std::string readAsset(const std::wstring& path, unsigned long limit) {
    HANDLE file = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
    if (file == INVALID_HANDLE_VALUE) throw std::runtime_error("无法打开原件文件");
    LARGE_INTEGER size{};
    if (!GetFileSizeEx(file, &size) || size.QuadPart <= 0 || size.QuadPart > static_cast<LONGLONG>(limit)) {
        CloseHandle(file);
        throw std::runtime_error("原件文件大小超出限额");
    }
    std::string bytes(static_cast<size_t>(size.QuadPart), '\0');
    DWORD count = 0;
    const BOOL ok = ReadFile(file, bytes.data(), static_cast<DWORD>(bytes.size()), &count, nullptr);
    CloseHandle(file);
    require(ok && count == bytes.size(), "原件文件读取不完整");
    return bytes;
}
} // namespace postal
