    DWORD probeColor_=0;
    RECT probeBox_{};
    void screenProof(HDC dc,RECT rect,const wchar_t* name){
        auto dwm=GetModuleHandleW(L"dwmapi.dll");
        auto attr=(HRESULT(WINAPI*)(HWND,DWORD,PVOID,DWORD))GetProcAddress(dwm,"DwmGetWindowAttribute");
        auto flush=(HRESULT(WINAPI*)())GetProcAddress(dwm,"DwmFlush");
        DWORD material=0;
        if(backdrop_!=Backdrop::Mica||!attr||!flush||FAILED(attr(window_,38,&material,4))||material!=2)ExitProcess(71);
        auto d=panel::current(window_);
        DWORD style=d?GetWindowLongW(d,GWL_STYLE):0,ex=d?GetWindowLongW(d,GWL_EXSTYLE):0;
        if(d&&(!(style&WS_POPUP)||(style&WS_CHILD)||(ex&(WS_EX_LAYERED|WS_EX_TRANSPARENT))||GetWindow(d,GW_OWNER)!=window_))ExitProcess(72);
        if(d){
            RECT from{},to{},host{};GetWindowRect(d,&from);GetWindowRect(window_,&host);
            SetWindowPos(window_,nullptr,host.left+3,host.top+2,0,0,SWP_NOSIZE|SWP_NOZORDER|SWP_NOACTIVATE);
            GetWindowRect(d,&to);
            SetWindowPos(window_,nullptr,host.left,host.top,0,0,SWP_NOSIZE|SWP_NOZORDER|SWP_NOACTIVATE);
            if(to.left-from.left!=3||to.top-from.top!=2)ExitProcess(73);
            RedrawWindow(d,nullptr,nullptr,RDW_INVALIDATE|RDW_ALLCHILDREN|RDW_UPDATENOW);
        }
        if(searchHost_&&IsWindowVisible(searchHost_))RedrawWindow(searchHost_,nullptr,nullptr,RDW_INVALIDATE|RDW_ALLCHILDREN|RDW_UPDATENOW);
        RedrawWindow(window_,nullptr,nullptr,RDW_INVALIDATE|RDW_UPDATENOW);
        GdiFlush();flush();Sleep(240);flush();
        POINT p{};ClientToScreen(window_,&p);
        RECT box{};if(d)GetWindowRect(d,&box);
        size_t bleed=0;
        HWND subject=d?d:(IsWindowVisible(searchHost_)?searchHost_:nullptr);
        if(subject){
            GetWindowRect(subject,&box);
            probeBox_=box;OffsetRect(&probeBox_,-p.x,-p.y);
            InflateRect(&probeBox_,-12,-8);
            int w=probeBox_.right-probeBox_.left,h=probeBox_.bottom-probeBox_.top;
            auto screen=GetDC(nullptr);
            auto memory=CreateCompatibleDC(screen);
            BITMAPINFO info{};auto& header=info.bmiHeader;
            header.biSize=sizeof(header);header.biWidth=w;header.biHeight=-h;header.biPlanes=1;header.biBitCount=32;
            DWORD* data=nullptr;
            auto bits=CreateDIBSection(screen,&info,DIB_RGB_COLORS,(void**)&data,nullptr,0);
            if(!bits)ExitProcess(77);
            auto old=SelectObject(memory,bits);
            auto probe=[&](DWORD color){
                probeColor_=color;
                RedrawWindow(window_,nullptr,nullptr,RDW_INVALIDATE|RDW_UPDATENOW);
                GdiFlush();flush();Sleep(45);flush();
                if(!BitBlt(memory,0,0,w,h,screen,p.x+probeBox_.left,p.y+probeBox_.top,SRCCOPY|CAPTUREBLT))ExitProcess(78);
                GdiFlush();
            };
            probe(0xffff00ff);
            std::vector<DWORD> before(data,data+w*h);
            probe(0xff00ff00);
            for(int i=0;i<w*h;i++){
                auto a=before[i],b=data[i];
                if(int(GetRValue(a))-GetRValue(b)>40&&int(GetBValue(a))-GetBValue(b)>40&&int(GetGValue(b))-GetGValue(a)>40)++bleed;
            }
            probe(0);
            SelectObject(memory,old);DeleteObject(bits);DeleteDC(memory);ReleaseDC(nullptr,screen);
        }
        FILE* log=_wfopen(L"mica.tsv",L"a");
        if(!log)ExitProcess(75);
        fprintf(log,"%ls-%ls\t%u\t%lu\t%08lx\t%08lx\t%ld\t%ld\t%ld\t%ld\t%zu\n",ui_.dark()?L"dark":L"light",name,dpi_,material,style,ex,box.left-p.x,box.top-p.y,box.right-box.left,box.bottom-box.top,bleed);
        fclose(log);
        if(subject){
            FILE* fp=_wfopen(L"controls.tsv",L"a");
            if(!fp)ExitProcess(79);
            for(HWND h=GetWindow(subject,GW_CHILD);h;h=GetWindow(h,GW_HWNDNEXT)){
                if(!IsWindowVisible(h))continue;
                wchar_t cls[48]{};GetClassNameW(h,cls,48);
                int length=GetWindowTextLengthW(h);
                if(!lstrcmpiW(cls,L"ListBox"))length=int(SendMessageW(h,LB_GETCOUNT,0,0));
                if(length<=0)continue;
                RECT r{};GetWindowRect(h,&r);
                fprintf(fp,"%ls-%ls\t%ls\t%d\t%d\t%ld\t%ld\t%ld\t%ld\n",ui_.dark()?L"dark":L"light",name,cls,
                    GetDlgCtrlID(h),int(IsWindowEnabled(h)),r.left-p.x,r.top-p.y,r.right-p.x,r.bottom-p.y);
            }
            fclose(fp);
        }
        HWND top=GetForegroundWindow();
        if(GetAncestor(top,GA_ROOTOWNER)!=window_)ExitProcess(74);
        auto desktop=GetDC(nullptr);
        BOOL copied=BitBlt(dc,0,0,rect.right,rect.bottom,desktop,p.x,p.y,SRCCOPY|CAPTUREBLT);
        ReleaseDC(nullptr,desktop);
        if(!copied)ExitProcess(76);
    }
    void capture(const wchar_t* suffix) {
        RedrawWindow(window_,nullptr,nullptr,RDW_INVALIDATE|RDW_ALLCHILDREN|RDW_UPDATENOW);
        RECT r{};GetClientRect(window_,&r);
        Gdiplus::Bitmap bmp(r.right,r.bottom,PixelFormat32bppRGB);
        {
            Graphics graphics(&bmp);
            HDC dc=graphics.GetHDC();
            if(!forceSoftware_)screenProof(dc,r,suffix);else{
            BitBlt(dc,0,0,r.right,r.bottom,frame_.dc(),0,0,SRCCOPY);
            for(HWND h:{searchHost_,panel::current(window_)}){
                if(!IsWindowVisible(h))continue;
                RECT b{};GetWindowRect(h,&b);MapWindowPoints(nullptr,window_,(POINT*)&b,2);
                int s=SaveDC(dc);SetViewportOrgEx(dc,b.left,b.top,nullptr);
                IntersectClipRect(dc,0,0,b.right-b.left,b.bottom-b.top);
                SendMessageW(h,WM_PRINT,(WPARAM)dc,PRF_CLIENT|PRF_CHILDREN|PRF_ERASEBKGND|PRF_NONCLIENT);
                RestoreDC(dc,s);
            }
            }
            graphics.ReleaseHDC(dc);
        }
        CLSID png{};CLSIDFromString(L"{557CF406-1A04-11D3-9A73-0000F81EF32E}",&png);
        auto file=std::wstring(ui_.dark()?L"dark-":L"light-")+suffix+L".png";
        if(bmp.Save(file.c_str(),&png,nullptr)!=Gdiplus::Ok)throw std::runtime_error("capture");
    }
    static inline Window* qaHost=nullptr;
    static inline const wchar_t* qaName=nullptr;
    static void CALLBACK samplePanel(HWND h,UINT,UINT_PTR timer,DWORD){
        KillTimer(h,timer);
        HWND d=panel::current(h);
        if(!d){d=GetLastActivePopup(h);if(d==h)return;}
        if(GetDlgItem(d,IDC_FILL_VALUE))SetDlgItemTextW(d,IDC_FILL_VALUE,L"VV000009013CN");
        if(GetDlgItem(d,IDC_MARK_STYLE)){
            bool art=!std::wcscmp(qaName,L"studio");
            if(!art&&!qaHost->forceSoftware_){
                qaHost->capture(L"first");
                for(int i:{1,2,3,5,13,4}){
                    SendDlgItemMessageW(d,IDC_MARK_STYLE,CB_SETCURSEL,i,0);
                    SendMessageW(d,WM_COMMAND,MAKEWPARAM(IDC_MARK_STYLE,CBN_SELCHANGE),0);
                    qaHost->capture((L"switch"+std::to_wstring(i)).c_str());
                }
                SetDlgItemTextW(d,IDC_MARK_REGION,L"");SetDlgItemTextW(d,IDC_MARK_OFFICE,L"");
                qaHost->capture(L"placeholder");
            }
            SendDlgItemMessageW(d,IDC_MARK_STYLE,CB_SETCURSEL,art?0:4,0);
            SendMessageW(d,WM_COMMAND,MAKEWPARAM(IDC_MARK_STYLE,CBN_SELCHANGE),0);
            if(art)Workspace::proofPhoto(d);
            if(!art){SetDlgItemTextW(d,IDC_MARK_REGION,L"北京");SetDlgItemTextW(d,IDC_MARK_OFFICE,L"学院路");
            SetDlgItemTextW(d,IDC_MARK_SEQUENCE,L"1");}
        }
        qaHost->capture(qaName);
        SendMessageW(d,WM_COMMAND,IDCANCEL,0);
    }
    void visual(){
        qaHost=this;
        if(!forceSoftware_){
            SetWindowPos(window_,nullptr,14,14,0,0,SWP_NOSIZE|SWP_NOZORDER);
            SetForegroundWindow(window_);
            if(auto f=_wfopen(L"mica.tsv",L"w"))fclose(f);
            if(auto f=_wfopen(L"controls.tsv",L"w"))fclose(f);
        }
        for(bool dark:{false,true}){
            ui_.proofState(dark);refreshBackdrop();
            invoke(Action::Library);capture(L"library");
            SetWindowTextW(search_,L"CN 06");capture(L"search");
            SetWindowTextW(search_,L"");
            invoke(Action::Workbench);capture(L"workbench");
            auto open=[&](Action a,const wchar_t* name){
                qaName=name;SetTimer(window_,921,300,samplePanel);invoke(a);KillTimer(window_,921);
            };
            open(Action::LoadValues,L"fill");
            open(Action::PlacePostmark,L"stamp");
            open(Action::PlacePostmark,L"studio");
            open(Action::ExportFile,L"export");
            invoke(Action::PrintReview);capture(L"print");
            open(Action::SheetLayout,L"layout");
            if(!forceSoftware_)open(Action::TuneGlobal,L"calibration");
            invoke(Action::Dismiss);
            open(Action::History,L"history");
            if(!forceSoftware_){
                int index=0;
                for(auto label:{L"scan",L"binding",L"extra",L"measure",L"confirm"}){
                    qaName=label;SetTimer(window_,921,280,samplePanel);Workspace::proofTools(window_,index++);KillTimer(window_,921);
                }
            }
        }
        DestroyWindow(window_);
    }
    void qaUi(const std::wstring& outDir) {
        CreateDirectoryW(outDir.c_str(), nullptr);
        CLSID png{};
        CLSIDFromString(L"{557CF406-1A04-11D3-9A73-0000F81EF32E}", &png);
        struct DpiSpec { unsigned dpi; const wchar_t* tag; };
        static constexpr DpiSpec dpis[]{
            {96, L"dpi100"}, {144, L"dpi150"}, {192, L"dpi200"}
        };
        struct ViewSpec {
            const wchar_t* name;
            Action page;
            const wchar_t* query;
            Workspace::CapFilter cap;
            Workspace::Overlay ov;
            bool fullOnly;
            Action hover;
        };
        static constexpr ViewSpec views[]{
            {L"library", Action::Library, L"", Workspace::CapFilter::All, Workspace::Overlay::None, false, Action::CapCounter},
            {L"library-counter", Action::Library, L"", Workspace::CapFilter::Counter, Workspace::Overlay::None, true, Action::None},
            {L"search", Action::Library, L"邮1101", Workspace::CapFilter::All, Workspace::Overlay::None, true, Action::None},
            {L"workbench", Action::Workbench, L"", Workspace::CapFilter::All, Workspace::Overlay::None, true, Action::None},
            {L"print", Action::Workbench, L"", Workspace::CapFilter::All, Workspace::Overlay::Review, false, Action::PaperInk},
            {L"guide", Action::Library, L"", Workspace::CapFilter::All, Workspace::Overlay::Guide, false, Action::None},
        };
        const float lw = 1240.0f, lh = 764.0f;
        for (const auto& ds : dpis) {
            const float sc = ds.dpi / 96.0f;
            const int pw = int(lw * sc + 0.5f), ph = int(lh * sc + 0.5f);
            for (bool dark : {false, true}) {
                for (const auto& vs : views) {
                    if (vs.fullOnly && ds.dpi != 96) continue;
                    ui_.setQaState(dark, vs.page, vs.query, vs.cap, vs.ov);
                    ui_.layout(lw, lh);
                    Gdiplus::Bitmap bmp(pw, ph, PixelFormat32bppRGB);
                    {
                        Graphics g(&bmp);
                        g.SetSmoothingMode(Gdiplus::SmoothingModeAntiAlias);
                        g.SetTextRenderingHint(Gdiplus::TextRenderingHintClearTypeGridFit);
                        g.ScaleTransform(sc, sc);
                        scene_.draw(g, {0, 0, lw, lh}, dark, false, 0);
                        ui_.draw(g, vs.hover, Action::None, Action::None, false, Backdrop::Software, GetTickCount());
                        if (vs.query && *vs.query) {
                            auto sr = ui_.searchRect();
                            Gdiplus::Font qf(L"Microsoft YaHei UI", 13.0f, Gdiplus::FontStyleRegular, Gdiplus::UnitPixel);
                            Gdiplus::SolidBrush qb(dark ? Color(0xffeff7f5) : Color(0xff182628));
                            g.DrawString(vs.query, -1, &qf, Gdiplus::PointF(sr.X + 10.0f, sr.Y + 6.0f), &qb);
                        }
                    }
                    std::wstring file = outDir + L"\\" + ds.tag + (dark ? L"-dark-" : L"-light-") + vs.name + L".png";
                    if (bmp.Save(file.c_str(), &png, nullptr) != Gdiplus::Ok)
                        throw std::runtime_error("qaUi save failed");
                }
            }
        }
    }
