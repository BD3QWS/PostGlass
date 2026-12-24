struct StudioCanvas{
    WNDPROC base{};
    int tool=0;
    RectF crop{0,0,1,1};
    POINT start{};
    float pixels=1,cx=0,cy=0,side=1;
    int x=0,y=0;
    std::vector<size_t> undo;
};
thread_local StudioCanvas studio;
static LRESULT CALLBACK moveDesign(HWND h,UINT msg,WPARAM w,LPARAM l){
    auto d=GetParent(h);
    auto read=[&](int id){return int(GetDlgItemInt(d,id,nullptr,TRUE));};
    POINT pt{SHORT(LOWORD(l)),SHORT(HIWORD(l))};
    if(draft.design.art && IsWindowVisible(GetDlgItem(d,1306))){
        if(msg==WM_MOUSEWHEEL){
            bool turn=(w&MK_SHIFT)!=0;
            int id=turn?1307:1306;
            int v=read(id)+(SHORT(HIWORD(w))>0?5:-5);
            SetDlgItemInt(d,id,turn?std::clamp(v,-360,360):std::clamp(v,20,300),TRUE);return 0;
        }
        if(msg==WM_LBUTTONDOWN){
            studio.start=pt;studio.x=read(1308);studio.y=read(1309);
            if(studio.tool)studio.undo.push_back(draft.strokes.size());
            SetCapture(h);
        }
        if((msg==WM_MOUSEMOVE||msg==WM_LBUTTONDOWN)&&GetCapture()==h&&studio.pixels>0){
            if(!studio.tool){
                SetDlgItemInt(d,1308,std::clamp(studio.x+int(round((pt.x-studio.start.x)*10/studio.pixels)),-1000,1000),TRUE);
                SetDlgItemInt(d,1309,std::clamp(studio.y+int(round((pt.y-studio.start.y)*10/studio.pixels)),-1000,1000),TRUE);
            }else if(!draft.path.empty()&&studio.side>0&&draft.strokes.size()<50000){
                float a=read(1307)*.0174532925f,x=(pt.x-studio.cx)/studio.side,y=(pt.y-studio.cy)/studio.side;
                float u=.5f+cosf(a)*x+sinf(a)*y,v=.5f-sinf(a)*x+cosf(a)*y;
                u=studio.crop.X+u*studio.crop.Width;v=studio.crop.Y+v*studio.crop.Height;
                if(u>0&&u<1&&v>0&&v<1){
                    draft.strokes.emplace_back(studio.tool==1?-u:u,v);
                    SetTimer(d,1300,100,nullptr);
                }
            }
            return 0;
        }
        if(msg==WM_LBUTTONUP&&GetCapture()==h){ReleaseCapture();return 0;}
    }
    return CallWindowProcW(studio.base,h,msg,w,l);
}