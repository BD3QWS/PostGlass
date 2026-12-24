#pragma once
#include "glass.hpp"
#include "../resources/editor_ids.h"
#include <vector>
#include <algorithm>
#include <cstring>
namespace panel {
inline thread_local bool dark=false;
inline thread_local POINT popup{};
struct Context {
    DLGPROC callback;
    LPARAM data;
    INT_PTR result=-1;
    bool closed=false;
    bool popup=false;
    HWND window=nullptr;
    HWND owner=nullptr;
    bool drawer=false,history=false;
    POINT anchor{};
    Context* parent=nullptr;
};
inline void finish(HWND d,INT_PTR result){
    if(auto c=(Context*)GetPropW(d,L"PostGlass.Panel")){
        if(!c->closed){c->closed=true;c->result=result;}
    }else EndDialog(d,result);
}
inline COLORREF surface(){return dark?RGB(37,39,44):RGB(244,246,248);}
inline COLORREF field(){return dark?RGB(55,58,64):RGB(255,255,255);}
inline COLORREF text(){return dark?RGB(239,242,245):RGB(29,33,39);}
// Never extend the owner's glass into a GDI surface.
inline thread_local Context* active=nullptr;
inline void opaqueFrame(HWND w){
    using Attr=HRESULT(WINAPI*)(HWND,DWORD,LPCVOID,DWORD);
    static HMODULE dwm=GetModuleHandleW(L"dwmapi.dll");
    static auto set=dwm?reinterpret_cast<Attr>(GetProcAddress(dwm,"DwmSetWindowAttribute")):nullptr;
    if(!set)return;
    const int corner=2,none=1;const BOOL night=dark;
    const COLORREF edge=night?RGB(81,85,92):RGB(205,211,216);
    set(w,38,&none,sizeof none);
    set(w,20,&night,sizeof night);
    set(w,33,&corner,sizeof corner);
    set(w,34,&edge,sizeof edge);
}
inline HWND current(HWND owner){
    for(auto c=active;c;c=c->parent)if(c->owner==owner&&c->window)return c->window;
    return nullptr;
}
inline void follow(HWND owner){
    if(!owner||IsIconic(owner))return;
    RECT r{};if(!GetClientRect(owner,&r)||!r.right||!r.bottom)return;
    POINT origin{};ClientToScreen(owner,&origin);
    if(auto toast=(HWND)GetPropW(owner,L"PostGlass.Toast")){
        RECT t{};GetWindowRect(toast,&t);
        SetWindowPos(toast,nullptr,origin.x+(r.right-t.right+t.left)/2,origin.y+r.bottom-68,0,0,
            SWP_NOACTIVATE|SWP_NOSIZE|SWP_NOZORDER);
    }
    for(auto c=active;c;c=c->parent){
        if(!c->window||c->owner!=owner)continue;
        RECT b{};GetWindowRect(c->window,&b);
        int w=b.right-b.left,h=b.bottom-b.top;
        int x=c->drawer?r.right-w-10:(r.right-w)/2,y=(r.bottom-h)/2;
        if(c->history){x=int(r.right*.198f);y=int(r.bottom*.147f);}
        if(c->popup){x=r.right-c->anchor.x-w;y=c->anchor.y;}
        x=std::clamp(x,0,(std::max)(0,int(r.right)-w));
        y=std::clamp(y,0,(std::max)(0,int(r.bottom)-h));
        if(b.left!=origin.x+x||b.top!=origin.y+y)
            SetWindowPos(c->window,nullptr,origin.x+x,origin.y+y,0,0,SWP_NOACTIVATE|SWP_NOSIZE|SWP_NOZORDER);
    }
}
struct PaintBuffer{
    HDC target,dc;HBITMAP bitmap=nullptr;HGDIOBJ prior=nullptr;
    int width,height;
    PaintBuffer(HDC dest,RECT rect):target(dest),dc(dest),width(rect.right),height(rect.bottom){
        if(width<=0||height<=0)return;
        HDC memory=CreateCompatibleDC(dest);
        if(!memory)return;
        bitmap=CreateCompatibleBitmap(dest,width,height);
        if(!bitmap){DeleteDC(memory);return;}
        dc=memory;prior=SelectObject(dc,bitmap);
        SelectObject(dc,GetCurrentObject(dest,OBJ_FONT));
    }
    void flush(){
        if(dc==target)return;
        BitBlt(target,0,0,width,height,dc,0,0,SRCCOPY);
        SelectObject(dc,prior);DeleteObject(bitmap);DeleteDC(dc);dc=target;
    }
    ~PaintBuffer(){flush();}
};
#include "panel_chrome.inc"
inline INT_PTR CALLBACK dispatch(HWND d,UINT msg,WPARAM w,LPARAM l){
    auto c=(Context*)GetPropW(d,L"PostGlass.Panel");
    if(msg==WM_INITDIALOG){
        c=(Context*)l;c->window=d;
        SetPropW(d,L"PostGlass.Panel",(HANDLE)c);
        l=c->data;
        for(auto h=GetWindow(d,GW_CHILD);h;h=GetWindow(h,GW_HWNDNEXT)){
            wchar_t name[32]{};GetClassNameW(h,name,32);
            LONG style=GetWindowLongW(h,GWL_STYLE);
            if((!lstrcmpiW(name,L"button")&&(style&15)==BS_AUTOCHECKBOX)||
               (!lstrcmpiW(name,L"combobox")&&(style&3)==CBS_DROPDOWNLIST))useChrome(h);
            if(!lstrcmpiW(name,L"button") && (style&15)<=1)
                SetWindowLongW(h,GWL_STYLE,(style&~15)|BS_OWNERDRAW);
            if(!lstrcmpiW(name,L"edit")||!lstrcmpiW(name,L"listbox")){
                useChrome(h);
                SetWindowLongW(h,GWL_EXSTYLE,GetWindowLongW(h,GWL_EXSTYLE)&~WS_EX_CLIENTEDGE);
                SetWindowLongW(h,GWL_STYLE,style&~WS_BORDER);
                SetWindowPos(h,nullptr,0,0,0,0,SWP_NOMOVE|SWP_NOSIZE|SWP_FRAMECHANGED|SWP_NOZORDER);
                if(!lstrcmpiW(name,L"edit"))SendMessageW(h,EM_SETMARGINS,EC_LEFTMARGIN|EC_RIGHTMARGIN,MAKELPARAM(5,5));
            }
        }
    }
    if(!c)return FALSE;
    if(msg==WM_WINDOWPOSCHANGED)follow(d);
    if(msg==0x02E0)PostMessageW(c->owner,WM_APP+291,0,0);
    if(msg==WM_ACTIVATE&&LOWORD(w)==WA_INACTIVE&&c->popup){finish(d,0);return TRUE;}
    if(msg==WM_CLOSE){finish(d,c->popup?0:IDCANCEL);return TRUE;}
    if(msg==WM_CTLCOLORDLG||msg==WM_CTLCOLORSTATIC||msg==WM_CTLCOLOREDIT||msg==WM_CTLCOLORLISTBOX||msg==WM_CTLCOLORBTN){
        auto dc=(HDC)w;
        auto bg=(msg==WM_CTLCOLOREDIT||msg==WM_CTLCOLORLISTBOX)?field():surface();
        SetBkColor(dc,bg);SetTextColor(dc,text());SetDCBrushColor(dc,bg);
        return (INT_PTR)GetStockObject(DC_BRUSH);
    }
    if(msg==WM_DRAWITEM){
        const auto& o=*(DRAWITEMSTRUCT*)l;
        if(o.CtlType==ODT_BUTTON){
            bool primary=o.CtlID==IDOK,disabled=o.itemState&ODS_DISABLED;
            PaintBuffer buffer(o.hDC,o.rcItem);auto dc=buffer.dc;
            RECT r=o.rcItem;SetDCBrushColor(dc,surface());FillRect(dc,&r,(HBRUSH)GetStockObject(DC_BRUSH));
            {
                Gdiplus::Graphics g(dc);g.SetSmoothingMode(Gdiplus::SmoothingModeAntiAlias);
                Gdiplus::RectF b{1,1,float(r.right-2),float(r.bottom-2)};
                roundFill(g,b,8,Gdiplus::Color(primary?0xff006857:dark?0xff404349:0xffffffff));
                roundStroke(g,b,8,Gdiplus::Color((o.itemState&(ODS_FOCUS|ODS_SELECTED))?0xff20af90:dark?0xff5c6066:0xffdce1e5));
            }
            wchar_t label[160]{};GetWindowTextW(o.hwndItem,label,160);
            SetBkMode(dc,TRANSPARENT);SetTextColor(dc,disabled?RGB(140,145,150):primary?RGB(255,255,255):text());
            DrawTextW(dc,label,-1,&r,DT_SINGLELINE|DT_VCENTER|DT_CENTER|DT_END_ELLIPSIS);
            return TRUE;
        }
    }
    if(msg==WM_NCDESTROY){RemovePropW(d,L"PostGlass.Panel");c->closed=true;c->window=nullptr;return FALSE;}
    return c->callback(d,msg,w,l);
}
// Use the original resource layout and validation handlers on an owned, opaque top-level surface.
inline INT_PTR show(HINSTANCE instance,LPCWSTR id,HWND owner,DLGPROC callback,LPARAM data){
    if(!owner||!IsWindow(owner))return -1;
    auto resource=FindResourceW(instance,id,MAKEINTRESOURCEW(5));
    if(!resource)return -1;
    DWORD bytes=SizeofResource(instance,resource);
    if(bytes<26)return -1;
    auto src=(BYTE*)LockResource(LoadResource(instance,resource));
    if(!src)return -1;
    std::vector<BYTE> layout(src,src+bytes);
    // DIALOGEX: extended style at +8, style at +12.
    if(layout[2]!=0xff||layout[3]!=0xff)return -1;
    DWORD ex=WS_EX_TOOLWINDOW|WS_EX_CONTROLPARENT;
    memcpy(layout.data()+8,&ex,4);
    DWORD style=WS_POPUP|DS_SETFONT|WS_CLIPCHILDREN;
    memcpy(layout.data()+12,&style,4);
    Context context{callback,data};context.popup=id==MAKEINTRESOURCEW(138);
    context.owner=GetAncestor(owner,GA_ROOT);
    owner=context.owner;
    context.parent=active;
    context.drawer=id==MAKEINTRESOURCEW(IDD_FILL_FORM);
    context.history=id==MAKEINTRESOURCEW(IDD_HISTORY);
    HWND previous=GetFocus();
    auto d=CreateDialogIndirectParamW(instance,(DLGTEMPLATE*)layout.data(),owner,dispatch,(LPARAM)&context);
    if(!d)return -1;
    RECT r{},area{};GetWindowRect(d,&r);GetClientRect(owner,&area);
    int width=r.right-r.left,height=r.bottom-r.top;
    HFONT adaptive=nullptr;
    if(width>area.right-12||height>area.bottom-12){
        const double z=(std::min)((area.right-14.)/width,(area.bottom-14.)/height);
        if(z<.42){DestroyWindow(d);return IDCANCEL;}
        LOGFONTW font{};
        if(GetObjectW((HFONT)SendMessageW(d,WM_GETFONT,0,0),sizeof(font),&font)){
            font.lfHeight=LONG(font.lfHeight*z);
            adaptive=CreateFontIndirectW(&font);
        }
        for(HWND child=GetWindow(d,GW_CHILD);child;child=GetWindow(child,GW_HWNDNEXT)){
            RECT b{};GetWindowRect(child,&b);MapWindowPoints(nullptr,d,(POINT*)&b,2);
            wchar_t cls[32]{};GetClassNameW(child,cls,32);
            if(adaptive)SendMessageW(child,WM_SETFONT,(WPARAM)adaptive,FALSE);
            MoveWindow(child,int(b.left*z),int(b.top*z),int((b.right-b.left)*z),
                !lstrcmpiW(cls,L"COMBOBOX")?int(height*z/2):int((b.bottom-b.top)*z),FALSE);
        }
        width=int(width*z);height=int(height*z);
    }
    const bool history=context.history,menu=context.popup;
    context.anchor={area.right-popup.x,popup.y};
    if(history){
        int w=int(area.right*.782f),h=int(area.bottom*.808f);
        if(w>=width*.85 && h>=height*.85){
            for(HWND child=GetWindow(d,GW_CHILD);child;child=GetWindow(child,GW_HWNDNEXT)){
                RECT b{};GetWindowRect(child,&b);MapWindowPoints(nullptr,d,(POINT*)&b,2);
                MoveWindow(child,b.left*w/width,b.top*h/height,(b.right-b.left)*w/width,(b.bottom-b.top)*h/height,FALSE);
            }
            width=w;height=h;
        }
    }
    opaqueFrame(d);
    SetWindowPos(d,nullptr,0,0,width,height,SWP_NOMOVE|SWP_NOACTIVATE|SWP_NOZORDER);
    active=&context;follow(owner);
    if(IsWindowVisible(owner)){ShowWindow(d,SW_SHOW);SetActiveWindow(d);}
    InvalidateRect(owner,nullptr,FALSE);
    if(IsWindowVisible(d)&&!IsChild(d,GetFocus()))SetFocus(GetNextDlgTabItem(d,nullptr,FALSE));
    MSG msg{};
    while(!context.closed){
        int status=GetMessageW(&msg,nullptr,0,0);
        if(status<=0){if(!status)PostQuitMessage(int(msg.wParam));break;}
        bool blocked=false;
        for(auto modal=&context;modal;modal=modal->parent){
            if(msg.hwnd==modal->owner||IsChild(modal->owner,msg.hwnd)){blocked=true;break;}
        }
        if(blocked){
            if(msg.hwnd!=d&&!IsChild(d,msg.hwnd)){
                if(msg.message==WM_LBUTTONDOWN&&(menu||history)){
                    finish(d,menu?0:IDCANCEL);
                    if(history)PostMessageW(msg.hwnd,msg.message,msg.wParam,msg.lParam);
                    continue;
                }
                if(msg.message==WM_CLOSE){finish(d,IDCANCEL);PostMessageW(owner,WM_CLOSE,0,0);continue;}
                if((msg.message>=WM_MOUSEFIRST&&msg.message<=WM_MOUSELAST)||
                   (msg.message>=WM_KEYFIRST&&msg.message<=WM_KEYLAST))continue;
            }
        }
        if(msg.message==WM_KEYDOWN&&msg.wParam==VK_ESCAPE){
            SendMessageW(d,WM_COMMAND,IDCANCEL,0);continue;
        }
        if(msg.message==WM_KEYDOWN && msg.wParam==VK_RETURN && !menu &&
           (GetKeyState(VK_CONTROL)&0x8000) && IsWindowEnabled(GetDlgItem(d,IDOK))){
            SendMessageW(d,WM_COMMAND,IDOK,0);continue;
        }
        if(!IsDialogMessageW(d,&msg)){TranslateMessage(&msg);DispatchMessageW(&msg);}
    }
    active=context.parent;
    bool restore=GetActiveWindow()==d||GetActiveWindow()==owner;
    if(context.window){
        DestroyWindow(d);
        InvalidateRect(owner,nullptr,FALSE);
    }
    if(adaptive)DeleteObject(adaptive);
    if(restore&&IsWindow(owner)){SetActiveWindow(owner);if(IsWindow(previous))SetFocus(previous);}
    return context.result;
}
#include "panel_actions.inc"
}
