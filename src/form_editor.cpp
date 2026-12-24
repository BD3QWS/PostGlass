#include <tinyxml2.h>
#include "panel.hpp"
#include "form_editor.hpp"
#include "editor_ids.h"

#include <commdlg.h>
#include <objbase.h>
#include <algorithm>
#include <cmath>
#include <cwchar>
#include <stdexcept>

using namespace Gdiplus;

namespace postal {
namespace {
struct ScanSize { double width, height; std::wstring name; };
struct FieldInput { std::wstring key; };

std::wstring entry(HWND dialog, int id) {
    wchar_t text[160]{};
    GetDlgItemTextW(dialog, id, text, static_cast<int>(sizeof(text) / sizeof(text[0])));
    return text;
}

double dimension(const std::wstring& value) {
    wchar_t* end = nullptr;
    const double number = std::wcstod(value.c_str(), &end);
    return end == value.c_str() || *end ? 0 : number;
}

INT_PTR CALLBACK sizeDialog(HWND dialog, UINT message, WPARAM wParam, LPARAM lParam) {
    if (message == WM_INITDIALOG) {
        auto input = reinterpret_cast<ScanSize*>(lParam);
        SetWindowLongPtrW(dialog, DWLP_USER, lParam);
        SetWindowTextW(dialog, L"扫描件物理标定");
        SetDlgItemTextW(dialog, IDC_LABEL_NAME, L"名称");
        SetDlgItemTextW(dialog, IDC_LABEL_WIDTH, L"实物宽度 mm");
        SetDlgItemTextW(dialog, IDC_LABEL_HEIGHT, L"高度 mm");
        SetDlgItemTextW(dialog, IDC_LABEL_HINT, L"宽高初值按图像 DPI 估算，请按原件尺寸确认。");
        SetDlgItemTextW(dialog, IDOK, L"确定");
        SetDlgItemTextW(dialog, IDCANCEL, L"取消");
        wchar_t measure[32];
        swprintf(measure, 32, L"%.2f", input->width);
        SetDlgItemTextW(dialog, IDC_FORM_WIDTH, measure);
        swprintf(measure, 32, L"%.2f", input->height);
        SetDlgItemTextW(dialog, IDC_FORM_HEIGHT, measure);
        SetDlgItemTextW(dialog, IDC_FORM_NAME, input->name.c_str());
        return TRUE;
    }
    if (message != WM_COMMAND) return FALSE;
    if (LOWORD(wParam) == IDCANCEL) { panel::finish(dialog, IDCANCEL); return TRUE; }
    if (LOWORD(wParam) != IDOK) return FALSE;
    auto input = reinterpret_cast<ScanSize*>(GetWindowLongPtrW(dialog, DWLP_USER));
    const auto width = dimension(entry(dialog, IDC_FORM_WIDTH));
    const auto height = dimension(entry(dialog, IDC_FORM_HEIGHT));
    const auto name = entry(dialog, IDC_FORM_NAME);
    if (name.empty() || name.size() > 128 || !std::isfinite(width) || !std::isfinite(height) ||
        width < 10 || width > 2000 || height < 10 || height > 2000) {
        panel::notify(dialog, L"请输入模板名称，并填写 10–2000 mm 范围内的实物宽高。", L"纸张尺寸", MB_ICONWARNING);
        return TRUE;
    }
    *input = {width, height, name};
    panel::finish(dialog, IDOK);
    return TRUE;
}

INT_PTR CALLBACK fieldDialog(HWND dialog, UINT message, WPARAM wParam, LPARAM lParam) {
    if (message == WM_INITDIALOG) {
        SetWindowLongPtrW(dialog, DWLP_USER, lParam);
        SetWindowTextW(dialog, L"绑定数据字段");
        SetDlgItemTextW(dialog, IDC_LABEL_FIELD, L"字段键");
        SetDlgItemTextW(dialog, IDOK, L"确定");
        SetDlgItemTextW(dialog, IDCANCEL, L"取消");
        const auto input = reinterpret_cast<FieldInput*>(lParam);
        SetDlgItemTextW(dialog, IDC_FORM_FIELD, input->key.c_str());
        return TRUE;
    }
    if (message != WM_COMMAND) return FALSE;
    if (LOWORD(wParam) == IDCANCEL) { panel::finish(dialog, IDCANCEL); return TRUE; }
    if (LOWORD(wParam) != IDOK) return FALSE;
    auto input = reinterpret_cast<FieldInput*>(GetWindowLongPtrW(dialog, DWLP_USER));
    const auto key = entry(dialog, IDC_FORM_FIELD);
    if (key.empty() || key.size() > 64 || key.find_first_not_of(
            L"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") != std::wstring::npos) {
        panel::notify(dialog, L"字段键使用 1–64 个英文字母、数字、下划线或连字符。", L"字段绑定", MB_ICONWARNING);
        return TRUE;
    }
    input->key = key;
    panel::finish(dialog, IDOK);
    return TRUE;
}

std::wstring uniqueName() {
    GUID guid{};
    if (FAILED(CoCreateGuid(&guid))) throw std::runtime_error("cannot allocate template id");
    wchar_t value[40]{};
    StringFromGUID2(guid, value, 40);
    return std::wstring(value + 1, 36);
}

std::wstring basename(const std::wstring& path) { return path.substr(path.find_last_of(L"\\/") + 1); }
} // namespace
void proofEditorPanel(HWND owner,bool field){
    ScanSize size{210,148,L"标定测试"};FieldInput key{L"sender"};
    panel::show(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(field?IDD_FORM_FIELD:IDD_FORM_SCAN),owner,
        field?fieldDialog:sizeDialog,field?LPARAM(&key):LPARAM(&size));
}
std::wstring chooseFormFile(HWND owner, bool save, const wchar_t* filter, const wchar_t* extension, const std::wstring& initial) {
    wchar_t path[MAX_PATH]{};
    OPENFILENAMEW file{};
    file.lStructSize = sizeof(file);
    file.hwndOwner = owner;
    file.lpstrFilter = filter;
    file.lpstrDefExt = extension;
    file.lpstrInitialDir = initial.empty() ? nullptr : initial.c_str();
    file.lpstrFile = path;
    file.nMaxFile = MAX_PATH;
    file.Flags = OFN_EXPLORER | OFN_NOCHANGEDIR | OFN_PATHMUSTEXIST |
                 (save ? OFN_OVERWRITEPROMPT : OFN_FILEMUSTEXIST);
    const BOOL ok = save ? GetSaveFileNameW(&file) : GetOpenFileNameW(&file);
    return ok ? std::wstring(path) : std::wstring{};
}

bool FormEditor::importScan(HWND owner) {
    if (form_ && panel::notify(owner, L"打开新底图会替换当前草稿。继续吗？", L"导入底图",
                             MB_YESNO | MB_DEFBUTTON2) != IDYES) return false;
    const auto path = chooseFormFile(owner, false, L"模板或底图 (*.cpform;*.png;*.jpg;*.jpeg;*.bmp;*.svg)\0*.cpform;*.png;*.jpg;*.jpeg;*.bmp;*.svg\0\0", nullptr);
    if (path.empty()) return false;
    if(!_wcsicmp(path.substr(path.find_last_of('.')+1).c_str(),L"cpform")){
        auto draft=loadForm(path);
        draft.document["id"]="scan-"+utf8(uniqueName());
        draft.document["name"]=draft.document.at("name").get<std::string>()+"（副本）";
        form_=std::move(draft);selected_=-1;anchor_.reset();tool_=EditorTool::Select;
        return true;
    }
    ScanSize size{210,297,L"自定义套打模板"};
    if(!_wcsicmp(path.substr(path.find_last_of('.')+1).c_str(),L"svg")){
        tinyxml2::XMLDocument doc;
        auto svg=readAsset(path);
        if(doc.Parse(svg.c_str(),svg.size())!=tinyxml2::XML_SUCCESS||!doc.RootElement())throw std::runtime_error("SVG 解析失败");
        auto mm=[](const char* dim){
            if(!dim)return 0.;
            char* end=nullptr;double v=strtod(dim,&end);
            return v*(strcmp(end,"mm")==0?1:strcmp(end,"cm")==0?10:strcmp(end,"in")==0?25.4:strcmp(end,"pt")==0?25.4/72:25.4/96);
        };
        auto svgRoot=doc.RootElement();
        auto w=mm(svgRoot->Attribute("width")),h=mm(svgRoot->Attribute("height"));
        if(w>=10&&h>=10&&w<=2000&&h<=2000){size.width=w;size.height=h;}
    }else{
    Bitmap bitmap(path.c_str());
    if (bitmap.GetLastStatus() != Ok || !bitmap.GetWidth() || !bitmap.GetHeight()) throw std::runtime_error("unreadable scan");
    float dpiX = bitmap.GetHorizontalResolution(), dpiY = bitmap.GetVerticalResolution();
    if (!(dpiX > 0) || !(dpiY > 0)) dpiX = dpiY = 96;
    size=ScanSize{std::clamp(bitmap.GetWidth() * 25.4 / dpiX, 10.0, 2000.0),
                  std::clamp(bitmap.GetHeight() * 25.4 / dpiY, 10.0, 2000.0), L"自定义套打模板"};
    }
    if (panel::show(GetModuleHandleW(nullptr), MAKEINTRESOURCEW(IDD_FORM_SCAN), owner, sizeDialog,
                       reinterpret_cast<LPARAM>(&size)) != IDOK) return false;
    auto extension = utf8(path.substr(path.find_last_of('.') + 1));
    for (auto& c : extension) if (c >= 'A' && c <= 'Z') c += 'a' - 'A';
    if (extension == "jpg") extension = "jpeg";
    const Json dimensions{{"width", size.width}, {"height", size.height}};
    Json doc{{"version", 2}, {"units", "mm"}, {"id", "scan-" + utf8(uniqueName())}, {"name", utf8(size.name)},
             {"category", "本地原件"}, {"paper", dimensions}, {"recommended_paper_size_mm", dimensions},
             {"paper_material", "与原件一致的纸张"}, {"printer_type_hint", "按原件材质选择打印机"}, {"feed_edge", "short"},
             {"provenance", {{"status", "user-original"}, {"note", "用户导入原件，宽高经用户确认。"},
                             {"sources", Json::array({utf8(basename(path))})}}},
             {"blank_layer", {{"format", extension}, {"content", encodeAsset(readAsset(path))}}},
             {"fields", Json::object()}, {"fill_layer", Json::array()}};
    form_ = parseForm(doc.dump());selected_=-1;
    anchor_.reset();
    return true;
}

Form FormEditor::save(const std::wstring& destination) const {
    if (!form_) throw std::runtime_error("no editor draft");
    exportOriginalPreview(*form_, destination + L".preview.png");
    saveForm(*form_, destination);
    return *form_;
}

RectF FormEditor::paper(RectF area) const {
    if (!form_ || area.Width <= 0 || area.Height <= 0) return {};
    const float ratio = (std::min)(area.Width / form_->width(), area.Height / form_->height());
    const float w = ratio * form_->width(), h = ratio * form_->height();
    return {area.X + (area.Width - w) / 2, area.Y + (area.Height - h) / 2, w, h};
}

PointF FormEditor::point(RectF area, float x, float y) const {
    const RectF b = paper(area);
    return {std::clamp((x - b.X) * form_->width() / b.Width, 0.0f, form_->width()),
            std::clamp((y - b.Y) * form_->height() / b.Height, 0.0f, form_->height())};
}

bool FormEditor::begin(RectF area, float x, float y) {
    if (!paper(area).Contains(x, y)) return false;
    cursor_ = point(area, x, y);
    selected_=-1;
    if(tool_==EditorTool::Select){
        auto& nodes=form_->document["fill_layer"];
        for(int i=int(nodes.size())-1;i>=0;--i){
            auto v=nodes[i]["box"].get<std::vector<float>>();
            RectF b(v[0],v[1],v[2],v[3]);
            if(b.Contains(cursor_.X,cursor_.Y)){
                selected_=i;
                sizing_=cursor_.X>b.GetRight()-(std::min)(2.5f,b.Width*.35f)&&cursor_.Y>b.GetBottom()-(std::min)(2.5f,b.Height*.35f);
                break;
            }
        }
        if(selected_<0)return false;
    }
    anchor_ = cursor_;
    return true;
}

void FormEditor::move(RectF area, float x, float y) { if (anchor_ && !paper(area).IsEmptyArea()) cursor_ = point(area, x, y); }

void FormEditor::finish(HWND owner) {
    if (!anchor_) return;
    const auto start = *anchor_;
    anchor_.reset();
    auto& doc = form_->document;
    auto& nodes = doc["fill_layer"];
    if(tool_==EditorTool::Select){
        if(selected_<0)return;
        auto& box=nodes.at(selected_)["box"];
        auto v=box.get<std::vector<float>>();
        if(sizing_){
            v[2]=std::clamp(v[2]+cursor_.X-start.X,.5f,form_->width()-v[0]);
            v[3]=std::clamp(v[3]+cursor_.Y-start.Y,.5f,form_->height()-v[1]);
        }else{
            v[0]=std::clamp(v[0]+cursor_.X-start.X,0.f,form_->width()-v[2]);
            v[1]=std::clamp(v[1]+cursor_.Y-start.Y,0.f,form_->height()-v[3]);
        }
        box=v;return;
    }
    if (nodes.size() >= 1000) throw std::runtime_error("instruction limit");
    const float width = std::abs(cursor_.X - start.X), height = std::abs(cursor_.Y - start.Y);
    if (width < 1 || height < 1) return;
    Json node{{"box", {(std::min)(start.X, cursor_.X), (std::min)(start.Y, cursor_.Y), width, height}}};
    {
        size_t index=nodes.size()+1;
        while(doc["fields"].contains("field_"+std::to_string(index)))++index;
        FieldInput input{L"field_"+std::to_wstring(index)};
        if (panel::show(GetModuleHandleW(nullptr), MAKEINTRESOURCEW(IDD_FORM_FIELD), owner, fieldDialog,
                           reinterpret_cast<LPARAM>(&input)) != IDOK) return;
        const auto key = utf8(input.key);
        if (doc["fields"].size() >= 256 && !doc["fields"].contains(key)) throw std::runtime_error("field limit");
        doc["fields"][key] = key;
        node["field"] = key;
        node["type"] = tool_ == EditorTool::Field ? "field" : tool_ == EditorTool::Barcode ? "barcode" : tool_==EditorTool::Check?"check":"qr";
        if (tool_ == EditorTool::Barcode) node["symbology"] = "code128";
    }
    nodes.push_back(std::move(node));
}

void FormEditor::eraseSelected(){
    if(!form_||selected_<0)return;
    auto& nodes=form_->document["fill_layer"];
    auto key=nodes.at(selected_).value("field","");
    nodes.erase(size_t(selected_));selected_=-1;
    for(auto& n:nodes)if(n.value("field","")==key)return;
    if(form_->hasBack())for(auto& n:form_->document.at("back").at("fill_layer"))if(n.value("field","")==key)return;
    form_->document["fields"].erase(key);
}
void FormEditor::undo() {
    selected_=-1;
    if (!form_) return;
    auto& nodes = form_->document["fill_layer"];
    if (!nodes.empty()) {
        const auto removed = nodes.back().value("field", "");
        nodes.erase(nodes.size() - 1);
        if (!removed.empty() && std::none_of(nodes.begin(), nodes.end(), [&](const Json& node) {
                return node.value("field", "") == removed;
            })) form_->document["fields"].erase(removed);
    }
}

void FormEditor::draw(Graphics& g, RectF area, const Palette& colors) const {
    const auto b = paper(area);
    if (b.IsEmptyArea()) return;
    const auto transform = g.Save();
    g.TranslateTransform(b.X, b.Y);
    g.ScaleTransform(b.Width / form_->width(), b.Height / form_->height());
    renderForm(g, *form_, {}, true);
    Pen guide(colors.focus, 0.35f);
    guide.SetDashStyle(DashStyleDash);
    int index=0;
    for (const auto& node : form_->document.at("fill_layer")) {
        if(index++==selected_){
            auto v=node.at("box").get<std::vector<float>>();
            Pen selection(Color(0xff008966),.55f);
            g.DrawRectangle(&selection,v[0],v[1],v[2],v[3]);
            SolidBrush handle(Color(0xff008966));
            g.FillRectangle(&handle,v[0]+v[2]-1.5f,v[1]+v[3]-1.5f,1.5f,1.5f);
        }
        const auto& box = node.at("box");
        g.DrawRectangle(&guide, box[0].get<float>(), box[1].get<float>(), box[2].get<float>(), box[3].get<float>());
    }
    if (anchor_) {
        g.DrawRectangle(&guide, (std::min)(anchor_->X, cursor_.X), (std::min)(anchor_->Y, cursor_.Y),
                             std::abs(anchor_->X - cursor_.X), std::abs(anchor_->Y - cursor_.Y));
    }
    g.Restore(transform);
}
} // namespace postal
