#pragma once
#include "glass.hpp"
#include <sstream>
#include <iomanip>
#include <vector>
#include <stdexcept>
#include <cmath>

// All shapes stay in the current GDI+ world transform. Only an explicit export
// installs a sink. Ordinary preview / GDI printing retain the native calls.
namespace pgvec {
using namespace Gdiplus;
struct Pixels { int w,h; std::string rgb,alpha; };
inline thread_local int inkOverride=-1;
struct Sink {
    std::vector<Pixels> photos;
    unsigned clips=0;
    void bitmap(Graphics& g,Bitmap& image,float w,float h){
        if(svg) throw std::invalid_argument("透明像素图案请选择 PDF 或 PNG 导出，纯矢量 SVG 需使用矢量图案");
        int nx=image.GetWidth(),ny=image.GetHeight();
        Pixels p{nx,ny,{},{}};
        p.rgb.reserve(size_t(nx)*ny*3);p.alpha.reserve(size_t(nx)*ny);
        Rect area(0,0,nx,ny);BitmapData lock{};
        if(image.LockBits(&area,ImageLockModeRead,PixelFormat32bppARGB,&lock)!=Ok)throw std::runtime_error("无法读取图案");
        for(int y=0;y<ny;++y){
            auto row=(BYTE*)lock.Scan0+y*lock.Stride;
            for(int x=0;x<nx;++x){
                auto v=row+x*4;
                p.rgb+=char(v[2]);p.rgb+=char(v[1]);p.rgb+=char(v[0]);p.alpha+=char(v[3]);
            }
        }
        image.UnlockBits(&lock);
        Matrix matrix;g.GetTransform(&matrix);REAL m[6];matrix.GetElements(m);
        out<<"q "<<m[0]*w<<" "<<m[1]*w<<" "<<-m[2]*h<<" "<<-m[3]*h<<" "<<m[4]+m[2]*h<<" "<<m[5]+m[3]*h<<" cm /Art"<<photos.size()<<" Do Q\n";
        photos.push_back(std::move(p));
    }
    std::ostringstream out;
    bool svg;
    explicit Sink(bool xml):svg(xml){
        out.imbue(std::locale::classic());out<<std::fixed<<std::setprecision(5);
    }
    void path(Graphics& g,const GraphicsPath* path,const Pen* pen,const Brush* brush){
        int count=path->GetPointCount();
        if(!count)return;
        Matrix matrix;g.GetTransform(&matrix);
        std::vector<PointF> points(count);std::vector<BYTE> types(count);
        path->GetPathPoints(points.data(),count);path->GetPathTypes(types.data(),count);
        matrix.TransformPoints(points.data(),count);
        Color color;
        if(pen)pen->GetColor(&color);else static_cast<const SolidBrush*>(brush)->GetColor(&color);
        REAL m[6];matrix.GetElements(m);
        float width=pen?pen->GetWidth()*std::sqrt(std::abs(m[0]*m[3]-m[1]*m[2])):0;
        bool alt=path->GetFillMode()==FillModeAlternate;
        if(pen&&!svg){
            out<<(pen->GetStartCap()==LineCapRound?1:pen->GetStartCap()==LineCapSquare?2:0)<<" J "
               <<(pen->GetLineJoin()==LineJoinRound?1:pen->GetLineJoin()==LineJoinBevel?2:0)<<" j [";
            int n=pen->GetDashPatternCount();
            if(n>0){
                std::vector<REAL> dashes(n);pen->GetDashPattern(dashes.data(),n);
                for(float len:dashes)out<<len*width<<" ";
            }
            out<<"] "<<pen->GetDashOffset()*width<<" d\n";
        }
        if(svg){
            out<<"<path "<<(pen?"fill=\"none\" stroke":"fill")<<"=\"#"<<std::hex<<std::setw(6)<<std::setfill('0')<<(color.GetValue()&0xffffff)<<std::dec<<"\" stroke-width=\""<<width<<"\" fill-rule=\""<<(alt?"evenodd":"nonzero")<<"\" "<<(pen?"stroke-opacity":"fill-opacity")<<"=\""<<color.GetA()/255.0<<"\" ";
            if(pen){
                out<<"stroke-linecap=\""<<(pen->GetStartCap()==LineCapRound?"round":pen->GetStartCap()==LineCapSquare?"square":"butt")
                   <<"\" stroke-linejoin=\""<<(pen->GetLineJoin()==LineJoinRound?"round":pen->GetLineJoin()==LineJoinBevel?"bevel":"miter")<<"\" ";
                int n=pen->GetDashPatternCount();
                if(n>0){
                    std::vector<REAL> pattern(n);pen->GetDashPattern(pattern.data(),n);
                    out<<"stroke-dasharray=\"";
                    for(float len:pattern)out<<len*width<<" ";
                    out<<"\" stroke-dashoffset=\""<<pen->GetDashOffset()*width<<"\" ";
                }
            }
            out<<"d=\"";
        }else{
            out<<std::setprecision(9)<<color.GetR()/255.0<<" "<<color.GetG()/255.0<<" "<<color.GetB()/255.0<<std::setprecision(5);
            if(pen)out<<" RG "<<width<<" w\n";else out<<" rg\n";
        }
        for(int i=0;i<count;++i){
            int t=types[i]&7;
            bool bezier=t==3;
            if(svg)out<<(t==0?'M':bezier?'C':'L');
            for(int k=0;k<(bezier?3:1);++k){
                auto p=points.at(i+k);out<<p.X<<" "<<p.Y<<" ";
            }
            if(bezier)i+=2;
            if(!svg)out<<(t==0?"m ":bezier?"c ":"l ");
            if(types.at(i)&128)out<<(svg?"Z":"h ");
        }
        if(svg)out<<"\"/>\n";else out<<(pen?"S\n":alt?"f*\n":"f\n");
    }
};
inline thread_local bool transparentPage=false;
inline thread_local Sink* active=nullptr;
struct Clip {
    Sink* sink=active;
    Clip(float x,float y,float w,float h){
        if(sink&&!sink->svg)sink->out<<"q "<<x<<" "<<y<<" "<<w<<" "<<h<<" re W n\n";
    }
    ~Clip(){if(sink&&!sink->svg)sink->out<<"Q\n";}
};
inline void fill(Graphics& g,const Brush* b,const GraphicsPath* p){
    if(active)active->path(g,p,nullptr,b);else g.FillPath(b,p);
}
inline void stroke(Graphics& g,const Pen* b,const GraphicsPath* p){
    if(active)active->path(g,p,b,nullptr);else g.DrawPath(b,p);
}
inline void rect(Graphics& g,const Brush* b,RectF r){
    if(!active){g.FillRectangle(b,r);return;}
    GraphicsPath p;p.AddRectangle(r);fill(g,b,&p);
}
inline void rect(Graphics& g,const Brush* b,float x,float y,float w,float h){rect(g,b,{x,y,w,h});}
inline void line(Graphics& g,const Pen* b,float x,float y,float u,float v){
    if(!active){g.DrawLine(b,x,y,u,v);return;}
    GraphicsPath p;p.AddLine(x,y,u,v);stroke(g,b,&p);
}
inline void ellipse(Graphics& g,const Pen* b,float x,float y,float w,float h){
    if(!active){g.DrawEllipse(b,x,y,w,h);return;}
    GraphicsPath p;p.AddEllipse(x,y,w,h);stroke(g,b,&p);
}
inline void dot(Graphics& g,const Brush* b,float x,float y,float w,float h){
    if(!active){g.FillEllipse(b,x,y,w,h);return;}
    GraphicsPath p;p.AddEllipse(x,y,w,h);fill(g,b,&p);
}
}