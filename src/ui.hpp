#pragma once

#include "glass.hpp"
#include "platform.hpp"
#include "form_editor.hpp"
#include "printing.hpp"

#include <vector>
#include <string>
#include <utility>

enum class Action {
    None, Minimize, Maximize, Close,
    Library, Workbench, History, Calibration, Settings, Appearance,
    Grid, ZoomOut, ZoomReset, ZoomIn, CopiesDown, CopiesUp, Numbering, ExportFile, PrintReview,
    CatalogPrev, CatalogNext, ImportForm, LoadValues, CatalogSearch, Atlas, AtlasPdf, PrintableOnly, ClearQuery,
    CatalogDomestic, CatalogInternational, CatalogSpecial, CatalogHistorical,
    Light, Dark, FollowSystem, Motion,
    Dismiss, SendPrint, StorageSettings, MoveData, MoveCache, ClearCache, Backup, Restore, DesktopShortcut,
    ChoosePrinter, SheetLayout, MatchPaper, ModeBlank, ModeOverlay, ModeFull, TestPage, TuneGlobal, TuneDevice,
    SwitchSide, PrintSides, PaperInk, PlacePostmark, PaperVariant,
    Editor, ScanImport, ScanSave, ScanUndo, ToolField, ToolBarcode, ToolQr, ToolCheck, ToolMove, DeleteBox,
    DetailsOpen, AddField, ReviewFill, CounterMode,
    CapAll, CapFillable, CapCounter, CapBarcode, CapReference,
    FirstGuide, GuideClose, GuideTestPage,
    CatalogRow = 1000, FieldBox = 10000
};

struct Control {
    Action action;
    RectF bounds;
};

class Workspace {
public:
    static void proofPhoto(HWND);
    static void proofTools(HWND,int);
    enum class CapFilter { All, Fillable, Counter, Barcode, Reference };
    enum class Overlay { None, Review, Guide };
    bool guideSeen() const { return preferences_.guideSeen; }
    void showGuide() { overlay_ = Overlay::Guide; layout(width_, height_); }
    void setQaState(bool dark, Action page, const wchar_t* query = L"",
                    CapFilter cap = CapFilter::All, Overlay ov = Overlay::None);
    void proofState(bool dark){
        preferences_.motion=false;preferences_.followSystem=false;preferences_.dark=dark;
        for(size_t i=0;i<forms_.size();++i)if(forms_[i].document.at("id")=="hd-068"){
            activateForm(i,GetTickCount());break;
        }
    }
    static int checkStartup();
    static int checkWorkflow();
    static int checkPdf(bool all,bool stamps=false);
    explicit Workspace(Preferences preferences);

    void layout(float width, float height);
    void draw(Graphics& graphics, Action hovered, Action pressed, Action focused,
              bool maximized, Backdrop backdrop, DWORD now) const;
    Action hit(float x, float y) const;
    Action moveFocus(Action current, bool backwards) const;
    bool contains(Action action) const;
    bool execute(Action action, DWORD now);
    bool animating(DWORD now) const;
    bool syncTheme() {
        if(!preferences_.followSystem)return false;
        const bool next=systemAppDark();
        if(next==preferences_.dark)return false;
        preferences_.dark=next;
        return true;
    }
    RectF searchRect() const {return bounds(Action::CatalogSearch);}
    const std::wstring& query() const {return browsingAtlas_?atlasQuery_:catalogQuery_;}
    void query(const wchar_t* v) {
        (browsingAtlas_?atlasQuery_:catalogQuery_)=v;
        catalogStart_=0;layout(width_,height_);
    }
    bool dark() const { return preferences_.dark; }
    void storagePaths(const std::wstring& data, const std::wstring& cache) { if(dataPath_.empty()){
            auto local=postal::scanForms(data,true);
            for(auto& form:local.forms) forms_.push_back(std::move(form));
        }
        dataPath_ = data; cachePath_ = cache; }
    void reloadCalibration(const Storage& storage);
    void clearCsvBatch();
    bool formCommand(HWND owner, Action action, DWORD now, Storage& storage);
    void openExternalForm(const std::wstring& path, DWORD now);
    bool beginStroke(float x, float y);
    void moveStroke(float x, float y);
    void finishStroke(HWND owner);
    void cancelStroke() { panning_=false; if(markDrag_){marks_=savedMarks_;postmark_=oldMark_;pendingPostmark_=oldPending_;markDrag_=false;} extraDrag_=false; editor_.cancel(); }

private:
    friend struct FillWorkflowTest;
    RectF bounds(Action action) const;
    void select(Action page, DWORD now);
    void drawWorkbench(Graphics& graphics, const Palette& colors, Action hovered, Action pressed) const;
    void drawPage(Graphics& graphics, const Palette& colors, Action hovered, Action pressed) const;
    void drawInspector(Graphics& graphics, const Palette& colors, Action hovered, Action pressed) const;
    void drawPaper(Graphics& graphics, RectF area, const Palette& colors) const;
    void drawOverlay(Graphics& graphics, const Palette& colors, Action hovered, Action pressed) const;

    RectF editorArea() const;
    RectF previewArea() const;
    RectF paperRect(RectF area) const;
    std::optional<postal::Form> replay_, measuredNotice_;
    const postal::Form& currentForm() const { return measuredNotice_ ? *measuredNotice_ : replay_ ? *replay_ : forms_[templateIndex_].ready(); }
    void activateForm(size_t index, DWORD now);
    Preferences preferences_;
    float width_ = 0, height_ = 0;
    RectF nav_, main_, inspector_, canvas_, overlayBounds_;
    std::vector<Control> controls_;
    Overlay overlay_ = Overlay::None;
    CapFilter capFilter_ = CapFilter::All;
    size_t firstActiveControl_ = 0;
    Action page_ = Action::Library;
    float selectionFrom_ = 1;
    DWORD transition_ = 0;
    bool transitioning_ = false;
    bool showGrid_ = true;
    std::vector<postal::Values> batch_;
    bool serial_=false;
    size_t templateIndex_ = 0, catalogStart_ = 0;
    size_t catalogPageSize_ = 1, catalogRejected_ = 0;
    Action catalogGroup_ = Action::None;
    std::wstring catalogQuery_;
    std::wstring atlasQuery_;
    bool browsingAtlas_ = false;
    bool references_ = false;
    bool printableOnly_ = false;
    size_t atlasEnd_ = 0;
    std::vector<size_t> catalogMatches_;
    size_t detailIndex_=size_t(-1);
    bool panning_=false;
    Gdiplus::PointF pan_{},lastPan_{};
    int copies_ = 1, zoom_ = 100;
    postal::PrintProfiles profiles_;
    postal::PrintTarget target_;
    postal::PrintMode mode_ = postal::PrintMode::Full;
    bool back_ = false;
    postal::Duplex duplex_ = postal::Duplex::None;
    bool calibrationReady_ = false;
    postal::SheetPlacement placement_{};
    RectF fieldRect(const postal::Json& node, RectF sheet, const postal::PageRender& page) const;
    postal::PageRender printPage(bool preview) const;
    int pdfCase_=0;
    std::wstring pdfOutput_;
    bool paperRejected_ = false;
    bool defaultChecked_ = false;
    std::wstring dataPath_, cachePath_;
    std::vector<postal::Form> forms_;
    size_t builtinCount_ = 0;
    postal::Values values_;
    std::optional<postal::Postmark> postmark_, pendingPostmark_;
    std::vector<postal::Postmark> marks_,savedMarks_;
    bool markDrag_=false;
    std::optional<postal::Postmark> oldMark_,oldPending_;
    Gdiplus::PointF grab_;
    Gdiplus::PointF markPoint(float x,float y) const;
    bool onMark(float x,float y) const;
    bool extraDrag_=false,addField_=false;
    Gdiplus::PointF extraStart_,extraEnd_;
    postal::FormEditor editor_;
};
