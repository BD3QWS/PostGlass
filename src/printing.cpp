#include "printing.hpp"
#include "panel.hpp"
#include "storage.hpp"
#include "editor_ids.h"
#include <commdlg.h>
#include <winspool.h>
#include <algorithm>
#include <cmath>
#include <cwchar>
#include <cstring>
#include <cstddef>
#include <stdexcept>

namespace postal {
namespace {
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

Calibration readCalibration(const Json& data) {
    const auto value = [&](const char* key, int low, int high) {
        const auto& item = data.at(key);
        require(item.is_number_integer() && item >= low && item <= high, "打印校准值超出范围");
        return item.get<int>();
    };
    return {value("x", -200, 200), value("y", -200, 200),
            value("sx", 900, 1100), value("sy", 900, 1100)};
}

Json saveCalibration(const Calibration& c) {
    return {{"x", c.xTenths}, {"y", c.yTenths}, {"sx", c.xScaleTenths}, {"sy", c.yScaleTenths}};
}

struct CalibrationDialog {
    std::wstring scope;
    Calibration value;
};

void putTenths(HWND dialog, int id, int value) {
    wchar_t text[24]{};
    swprintf(text, 24, L"%.1f", value / 10.0);
    SetDlgItemTextW(dialog, id, text);
}

bool getTenths(HWND dialog, int id, int low, int high, int& target) {
    wchar_t text[24]{}, *end = nullptr;
    GetDlgItemTextW(dialog, id, text, 24);
    const double value = std::wcstod(text, &end) * 10;
    if (end == text || *end || !std::isfinite(value) || value < low || value > high) return false;
    const auto rounded = std::lround(value);
    if (std::abs(value - rounded) > 0.0001) return false;
    target = static_cast<int>(rounded);
    return true;
}

INT_PTR CALLBACK calibrationDialog(HWND dialog, UINT msg, WPARAM command, LPARAM data) {
    if (msg == WM_INITDIALOG) {
        const auto state = reinterpret_cast<CalibrationDialog*>(data);
        SetWindowLongPtrW(dialog, DWLP_USER, data);
        SetWindowTextW(dialog, L"打印偏移与缩放");
        SetDlgItemTextW(dialog, IDC_CAL_SCOPE, state->scope.c_str());
        SetDlgItemTextW(dialog, IDC_CAL_LABEL_X, L"X 偏移 mm");
        SetDlgItemTextW(dialog, IDC_CAL_LABEL_Y, L"Y 偏移 mm");
        SetDlgItemTextW(dialog, IDC_CAL_LABEL_SX, L"X 缩放 %");
        SetDlgItemTextW(dialog, IDC_CAL_LABEL_SY, L"Y 缩放 %");
        SetDlgItemTextW(dialog, IDC_CAL_HINT, L"右移、下移为正。偏移 −20.0 至 20.0 mm，缩放 90.0% 至 110.0%。");
        SetDlgItemTextW(dialog, IDOK, L"保存");
        SetDlgItemTextW(dialog, IDCANCEL, L"取消");
        putTenths(dialog, IDC_CAL_X, state->value.xTenths);
        putTenths(dialog, IDC_CAL_Y, state->value.yTenths);
        putTenths(dialog, IDC_CAL_SX, state->value.xScaleTenths);
        putTenths(dialog, IDC_CAL_SY, state->value.yScaleTenths);
        return TRUE;
    }
    if (msg != WM_COMMAND) return FALSE;
    if (LOWORD(command) == IDCANCEL) { panel::finish(dialog, IDCANCEL); return TRUE; }
    if (LOWORD(command) != IDOK) return FALSE;
    Calibration values;
    if (!getTenths(dialog, IDC_CAL_X, -200, 200, values.xTenths) ||
        !getTenths(dialog, IDC_CAL_Y, -200, 200, values.yTenths) ||
        !getTenths(dialog, IDC_CAL_SX, 900, 1100, values.xScaleTenths) ||
        !getTenths(dialog, IDC_CAL_SY, 900, 1100, values.yScaleTenths)) {
        panel::notify(dialog, L"请在范围内输入至多一位小数。", L"打印偏移与缩放", MB_OK | MB_ICONINFORMATION);
        return TRUE;
    }
    reinterpret_cast<CalibrationDialog*>(GetWindowLongPtrW(dialog, DWLP_USER))->value = values;
    panel::finish(dialog, IDOK);
    return TRUE;
}

HGLOBAL fromBytes(const std::vector<BYTE>& bytes) {
    if (bytes.empty()) return nullptr;
    HGLOBAL handle = GlobalAlloc(GMEM_MOVEABLE, bytes.size());
    if (!handle) throw std::bad_alloc();
    void* address = GlobalLock(handle);
    if (!address) { GlobalFree(handle); throw std::bad_alloc(); }
    std::memcpy(address, bytes.data(), bytes.size());
    GlobalUnlock(handle);
    return handle;
}

std::vector<BYTE> fromGlobal(HGLOBAL handle) {
    if (!handle) return {};
    const auto size = GlobalSize(handle);
    std::vector<BYTE> bytes(size);
    if (size) {
        const void* address = GlobalLock(handle);
        require(address != nullptr, "无法读取打印机设置");
        std::memcpy(bytes.data(), address, size);
        GlobalUnlock(handle);
    }
    return bytes;
}

DEVMODEW* model(std::vector<BYTE>& mode) {
    constexpr size_t minimum = offsetof(DEVMODEW, dmDuplex) + sizeof(short);
    if (mode.size() < minimum) return nullptr;
    auto data = reinterpret_cast<DEVMODEW*>(mode.data());
    return data->dmSize >= minimum && static_cast<size_t>(data->dmSize) + data->dmDriverExtra <= mode.size()
        ? data : nullptr;
}

bool driverMode(HWND owner, std::wstring name, std::vector<BYTE>& input, short duplex = DMDUP_SIMPLEX) {
    auto dm = model(input);
    if (!dm) return false;
    HANDLE printer = nullptr;
    if (!OpenPrinterW(name.data(), &printer, nullptr)) return false;
    const LONG size = DocumentPropertiesW(owner, printer, name.data(), nullptr, nullptr, 0);
    bool accepted = false;
    try {
        if (size >= static_cast<LONG>(offsetof(DEVMODEW, dmDuplex) + sizeof(short))) {
            std::vector<BYTE> result(static_cast<size_t>(size));
            accepted = DocumentPropertiesW(owner, printer, name.data(), reinterpret_cast<DEVMODEW*>(result.data()),
                                           dm, DM_IN_BUFFER | DM_OUT_BUFFER) == IDOK;
            auto normalized = model(result);
            accepted = accepted && normalized &&
                (!(normalized->dmFields & DM_COPIES) || normalized->dmCopies == 1) &&
                (!(normalized->dmFields & DM_SCALE) || normalized->dmScale == 100) &&
                ((normalized->dmFields & DM_DUPLEX) ? normalized->dmDuplex == duplex : duplex == DMDUP_SIMPLEX);
            if (accepted) input = std::move(result);
        }
    } catch (...) {
        ClosePrinter(printer);
        throw;
    }
    ClosePrinter(printer);
    return accepted;
}

void onePass(DEVMODEW& dm) {
    if (dm.dmFields & DM_COPIES) dm.dmCopies = 1;
    if (dm.dmFields & DM_SCALE) dm.dmScale = 100;
    if (dm.dmFields & DM_DUPLEX) dm.dmDuplex = DMDUP_SIMPLEX;
}

std::pair<float, float> sizeOn(HDC dc) {
    if (!dc) return {};
    const int x = GetDeviceCaps(dc, LOGPIXELSX), y = GetDeviceCaps(dc, LOGPIXELSY);
    if (x <= 0 || y <= 0) return {};
    return {GetDeviceCaps(dc, PHYSICALWIDTH) * 25.4f / x, GetDeviceCaps(dc, PHYSICALHEIGHT) * 25.4f / y};
}
} // namespace

PageRender PrintProfiles::page(PrintMode mode, const std::wstring& printer, bool preview) const {
    Calibration device;
    const auto position = devices.find(printer);
    if (position != devices.end()) device = position->second;
    // 校准叠加规则：全局偏移与单打印机偏移相加（0.1 mm 为单位，右/下为正）；X/Y 缩放比例分别相乘。
    return {mode, preview, false, (global.xTenths + device.xTenths) / 10.0f,
            (global.yTenths + device.yTenths) / 10.0f,
            global.xScaleTenths / 1000.0f * device.xScaleTenths / 1000.0f,
            global.yScaleTenths / 1000.0f * device.yScaleTenths / 1000.0f};
}

PrintProfiles loadPrintProfiles(const Storage& storage) {
    PrintProfiles profiles;
    const auto saved = storage.printProfiles();
    if (saved.empty()) {
        const auto legacy = storage.calibration();
        profiles.global.xTenths = legacy.first * 10;
        profiles.global.yTenths = legacy.second * 10;
        return profiles;
    }
    const auto data = Json::parse(utf8(saved));
    profiles.global = readCalibration(data.at("global"));
    const auto& devices = data.at("printers");
    require(devices.is_object(), "打印机校准配置无效");
    for (auto item = devices.begin(); item != devices.end(); ++item) {
        profiles.devices.emplace(wide(item.key()), readCalibration(item.value()));
    }
    return profiles;
}

void savePrintProfiles(const Storage& storage, const PrintProfiles& profiles) {
    Json devices = Json::object();
    for (const auto& item : profiles.devices) devices[utf8(item.first)] = saveCalibration(item.second);
    storage.savePrintProfiles(wide(Json{{"global", saveCalibration(profiles.global)}, {"printers", devices}}.dump(2)));
}

bool editCalibration(HWND owner, const std::wstring& scope, Calibration& value) {
    CalibrationDialog dialog{scope, value};
    if (panel::show(GetModuleHandleW(nullptr), MAKEINTRESOURCEW(IDD_PRINT_CAL), owner, calibrationDialog,
                       reinterpret_cast<LPARAM>(&dialog)) != IDOK) return false;
    value = dialog.value;
    return true;
}

PrintTarget::~PrintTarget() { if (dc_) DeleteDC(dc_); }

bool PrintTarget::choose(HWND owner, bool defaultOnly) {
    PRINTDLGW dialog{};
    dialog.lStructSize = sizeof(dialog);
    dialog.hwndOwner = owner;
    dialog.Flags = defaultOnly ? PD_RETURNDEFAULT : PD_PRINTSETUP;
    try {
        if (!defaultOnly) {
            dialog.hDevMode = fromBytes(mode_);
            dialog.hDevNames = fromBytes(names_);
        }
        if (!PrintDlgW(&dialog)) {
            const DWORD error = CommDlgExtendedError();
            if (dialog.hDevMode) GlobalFree(dialog.hDevMode);
            if (dialog.hDevNames) GlobalFree(dialog.hDevNames);
            dialog.hDevMode = dialog.hDevNames = nullptr;
            require(defaultOnly || !error, "打印机对话框无法打开");
            return false;
        }
        auto mode = fromGlobal(dialog.hDevMode);
        auto names = fromGlobal(dialog.hDevNames);
        if (dialog.hDevMode) GlobalFree(dialog.hDevMode);
        if (dialog.hDevNames) GlobalFree(dialog.hDevNames);
        dialog.hDevMode = dialog.hDevNames = nullptr;
        auto dm = model(mode);
        require(dm && names.size() >= sizeof(DEVNAMES), "打印机未返回可用配置");
        const auto dn = reinterpret_cast<const DEVNAMES*>(names.data());
        const auto textAt = [&](WORD offset) {
            const auto length = names.size() / sizeof(wchar_t);
            require(offset < length, "打印机名称无效");
            const auto base = reinterpret_cast<const wchar_t*>(names.data());
            const auto end = std::find(base + offset, base + length, L'\0');
            require(end != base + length, "打印机名称无效");
            return std::wstring(base + offset, end);
        };
        auto name = textAt(dn->wDeviceOffset);
        auto port = textAt(dn->wOutputOffset);
        onePass(*dm);
        require(driverMode(owner, name, mode), "此驱动未接受单面、100% 缩放的作业配置");
        HDC dc = CreateDCW(L"WINSPOOL", name.c_str(), nullptr, model(mode));
        require(dc != nullptr, "无法打开所选打印机");
        if (dc_) DeleteDC(dc_);
        dc_ = dc;
        name_ = std::move(name);
        port_ = std::move(port);
        mode_ = std::move(mode);
        names_ = std::move(names);
        return true;
    } catch (...) {
        if (dialog.hDevMode) GlobalFree(dialog.hDevMode);
        if (dialog.hDevNames) GlobalFree(dialog.hDevNames);
        throw;
    }
}

void PrintTarget::connectPdf(){
    name_=L"Microsoft Print to PDF";
    port_=L"PORTPROMPT:";
    HANDLE h{};
    require(OpenPrinterW(name_.data(),&h,nullptr)!=0,"无法打开 Microsoft Print to PDF");
    const auto n=DocumentPropertiesW(nullptr,h,name_.data(),nullptr,nullptr,0);
    if(n>0)mode_.resize(n);
    const bool ok=n>0 && DocumentPropertiesW(nullptr,h,name_.data(),reinterpret_cast<DEVMODEW*>(mode_.data()),nullptr,DM_OUT_BUFFER)==IDOK;
    ClosePrinter(h);
    require(ok,"无法读取 PDF 驱动");
    selectSheet(DMPAPER_A4,true);
}
void PrintTarget::selectSheet(short code,bool landscape){
    auto candidate=mode_;
    auto dm=model(candidate);
    require(dm && (code==DMPAPER_A4||code==DMPAPER_A3),"请先选择打印机");
    dm->dmFields&=~(DM_FORMNAME|DM_PAPERWIDTH|DM_PAPERLENGTH);
    dm->dmFields|=DM_PAPERSIZE|DM_ORIENTATION;
    dm->dmPaperSize=code;
    dm->dmOrientation=landscape?DMORIENT_LANDSCAPE:DMORIENT_PORTRAIT;
    onePass(*dm);
    require(driverMode(nullptr,name_,candidate),"驱动拒绝纸型");
    auto dc=CreateDCW(L"WINSPOOL",name_.c_str(),nullptr,model(candidate));
    require(dc!=nullptr,"无法创建打印上下文");
    float w=code==DMPAPER_A4?210:297,h=code==DMPAPER_A4?297:420;
    if(landscape)std::swap(w,h);
    const auto size=sizeOn(dc);
    if(!paperMatches(size.first,size.second,w,h)){
        DeleteDC(dc);
        throw std::runtime_error("驱动不支持所选纸张或方向，请改用打印机属性");
    }
    if(dc_)DeleteDC(dc_);
    dc_=dc;
    mode_=std::move(candidate);
}
void PrintTarget::preflight(const Form& f,const Values& v,const PageRender& page) const {
    validatePrinterPage(dc_,f,v,page);
}

bool PrintTarget::matchPaper(const Form& form) {
    if (!dc_) return false;
    const auto input = reinterpret_cast<const DEVMODEW*>(mode_.data());
    const auto accept = [&](short code, bool landscape, int custom) {
        auto candidate = mode_;
        auto dm = model(candidate);
        dm->dmFields |= DM_ORIENTATION;
        dm->dmOrientation = landscape ? DMORIENT_LANDSCAPE : DMORIENT_PORTRAIT;
        dm->dmFields &= ~(DM_FORMNAME | DM_PAPERWIDTH | DM_PAPERLENGTH | DM_PAPERSIZE);
        dm->dmPaperSize = code;
        if (code) dm->dmFields |= DM_PAPERSIZE;
        if (custom) {
            dm->dmFields |= DM_PAPERWIDTH | DM_PAPERLENGTH;
            dm->dmPaperWidth = static_cast<short>(std::lround((landscape ? form.height() : form.width()) * 10));
            dm->dmPaperLength = static_cast<short>(std::lround((landscape ? form.width() : form.height()) * 10));
        }
        onePass(*dm);
        if (!driverMode(nullptr, name_, candidate)) return false;
        HDC updated = CreateDCW(L"WINSPOOL", name_.c_str(), nullptr, model(candidate));
        if (!updated) return false;
        const auto size = sizeOn(updated);
        if (std::abs(size.first - form.width()) > 0.6f || std::abs(size.second - form.height()) > 0.6f) {
            DeleteDC(updated);
            return false;
        }
        DeleteDC(dc_);
        dc_ = updated;
        mode_ = std::move(candidate);
        return true;
    };
    const int count = DeviceCapabilitiesW(name_.c_str(), port_.c_str(), DC_PAPERS, nullptr, input);
    const int sizeCount = DeviceCapabilitiesW(name_.c_str(), port_.c_str(), DC_PAPERSIZE, nullptr, input);
    if (count > 0 && count == sizeCount && count <= 4096) {
        std::vector<WORD> codes(count);
        std::vector<POINT> sizes(count);
        if (DeviceCapabilitiesW(name_.c_str(), port_.c_str(), DC_PAPERS, reinterpret_cast<LPWSTR>(codes.data()), input) == count &&
            DeviceCapabilitiesW(name_.c_str(), port_.c_str(), DC_PAPERSIZE, reinterpret_cast<LPWSTR>(sizes.data()), input) == count) {
            for (int i = 0; i < count; ++i) {
                for (bool landscape : {false, true}) {
                    const auto width = (landscape ? sizes[i].y : sizes[i].x) / 10.0f;
                    const auto height = (landscape ? sizes[i].x : sizes[i].y) / 10.0f;
                    if (std::abs(width - form.width()) <= 0.6f && std::abs(height - form.height()) <= 0.6f &&
                        accept(static_cast<short>(codes[i]), landscape, 0)) return true;
                }
            }
        }
    }
    return accept(DMPAPER_USER, false, 1) || accept(0, false, 1) ||
           accept(DMPAPER_USER, true, 1) || accept(0, true, 1);
}

std::pair<float, float> PrintTarget::paper() const { return sizeOn(dc_); }

bool PrintTarget::matches(const Form& form) const {
    const auto size = paper();
    return ready() && paperMatches(size.first, size.second, form.width(), form.height());
}

void PrintTarget::beginProof(const std::wstring& file){
    require(!proof_ && name_==L"Microsoft Print to PDF" && dc_,"需要 PDF 打印机");
    DOCINFOW job{};job.cbSize=sizeof(job);
    job.lpszDocName=L"PostGlass · 全库校样";
    job.lpszOutput=file.c_str();
    require(StartDocW(dc_,&job)>0,"无法创建校样");
    proof_=true;
}
void PrintTarget::finishProof(){
    if(!proof_)return;
    proof_=false;
    require(EndDoc(dc_)>0,"无法完成校样");
}
void PrintTarget::submit(const Form& form, const Values& values, const PageRender& page,
                         int copies, const wchar_t* output, Duplex duplex,const std::vector<Values>* batch) const {
    require(dc_ && (page.placement.anchor || matches(form)), "纸张尺寸尚未匹配");
    const bool paired = duplex != Duplex::None && page.mode != PrintMode::Calibration;
    struct LocalDC {
        HDC handle = nullptr;
        ~LocalDC() { if (handle) DeleteDC(handle); }
    } duplexDC;
    HDC dc = dc_;
    PageRender front = page, back = page;
    if (paired) {
        require(form.duplexSheet(), "当前单式由独立联次组成，请分别打印");
        auto candidate = mode_;
        const short binding = duplex == Duplex::ShortEdge ? DMDUP_HORIZONTAL : DMDUP_VERTICAL;
        auto dm = model(candidate);
        require(dm && DeviceCapabilitiesW(name_.c_str(), port_.c_str(), DC_DUPLEX, nullptr, dm) == 1,
                "此驱动未提供自动双面打印，请分别打印正面和背面");
        dm->dmFields |= DM_DUPLEX;
        dm->dmDuplex = binding;
        require(driverMode(nullptr, name_, candidate, binding), "驱动拒绝当前纸张的双面设置");
        duplexDC.handle = CreateDCW(L"WINSPOOL", name_.c_str(), nullptr, model(candidate));
        require(duplexDC.handle != nullptr, "无法打开双面打印作业");
        dc = duplexDC.handle;
        front.back = false;
        back.back = true;
        if (page.mode == PrintMode::Overlay) {
            const auto dataOn = [&](bool reverse) {
                const auto& layers = form.side(reverse).at("fill_layer");
                return std::any_of(layers.begin(), layers.end(), [&](const Json& field) {
                    const auto value = values.find(field.at("field").get<std::string>());
                    if (value == values.end() || value->second.empty()) return false;
                    return field.at("type") != "check" || value->second == "1" || value->second == "true";
                });
            };
            require(dataOn(false) || dataOn(true) || page.postmark.has_value(),
                    "填空层没有可打印的数据，请先载入填单 JSON 或添加日戳");
            front.allowEmptyOverlay = true;
            back.allowEmptyOverlay = true;
        }
    }
    validatePrinterPage(dc, form, values, front);
    if (paired) validatePrinterPage(dc, form, values, back);
    if(batch){
        require(!batch->empty()&&batch->size()<=1000&&!page.serial,"CSV 批次无效");
        for(auto& row:*batch){
            validatePrinterPage(dc,form,row,front);
            if(paired)validatePrinterPage(dc,form,row,back);
            Gdiplus::Bitmap probe(1,1);Gdiplus::Graphics g(&probe);
            auto a=front,b=back;
            a.placement.rows=a.placement.cols=b.placement.rows=b.placement.cols=1;
            a.placement.cuts=b.placement.cuts=false;
            require(renderForm(g,form,row,a).empty()&&(!paired||renderForm(g,form,row,b).empty()),"CSV 批次含无效字段，未提交打印");
        }
    }
    const int perPage=page.placement.anchor?page.placement.rows*page.placement.cols:1;
    if(page.serial)numbered(form,values,std::clamp(copies,1,99)*perPage-1);
    const auto title = page.mode == PrintMode::Calibration ? std::wstring(L"套打校准测试页") : form.name();
    DOCINFOW job{};
    job.cbSize = sizeof(job);
    job.lpszDocName = title.c_str();
    job.lpszOutput = output;
    require(!proof_ || (!paired && !output && copies==1),"校样配置错误");
    if(!proof_)require(StartDocW(dc, &job) > 0, "无法创建打印作业");
    try {
        const int count = batch?int((batch->size()+perPage-1)/perPage):page.mode == PrintMode::Calibration ? 1 : std::clamp(copies, 1, 99);
        const auto print = [&](const PageRender& side,const Values& row) {
            require(StartPage(dc) > 0, "无法开始打印页面");
            renderPrinterPage(dc, form, row, side);
            require(EndPage(dc) > 0, "打印页面未完成");
        };
        for (int index = 0; index < count; ++index) {
            front.rows=back.rows=batch;
            front.firstRow=back.firstRow=size_t(index)*perPage;
            auto row=batch?batch->at(front.firstRow):page.serial?numbered(form,values,index*perPage):values;
            print(front,row);
            if (paired) print(back,row);
        }
        if(!proof_)require(EndDoc(dc) > 0, "打印作业未完成");
    } catch (...) {
        AbortDoc(dc);
        throw;
    }
}
} // namespace postal
