#pragma once
#include "glass.hpp"
#include "original.hpp"
#include "postmark.hpp"
#include <json.hpp>
#include <map>
#include <optional>
#include <string>
#include <vector>

namespace postal {
using Json = nlohmann::json;
using Values = std::map<std::string, std::string>;
enum class PrintMode { Blank, Overlay, Full, Calibration };

struct SheetPlacement {
    int anchor=0; // 0 exact, 1 upper left, 2 centre
    int x=0,y=0;
    int rows=1,cols=1,gap=0;
    bool cuts=false,paperInk=true;
    int stock=0;
    float width=0,height=0;
 // tenths of mm
};
struct PageRender {
    PrintMode mode = PrintMode::Full;
    bool preview = false;
    bool showReference = false;
    float offsetX = 0, offsetY = 0;
    float scaleX = 1, scaleY = 1;
    bool back = false;
    bool allowEmptyOverlay = false;
    std::optional<Postmark> postmark = std::nullopt;
    SheetPlacement placement{};
    float sheetWidth=0,sheetHeight=0;
    std::vector<Postmark> marks{};
    bool serial=false;
    const std::vector<Values>* rows=nullptr; // borrowed only during synchronous rendering
    size_t firstRow=0;
};

struct PaperGuide {
    std::wstring material, printer;
    bool shortEdge = true;
};

struct Form {
    mutable Json document;
    mutable std::shared_ptr<OriginalArtwork> original, reverse;
    mutable std::wstring pack{};
    DWORD offset=0,length=0;
    const Form& ready() const;
    std::wstring name() const;
    float width() const;
    float height() const;
    PaperGuide paperGuide() const;
    bool hasBack() const;
    bool duplexSheet() const;
    bool referenceBack() const {return document.contains("standard")&&document.at("standard").value("reference_back",false);}
    bool allowsPrint(PrintMode mode) const;
    bool previewSizeOnly() const;
    const Json& side(bool back) const;
    const OriginalArtwork& artwork(bool back) const;
};

std::wstring wide(const std::string& value);
std::string utf8(const std::wstring& value);
Form counterForm(const Form&,bool,bool,bool,bool barcode=true);
Form parseForm(const std::string& bytes);
Form loadForm(const std::wstring& path);
struct FormCatalog {
    std::vector<Form> forms;
    std::vector<std::wstring> rejected;
};
std::wstring installedTemplateDirectory();
FormCatalog scanForms(const std::wstring& root,bool personal=false);
void exportSheet(const Form&,const Values&,PageRender,const std::wstring&,int,bool,bool,bool,int copies=1,bool both=false,const std::vector<Values>* batch=nullptr);
Values numbered(const Form&,const Values&,unsigned);
Values loadValues(const std::wstring& path);
void saveForm(const Form& form, const std::wstring& path);
void exportOriginalPreview(const Form& form, const std::wstring& path);
void exportFormPreview(const Form& form, const Values& values, PrintMode mode, const std::wstring& path, bool back = false);
std::vector<std::wstring> renderForm(Graphics& graphics, const Form& form, const Values& values,
                                     bool preview, float offsetX = 0, float offsetY = 0);
std::vector<std::wstring> renderForm(Graphics& graphics, const Form& form, const Values& values,
                                     const PageRender& settings);
// Draws one page on a caller-owned printer DC between StartPage/EndPage.
// Throws on an incompatible selected paper size or invalid supplied barcode.
void renderPrinterPage(HDC dc, const Form& form, const Values& values, float offsetX, float offsetY);
void validatePrinterPage(HDC dc, const Form& form, const Values& values, float offsetX, float offsetY);
void renderPrinterPage(HDC dc, const Form& form, const Values& values, const PageRender& settings);
void validatePrinterPage(HDC dc, const Form& form, const Values& values, const PageRender& settings);
inline constexpr char customStockHint[]="请在打印机属性中设置与自定义纸张一致的尺寸";
bool carrierMatches(float actualWidth,float actualHeight,float width,float height);
bool paperMatches(float actualWidth, float actualHeight, float targetWidth, float targetHeight);
} // namespace postal
