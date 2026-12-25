#include "vector_sink.hpp"
#include "postmark.hpp"
#include "original.hpp"
#include <map>
#include <vector>
#include <algorithm>
#include <cmath>

using namespace Gdiplus;

namespace postal {
namespace {
constexpr float pi = 3.14159265358979323846f;
constexpr float rule = 0.5f;
constexpr float dateZoneHeight = 6.0f;
constexpr float waveLength = 26.0f;
constexpr float waveAmplitude = 1.5f;

bool timestamp(const std::wstring& value, bool machine) {
    if (value.size() != 13 && !(machine && value.size() == 10)) return false;
    for (size_t i = 0; i < value.size(); ++i) {
        const auto c = value[i];
        if (i == 4 || i == 7 || i == 10 ? c != L'.' : c < L'0' || c > L'9') return false;
    }
    const auto number = [&](size_t start, size_t length) { return std::stoi(value.substr(start, length)); };
    const int year = number(0, 4), month = number(5, 2), day = number(8, 2);
    if (!year || month < 1 || month > 12 || day < 1 || (value.size() == 13 && number(11, 2) > 23)) return false;
    constexpr int days[] = {31,28,31,30,31,30,31,31,30,31,30,31};
    return day <= days[month - 1] + (month == 2 && year % 4 == 0 && (year % 100 != 0 || year % 400 == 0));
}

// Reuse the original outlined FangSong glyph if the PDF contains it.
bool originalLetter(Graphics& g,const Brush& brush,wchar_t c,RectF box){
    static const std::map<wchar_t,const char*> paths={
#include "stamp_letters.inc"
    };
    auto it=paths.find(c);
    if(it==paths.end())return false;
    Color color;
    static_cast<const SolidBrush&>(brush).GetColor(&color);
    static thread_local std::map<unsigned,std::shared_ptr<OriginalArtwork>> cache;
    auto& art=cache[unsigned(c)*2+(color.GetRed()>160)];
    if(!art){
        std::string svg=R"svg(<svg xmlns="http://www.w3.org/2000/svg" width="2mm" height="2mm" viewBox="0 0 2 2"><path transform="translate(.25 1.4) scale(1 -1)" fill=")svg";
        svg+=(color.GetRed()>160?"#c8102e":"#111111");
        svg+=R"svg(" d=")svg";svg+=it->second;svg+=R"svg("/></svg>)svg";
        art=loadOriginal({{"format","svg"},{"content",encodeAsset(svg)}},2,2);
    }
    auto b=art->inkBounds(2,2);
    if(b.Width<=0||b.Height<=0)return false;
    if(c==L'1'){box.X+=box.Width*.2f;box.Width*=.60f;}
    auto saved=g.Save();
    g.TranslateTransform(box.X,box.Y);g.ScaleTransform(box.Width/b.Width,box.Height/b.Height);
    g.TranslateTransform(-b.X,-b.Y);art->draw(g,2,2);g.Restore(saved);
    return true;
}
void glyphs(Graphics& g, const Brush& brush, const std::wstring& value, RectF box, const wchar_t* familyName,bool bold=false) {
    if(value.empty())return;
    if(!wcscmp(familyName,L"FangSong")){
        if(value.size()==1 && originalLetter(g,brush,value.front(),box))return;
        if(value.size()>1 && value.find_first_not_of(L"0123456789.")==std::wstring::npos){
            const float step=box.Width/value.size();
            for(size_t j=0;j<value.size();++j){
                float x=box.X+step*j;
                if(value[j]==L'.')pgvec::dot(g,&brush,x+step*.38f,box.GetBottom()-.43f,.37f,.43f);
                else originalLetter(g,brush,value[j],{x+.1f*step,box.Y,step*.8f,box.Height});
            }
            return;
        }
    }
    FontFamily preferred(familyName);
    FontFamily chinese(L"SimSun");
    const auto family = preferred.GetLastStatus() == Ok ? &preferred :
                        chinese.GetLastStatus() == Ok ? &chinese : FontFamily::GenericSansSerif();
    GraphicsPath path;
    StringFormat shaped(StringFormat::GenericTypographic());
    if(value.find_first_of(L"ابت")!=std::wstring::npos || (value[0]>=0x600 && value[0]<=0x8ff))
        shaped.SetFormatFlags(shaped.GetFormatFlags()|StringFormatFlagsDirectionRightToLeft);
    const auto format=&shaped;
    path.AddString(value.c_str(), static_cast<int>(value.size()), family, bold && family->IsStyleAvailable(FontStyleBold)?FontStyleBold:FontStyleRegular, 10, PointF{}, format);
    RectF extent;
    path.GetBounds(&extent);
    if (extent.Width <= 0 || extent.Height <= 0) return;
    // Fit outline geometry, so font metrics do not change the physical bounding box.
    float sy = box.Height / extent.Height;
    // Fit replacement lettering without crushing wide strings into narrow slots.
    const bool condensed=wcscmp(familyName,L"Arial Narrow")==0;
    if(!condensed && value.size()>1 && wcscmp(familyName,L"FangSong")!=0)
        sy=(std::min)(sy,box.Width/extent.Width*1.15f);
    box.Y+=(box.Height-extent.Height*sy)*.5f;
    const float sx = (std::min)(sy, box.Width / extent.Width);
    Matrix transform(sx, 0, 0, sy, box.X + (box.Width - extent.Width * sx) / 2 - extent.X * sx,
                     box.Y - extent.Y * sy);
    path.Transform(&transform);
    pgvec::fill(g,&brush, &path);
}

void arc(Graphics& g, const Brush& brush, const std::wstring& value, float radius, bool upper,
         bool latin, float height,bool dateArc=false,bool blackFace=false,float protectedHalf=3.13f) {
    if (value.empty()) return;
    const float total=float(value.size()-1);
    const float ratio=latin?.60f:.79f;
    float track=0,spacing=0,width=0;
    // Reserve a complete oriented glyph box, including its inner corners.
    for(int pass=0;pass<160;++pass){
        track=radius-1.12f-height*.5f;
        width=height*ratio;
        float safe=std::acos(std::clamp((protectedHalf+1.f+height*.58f)/track,0.f,.98f));
        float corner=std::acos(std::clamp((protectedHalf+1.f+width*.5f)/(track-height*.5f),0.f,1.f));
        safe=(std::min)(safe,corner);
        if(blackFace)safe=(std::min)(safe,.48f);
        if(dateArc)safe=(std::min)(safe,.87f);
        float minimum=2*std::atan2(width*.57f,track-height*.5f);
        float preferred=latin?.25f:upper&&value.size()==2?.85f:.51f;
        spacing=(std::min)((std::max)(minimum,preferred),2*safe/(std::max)(1.f,total));
        if(total==0 || spacing>=minimum)break;
        height*=.96f;
    }
    for (size_t i = 0; i < value.size(); ++i) {
        if (value[i] == L' ' || value[i] == L'　') continue;
        if(pgvec::active&&pgvec::active->svg)pgvec::active->out<<"<g>";
        const float angle = (static_cast<float>(i) - total / 2) * spacing;
        const auto state = g.Save();
        g.TranslateTransform(track * std::sin(angle), (upper ? -1.0f : 1.0f) * track * std::cos(angle));
        const bool digit=!upper&&!dateArc&&value[i]>=L'0'&&value[i]<=L'9';
        g.RotateTransform((upper ? angle : -angle) * 180 / pi);
        if(digit)g.ScaleTransform(.85f,.73f);
        if(!upper&&(value[i]==L'（'||value[i]==L'）'||value[i]==L'('||value[i]==L')')){
            glyphs(g,brush,value[i]==L'（'||value[i]==L'('?L"(":L")",{-width*.27f,-height*.39f,width*.54f,height*.78f},L"Arial");
        }else if(value[i]==L'.')pgvec::dot(g,&brush,-.16f,height*.28f,.32f,.32f);
        else glyphs(g, brush, value.substr(i, 1), {-width / 2, -height / 2, width, height}, latin ? L"Arial" : blackFace?L"SimHei":L"FangSong");
        g.Restore(state);
        if(pgvec::active&&pgvec::active->svg)pgvec::active->out<<"</g>";
    }
}
} // namespace

const StampPlate* stampPlate(PostmarkStyle style) {
    static const StampPlate plates[]={
        {44,46,L"八一",L"义务兵免费信件",{19,18,6,6},{13.65f,31.2f,16.7f,2.25f},true},
        {40,31,L"欠资",L"应收",{12.75f,5.5f,14.5f,2.8f},{13.6f,13.7f,12.8f,3.6f},false},
        {37,13,L"空运水陆路",L"SAL",{2,1.6f,33,4},{2,7.5f,33,3.7f},true},
        {37,13,L"保价",L"Insured",{2,1.6f,33,4},{2,7.5f,33,3.7f},true},
        {37,13,L"Ships",L"船",{2,1.6f,33,4},{2,7.5f,33,3.7f},true},
        {60,24,L"欠资　　　元",L"欠资处理费　　元",{20,3,38,5},{20,15,38,5},false,L"应收"},
        {36,36,L"楼兰故城",L"2020.08.27",{10,5.6f,16,2.6f},{10,10,16,2},false,L"新疆巴州"},
        {37,38,L"大雁塔",L"2020.08.27",{13,1,11,2.8f},{0,0,0,0},false,L"陕西西安"},
        {37,32,L"高台民屋",L"2020.08.27",{11,5.5f,15,2.5f},{11,9.7f,15,2},false,L"新疆喀什"},
        {38,38,L"国家考古遗址公园",L"2023.10.17",{},{},false,L"中国"},
        {38,38,L"台湾光复纪念日",L"2025.10.25",{},{},true,L"北京"},
        {32,32,L"呼和浩特",L"2019.01.01.00",{},{5.5f,14,21,4},false,L"北门1"},
        {30,30,L"北京",L"2020.03.01.00",{},{4,13,22,4},false,L"学院路1"},
        {30,30,L"山东泗水",L"2020.03.01.00",{},{4,13,22,4},false,L"泉林1"},
        {31,31,L"中国",L"2020.01.01.00",{},{4,13.5f,23,4},false,L"BEIJING1"},
        {31,31,L"北京",L"2020.03.01.00",{},{4,13.5f,23,4},false,L"水鼠峪(临)"},
        {30,30,L"北京",L"2020.07.20.08",{},{4,13,22,4},false,L"封发1"},
        {30,30,L"合肥",L"2020.07.20.08",{},{4,13,22,4},false,L"转运4"},
        {37,13,L"航空",L"By Airmail",{2,1.6f,33,4},{2,7.5f,33,3.7f},true},
        {37,13,L"航空",L"By Airmail",{2,1.6f,33,4},{2,7.5f,33,3.7f},false},
        {40,20,L"收件人总付邮费",L"平常信函交寄 不再另收邮资",{14,1.5f,24,3},{2,17,36,2.1f},false,L"登记号"},
        {38,37,L"杂交水稻培育成功五十周年",L"2023.10.25",{},{},false},
        {20,46.67f,L"龙腾贺岁",L"2024.1.15",{},{},false},
        {38,37,L"中国现代文学家",L"2024.10.15",{},{},false},
        {38,35.5f,L"中山大学建校一百周年",L"2024.11.12",{},{},false},
        {32,40,L"中国2024亚洲国际集邮展览",L"2024.11.29",{},{},false},
        {38,38,L"自定义印章",L"日期",{},{},false,L"地点"},
        {40,12.0f,L"信 函",L"Letter",{},{},false},
        {40,12.0f,L"印刷品",L"Imprimé",{},{},false},
        {40,12.0f,L"小 包",L"Petit paquet",{},{},false},
        {40,12.0f,L"盲人邮件",L"Mail for the Blind",{},{},false},
        {36,10.0f,L"已验视",L" ",{},{},true},
        {36,10.0f,L"回 执",L" ",{},{},true},
        {40,12.0f,L"挂 号",L"Recommandé",{},{},false},
        {40,12.0f,L"保 价",L"Valeur déclarée",{},{},false},
        {40,12.0f,L"航 空",L"Par avion",{},{},false},
        {36,8.0f,L"已提示用户保价",L" ",{},{},true},
        {36,8.0f,L"用户自愿不保价",L" ",{},{},true},
        {24,8.0f,L"自贴票",L" ",{},{},true},
        {37,13.0f,L"邮资已付",L"T.P.",{},{},true},
        {40,12.0f,L"印刷品",L"Printed Papers",{},{},true},
        {40,12.0f,L"盲人读物",L"Cécogramme",{},{},true},
        {37,13.0f,L"水陆路",L"Surface",{},{},true},
        {37,13.0f,L"回 执",L"A.R.",{},{},true},
        {40,12.0f,L"邮政公事",L"Service des postes",{},{},true},
        {40,12.0f,L"存局候领",L"Poste Restante",{},{},true},
        {37,13.0f,L"退 回",L"Retour",{},{},true},
        {36,8.0f,L"仅供查询使用",L" ",{},{},true},
        {30,9.0f,L"已安检",L" ",{},{},true},
        {36,9.0f,L"红 杯 · 易碎品",L" ",{},{},true},
        {30,9.0f,L"信箱开出",L" ",{},{},true}
    };
    const int i=int(style)-int(PostmarkStyle::Triangle);
    return i>=0 && i<int(sizeof(plates)/sizeof(plates[0])) ? &plates[i] : nullptr;
}
constexpr int sketchSize=512;
// One monochrome bit per sample, hexadecimal for portable job snapshots.
static std::string encodePlate(Bitmap& out){
    IStream* stream=nullptr;
    if(FAILED(CreateStreamOnHGlobal(nullptr,TRUE,&stream)))throw std::bad_alloc();
    struct Release{IStream* p;~Release(){p->Release();}} guard{stream};
    CLSID png{0x557cf406,0x1a04,0x11d3,{0x9a,0x73,0,0,0xf8,0x1e,0xf3,0x2e}};
    STATSTG stat{};HGLOBAL data{};
    if(out.Save(stream,&png,nullptr)!=Ok||FAILED(stream->Stat(&stat,STATFLAG_NONAME))||
       FAILED(GetHGlobalFromStream(stream,&data)))throw std::runtime_error("无法保存灰度图案");
    auto raw=(const char*)GlobalLock(data);
    if(!raw)throw std::bad_alloc();
    std::string bytes(raw,stat.cbSize.LowPart);GlobalUnlock(data);
    return encodeAsset(bytes);
}
#include "photo031.inc"
std::string trimPNG(const wchar_t* path){
    Bitmap b(path);int w=b.GetWidth(),h=b.GetHeight();
    if(!w||!h||double(w)*h>8000000)throw std::runtime_error("图案无效或超过 800 万像素");
    int l=w,t=h,r=-1,d=-1;bool clear=false;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        Color c;b.GetPixel(x,y,&c);
        if(!c.GetA()){clear=true;continue;}
        if(c.GetR()==255&&c.GetG()==255&&c.GetB()==255)continue;
        l=(std::min)(l,x);r=(std::max)(r,x);t=(std::min)(t,y);d=(std::max)(d,y);
    }
    if(clear){
        l=w;t=h;r=d=-1;
        for(int y=0;y<h;y++)for(int x=0;x<w;x++){
            Color c;b.GetPixel(x,y,&c);if(!c.GetA())continue;
            l=(std::min)(l,x);r=(std::max)(r,x);t=(std::min)(t,y);d=(std::max)(d,y);
        }
    }
    if(l>r||d<t)throw std::runtime_error("图案没有可见内容");
    std::unique_ptr<Bitmap> cut(b.Clone(l,t,r-l+1,d-t+1,PixelFormat32bppARGB));
    if(!cut)throw std::bad_alloc();
    return encodePlate(*cut);
}
std::string greyDesign(const wchar_t* path,int bias,bool inverse){
    Bitmap image(path);
    UINT w=image.GetWidth(),h=image.GetHeight();
    if(!w||!h||double(w)*h>8000000)throw std::runtime_error("灰度图案最多 800 万像素");
    Bitmap out(w,h,PixelFormat32bppARGB);
    for(UINT y=0;y<h;y++)for(UINT x=0;x<w;x++){
        Color c;image.GetPixel(x,y,&c);
        int l=(30*c.GetR()+59*c.GetG()+11*c.GetB())/100;
        int a=std::clamp((inverse?l:255-l)+bias,0,255)*c.GetA()/255;
        out.SetPixel(x,y,Color(BYTE(a),0,0,0));
    }
    return encodePlate(out);
}
bool makeSketch(const wchar_t* path,int level,std::string& result,int bias,int thickness,bool invert){
    constexpr int side=sketchSize;
    Bitmap input(path);
    auto w=input.GetWidth(), h=input.GetHeight();
    if(!w||!h||double(w)*h>64000000||level<0||level>2)return false;
    float scale=(side-6.f)/(std::max)(w,h);
    float left=(side-w*scale)*.5f,top=(side-h*scale)*.5f;
    Bitmap smallBmp(side,side);
    {
        Graphics canvas(&smallBmp);
        canvas.Clear(Color::White);
        canvas.SetInterpolationMode(InterpolationModeHighQualityBicubic);

        if(canvas.DrawImage(&input,(side-w*scale)/2,(side-h*scale)/2,w*scale,h*scale)!=Ok)return false;
    }
    std::vector<int> lum(side*side),smooth(lum.size()),broad(lum.size());
    int hist[256]={};
    double sum=0;
    for(int i=0;i<side*side;i++){
        Color c;smallBmp.GetPixel(i%side,i/side,&c);
        int l=(30*c.GetR()+59*c.GetG()+11*c.GetB())/100;
        if(invert)l=255-l;
        lum[i]=l;hist[l]++;sum+=l;
    }
    int threshold=128,n=0;
    double best=0,a=0;
    for(int j=0;j<255;j++){
        n+=hist[j];a+=hist[j]*j;
        if(!n||n==side*side)continue;
        double d=a/n-(sum-a)/(side*side-n),score=n*double(side*side-n)*d*d;
        if(score>best){threshold=j;best=score;}
    }
    auto blur=[&](const std::vector<int>& in,std::vector<int>& out){
        out=in;
        for(int i=side+1;i<side*(side-1)-1;++i){
            int s=0;
            for(int j=-1;j<=1;j++)for(int k=-1;k<=1;k++)s+=in[i+j*side+k]*(j?1:2)*(k?1:2);
            out[i]=s/16;
        }
    };
    blur(lum,smooth);broad=smooth;
    std::vector<int> temp;
    for(int j=0;j<6;j++){blur(broad,temp);broad.swap(temp);}
    std::string bits(side*side/4,0);
    int count=0;
    for(int y=2;y<side-2;y++)for(int x=2;x<side-2;x++){
        if(x<left+7||x>=side-left-7||y<top+7||y>=side-top-7)continue;
        int i=y*side+x;
        bool on=lum[i]<=std::clamp(threshold+bias,0,253);
        if(level==1){
            int adjacent=0;
            for(int j=-1;j<=1;j++)for(int k=-1;k<=1;k++){
                int t=i+j*side+k;
                adjacent+=broad[t]-smooth[t]>(std::max)(1,5-bias/4);
            }
            on=broad[i]-smooth[i]>(std::max)(1,5-bias/4) && adjacent>=4;
        }else if(level==2)on=lum[i]<160;
        if(on){bits[i/4]|=1<<(i%4);count++;}
    }
    if(count<15)return false;
    for(int pass=0;pass<std::abs(thickness);++pass){
        auto old=bits;
        for(int i=side+1;i<side*(side-1)-1;i++){
            int n=0;
            for(int j:{-side,-1,0,1,side})n+=bool(old[(i+j)/4]&(1<<((i+j)%4)));
            auto mask=1<<(i%4);
            if(thickness>0?n>0:n==5)bits[i/4]|=mask;else bits[i/4]&=~mask;
        }
    }
    for(auto& b:bits)b="0123456789abcdef"[int(b)];
    result=std::move(bits);
    return true;
}

static void designArt(Graphics& g,const Design& a,float side){
    float ratio=a.art->aspect(),w=side/(std::max)(1.f,ratio)*ratio*a.zoom/100.f,h=w/ratio;
    auto saved=g.Save();

    auto sink=pgvec::active;
    if(!a.whole){
        float rw=side*(a.mask==1?1.25f:1.f);
        RectF box(-rw/2,-side/2,rw,side);
        GraphicsPath mask;if(a.mask==2)mask.AddRectangle(box);else mask.AddEllipse(box);g.SetClip(&mask,CombineModeIntersect);
        if(sink){
            Matrix m;g.GetTransform(&m);
            PointF pts[2]={{box.X,box.Y},{box.GetRight(),box.GetBottom()}};
            m.TransformPoints(pts,2);
            float x=pts[0].X,y=pts[0].Y,bw=pts[1].X-x,bh=pts[1].Y-y;
            if(sink->svg){
                auto id=++sink->clips;
                if(a.mask==2)sink->out<<"<clipPath id=\"mask"<<id<<"\"><rect x=\""<<x<<"\" y=\""<<y<<"\" width=\""<<bw<<"\" height=\""<<bh<<"\"/></clipPath><g clip-path=\"url(#mask"<<id<<")\">";
                else sink->out<<"<clipPath id=\"mask"<<id<<"\"><ellipse cx=\""<<x+bw/2<<"\" cy=\""<<y+bh/2<<"\" rx=\""<<bw/2<<"\" ry=\""<<bh/2<<"\"/></clipPath><g clip-path=\"url(#mask"<<id<<")\">";
            }else if(a.mask==2)sink->out<<"q "<<x<<" "<<y<<" "<<bw<<" "<<bh<<" re W n\n";else {
                sink->out<<"q ";
                for(int i=0;i<180;i++){
                    double angle=i*6.283185307179586/180;
                    sink->out<<x+bw*.5*(1+cos(angle))<<" "<<y+bh*.5*(1+sin(angle))<<(i?" l ":" m ");
                }
                sink->out<<"h W n\n";
            }
        }
    }
    g.TranslateTransform(a.dx*.1f,a.dy*.1f);
    g.RotateTransform(float(a.rotation));g.TranslateTransform(-w/2,-h/2);
    struct Restore{int prev=pgvec::inkOverride;~Restore(){pgvec::inkOverride=prev;}} reset;
    pgvec::inkOverride=a.tint?a.rgb:-1;
    a.art->draw(g,w,h);
    if(sink&&!a.whole)sink->out<<(sink->svg?"</g>":"Q\n");
    g.Restore(saved);
}
static void picture(Graphics& g,SolidBrush& brush,const Postmark& m,const StampPlate& p){
    float x=p.width/2,y=p.height/2,r=(std::min)(x,y);
    g.TranslateTransform(x,y);
    Pen pen(&brush,.36f);
    pgvec::ellipse(g,&pen,-r+.25f,-r+.25f,2*r-.5f,2*r-.5f);
    arc(g,brush,m.region,r,true,false,3.1f,false,false,r*.55f);
    arc(g,brush,m.sequence,r,false,false,2.85f,false,false,r*.46f+2);
    glyphs(g,brush,m.office,{-r*.55f,r*.46f,1.1f*r,2.f},L"FangSong");
    if(m.design.art){g.TranslateTransform(0,-.075f*r);designArt(g,m.design,.95f*r);return;}
    const int side=m.sketch.size()==224*224/4?224:sketchSize;
    float step=r*.95f/side;
    GraphicsPath runs;
    for(int row=0;row<side;row++){
        int start=-1;
        for(int col=0;col<=side;col++){
            int i=row*side+col;
            char b=col==side?'0':m.sketch[i/4];
            if((b<='9'?b-'0':b-'a'+10)&(1<<(i%4))){
                if(start<0)start=col;
            }else if(start>=0){
                runs.AddRectangle(RectF((start-side/2)*step,row*step-r*.55f,(col-start+.42f)*step,1.42f*step));
                start=-1;
            }
        }
    }
    pgvec::fill(g,&brush,&runs);
}
static StampPlate fittedPlate(const Postmark& m,const StampPlate& source){
    auto p=source;
    const int ix=int(m.style)-int(PostmarkStyle::Triangle);
    if(!m.legacyPlate&&((ix>=6&&ix<=10)||(ix>=21&&ix<=25))){
        static constexpr float sizes[][2]={
#include "official_size031.inc"
        };
        auto wh=sizes[ix<=9?ix-6:ix==10?9:ix-17];
        for(auto rect:{&p.top,&p.bottom}){
            rect->X*=wh[0]/p.width;rect->Width*=wh[0]/p.width;
            rect->Y*=wh[1]/p.height;rect->Height*=wh[1]/p.height;
        }
        p.width=wh[0];p.height=wh[1];
    }
    return p;
}
static void drawPlate(Graphics& g,const Postmark& m,const StampPlate& plate){
    static const std::string layers[][4]={
#include "stamp_assets.inc"
    };
    const int index=int(m.style)-int(PostmarkStyle::Triangle);
    const bool red=m.ink==PostmarkInk::Automatic ? plate.red : m.ink==PostmarkInk::Red;
    SolidBrush brush(Color(index==19?0xffffffff:(red?0xffd32f2f:0xff111111)));
    const auto layer=[&](int n){
        static thread_local std::map<int,std::shared_ptr<OriginalArtwork>> cache;
        auto& art=cache[(index*4+n)*3+int(m.ink)];
        if(!art){
            std::string svg=layers[index][n];
            for(auto ink:{"#111111","#000000","#d32f2f"}){
                size_t p=0;
                while((p=svg.find(ink,p))!=std::string::npos){
                    svg.replace(p,7,red?"#d32f2f":"#111111");p+=7;
                }
            }
            if(index==19 && m.ink!=PostmarkInk::Automatic){
                size_t pos;
                while((pos=svg.find("#005baa"))!=std::string::npos)svg.replace(pos,7,red?"#d32f2f":"#111111");
            }
            art=loadOriginal({{"format","svg"},{"content",encodeAsset(svg)}},plate.width,plate.height);
        }
        art->draw(g,plate.width,plate.height);
    };
    const auto state=g.Save();
    g.TranslateTransform(m.x-plate.width/2,m.y-plate.height/2);
    if(index>=27){
        Color c(m.ink==PostmarkInk::Blue?0xff193e85:red?0xffc8102e:0xff171717);
        const float w=plate.width,h=plate.height;
        SolidBrush paint(c); Pen edge(c,h<=9.5f?.28f:.32f);
        for(float y:{.25f,h-.25f})pgvec::line(g,&edge,.25f,y,w-.25f,y);
        for(float x:{.25f,w-.25f})pgvec::line(g,&edge,x,.25f,x,h-.25f);
        const bool twoLine=!m.office.empty()&&m.office!=L" ";
        if(twoLine){
            glyphs(g,paint,m.region,{2.4f,h*.10f,w-4.8f,h*.37f},L"SimSun");
            glyphs(g,paint,m.office,{2.4f,h*.53f,w-4.8f,h*.33f},L"Times New Roman");
        }else if(h<=9.5f){
            glyphs(g,paint,m.region,{2.0f,1.25f,w-4.0f,h-2.5f},L"SimSun");
        }else{
            glyphs(g,paint,m.region,{3.2f,1.8f,w-6.4f,h-3.6f},L"SimSun");
        }
        g.Restore(state);return;
    }
    if((!m.sketch.empty()||m.design.art) && ((index>=6 && index<=10)||index==26)){
        picture(g,brush,m,plate);g.Restore(state);return;
    }
    if((!m.legacyPlate&&index>=6&&index<=10)||index>=21){
        static const char* const raw[][4]={
#include "official031.inc"
        };
        if(index==26){g.Restore(state);return;}
        const int source=index<=9?index-6:index==10?9:index-17;
        static thread_local std::map<int,std::shared_ptr<OriginalArtwork>> cache;
        for(int part=0;part<4;++part){
            if(index<=10&&((part==1&&m.region!=plate.first)||(part==2&&m.office!=plate.second)||(part==3&&m.sequence!=plate.third)))continue;
            if(index>=21&&part)break;
            auto& art=cache[source*8+part*2+red];
            if(!art){
                std::string svg=raw[source][part];
                auto pos=svg.find('#');if(pos!=std::string::npos)svg.replace(pos,7,red?"#ce1728":"#111111");
                art=stampArt(encodeAsset(svg),-1);
            }
            art->draw(g,plate.width,plate.height);
        }
        if(index<=10){
            float w=plate.width,h=plate.height;
            auto curvedText=[&](const std::wstring& value,float center,float span,bool top,bool numeric){
                if(value.empty())return;
                float radius=index>=9?.427f:.397f;
                float step=(std::min)(span/float(value.size()),numeric?.146f:.34f);
                float size=(std::min)(h*(numeric?.064f:.083f),w*radius*step*(numeric?1.42f:.81f));
                for(size_t k=0;k<value.size();k++){
                    auto st=g.Save();
                    float a=center+(float(k)-.5f*(value.size()-1))*step;
                    g.TranslateTransform(w*(.5f+radius*sinf(a)),h*(.5f+(top?-1:1)*radius*cosf(a)));
                    g.RotateTransform((top?1:-1)*atan2f(h*sinf(a),w*cosf(a))*180/pi);
                    if(numeric&&value[k]==L'.'){
                        glyphs(g,brush,L".",{-.08f*size,.33f*size,.16f*size,.16f*size},L"Arial");
                        g.Restore(st);continue;
                    }
                    float cw=numeric?size*.56f:size;
                    glyphs(g,brush,value.substr(k,1),{-cw/2,-size/2,cw,size},numeric?L"Arial":L"SimHei",index==10&&!numeric);
                    g.Restore(st);
                }
            };
            if(m.region!=plate.first){
                if(index==7)glyphs(g,brush,m.region,{.14f*w,.01f*h,.32f*w,.095f*h},L"SimHei");
                else curvedText(m.region,0,index>=9?2.7f:1.14f,true,false);
            }
            if(m.office!=plate.second){
                if(index==7){auto st=g.Save();g.TranslateTransform(0,h*.59f);g.RotateTransform(-90);glyphs(g,brush,m.office,{0,0,h*.45f,w*.085f},L"Arial");g.Restore(st);}
                else if(index>=9)curvedText(m.office,-.31f,1.16f,false,true);
                else glyphs(g,brush,m.office,{.27f*w,.232f*h,.46f*w,.085f*h},L"Arial");
            }
            if(m.sequence!=plate.third){
                if(index==7){
                    float step=h*.46f/(std::max)(1.f,float(m.sequence.size()));
                    for(size_t k=0;k<m.sequence.size();k++)
                        glyphs(g,brush,m.sequence.substr(k,1),{.883f*w,h*.16f+k*step,.092f*w,(std::min)(step*.82f,w*.095f)},L"SimHei");
                }else curvedText(m.sequence,index>=9?.655f:0.f,index>=9?.48f:1.13f,false,false);
            }
        }
        g.Restore(state);return;
    }
    layer(0);
    if(m.style==PostmarkStyle::Prepaid){
        if((m.brand.empty()||m.brand==L"中国邮政")&&(m.latinBrand.empty()||m.latinBrand==L"CHINA POST")){
            static const std::string logo=
#include "stamp_wordmark.inc"
            ;
            static thread_local auto art=loadOriginal({{"format","svg"},{"content",encodeAsset(logo)}},40,20);
            art->draw(g,40,20);
        }else{
            glyphs(g,brush,m.brand.empty()?L"中国邮政":m.brand,{5.1f,1.55f,7.8f,1.7f},L"SimHei",true);
            glyphs(g,brush,m.latinBrand.empty()?L"CHINA POST":m.latinBrand,{5.1f,3.6f,7.8f,.92f},L"Arial",true);
        }
    }
    if(m.style==PostmarkStyle::Hohhot){
        if(m.mongolian.empty()){
            static const char* source=
#include "stamp_mongol.inc"
            ;
            static thread_local std::shared_ptr<OriginalArtwork> original[2];
            auto& art=original[red?1:0];
            if(!art){
                std::string svg=source;
                if(red)for(size_t at;(at=svg.find("#111111"))!=std::string::npos;)svg.replace(at,7,"#d32f2f");
                art=loadOriginal({{"format","svg"},{"content",encodeAsset(svg)}},32,32);
            }
            art->draw(g,32,32);
        }else{
            // Shape the entire word before turning the baseline vertical.
            auto saved=g.Save();g.TranslateTransform(13.4f,19.15f);g.RotateTransform(90);
            const float length=m.mongolian.size()>12 ? 6.1f : 4.65f;
            if(length>5)g.TranslateTransform(-.55f,-1.0f);
            glyphs(g,brush,m.mongolian,{0,0,length,5.9f},L"Mongolian Baiti");g.Restore(saved);
        }
    }
    auto curved=[&](const std::wstring& value,bool upper,float radius,float h){
        auto save=g.Save();
        g.TranslateTransform(plate.width/2,plate.height/2);
        const bool dateArc=(index==9||index==10)&&!upper;
        arc(g,brush,value,radius,upper,(index==14 && !upper)||dateArc,h,dateArc,index==6||index==8);g.Restore(save);
    };
    const bool souvenir=index==9 || index==10;
    if(m.region==plate.first)layer(1);
    else if(index==2||index==3||index==4||index==18||index==19){
        glyphs(g,brush,m.region,{2,3,33,3.35f},index==4?L"Arial":L"SimHei",true);
    }
    else if(index==0){
        for(size_t j=0;j<m.region.size();++j)
            glyphs(g,brush,m.region.substr(j,1),{21.05f,19.55f+j*1.92f,1.9f,1.48f},L"SimHei");
    }
    else if(index>=9 && index<=17)curved(m.region,true,souvenir?18.f:plate.width/2-.7f,3.7f);
    else glyphs(g,brush,m.region,plate.top,index==1||index==5?L"SimSun":L"SimHei");
    if(m.office==plate.second)layer(2);
    else if(index==2||index==3||index==4||index==18||index==19){
        glyphs(g,brush,m.office,{2,8,33,2.65f},index==4?L"SimHei":L"Arial",true);
    }
    else if(index==6||index==8)glyphs(g,brush,m.office,plate.bottom,L"Arial");
    else if(souvenir)curved(m.office,false,18,2.1f);
    else if(index==7){
        auto saved=g.Save();g.TranslateTransform(2.25f,26);g.RotateTransform(-90);
        glyphs(g,brush,m.office,{0,0,14,1.65f},L"Arial");g.Restore(saved);
    }
    else glyphs(g,brush,m.office,plate.bottom,index>=6 && index<=17?L"FangSong":index==5||index==1||index==20?L"SimSun":L"SimHei");
    if(plate.third){
        if(m.sequence==plate.third || (index==5 && m.sequence.empty()))layer(3);
        else if(index==5)glyphs(g,brush,m.sequence,{1,10,15,4},L"SimSun");
        else if(index==20){
            const float step=9.f/(std::max)(1,int(m.sequence.size()));
            for(size_t j=0;j<m.sequence.size();++j)
                glyphs(g,brush,m.sequence.substr(j,1),{1.1f,6.6f+step*j,2.f,(std::min)(1.7f,step*.8f)},L"SimSun");
        }
        else if(index==7){
            const float step=14.f/(std::max)(1,int(m.sequence.size()));
            for(size_t j=0;j<m.sequence.size();++j)
                glyphs(g,brush,m.sequence.substr(j,1),{33.7f,12+step*j,2.6f,step*.86f},L"SimSun");
        } else if(souvenir){
            for(size_t j=0;j<m.sequence.size();++j)
                glyphs(g,brush,m.sequence.substr(j,1),{j?29.f:4.f,25,4,2.5f},L"SimSun");
        } else if(index==11 && m.sequence.size()>3){
            // Leave the lower left quadrant to the vertical Mongolian inscription.
            const auto saved=g.Save();g.TranslateTransform(16,16);g.RotateTransform(-23);
            const float h=(std::min)(3.2f,20.f/m.sequence.size());
            arc(g,brush,m.sequence,15.f,false,false,h);
            g.Restore(saved);
        } else if(index>=11 && index<=17)curved(m.sequence,false,plate.width/2-.8f,3.45f);
        else curved(m.sequence,false,index==8?13.f:15.f,2.45f);
    }
    if(index==20 && !m.date.empty())glyphs(g,brush,m.date,{6,9,31,4},L"FangSong");
    if(m.style==PostmarkStyle::Due && !m.sequence.empty())
        glyphs(g,brush,m.sequence,{14,22.5f,12,3.4f},L"SimSun");
    g.Restore(state);
}
static const wchar_t* scripts[]={L"",L"Mongolian Baiti",L"Microsoft Himalaya",L"Microsoft Uighur",L"Microsoft Uighur",L"Microsoft Uighur",L"Malgun Gothic",L"Microsoft Yi Baiti",L"Arial",L"Microsoft Tai Le",L"Microsoft New Tai Lue",L"Segoe UI"};
bool validPostmark(const Postmark& mark) {
    const auto& a=mark.design;
    if(a.art && (a.mask<0||a.mask>2||a.width<1||a.width>300||a.zoom<20||a.zoom>300||a.dx< -1000||a.dx>1000||a.dy< -1000||a.dy>1000||
        a.rotation< -360||a.rotation>360||a.rgb< -1||a.rgb>0xffffff||a.art->aspect()<.01f||a.art->aspect()>100||
        mark.style<PostmarkStyle::Loulan||(mark.style>PostmarkStyle::Taiwan&&mark.style!=PostmarkStyle::Custom)))return false;
    if(mark.style==PostmarkStyle::Custom&&!a.art)return false;
    if(!mark.sketch.empty() && (mark.style<PostmarkStyle::Loulan || mark.style>PostmarkStyle::Taiwan ||
        (mark.sketch.size()!=224*224/4 && mark.sketch.size()!=sketchSize*sketchSize/4) || mark.sketch.find_first_not_of("0123456789abcdef")!=std::string::npos))return false;
    if(mark.script<0||mark.script>=int(sizeof(scripts)/sizeof(*scripts))||mark.placement<0||mark.placement>2)return false;
    if(mark.script){
        if((mark.diameter!=30 && mark.diameter!=25) || mark.local.find_first_not_of(L" 　")==std::wstring::npos || mark.local.size()>32 ||
           (mark.style!=PostmarkStyle::Acceptance && mark.style!=PostmarkStyle::Delivery &&
            mark.style!=PostmarkStyle::Temporary && mark.style!=PostmarkStyle::Waves))return false;
        FontFamily family(scripts[mark.script]);
        if(family.GetLastStatus()!=Ok)return false;
    }
    if(mark.style==PostmarkStyle::Prepaid && (mark.brand.size()>8||mark.latinBrand.size()>20))return false;
    if(mark.style==PostmarkStyle::Hohhot && !mark.mongolian.empty()){
        FontFamily font(L"Mongolian Baiti");
        if(font.GetLastStatus()!=Ok || mark.mongolian.size()>24)return false;
        bool letter=false;
        for(auto c:mark.mongolian){
            if(c>=0x1820 && c<=0x18aa)letter=true;
            else if(!(c>=0x1800 && c<=0x1819) && c!=0x202f && c!=0x200d && c!=0x200c && c!=32)return false;
        }
        if(!letter)return false;
    }
    if(mark.percent<20 || mark.percent>200)return false;
    if (mark.ink!=PostmarkInk::Automatic && mark.ink!=PostmarkInk::Black && mark.ink!=PostmarkInk::Red && !(mark.ink==PostmarkInk::Blue && mark.style>=PostmarkStyle::Letter)) return false;
    if(stampPlate(mark.style))
        return std::isfinite(mark.x) && std::isfinite(mark.y) && !mark.region.empty() && !mark.office.empty()
            && mark.region.size()<=(mark.style==PostmarkStyle::Triangle?2u:16u) && mark.office.size()<=20 && mark.sequence.size()<=((mark.style==PostmarkStyle::Park||mark.style==PostmarkStyle::Taiwan)?2u:16u);
    if(int(mark.style)<0 || mark.style>PostmarkStyle::Machine)return false;
    if ((mark.diameter != 25 && mark.diameter != 30) || !std::isfinite(mark.x) || !std::isfinite(mark.y) ||
        !timestamp(mark.date, mark.style == PostmarkStyle::Machine)) return false;
    if (mark.style == PostmarkStyle::Machine) return mark.diameter == 25 && mark.date.size() == 10;
    if (mark.style == PostmarkStyle::Waves && mark.diameter != 30) return false;
    if (!mark.sequence.empty() && (mark.sequence.size() > 3 || mark.sequence.find_first_not_of(L"0123456789") != std::wstring::npos))
        return false;
    if (mark.style == PostmarkStyle::Exchange)
        return mark.diameter == 30 && mark.region.size()<=14 && !mark.office.empty() && mark.office.size() <= 13 &&
               mark.office.find_first_not_of(L"ABCDEFGHIJKLMNOPQRSTUVWXYZ") == std::wstring::npos;
    const size_t maxRegion=14;
    return mark.region.size() >= 2 && mark.region.size() <= maxRegion && !mark.office.empty() &&
           mark.office.size()+mark.sequence.size()<=18;
}

RectF postmarkBounds(const Postmark& mark) {
    if(mark.percent!=100){
        Postmark original=mark;original.x=original.y=0;original.percent=100;
        const auto b=postmarkBounds(original);const float z=mark.percent/100.f;
        return {mark.x+b.X*z,mark.y+b.Y*z,b.Width*z,b.Height*z};
    }
    if(mark.design.art && mark.design.whole){
        const auto& a=mark.design;
        float ratio=a.art->aspect(),w=a.width*a.zoom*.01f,h=w/ratio;
        float s=std::abs(std::sin(a.rotation*pi/180)),c=std::abs(std::cos(a.rotation*pi/180));
        float x=c*w+s*h,y=c*h+s*w;
        return {mark.x+a.dx*.1f-x/2,mark.y+a.dy*.1f-y/2,x,y};
    }
    if(auto p=stampPlate(mark.style)){auto a=fittedPlate(mark,*p);return {mark.x-a.width/2,mark.y-a.height/2,a.width,a.height};}
    const float r = mark.diameter / 2;
    const float right = mark.style == PostmarkStyle::Waves ? 17.5f + 39 + 0.125f : r;
    return {mark.x - r, mark.y - r, r + right, mark.diameter};
}

void drawPostmark(Graphics& g, const Postmark& mark) {
    if(mark.design.art && mark.design.whole && mark.percent==100){
        auto save=g.Save();g.TranslateTransform(mark.x,mark.y);
        designArt(g,mark.design,mark.design.width*(std::max)(1.f,1.f/mark.design.art->aspect()));
        g.Restore(save);return;
    }
    if(mark.percent!=100){
        Postmark original=mark;original.x=original.y=0;original.percent=100;
        auto save=g.Save();g.TranslateTransform(mark.x,mark.y);
        g.ScaleTransform(mark.percent/100.f,mark.percent/100.f);
        drawPostmark(g,original);g.Restore(save);return;
    }
    if(auto p=stampPlate(mark.style)){drawPlate(g,mark,fittedPlate(mark,*p));return;}
    const bool machine = mark.style == PostmarkStyle::Machine;
    const bool exchange = mark.style == PostmarkStyle::Exchange;
    const bool waves = mark.style == PostmarkStyle::Waves;
    const float r = mark.diameter / 2;
    const bool standardRed = mark.style == PostmarkStyle::Delivery || waves || machine;
    const bool useRed = mark.ink == PostmarkInk::Red || (mark.ink == PostmarkInk::Automatic && standardRed);
    const Color color(useRed ? 0xffc8102e : 0xff000000);
    SolidBrush ink(color);
    Pen rim(color, rule);
    const auto state = g.Save();
    g.TranslateTransform(mark.x, mark.y);
    g.SetSmoothingMode(SmoothingModeAntiAlias);
    pgvec::ellipse(g,&rim, -r + rule / 2, -r + rule / 2, mark.diameter - rule, mark.diameter - rule);
    if(mark.waist&&!machine){
        Pen border(color,.25f);
        float edge=std::sqrt((r-.3f)*(r-.3f)-9);
        for(float y:{-3.f,3.f})pgvec::line(g,&border,-edge,y,edge,y);
    }
    const float dateWidth = machine ? 11.0f : 18.0f;
    constexpr float dateTextHeight = dateZoneHeight * 0.55f;
    glyphs(g, ink, mark.date, {-dateWidth / 2, -dateTextHeight / 2, dateWidth, dateTextHeight}, L"Arial Narrow");
    if (!machine) {
        const auto lower = mark.office + (mark.sequence.empty() ? L"" : (exchange ? L" " : L"") + mark.sequence) +
                           (mark.style == PostmarkStyle::Temporary ? L"（临）" : L"");
        const auto upper = exchange && (mark.region.empty() || mark.region==L"中国") ? std::wstring(L"中　国") : mark.region;
        const float upperHeight = mark.diameter == 25 ? (upper.size() <= 5 ? 4.2f : 3.68f)
                                                       : (upper.size() <= 7 ? 5.0f : upper.size() <= 9 ? 3.68f : 3.0f);
        const float lowerHeight = exchange ? (lower.size() <= 5 ? 4.0f : 3.0f)
                                         : lower.size() <= 3 && mark.diameter == 30 ? 5.0f
                                         : lower.size() <= 5 ? 4.2f : 3.68f;
        SolidBrush ghost(Color(0xffa0a0a0));
        arc(g, mark.ghostUpper?ghost:ink, upper, r, true, false, upperHeight);
        if(mark.script){
            if(pgvec::active&&pgvec::active->svg)pgvec::active->out<<"<g>";
            const float top=4.15f,bottom=r*.47f;
            const float half=std::sqrt((r-1.2f)*(r-1.2f)-bottom*bottom)-.5f;
            float w=mark.script==1?2.8f:half*(mark.placement==2?1.7f:1.1f);
            float x=mark.placement==2?0.f:(mark.placement==1?1.f:-1.f)*(half-w/2);
            if(mark.script==1){
                auto saved=g.Save();
                g.TranslateTransform(x+w/2,top);g.RotateTransform(90);
                glyphs(g,ink,mark.local,{0,0,bottom-top,w},scripts[1]);
                g.Restore(saved);
            }else glyphs(g,ink,mark.local,{x-w/2,top,w,bottom-top},scripts[mark.script]);
            if(pgvec::active&&pgvec::active->svg)pgvec::active->out<<"</g>";
            arc(g,mark.ghostLower?ghost:ink,lower,r,false,false,3.25f,false,false,bottom);
        }else arc(g, mark.ghostLower?ghost:ink, lower, r, false, exchange, lowerHeight);
    }
    if (waves) {
        Pen line(color, 0.25f);
        for (int row = 0; row < 5; ++row) {
            GraphicsPath curve;
            constexpr float angularFrequency=2*pi/waveLength, step=waveLength/4;
            const float centre=-r+3.5f+row*4.5f;
            const auto phase=[](float x) { return 2*pi*x/waveLength-pi/2; };
            const auto y=[&](float x) { return centre-waveAmplitude*std::sin(phase(x)); };
            const auto tangent=[&](float x) { return -waveAmplitude*angularFrequency*std::cos(phase(x)); };
            for (int i = 0; i < 6; ++i) {
                const float a=i*step, b=a+step, c=step/3;
                curve.AddBezier(17.5f+a,y(a),17.5f+a+c,y(a)+c*tangent(a),
                                17.5f+b-c,y(b)-c*tangent(b),17.5f+b,y(b));
            }
            pgvec::stroke(g,&line,&curve);
        }
    }
    g.Restore(state);
}
} // namespace postal
