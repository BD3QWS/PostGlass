#pragma once
#include "forms.hpp"
#include <optional>

namespace postal {
enum class EditorTool { Field, Barcode, Qr, Check, Select };

std::wstring chooseFormFile(HWND owner, bool save, const wchar_t* filter, const wchar_t* extension,
                            const std::wstring& initial = {});

void proofEditorPanel(HWND,bool);
class FormEditor {
public:
    bool importScan(HWND owner);
    const Form* draft() const { return form_ ? &*form_ : nullptr; }
    Form save(const std::wstring& destination) const;
    void tool(EditorTool value) { tool_ = value; }
    EditorTool tool() const { return tool_; }
    RectF paper(RectF area) const;
    bool begin(RectF area, float x, float y);
    void move(RectF area, float x, float y);
    void finish(HWND owner);
    void cancel() { anchor_.reset(); }
    void eraseSelected();
    void undo();
    void draw(Graphics& graphics, RectF area, const Palette& colors) const;
private:
    Gdiplus::PointF point(RectF area, float x, float y) const;
    std::optional<Form> form_;
    std::optional<Gdiplus::PointF> anchor_;
    Gdiplus::PointF cursor_{};
    int selected_=-1;
    bool sizing_=false;
    EditorTool tool_ = EditorTool::Field;
};
} // namespace postal
