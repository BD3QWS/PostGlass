// Stream one page at a time. Commit only after every row passed validation.
struct VectorOutput {
    std::wstring temp;
    FILE* f;
    std::vector<long long> offsets;
    explicit VectorOutput(const std::wstring& path):temp(path+L"."+std::to_wstring(GetCurrentProcessId())+L".tmp"),f(nullptr){
        HANDLE handle=CreateFileW(temp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
        require(handle!=INVALID_HANDLE_VALUE,"无法新建临时文件");
        int fd=_open_osfhandle(reinterpret_cast<intptr_t>(handle),_O_BINARY|_O_WRONLY);
        if(fd>=0)f=_fdopen(fd,"wb");
        if(!f){
            if(fd<0)CloseHandle(handle);else _close(fd);
            DeleteFileW(temp.c_str());
        }
        require(f!=nullptr,"无法创建导出文件");
    }
    ~VectorOutput(){if(f)fclose(f);if(!temp.empty())DeleteFileW(temp.c_str());}
    void write(const std::string& s){require(fwrite(s.data(),1,s.size(),f)==s.size(),"导出写入失败");}
    void object(const std::string& body){
        offsets.push_back(_ftelli64(f));
        write(std::to_string(offsets.size())+" 0 obj\n"+body+"\nendobj\n");
    }
    int nextAsset=0;
    std::vector<pgvec::Pixels> assets;
    void start(int count){
        nextAsset=3+2*count;
        write("%PDF-1.4\n");
        object("<< /Type /Catalog /Pages 2 0 R >>");
        std::string kids;
        for(int i=0;i<count;i++)kids+=std::to_string(3+2*i)+" 0 R ";
        object("<< /Type /Pages /Kids ["+kids+"] /Count "+std::to_string(count)+" >>");
    }
    void page(double w,double h,const std::string& art,pgvec::Sink& sink){
        std::string refs;
        for(size_t i=0;i<sink.photos.size();++i){
            refs+=" /Art"+std::to_string(i)+" "+std::to_string(nextAsset+2*assets.size())+" 0 R";
            assets.push_back(std::move(sink.photos[i]));
        }
        constexpr double u=72/25.4;
        std::ostringstream header,content;
        header.imbue(std::locale::classic());content.imbue(std::locale::classic());
        header<<std::fixed<<std::setprecision(7)<<"<< /Type /Page /Parent 2 0 R /Resources << /XObject << "<<refs<<" >> >> /MediaBox [0 0 "<<w*u<<" "<<h*u<<"] /Contents "<<offsets.size()+2<<" 0 R >>";
        object(header.str());
        content<<std::fixed<<std::setprecision(9)<<"q "<<u<<" 0 0 "<<-u<<" 0 "<<h*u<<" cm 0 0 "<<w<<" "<<h<<" re W n\n"<<art<<"Q\n";
        object("<< /Length "+std::to_string(static_cast<long long>(content.tellp()))+" >>\nstream\n"+content.str()+"endstream");
    }
    void finish(){
        for(auto& p:assets){
            auto head="<< /Type /XObject /Subtype /Image /BitsPerComponent 8 /Width "+std::to_string(p.w)+" /Height "+std::to_string(p.h);
            object(head+" /ColorSpace /DeviceRGB /SMask "+std::to_string(offsets.size()+2)+" 0 R /Length "+std::to_string(p.rgb.size())+" >>\nstream\n"+p.rgb+"\nendstream");
            object(head+" /ColorSpace /DeviceGray /Length "+std::to_string(p.alpha.size())+" >>\nstream\n"+p.alpha+"\nendstream");
        }
        auto pos=_ftelli64(f);
        require(pos>0&&pos<10000000000LL,"PDF 超出大小限制");
        std::ostringstream x;x.imbue(std::locale::classic());
        x<<"xref\n0 "<<offsets.size()+1<<"\n0000000000 65535 f \n";
        for(auto v:offsets)x<<std::setfill('0')<<std::setw(10)<<v<<" 00000 n \n";
        x<<"trailer\n<< /Size "<<offsets.size()+1<<" /Root 1 0 R >>\nstartxref\n"<<pos<<"\n%%EOF\n";
        write(x.str());
    }
    void commit(const std::wstring& path){
        int rc=fclose(f);f=nullptr;
        require(!rc&&MoveFileExW(temp.c_str(),path.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH),"无法保存导出文件");
        temp.clear();
    }
};
void exportSheet(const Form& form,const Values& values,PageRender page,const std::wstring& path,
                 int dpi,bool transparent,bool stampOnly,bool svg,int copies,bool both,const std::vector<Values>* batch){
    require(form.allowsPrint(page.mode)||stampOnly,"参考页不可导出打印");
    form.ready();
    require(!page.back||!form.referenceBack()||stampOnly,"展开图仅供参考");
    page.preview=false;
    float w=page.placement.anchor?page.sheetWidth:form.width();
    float h=page.placement.anchor?page.sheetHeight:form.height();
    if(stampOnly){
        require(page.postmark.has_value()&&validPostmark(*page.postmark),"请先选中一枚印章");
        auto b=postmarkBounds(*page.postmark);
        w=b.Width;h=b.Height;
        page.postmark->x-=b.X;page.postmark->y-=b.Y;
    }
    require(w>0&&h>0,"导出尺寸无效");
    Values current=values;
    auto paint=[&](Graphics& g){
        g.SetSmoothingMode(SmoothingModeAntiAlias);
        if(stampOnly)drawPostmark(g,*page.postmark);
        else require(renderForm(g,form,current,page).empty(),"无法导出，请检查号码、纸张或排版");
    };
    if(dpi){
        require(dpi==300||dpi==600,"导出分辨率无效");
        int x=int(std::lround(w*dpi/25.4)),y=int(std::lround(h*dpi/25.4));
        require(1LL*x*y<=90000000,"PNG 尺寸过大，请降低分辨率");
        Bitmap image(x,y,PixelFormat32bppARGB);
        require(image.GetLastStatus()==Ok,"内存不足");
        image.SetResolution(float(dpi),float(dpi));
        {
            Graphics g(&image);
            g.Clear(Color(transparent?0u:0xffffffffu));g.ScaleTransform(x/w,y/h);
            struct ClearFlag{~ClearFlag(){pgvec::transparentPage=false;}} clear;
            pgvec::transparentPage=transparent;
            paint(g);
        }
        const CLSID encoder{0x557cf406,0x1a04,0x11d3,{0x9a,0x73,0,0,0xf8,0x1e,0xf3,0x2e}};
        require(image.Save(path.c_str(),&encoder,nullptr)==Ok,"PNG 写入失败");return;
    }
    Bitmap scratch(2,2);Graphics g(&scratch);g.SetPageUnit(UnitPixel);
    if(!page.placement.anchor)page.placement.rows=page.placement.cols=1;
    int capacity=page.placement.rows*page.placement.cols;
    require(capacity>=1&&capacity<=200&&copies>0&&copies<=99,"拼版数量无效");
    require(!both||form.duplexSheet(),"此单式没有可打印的背面");
    if(batch)require(!batch->empty()&&batch->size()<=1000&&!page.serial&&page.mode!=PrintMode::Blank,"CSV 请使用同号套打或合成");
    const int count=svg?1:batch?int((batch->size()+capacity-1)/capacity):copies;
    const int faces=both?2:1;
    VectorOutput output(path);
    if(!svg)output.start(count*faces);
    page.rows=batch;
    for(int i=0;i<count;i++){
        page.firstRow=size_t(i)*capacity;
        current=batch?batch->at(page.firstRow):page.serial?numbered(form,values,int(page.firstRow)):values;
        for(int side=0;side<faces;side++){
            if(both){page.back=side!=0;page.allowEmptyOverlay=true;}
            pgvec::Sink sink(svg);
            struct Reset{~Reset(){pgvec::active=nullptr;}} reset;
            pgvec::active=&sink;
            if(svg)sink.out<<"<svg xmlns=\"http://www.w3.org/2000/svg\" width=\""<<w<<"mm\" height=\""<<h<<"mm\" viewBox=\"0 0 "<<w<<" "<<h<<"\">\n";
            paint(g);
            if(svg)output.write(sink.out.str()+"</svg>");
            else output.page(w,h,sink.out.str(),sink);
        }
    }
    if(!svg)output.finish();
    output.commit(path);
}
