// Brush coordinates are normalized to the square image plane, before rotation.
std::string photoPlate(const wchar_t* path,int mode,int bias,int weight,bool inverse,int focus,const std::vector<PointF>& strokes,RectF* crop){
    constexpr int N=768;
    Bitmap image(path);int w=image.GetWidth(),h=image.GetHeight();
    if(!w||!h||double(w)*h>64000000)throw std::runtime_error("图像尺寸无效");
    float z=float(N)/(std::max)(w,h),x0=(N-w*z)/2,y0=(N-h*z)/2;
    Bitmap smallBmp(N,N);
    {Graphics g(&smallBmp);g.Clear(Color::White);g.SetInterpolationMode(InterpolationModeHighQualityBicubic);
    g.DrawImage(&image,x0,y0,w*z,h*z);}
    std::vector<int> l(N*N,255),base(l),mask(N*N),ink(N*N);
    for(int y=0;y<N;y++)for(int x=0;x<N;x++){
        Color c;smallBmp.GetPixel(x,y,&c);int t=(30*c.GetR()+59*c.GetG()+11*c.GetB())/100;
        l[y*N+x]=inverse?255-t:t;
    }
    for(auto p:strokes){
        int cx=int(std::abs(p.X)*N),cy=int(p.Y*N);
        for(int y=(std::max)(0,cy-19);y<(std::min)(N,cy+20);y++)
        for(int x=(std::max)(0,cx-19);x<(std::min)(N,cx+20);x++)
            if((x-cx)*(x-cx)+(y-cy)*(y-cy)<361)mask[y*N+x]=p.X<0?-1:1;
    }
    base=l;
    if(mode==1)for(int pass=0;pass<3;pass++){
        for(int y=3;y<N-3;y++)for(int x=3;x<N-3;x++){
            int i=y*N+x,sum=0,n=0;
            for(int j=-3;j<=3;j++)for(int k=-3;k<=3;k++){
                int v=l[i+j*N+k],a=(std::max)(0,32-std::abs(v-l[i]));
                sum+=v*a;n+=a;
            }
            base[i]=sum/n;
        }
        l=base;
    }
    std::vector<float> err(N*N);
    for(int y=4;y<N-4;y++)for(int x=4;x<N-4;x++){
        int i=y*N+x;
        if(x<x0+3||x>=N-x0-3||y<y0+3||y>=N-y0-3||mask[i]<0)continue;
        float rx=(x-N*.5f)/(N*.5f-x0),ry=(y-N*.48f)/(N*.5f-y0);
        float falloff=mask[i]>0?0.f:std::clamp((rx*rx+ry*ry*.12f-.05f)*focus*.09f,0.f,1.f);
        int t=l[i],local=(l[i-3]+l[i+3]+l[i-3*N]+l[i+3*N])/4;
        float density=std::clamp((130-t)*1.65f+120+bias+.85f*(local-t),0.f,255.f)*(1-falloff);
        if(mode!=1&&mask[i]==0&&focus>0&&t>160&&std::abs(local-t)<10)density*=std::clamp(1.f-focus*.018f,0.f,1.f);
        if(mode==1){
            int diff=std::abs(l[i-2]-l[i+2])+std::abs(l[i-2*N]-l[i+2*N]);
            ink[i]=diff>(32-bias/4+falloff*180)&&falloff<.98f&&local>=t;
        }else if(mode==3){
            float q=density+err[i];ink[i]=q>=128;
            float e=(q-255*ink[i])/16;
            err[i+1]+=7*e;err[i+N-1]+=3*e;err[i+N]+=5*e;err[i+N+1]+=e;
        }else if(mode==4)ink[i]=density>16+31*((x+2*y)%8);
        else ink[i]=density>128;
    }
    if(mode==1){
        std::vector<int> seen(N*N),q;
        for(int i=N;i<N*N-N;i++)if(ink[i]&&!seen[i]){
            q.clear();q.push_back(i);seen[i]=1;
            for(size_t j=0;j<q.size();j++)for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
                int k=q[j]+dy*N+dx;
                if(ink[k]&&!seen[k]){seen[k]=1;q.push_back(k);}
            }
            if(q.size()<36)for(int k:q)ink[k]=0;
        }
    }
    for(int j=0;j<std::abs(weight);j++){
        auto old=ink;
        for(int i=N;i<N*N-N;i++){
            int n=old[i]+old[i+1]+old[i-1]+old[i-N]+old[i+N];
            ink[i]=weight>0?n>0:n==5;
        }
    }
    int x1=N,y1=N,x2=0,y2=0;
    for(int i=0;i<N*N;++i)if(ink[i]){
        x1=(std::min)(x1,i%N);x2=(std::max)(x2,i%N);y1=(std::min)(y1,i/N);y2=(std::max)(y2,i/N);
    }
    if(x2<=x1||y2<=y1)throw std::runtime_error("没有可用笔画，请降低聚焦强度或调整浓度");
    const int span=(std::max)(x2-x1,y2-y1)+9;
    const int left=(x1+x2-span)/2,top=(y1+y2-span)/2;
    Bitmap out(N,N,PixelFormat32bppARGB);
    for(int i=N;i<N*N-N;i++){
        int alpha=159*ink[i]+24*(ink[i-1]+ink[i+1]+ink[i-N]+ink[i+N]);
        if(alpha)out.SetPixel(i%N,i/N,Color(BYTE(alpha),0,0,0));
    }
    Bitmap tight(N,N,PixelFormat32bppARGB);
    {Graphics g(&tight);g.Clear(Color(0,0,0,0));g.SetInterpolationMode(InterpolationModeHighQualityBicubic);
    g.DrawImage(&out,Rect(0,0,N,N),left,top,span,span,UnitPixel);}
    auto data=encodePlate(tight);
    if(crop)*crop=RectF(float(left)/N,float(top)/N,float(span)/N,float(span)/N);
    return data;
}