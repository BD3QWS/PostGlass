// Keep native IME, accessibility, hit testing and keyboard handling.
inline LRESULT CALLBACK chrome(HWND h,UINT msg,WPARAM wp,LPARAM lp){
    auto old=(WNDPROC)GetPropW(h,L"PostGlass.WndProc");
    if(!old)return DefWindowProcW(h,msg,wp,lp);
    if(msg==WM_NCDESTROY){
        RemovePropW(h,L"PostGlass.WndProc");
        SetWindowLongPtrW(h,GWLP_WNDPROC,(LONG_PTR)old);
        return CallWindowProcW(old,h,msg,wp,lp);
    }
    wchar_t name[24]{};GetClassNameW(h,name,24);
    bool toggle=!lstrcmpiW(name,L"BUTTON"),combo=!lstrcmpiW(name,L"COMBOBOX");
    if((combo||toggle)&&(msg==WM_PAINT||msg==WM_PRINTCLIENT||msg==WM_PRINT)){
        PAINTSTRUCT ps{};
        auto dest=msg==WM_PAINT?BeginPaint(h,&ps):(HDC)wp;
        RECT area{};GetClientRect(h,&area);
        PaintBuffer buffer(dest,area);auto dc=buffer.dc;
        auto saved=SaveDC(dc);
        RECT r{};GetClientRect(h,&r);
        bool checked=toggle&&SendMessageW(h,BM_GETCHECK,0,0)==BST_CHECKED;
        bool focused=GetFocus()==h;
        float height=float(r.bottom),width=float(r.right),sz=(std::min)(height*.76f,21.f);
        SetDCBrushColor(dc,surface());FillRect(dc,&r,(HBRUSH)GetStockObject(DC_BRUSH));
        {
            using namespace Gdiplus;
            Graphics g(dc);g.SetSmoothingMode(SmoothingModeAntiAlias);
            RectF box=toggle?RectF(1,(height-sz)/2,sz,sz):RectF(1,1,width-2,height-2);
            roundFill(g,box,toggle?4:7,Color(checked?0xff006857:dark?0xff373a40:0xffffffff));
            roundStroke(g,box,toggle?4:7,Color(focused?0xff20b290:dark?0xff666a72:0xffcbd1d6),focused?2.f:1.f);
            Pen pen(Color(checked||dark?0xfff3f6f9:0xff384b4b),1.7f);
            pen.SetLineCap(LineCapRound,LineCapRound,DashCapRound);
            if(checked){
                g.DrawLine(&pen,sz*.25f,height*.5f,sz*.46f,height*.5f+sz*.21f);
                g.DrawLine(&pen,sz*.46f,height*.5f+sz*.21f,sz*.83f,height*.5f-sz*.2f);
            }
            if(combo){
                g.DrawLine(&pen,width-19,height/2-2,width-14,height/2+3);
                g.DrawLine(&pen,width-14,height/2+3,width-9,height/2-2);
            }
        }
        if(auto font=(HFONT)SendMessageW(h,WM_GETFONT,0,0))SelectObject(dc,font);
        wchar_t caption[512]{};GetWindowTextW(h,caption,512);
        r.left=toggle?int(sz)+8:9;if(combo)r.right-=22;
        SetTextColor(dc,IsWindowEnabled(h)?text():RGB(136,141,148));SetBkMode(dc,TRANSPARENT);
        DrawTextW(dc,caption,-1,&r,DT_NOPREFIX|DT_SINGLELINE|DT_VCENTER|DT_END_ELLIPSIS);
        RestoreDC(dc,saved);
        buffer.flush();
        if(msg==WM_PAINT)EndPaint(h,&ps);
        return 0;
    }
    LRESULT result=CallWindowProcW(old,h,msg,wp,lp);
    // Paint only the native scrollbar track. Keep Windows line, page and thumb tracking.
    if(!combo&&!toggle && IsWindow(h) && (GetWindowLongW(h,GWL_STYLE)&WS_VSCROLL) &&
        (msg==WM_NCPAINT||msg==WM_VSCROLL||msg==WM_MOUSEWHEEL||msg==WM_KEYUP||msg==WM_PAINT)){
        SCROLLINFO si{};si.cbSize=sizeof(si);si.fMask=SIF_ALL;
        if(GetScrollInfo(h,SB_VERT,&si)&&si.nPage>0){
            RECT box{},client{};GetWindowRect(h,&box);GetClientRect(h,&client);
            int width=box.right-box.left-client.right;
            if(width>3&&client.bottom>width*2){
                HDC dc=GetWindowDC(h);
                RECT rail{client.right,0,box.right-box.left,client.bottom};
                SetDCBrushColor(dc,field());FillRect(dc,&rail,(HBRUSH)GetStockObject(DC_BRUSH));
                const int range=si.nMax-si.nMin+1;
                if(range>int(si.nPage)){
                    using namespace Gdiplus;
                    Graphics g(dc);g.SetSmoothingMode(SmoothingModeAntiAlias);
                    float height=float(client.bottom-width*2);
                    float thumb=(std::min)(height,(std::max)(12.f,height*si.nPage/range));
                    float y=width+(height-thumb)*(si.nPos-si.nMin)/(range-si.nPage);
                    roundFill(g,{client.right+width*.34f,y,width*.32f,thumb},width*.16f,Color(dark?0xff969da4:0xffa4acb5));
                }
                ReleaseDC(h,dc);
            }
        }
    }
    if(!IsWindow(h))return result;
    if(msg==WM_KILLFOCUS||msg==WM_SETFOCUS||msg==BM_SETCHECK||msg==CB_SETCURSEL||
       msg==WM_LBUTTONUP||msg==WM_ENABLE||msg==WM_KEYUP)InvalidateRect(h,nullptr,TRUE);
    if(!toggle&&!combo&&(msg==WM_PAINT||msg==WM_PRINT||msg==WM_PRINTCLIENT)){
        auto dc=msg==WM_PAINT?GetDC(h):(HDC)wp;
        RECT r{};GetClientRect(h,&r);
        SetDCBrushColor(dc,GetFocus()==h?RGB(36,169,144):dark?RGB(74,78,85):RGB(218,223,229));
        FrameRect(dc,&r,(HBRUSH)GetStockObject(DC_BRUSH));
        if(msg==WM_PAINT)ReleaseDC(h,dc);
    }
    return result;
}
inline void useChrome(HWND h){
    if(SetPropW(h,L"PostGlass.WndProc",(HANDLE)GetWindowLongPtrW(h,GWLP_WNDPROC)))
        SetWindowLongPtrW(h,GWLP_WNDPROC,(LONG_PTR)chrome);
}