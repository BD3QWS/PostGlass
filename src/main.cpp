#include "ui.hpp"
#include "panel.hpp"
#include "history.hpp"
#include "backup.hpp"
#include "original.hpp"
#include "storage.hpp"
#include "elevation.hpp"

#include <windowsx.h>
#include <commctrl.h>
#include <shellapi.h>
#include <objbase.h>
#include <algorithm>
#include <cwchar>

namespace {

constexpr wchar_t windowClass[] = L"PostGlassWindow";
constexpr wchar_t appTitle[] = L"邮境 (PostGlass)";
constexpr ULONG_PTR openTemplateMessage = 0x5047464D;
constexpr UINT dpiChanged = 0x02E0;
constexpr UINT compositionChanged = 0x031E;
constexpr UINT_PTR animationTimer = 1;
constexpr int minWidth = 720;
constexpr int minHeight = 514;

class Window {
public:
    Window(bool forceSoftware, Storage& storage)
        : forceSoftware_(forceSoftware), ui_(loadPreferences()), storage_(storage) {
        ui_.storagePaths(storage.data(), storage.cache());
        scene_.useCache(storage.availableCache());
        ui_.reloadCalibration(storage);
    }

    static LRESULT CALLBACK procedure(HWND window, UINT message, WPARAM wParam, LPARAM lParam);
    bool open(HINSTANCE instance, int show);
#include "../tests/visual.inc"
    void openTemplate(const std::wstring& path);
    bool guideSeen() const { return ui_.guideSeen(); }
    void openGuide() { ui_.showGuide(); InvalidateRect(window_, nullptr, FALSE); }

private:
    LRESULT handle(UINT message, WPARAM wParam, LPARAM lParam);
    void layout();
    void paint();
    void refreshBackdrop();
    void invoke(Action action);
    void manageStorage(Action action);
    LRESULT hitTest(LPARAM lParam) const;
    Action controlAt(LPARAM lParam) const;

    HWND search_=nullptr,searchHost_=nullptr;
    static LRESULT CALLBACK hostProc(HWND h,UINT m,WPARAM w,LPARAM l){
        if(m==WM_CTLCOLOREDIT||m==WM_COMMAND)return SendMessageW(GetWindow(h,GW_OWNER),m,w,l);
        if(m==WM_SIZE){MoveWindow(GetDlgItem(h,9011),0,0,LOWORD(l),HIWORD(l),TRUE);return 0;}
        if(m==WM_CLOSE){SetActiveWindow(GetWindow(h,GW_OWNER));return 0;}
        return DefWindowProcW(h,m,w,l);
    }
    HFONT searchFont_=nullptr;
    float searchScale_=0;
    static LRESULT CALLBACK searchProc(HWND h,UINT msg,WPARAM w,LPARAM l){
        auto prev=(WNDPROC)GetPropW(h,L"PostGlass.Search");
        if(msg==WM_KEYDOWN&&(w==VK_ESCAPE||w==VK_RETURN)){
            auto parent=GetWindow(GetParent(h),GW_OWNER);
            auto self=(Window*)GetWindowLongPtrW(parent,GWLP_USERDATA);
            if(w==VK_ESCAPE)SetWindowTextW(h,L"");
            SetActiveWindow(parent);SetFocus(parent);
            if(self&&w==VK_RETURN&&self->ui_.contains(Action::CatalogRow))self->invoke(Action::CatalogRow);
            return 0;
        }
        if(msg==WM_NCDESTROY)RemovePropW(h,L"PostGlass.Search");
        return CallWindowProcW(prev,h,msg,w,l);
    }
    void syncSearch(){
        if(!ui_.contains(Action::CatalogSearch)||IsIconic(window_)||!IsWindowVisible(window_)||panel::current(window_)){
            if(searchHost_&&IsWindowVisible(searchHost_))ShowWindow(searchHost_,SW_HIDE);
            return;
        }
        if(!search_){
            WNDCLASSW wc{};wc.lpfnWndProc=hostProc;wc.hInstance=GetModuleHandleW(nullptr);
            wc.lpszClassName=L"PostGlass.SearchSurface";RegisterClassW(&wc);
            searchHost_=CreateWindowExW(WS_EX_TOOLWINDOW,wc.lpszClassName,L"",WS_POPUP|WS_CLIPCHILDREN,0,0,1,1,window_,nullptr,wc.hInstance,nullptr);
            if(!searchHost_)return;
            search_=CreateWindowExW(0,L"EDIT",L"",WS_CHILD|WS_VISIBLE|WS_TABSTOP|ES_AUTOHSCROLL,0,0,1,1,searchHost_,(HMENU)9011,GetModuleHandleW(nullptr),nullptr);
            if(SetPropW(search_,L"PostGlass.Search",(HANDLE)GetWindowLongPtrW(search_,GWLP_WNDPROC)))
                SetWindowLongPtrW(search_,GWLP_WNDPROC,(LONG_PTR)searchProc);
            SendMessageW(search_,EM_SETLIMITTEXT,128,0);
            SendMessageW(search_,0x1501,TRUE,(LPARAM)L"搜索单式名称、编号或用途（如 邮1101、CN22）");
        }
        if(searchScale_!=scale_){
            auto prev=searchFont_;
            searchFont_=CreateFontW(-int(14*scale_),0,0,0,400,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Microsoft YaHei UI");
            SendMessageW(search_,WM_SETFONT,(WPARAM)searchFont_,TRUE);
            if(prev)DeleteObject(prev);
            searchScale_=scale_;
        }
        wchar_t text[129]{};
        GetWindowTextW(search_,text,129);
        if(ui_.query()!=text)SetWindowTextW(search_,ui_.query().c_str());
        auto r=ui_.searchRect();
        POINT origin{LONG((r.X+9)*scale_),LONG((r.Y+5)*scale_)};
        ClientToScreen(window_,&origin);
        SetWindowPos(searchHost_,nullptr,origin.x,origin.y,int((r.Width-18)*scale_),int(21*scale_),SWP_NOACTIVATE|SWP_SHOWWINDOW|SWP_NOZORDER);
    }
    HWND window_ = nullptr;
    bool forceSoftware_;
    Workspace ui_;
    Storage& storage_;
    Platform platform_;
    Framebuffer frame_;
    GlassScene scene_;
    Backdrop backdrop_ = Backdrop::Software;
    unsigned dpi_ = 96;
    float scale_ = 1;
    Action hovered_ = Action::None, pressed_ = Action::None, focused_ = Action::None;
    bool trackingMouse_ = false, keyboardFocus_ = false;
    bool drawing_ = false;
    bool layeredFailed_ = false;
};

LRESULT CALLBACK Window::procedure(HWND window, UINT message, WPARAM wParam, LPARAM lParam) {
    auto self = reinterpret_cast<Window*>(GetWindowLongPtrW(window, GWLP_USERDATA));
    if (message == WM_NCCREATE) {
        const auto data = reinterpret_cast<const CREATESTRUCTW*>(lParam);
        self = static_cast<Window*>(data->lpCreateParams);
        self->window_ = window;
        SetWindowLongPtrW(window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(self));
    }
    if (message == WM_NCDESTROY) {
        SetWindowLongPtrW(window, GWLP_USERDATA, 0);
        return DefWindowProcW(window, message, wParam, lParam);
    }
    return self ? self->handle(message, wParam, lParam) : DefWindowProcW(window, message, wParam, lParam);
}

bool Window::open(HINSTANCE instance, int show) {
    WNDCLASSEXW type{};
    type.cbSize = sizeof(type);
    type.style = CS_DBLCLKS;
    type.lpfnWndProc = procedure;
    type.hInstance = instance;
    type.hCursor = LoadCursorW(nullptr, IDC_ARROW);
    type.hIcon = LoadIconW(instance, MAKEINTRESOURCEW(101));
    type.hIconSm = type.hIcon;
    type.lpszClassName = windowClass;
    if (!RegisterClassExW(&type)) return false;

    RECT work{};
    if (!SystemParametersInfoW(SPI_GETWORKAREA, 0, &work, 0)) {
        work.right = GetSystemMetrics(SM_CXSCREEN);
        work.bottom = GetSystemMetrics(SM_CYSCREEN);
    }
    dpi_ = platform_.dpi(nullptr);
    const int width = (std::min)(MulDiv(1240, dpi_, 96), static_cast<int>(work.right - work.left - 24));
    const int height = (std::min)(MulDiv(764, dpi_, 96), static_cast<int>(work.bottom - work.top - 24));
    const auto window = CreateWindowExW(WS_EX_APPWINDOW, windowClass, appTitle,
        WS_POPUP | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_CLIPCHILDREN,
        work.left + (work.right - work.left - width) / 2,
        work.top + (work.bottom - work.top - height) / 2,
        width, height, nullptr, nullptr, instance, this);
    if (!window) return false;
    dpi_ = platform_.dpi(window);
    layout();
    refreshBackdrop();
    ShowWindow(window, show);
    UpdateWindow(window);
    return true;
}

void Window::openTemplate(const std::wstring& path) {
    try {
        const auto extension = path.find_last_of(L'.');
        if (extension == std::wstring::npos || _wcsicmp(path.c_str() + extension, L".cpform") != 0)
            throw std::invalid_argument("请选择 .cpform 模板文件");
        ui_.openExternalForm(path, GetTickCount());
        InvalidateRect(window_, nullptr, FALSE);
    } catch (const std::exception& error) {
        panel::notify(window_, postal::wide(error.what()).c_str(), appTitle, MB_OK | MB_ICONWARNING);
    }
}

void Window::refreshBackdrop() {
    panel::dark=ui_.dark();
    if(search_)InvalidateRect(search_,nullptr,TRUE);
    for(auto c=panel::active;c;c=c->parent)if(c->window){
        panel::opaqueFrame(c->window);RedrawWindow(c->window,nullptr,nullptr,RDW_INVALIDATE|RDW_ALLCHILDREN|RDW_ERASE);
    }
    backdrop_ = platform_.backdrop(window_, ui_.dark(), forceSoftware_);
    if (layeredFailed_ && backdrop_ == Backdrop::Layered) backdrop_ = Backdrop::Software;
    Platform::useLayeredStyle(window_, backdrop_ == Backdrop::Layered);
    InvalidateRect(window_, nullptr, FALSE);
}

void Window::layout() {
    RECT rect{};
    GetClientRect(window_, &rect);
    if (rect.right <= 0 || rect.bottom <= 0) return;
    scale_ = (std::min)({dpi_ / 96.0f, rect.right / static_cast<float>(minWidth),
                         rect.bottom / static_cast<float>(minHeight)});
    ui_.layout(rect.right / scale_, rect.bottom / scale_);
}

void Window::paint() {
    PAINTSTRUCT ps{};
    HDC target = BeginPaint(window_, &ps);
    RECT client{};
    GetClientRect(window_, &client);
    bool retryWithoutLayering = false;
    if (!IsIconic(window_) && frame_.resize(target, client.right, client.bottom)) {
        const bool layered = backdrop_ == Backdrop::Layered;
        const bool material = backdrop_ == Backdrop::Mica || backdrop_ == Backdrop::Acrylic;
        {
            Graphics graphics(&frame_.bitmap());
            graphics.Clear(Color(0, 0, 0, 0));
            graphics.ScaleTransform(scale_, scale_);
            graphics.SetSmoothingMode(Gdiplus::SmoothingModeAntiAlias);
            graphics.SetPixelOffsetMode(Gdiplus::PixelOffsetModeHighQuality);
            graphics.SetTextRenderingHint(Gdiplus::TextRenderingHintAntiAliasGridFit);
            scene_.draw(graphics, {0, 0, client.right / scale_, client.bottom / scale_},
                        ui_.dark(), material, layered && !IsZoomed(window_) ? 18.0f : 0.0f);
            const auto focus = keyboardFocus_ && GetFocus() == window_ ? focused_ : Action::None;
            ui_.draw(graphics, hovered_, pressed_, focus, IsZoomed(window_) != FALSE, backdrop_, GetTickCount());
            if(auto child=panel::current(window_)){
                auto ctx=(panel::Context*)GetPropW(child,L"PostGlass.Panel");
                if(ctx&&!ctx->popup&&IsWindowVisible(child)){
                RECT r{};GetWindowRect(child,&r);MapWindowPoints(nullptr,window_,(POINT*)&r,2);
                Gdiplus::SolidBrush veil(Color(54,8,12,19));
                graphics.FillRectangle(&veil,0,0,int(client.right/scale_),int(client.bottom/scale_));
                RectF card{r.left/scale_,r.top/scale_,(r.right-r.left)/scale_,(r.bottom-r.top)/scale_};
                auto shadow=card;shadow.Inflate(4,4);shadow.Y+=3;
                roundFill(graphics,shadow,17,Color(26,0,0,0));card.Inflate(.7f,.7f);
                roundStroke(graphics,card,14,Color(115,245,249,251));}
            }
            if(probeColor_){
                graphics.ResetTransform();
                Gdiplus::SolidBrush paint{Color(probeColor_)};
                graphics.FillRectangle(&paint,int(probeBox_.left),int(probeBox_.top),int(probeBox_.right-probeBox_.left),int(probeBox_.bottom-probeBox_.top));
            }
        }

        if (layered) {
            SIZE size = frame_.size();
            POINT source{0, 0};
            BLENDFUNCTION blend{AC_SRC_OVER, 0, 255, AC_SRC_ALPHA};
            if (!UpdateLayeredWindow(window_, nullptr, nullptr, &size, frame_.dc(), &source,
                                     0, &blend, ULW_ALPHA)) {
                retryWithoutLayering = true;
            }
        } else {
            BitBlt(target, ps.rcPaint.left, ps.rcPaint.top, ps.rcPaint.right - ps.rcPaint.left,
                   ps.rcPaint.bottom - ps.rcPaint.top, frame_.dc(), ps.rcPaint.left, ps.rcPaint.top, SRCCOPY);
        }
    }
    EndPaint(window_, &ps);
    syncSearch();
    if (retryWithoutLayering) {
        layeredFailed_ = true;
        backdrop_ = Backdrop::Software;
        Platform::useLayeredStyle(window_, false);
        InvalidateRect(window_, nullptr, FALSE);
    }
}

Action Window::controlAt(LPARAM lParam) const {
    return ui_.hit(GET_X_LPARAM(lParam) / scale_, GET_Y_LPARAM(lParam) / scale_);
}

void showResult(HWND parent, const wchar_t* title, DWORD result) {
    if (result == ERROR_CANCELLED) return;
    const auto message = result == ERROR_SUCCESS ? std::wstring(L"操作已完成。") :
        L"操作未完成。Windows 错误代码 " + std::to_wstring(result) + L"。";
    panel::notify(parent, message.c_str(), title, MB_OK | (result ? MB_ICONWARNING : MB_ICONINFORMATION));
}

void Window::manageStorage(Action action) {
    try {
        if (action == Action::MoveData) {
            const auto path = browseStorageFolder(window_, L"选择资料目录的上一级文件夹", storage_.data());
            if (path.empty()) return;
            if (panel::notify(window_, L"复制并校验资料，成功后切换目录。原资料会保留，可用于恢复。继续吗？",
                            L"迁移资料", MB_YESNO | MB_DEFBUTTON2 | MB_ICONQUESTION) != IDYES) return;
            storage_.moveData(path);
            ui_.reloadCalibration(storage_);
        } else if (action == Action::MoveCache) {
            const auto path = browseStorageFolder(window_, L"选择缓存目录的上一级文件夹", storage_.cache());
            if (path.empty()) return;
            const int choice = panel::notify(window_, L"切换目录后清理原缓存吗？", L"更改缓存目录",
                                           MB_YESNOCANCEL | MB_DEFBUTTON2 | MB_ICONQUESTION);
            if (choice == IDCANCEL) return;
            if (!storage_.changeCache(path, choice == IDYES)) {
                panel::notify(window_, L"新缓存目录已生效。原缓存有文件未能清理。", L"缓存目录", MB_OK | MB_ICONWARNING);
            }
            scene_.useCache(storage_.availableCache());
        } else {
            if (panel::notify(window_, L"清理当前目录中的应用缓存文件吗？", L"清理缓存",
                            MB_YESNO | MB_DEFBUTTON2 | MB_ICONQUESTION) != IDYES) return;
            storage_.clearCache();
        }
    } catch (DWORD error) {
        showResult(window_, L"存储管理", error);
    }
    ui_.storagePaths(storage_.data(), storage_.cache());
    InvalidateRect(window_, nullptr, FALSE);
}

LRESULT Window::hitTest(LPARAM lParam) const {
    POINT point{GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam)};
    ScreenToClient(window_, &point);
    RECT rect{};
    GetClientRect(window_, &rect);
    if (!IsZoomed(window_)) {
        const int edge = (std::max)(4, static_cast<int>(6 * scale_));
        const bool left = point.x < edge, right = point.x >= rect.right - edge;
        const bool top = point.y < edge, bottom = point.y >= rect.bottom - edge;
        if (top) return left ? HTTOPLEFT : (right ? HTTOPRIGHT : HTTOP);
        if (bottom) return left ? HTBOTTOMLEFT : (right ? HTBOTTOMRIGHT : HTBOTTOM);
        if (left) return HTLEFT;
        if (right) return HTRIGHT;
    }
    if (point.y < 55 * scale_ && ui_.hit(point.x / scale_, point.y / scale_) == Action::None) {
        return HTCAPTION;
    }
    return HTCLIENT;
}

void Window::invoke(Action action) {
    switch (action) {
    case Action::Minimize: SendMessageW(window_, WM_SYSCOMMAND, SC_MINIMIZE, 0); return;
    case Action::Maximize: SendMessageW(window_, WM_SYSCOMMAND, IsZoomed(window_) ? SC_RESTORE : SC_MAXIMIZE, 0); return;
    case Action::Close: SendMessageW(window_, WM_CLOSE, 0, 0); return;
    case Action::MoveData: case Action::MoveCache: case Action::ClearCache:
        manageStorage(action); return;
    case Action::DesktopShortcut:
        showResult(window_,L"创建桌面快捷方式",createDesktopShortcut()); return;
    default:
        break;
    }
    panel::dark=ui_.dark();
    const bool wasDark = ui_.dark();
    const auto now = GetTickCount();
    try {
        if (ui_.formCommand(window_, action, now, storage_)) {
            if (!ui_.contains(focused_)) focused_ = Action::Workbench;
            if (ui_.animating(now)) SetTimer(window_, animationTimer, 15, nullptr);
            InvalidateRect(window_, nullptr, FALSE);
            return;
        }
    } catch (const std::exception& error) {
        panel::notify(window_, postal::wide(error.what()).c_str(), L"面单引擎", MB_OK | MB_ICONWARNING);
        return;
    } catch (DWORD error) {
        showResult(window_, L"打印校准", error);
        return;
    }
    if (ui_.execute(action, now)) {
        if (ui_.dark() != wasDark) refreshBackdrop();
        if (action == Action::PrintReview || action == Action::TestPage) {
            focused_ = ui_.moveFocus(Action::None, false);
        } else if (action == Action::Dismiss) {
            focused_ = Action::PrintReview;
        } else if (!ui_.contains(focused_)) {
            focused_ = Action::Workbench;
        }
        if (!ui_.contains(hovered_)) hovered_ = Action::None;
        if (ui_.animating(now)) SetTimer(window_, animationTimer, 15, nullptr);
        InvalidateRect(window_, nullptr, FALSE);
    }
}

LRESULT Window::handle(UINT message, WPARAM wParam, LPARAM lParam) {
    if (message == WM_COPYDATA) {
        const auto* request = reinterpret_cast<const COPYDATASTRUCT*>(lParam);
        if (!request || request->dwData != openTemplateMessage || !request->lpData ||
            request->cbData < sizeof(wchar_t) * 2 || request->cbData > MAX_PATH * sizeof(wchar_t) ||
            request->cbData % sizeof(wchar_t)) return FALSE;
        const auto* path = static_cast<const wchar_t*>(request->lpData);
        const auto count = request->cbData / sizeof(wchar_t);
        if (path[count - 1] || std::find(path, path + count - 1, L'\0') != path + count - 1) return FALSE;
        openTemplate(path);
        ShowWindow(window_, SW_RESTORE);
        SetForegroundWindow(window_);
        return TRUE;
    }
    switch (message) {
    case WM_NCCALCSIZE:
        return 0;
    case WM_NCHITTEST:
        return hitTest(lParam);
    case WM_NCACTIVATE:
        return DefWindowProcW(window_, message, wParam, -1);
    case WM_GETMINMAXINFO: {
        const auto limits = reinterpret_cast<MINMAXINFO*>(lParam);
        MONITORINFO monitor{};
        monitor.cbSize = sizeof(monitor);
        if (GetMonitorInfoW(MonitorFromWindow(window_, MONITOR_DEFAULTTONEAREST), &monitor)) {
            limits->ptMaxPosition.x = monitor.rcWork.left - monitor.rcMonitor.left;
            limits->ptMaxPosition.y = monitor.rcWork.top - monitor.rcMonitor.top;
            limits->ptMaxSize.x = monitor.rcWork.right - monitor.rcWork.left;
            limits->ptMaxSize.y = monitor.rcWork.bottom - monitor.rcWork.top;
            limits->ptMinTrackSize.x = (std::min)(static_cast<LONG>(MulDiv(minWidth, dpi_, 96)), limits->ptMaxSize.x);
            limits->ptMinTrackSize.y = (std::min)(static_cast<LONG>(MulDiv(minHeight, dpi_, 96)), limits->ptMaxSize.y);
        }
        return 0;
    }
    case WM_ERASEBKGND:
        return 1;
    case WM_CTLCOLOREDIT:
        if((HWND)lParam==search_){
            HDC dc=(HDC)wParam;
            SetTextColor(dc,ui_.dark()?RGB(246,247,249):RGB(30,34,39));
            SetDCBrushColor(dc,ui_.dark()?RGB(50,53,58):RGB(250,251,252));
            SetBkColor(dc,GetDCBrushColor(dc));
            return (LRESULT)GetStockObject(DC_BRUSH);
        }
        break;
    case WM_COMMAND:
        if(LOWORD(wParam)==9011 && HIWORD(wParam)==EN_CHANGE && ui_.contains(Action::CatalogSearch)){
            wchar_t q[129]{};GetWindowTextW(search_,q,129);
            if(ui_.query()!=q){ui_.query(q);InvalidateRect(window_,nullptr,FALSE);}
            return 0;
        }
        break;
    case WM_PAINT:
        paint();
        return 0;
    case WM_APP+291:case WM_MOVE:case WM_WINDOWPOSCHANGED:
        panel::follow(window_);
        if(searchHost_)syncSearch();
        break;
    case WM_SIZE:
        layout();panel::follow(window_);
        InvalidateRect(window_, nullptr, FALSE);
        return 0;
    case dpiChanged: {
        dpi_ = LOWORD(wParam);
        const auto suggested = reinterpret_cast<const RECT*>(lParam);
        SetWindowPos(window_, nullptr, suggested->left, suggested->top,
                     suggested->right - suggested->left, suggested->bottom - suggested->top,
                     SWP_NOZORDER | SWP_NOACTIVATE);
        layout();
        InvalidateRect(window_, nullptr, FALSE);
        return 0;
    }
    case WM_DISPLAYCHANGE:
        layeredFailed_ = false;
        refreshBackdrop();
        return 0;
    case WM_DEVICECHANGE:
        scene_.useCache(storage_.availableCache());
        InvalidateRect(window_, nullptr, FALSE);
        break;
    case WM_SETTINGCHANGE: case WM_SYSCOLORCHANGE:
        if(ui_.syncTheme()) refreshBackdrop();
        break;
    case WM_THEMECHANGED: case compositionChanged:
        ui_.syncTheme();
        refreshBackdrop();
        return 0;
    case WM_MOUSEMOVE: {
        if (drawing_) {
            ui_.moveStroke(GET_X_LPARAM(lParam) / scale_, GET_Y_LPARAM(lParam) / scale_);
            InvalidateRect(window_, nullptr, FALSE);
            return 0;
        }
        const auto action = controlAt(lParam);
        if (!trackingMouse_) {
            TRACKMOUSEEVENT track{sizeof(track), TME_LEAVE, window_, 0};
            trackingMouse_ = TrackMouseEvent(&track) != FALSE;
        }
        if (action != hovered_) {
            hovered_ = action;
            InvalidateRect(window_, nullptr, FALSE);
        }
        return 0;
    }
    case WM_MOUSELEAVE:
        trackingMouse_ = false;
        hovered_ = Action::None;
        InvalidateRect(window_, nullptr, FALSE);
        return 0;
    case WM_LBUTTONDOWN: case WM_LBUTTONDBLCLK:
        pressed_ = controlAt(lParam);
        keyboardFocus_ = false;
        if (pressed_ != Action::None) {
            if (ui_.contains(pressed_)) focused_ = pressed_;
            SetFocus(window_);
            SetCapture(window_);
        } else if (ui_.beginStroke(GET_X_LPARAM(lParam) / scale_, GET_Y_LPARAM(lParam) / scale_)) {
            drawing_ = true;
            SetCapture(window_);
        }
        InvalidateRect(window_, nullptr, FALSE);
        return 0;
    case WM_LBUTTONUP: {
        if (drawing_) {
            ui_.moveStroke(GET_X_LPARAM(lParam) / scale_, GET_Y_LPARAM(lParam) / scale_);
            drawing_ = false;
            if (GetCapture() == window_) ReleaseCapture();
            try { ui_.finishStroke(window_); }
            catch (const std::exception& error) {
                panel::notify(window_, postal::wide(error.what()).c_str(), L"底图标定编辑器", MB_OK | MB_ICONWARNING);
            }
            InvalidateRect(window_, nullptr, FALSE);
            return 0;
        }
        const auto target = controlAt(lParam);
        const auto action = pressed_;
        pressed_ = Action::None;
        if (GetCapture() == window_) ReleaseCapture();
        InvalidateRect(window_, nullptr, FALSE);
        if (target == action) invoke(action);
        return 0;
    }
    case WM_CAPTURECHANGED:
        if (drawing_) { drawing_ = false; ui_.cancelStroke(); }
        pressed_ = Action::None;
        InvalidateRect(window_, nullptr, FALSE);
        return 0;
    case WM_SETFOCUS: case WM_KILLFOCUS:
        InvalidateRect(window_, nullptr, FALSE);
        return 0;
    case WM_MOUSEWHEEL:
        if((GET_KEYSTATE_WPARAM(wParam)&MK_CONTROL) && ui_.contains(Action::ZoomIn)){
            invoke(GET_WHEEL_DELTA_WPARAM(wParam)>0?Action::ZoomIn:Action::ZoomOut);return 0;
        }
        if (ui_.contains(Action::CatalogSearch)) {
            const auto direction = GET_WHEEL_DELTA_WPARAM(wParam);
            const auto action = direction > 0 ? Action::CatalogPrev : Action::CatalogNext;
            if (direction && ui_.contains(action)) invoke(action);
            return 0;
        }
        break;
    case WM_KEYDOWN:
        if(wParam==VK_DELETE && ui_.contains(Action::DeleteBox)){invoke(Action::DeleteBox);return 0;}
        if (ui_.contains(Action::CatalogSearch)) {
            if (wParam == 'F' && GetKeyState(VK_CONTROL) < 0) {
                SetFocus(search_);SendMessageW(search_,EM_SETSEL,0,-1);
                return 0;
            }
            if (wParam == VK_PRIOR || wParam == VK_NEXT) {
                const auto action = wParam == VK_PRIOR ? Action::CatalogPrev : Action::CatalogNext;
                if (ui_.contains(action)) invoke(action);
                return 0;
            }
        }
        if (wParam == VK_ESCAPE) {
            if (drawing_) {
                drawing_ = false;
                ui_.cancelStroke();
                ReleaseCapture();
            }
            invoke(Action::Dismiss);
            return 0;
        }
        if (wParam == VK_TAB) {
            keyboardFocus_ = true;
            focused_ = ui_.moveFocus(focused_, (GetKeyState(VK_SHIFT) & 0x8000) != 0);
            InvalidateRect(window_, nullptr, FALSE);
            return 0;
        }
        if ((wParam == VK_RETURN || wParam == VK_SPACE) && keyboardFocus_) {
            if (!(lParam & (1L << 30))) invoke(focused_);
            return 0;
        }
        break;
    case WM_TIMER:
        if (wParam == animationTimer) {
            if (!ui_.animating(GetTickCount())) KillTimer(window_, animationTimer);
            InvalidateRect(window_, nullptr, FALSE);
            return 0;
        }
        break;
    case WM_DESTROY:
        if(searchFont_)DeleteObject(searchFont_);
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(window_, message, wParam, lParam);
}

}  // namespace

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE, PWSTR arguments, int show) {
    if (arguments && std::wcscmp(arguments, L"--upgrade-check") == 0) return checkUpgradeProcesses(false);
    if (arguments && std::wcscmp(arguments, L"--upgrade-close") == 0) return checkUpgradeProcesses(true);
    if (arguments && std::wcscmp(arguments, L"--launch-desktop") == 0) return runInDesktopAccount(L"", false);
    if (arguments && std::wcscmp(arguments, L"--purge-desktop-profile") == 0)
        return runInDesktopAccount(L"--purge-own-profile", true);
    if (arguments && std::wcscmp(arguments, L"--purge-own-profile") == 0) {
        try { Storage::removeCurrentProfile(); return ERROR_SUCCESS; }
        catch (DWORD error) { return error; }
        catch (...) { return ERROR_GEN_FAILURE; }
    }
    if (setupInProgress()) {
        panel::notify(nullptr, L"安装或升级正在进行，请完成后再打开软件。", appTitle, MB_OK | MB_ICONINFORMATION);
        return ERROR_INSTALL_ALREADY_RUNNING;
    }
    std::wstring templatePath;
    int argumentCount = 0;
    if (auto argv = CommandLineToArgvW(GetCommandLineW(), &argumentCount)) {
        if (argumentCount == 3 && std::wcscmp(argv[1], L"--open-template") == 0) templatePath = argv[2];
        LocalFree(argv);
    }
    if (!templatePath.empty() && templatePath.size() < MAX_PATH) {
        if (const auto running = FindWindowW(windowClass, nullptr)) {
            COPYDATASTRUCT data{openTemplateMessage, static_cast<DWORD>((templatePath.size() + 1) * sizeof(wchar_t)),
                               templatePath.data()};
            DWORD_PTR result = 0;
            if (SendMessageTimeoutW(running, WM_COPYDATA, 0, reinterpret_cast<LPARAM>(&data),
                                    SMTO_ABORTIFHUNG | SMTO_BLOCK, 3000, &result) && result) return 0;
        }
    }
    InitCommonControls();
    const HRESULT com = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    Gdiplus::GdiplusStartupInput startup;
    ULONG_PTR token = 0;
    if (Gdiplus::GdiplusStartup(&token, &startup, nullptr) != Gdiplus::Ok) {
        if (SUCCEEDED(com)) CoUninitialize();
        panel::notify(nullptr, L"无法初始化 GDI+。", appTitle, MB_OK | MB_ICONERROR);
        return 1;
    }
    int exitCode = 1;
    try {
        if(arguments && !std::wcscmp(arguments,L"--art-backup")){
            wchar_t cwd[MAX_PATH]{};GetCurrentDirectoryW(MAX_PATH,cwd);
            auto base=std::wstring(cwd)+L"\\out\\qa033\\";
            auto dir=base+L"restore-"+std::to_wstring(GetCurrentProcessId());
            auto fresh=dir+L"\\other";
            if(!CreateDirectoryW(dir.c_str(),nullptr)||!CreateDirectoryW(fresh.c_str(),nullptr))return 44;
            Storage source(dir),dest(fresh);
            auto f=postal::loadForm(L"atlas/035.cpform");
            postal::PageRender page{};page.mode=postal::PrintMode::Full;
            for(auto ext:{L"ink.svg",L"ink.png"}){
                postal::Postmark m{postal::PostmarkStyle::Park,30,L"文化纪念",L"2026.12.23",L"北京",L"",40,40};
                auto& a=m.design;
                a.whole=!page.marks.empty();a.tint=a.whole;a.rgb=0xc8102e;
                a.rotation=18;a.zoom=86;a.dx=5;a.dy=-4;
                if(a.whole)m.x=120;
                a.content=postal::encodeAsset(postal::readAsset(base+ext));
                a.art=postal::stampArt(a.content,a.tint?a.rgb:-1);
                page.marks.push_back(m);
            }
            auto file=dir+L"\\art.pgbackup";
            postal::archiveJob(source,f,{},page,1,postal::Duplex::None,L"QA");
            auto count=postal::backupData(source,file);
            if(!count||postal::restoreData(dest,file)!=count)return 45;
            WIN32_FIND_DATAW info{};
            auto folder=dest.data()+L"\\PrintHistory\\";
            HANDLE h=FindFirstFileW((folder+L"*.pgjob").c_str(),&info);
            if(h==INVALID_HANDLE_VALUE)return 46;
            FindClose(h);
            auto job=postal::readArchived(folder+info.cFileName);
            if(job.page.marks.size()!=2)return 47;
            auto one=base+L"before.pdf",two=base+L"after.pdf";
            postal::exportSheet(f,{},page,one,0,false,false,false);
            postal::exportSheet(job.form,{},job.page,two,0,false,false,false);
            return postal::readAsset(one)==postal::readAsset(two)?0:48;
        }
        if(arguments && std::wcsstr(arguments, L"--qa-ui")){
            int argc2 = 0;
            std::wstring outDir;
            if (auto argv2 = CommandLineToArgvW(GetCommandLineW(), &argc2)) {
                if (argc2 >= 3 && std::wcscmp(argv2[1], L"--qa-ui") == 0) outDir = argv2[2];
                LocalFree(argv2);
            }
            if (!outDir.empty()) {
                wchar_t cwd[MAX_PATH]{}; GetCurrentDirectoryW(MAX_PATH, cwd);
                {
                    Storage isolated(cwd);
                    Window sample(true, isolated);
                    sample.qaUi(outDir);
                }
                Gdiplus::GdiplusShutdown(token);
                if (SUCCEEDED(com)) CoUninitialize();
                return 0;
            }
        }
        if(arguments && (!std::wcscmp(arguments,L"--visual-check")||!std::wcscmp(arguments,L"--mica-check"))){
            bool live=!std::wcscmp(arguments,L"--mica-check");
            wchar_t cwd[MAX_PATH]{};GetCurrentDirectoryW(MAX_PATH,cwd);
            Storage isolated(cwd);
            Window sample(!live,isolated);
            if(!sample.open(instance,live?SW_SHOW:SW_SHOWNOACTIVATE))return 42;
            sample.visual();
            return 0;
        }
        if(arguments && (!std::wcscmp(arguments,L"--catalog-benchmark")||!std::wcscmp(arguments,L"--workflow-check"))){
            int result=!std::wcscmp(arguments,L"--workflow-check")?Workspace::checkWorkflow():Workspace::checkStartup();
            Gdiplus::GdiplusShutdown(token);
            if(SUCCEEDED(com))CoUninitialize();
            return result;
        }
        if(arguments && (!std::wcscmp(arguments,L"--verify-large-paper")||!std::wcscmp(arguments,L"--proof-stamps")||!std::wcscmp(arguments,L"--proof-catalog"))){
            int result=Workspace::checkPdf(std::wcscmp(arguments,L"--verify-large-paper")!=0,!std::wcscmp(arguments,L"--proof-stamps"));
            Gdiplus::GdiplusShutdown(token);
            if(SUCCEEDED(com))CoUninitialize();
            return result;
        }
        Storage storage;
        Window window(arguments && std::wcscmp(arguments, L"--software") == 0, storage);
        if (window.open(instance, show)) {
            if (!templatePath.empty()) window.openTemplate(templatePath);
            else if (!window.guideSeen()) window.openGuide();
            MSG message{};
            BOOL result = 0;
            while ((result = GetMessageW(&message, nullptr, 0, 0)) > 0) {
                TranslateMessage(&message);
                DispatchMessageW(&message);
            }
            exitCode = result == 0 ? static_cast<int>(message.wParam) : 1;
        } else {
            panel::notify(nullptr, L"无法创建主窗口。", appTitle, MB_OK | MB_ICONERROR);
        }
    } catch (DWORD error) {
        showResult(nullptr, error == ERROR_SHARING_VIOLATION ? L"程序已在运行" : L"初始化存储", error);
    } catch (const std::exception& error) {
        panel::notify(nullptr, postal::wide(error.what()).c_str(), L"初始化面单引擎", MB_OK | MB_ICONERROR);
    }
    Gdiplus::GdiplusShutdown(token);
    if (SUCCEEDED(com)) CoUninitialize();
    return exitCode;
}
