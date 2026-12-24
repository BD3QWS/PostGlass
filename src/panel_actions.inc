struct Question {LPCWSTR message,title;UINT kind;};
inline INT_PTR CALLBACK questionProc(HWND d,UINT msg,WPARAM w,LPARAM l){
    if(msg==WM_INITDIALOG){
        auto& p=*reinterpret_cast<Question*>(l);
        SetDlgItemTextW(d,1370,p.title);SetDlgItemTextW(d,1371,p.message);
        if(p.kind==MB_OK){
            ShowWindow(GetDlgItem(d,IDYES),SW_HIDE);
            ShowWindow(GetDlgItem(d,IDNO),SW_HIDE);
            SetDlgItemTextW(d,IDCANCEL,L"知道了");
        }else if(p.kind==MB_YESNO)ShowWindow(GetDlgItem(d,IDCANCEL),SW_HIDE);
        SetFocus(GetDlgItem(d,p.kind==MB_OK?IDCANCEL:IDNO));
        return FALSE;
    }
    if(msg==WM_COMMAND&&(LOWORD(w)==IDYES||LOWORD(w)==IDNO||LOWORD(w)==IDCANCEL)){
        finish(d,LOWORD(w));return TRUE;
    }
    return FALSE;
}
inline LRESULT CALLBACK toastProc(HWND h,UINT msg,WPARAM w,LPARAM l){
    if(msg==WM_ERASEBKGND)return 1;
    if(msg==WM_PAINT){
        PAINTSTRUCT ps{};HDC dc=BeginPaint(h,&ps);
        RECT r{};GetClientRect(h,&r);
        PaintBuffer buffer(dc,r);auto mem=buffer.dc;
        SetDCBrushColor(mem,RGB(0,104,87));FillRect(mem,&r,(HBRUSH)GetStockObject(DC_BRUSH));
        SetTextColor(mem,RGB(255,255,255));SetBkMode(mem,TRANSPARENT);
        SelectObject(mem,GetStockObject(DEFAULT_GUI_FONT));
        wchar_t s[110]{};GetWindowTextW(h,s,110);
        DrawTextW(mem,s,-1,&r,DT_SINGLELINE|DT_CENTER|DT_VCENTER|DT_NOPREFIX|DT_END_ELLIPSIS);
        buffer.flush();EndPaint(h,&ps);return 0;
    }
    if(msg==WM_NCDESTROY)RemovePropW(GetWindow(h,GW_OWNER),L"PostGlass.Toast");
    return DefWindowProcW(h,msg,w,l);
}
inline void CALLBACK hideNotice(HWND w,UINT,UINT_PTR id,DWORD){
    KillTimer(w,id);RemovePropW(GetWindow(w,GW_OWNER),L"PostGlass.Toast");DestroyWindow(w);
}
inline int notify(HWND owner,LPCWSTR message,LPCWSTR title,UINT flags){
    if(!owner)return MessageBoxW(owner,message,title,flags);
    UINT kind=flags&MB_TYPEMASK;
    if(kind!=MB_YESNO&&kind!=MB_YESNOCANCEL&&kind!=MB_OK)return MessageBoxW(owner,message,title,flags);
    if(kind==MB_OK&&!(flags&(MB_ICONWARNING|MB_ICONERROR))&&wcslen(message)<105){
        RECT r{};GetClientRect(owner,&r);
        int width=(std::min)(int(r.right)-24,600);
        if(auto old=(HWND)RemovePropW(owner,L"PostGlass.Toast"))DestroyWindow(old);
        WNDCLASSW wc{};wc.lpfnWndProc=toastProc;wc.hInstance=GetModuleHandleW(nullptr);
        wc.lpszClassName=L"PostGlass.Notification";RegisterClassW(&wc);
        HWND h=CreateWindowExW(WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW,wc.lpszClassName,message,WS_POPUP,
            0,0,width,48,owner,nullptr,GetModuleHandleW(nullptr),nullptr);
        if(h){
            SetPropW(owner,L"PostGlass.Toast",h);
            SendMessageW(h,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),0);
            opaqueFrame(h);follow(owner);
            ShowWindow(h,SW_SHOWNOACTIVATE);
            SetTimer(h,17,4200,hideNotice);return IDOK;
        }
    }
    Question q{message,title,kind};
    auto result=show(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(137),owner,questionProc,(LPARAM)&q);
    return kind==MB_OK?IDOK:int(result);
}
inline INT_PTR CALLBACK menuProc(HWND d,UINT msg,WPARAM w,LPARAM l){
    if(msg==WM_INITDIALOG){
        auto menu=(HMENU)l;
        int y=0;
        RECT b{0,0,122,16};MapDialogRect(d,&b);
        for(int i=0;i<GetMenuItemCount(menu);++i){
            wchar_t label[320]{};
            if(!GetMenuStringW(menu,i,label,320,MF_BYPOSITION))continue;
            auto id=GetMenuItemID(menu,i);
            HWND item=CreateWindowExW(0,L"BUTTON",label,WS_VISIBLE|WS_CHILD|WS_TABSTOP|BS_OWNERDRAW,
                9,y+8,b.right-18,b.bottom-3,d,(HMENU)(INT_PTR)(1400+id),GetModuleHandleW(nullptr),nullptr);
            SendMessageW(item,WM_SETFONT,SendMessageW(d,WM_GETFONT,0,0),0);
            y+=b.bottom;
        }
        SetWindowPos(d,nullptr,0,0,b.right,y+14,SWP_NOMOVE|SWP_NOZORDER);
        return TRUE;
    }
    if(msg==WM_COMMAND){
        int id=LOWORD(w);
        if(id==IDOK)id=GetDlgCtrlID(GetFocus());
        finish(d,id>1400?id-1400:0);return TRUE;
    }
    return FALSE;
}
inline int menu(HWND owner,HMENU h,POINT anchor){
    ScreenToClient(owner,&anchor);popup=anchor;
    int result=int(show(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(138),owner,menuProc,(LPARAM)h));
    return (std::max)(0,result);
}
