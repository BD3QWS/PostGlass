#include "barcode.hpp"
#include "forms.hpp"
#include "original.hpp"
#include <cmath>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <cwchar>
#include <array>

using namespace postal;
using namespace Gdiplus;

namespace {
void check(bool condition, const char* message) { if (!condition) throw std::invalid_argument(message); }

Form fixture() {
    const auto svg = encodeAsset(R"svg(<svg xmlns="http://www.w3.org/2000/svg" width="100" height="60" viewBox="0 0 100 60">
      <path fill="#146d4c" d="M 5 5 L 14 5 L 14 12 L 5 12 Z"/>
    </svg>)svg");
    Json paper{{"width", 100}, {"height", 60}};
    return parseForm(Json{
        {"version", 2}, {"units", "mm"}, {"id", "geometry-test"}, {"name", "Test"}, {"category", "Tests"},
        {"paper", paper}, {"recommended_paper_size_mm", paper}, {"feed_edge", "short"},
        {"paper_material", "Test"}, {"printer_type_hint", "Test"},
        {"provenance", {{"status", "user-original"}, {"note", "Geometric test fixture"},
                        {"sources", Json::array({"test-only"})}}},
        {"blank_layer", {{"format", "svg"}, {"content", svg}}},
        {"fields", {{"item", "Item"}}},
        {"fill_layer", Json::array({{{"type", "barcode"}, {"field", "item"}, {"symbology", "code128"},
                                    {"box", {20, 30, 75, 17}}}})}
    }.dump());
}

bool ink(Bitmap& bitmap, int x, int y, int width, int height) {
    Color pixel;
    for (int row = y; row < y + height; ++row)
        for (int col = x; col < x + width; ++col) {
            bitmap.GetPixel(col, row, &pixel);
            if (pixel.GetR() < 150) return true;
        }
    return false;
}

std::array<Postmark, 6> postmarks() {
    return {{{PostmarkStyle::Acceptance, 25, L"北京", L"学院路", L"1", L"2020.03.01.00", 20, 20},
             {PostmarkStyle::Delivery, 25, L"山东济水", L"泉林", L"1", L"2020.03.01.00", 59, 20},
             {PostmarkStyle::Exchange, 30, L"", L"BEIJING", L"1", L"2020.01.01.00", 20, 59},
             {PostmarkStyle::Temporary, 25, L"北京", L"木鱼峪", L"", L"2020.03.01.00", 59, 59},
             {PostmarkStyle::Waves, 30, L"北京", L"学院路", L"1", L"2020.03.01.00", 20, 100},
             {PostmarkStyle::Machine, 25, L"", L"", L"", L"2020.03.01", 100, 20}}};
}

void postmarkProof(const wchar_t* output) {
    Bitmap bitmap(1240, 1200, PixelFormat32bppARGB);
    Graphics graphics(&bitmap);
    graphics.Clear(Color(0xffffffff));
    graphics.ScaleTransform(10, 10);
    for (const auto& mark : postmarks()) {
        check(validPostmark(mark), "valid postmark rejected");
        drawPostmark(graphics, mark);
    }
    Color color;
    bitmap.GetPixel(590, 77, &color);
    check(color.GetR() > color.GetG() * 2, "delivery mark is not red");
    bitmap.GetPixel(200, 77, &color);
    check(color.GetR() < 25, "acceptance mark or rim missing");
    bitmap.GetPixel(376, 900, &color);
    check(color.GetR() > color.GetG() * 2, "wave does not start at specified phase or position");
    if (output) {
        CLSID png{};
        check(CLSIDFromString(L"{557CF406-1A04-11D3-9A73-0000F81EF32E}", &png) == S_OK &&
              bitmap.Save(output, &png, nullptr) == Ok, "postmark proof could not be saved");
    }
}

void tests() {
    const auto form = fixture();
    for (auto mode : {PrintMode::Blank, PrintMode::Overlay, PrintMode::Full}) {
        Bitmap bitmap(1000, 600, PixelFormat32bppARGB);
        Graphics graphics(&bitmap);
        graphics.Clear(Color(0xffffffff));
        graphics.ScaleTransform(10, 10);
        const auto errors = renderForm(graphics, form, {{"item", "ABC 123"}}, PageRender{mode});
        check(errors.empty(), "render error");
        check(ink(bitmap, 62, 62, 10, 10) == (mode != PrintMode::Overlay), "blank layer isolation");
        check(ink(bitmap, 210, 310, 730, 80) == (mode != PrintMode::Blank), "fill layer isolation");
    }
    auto reject = [](const Json& bad) {
        try { parseForm(bad.dump()); }
        catch (const std::exception&) { return true; }
        return false;
    };
    auto previous = form.document;
    previous["version"] = 1;
    check(reject(previous), "retired template loaded");
    auto drawnForm = form.document;
    drawnForm["fill_layer"][0]["type"] = "rect";
    check(reject(drawnForm), "fixed instruction allowed in fill layer");
    auto renderedText = form.document;
    renderedText["blank_layer"]["content"] = encodeAsset(
        "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"60\"><text>unsupported</text></svg>");
    check(reject(renderedText), "unsupported SVG silently discarded");
    check(completeS10("EA","12345678","CN") == "EA123456785CN", "S10 regression");
    check(completeS10("RR","00000901","CN") == "RR000009013CN", "CN04 standard example checksum");
    auto invalid = postmarks()[0];
    invalid.date = L"2021.02.29.24";
    check(!validPostmark(invalid), "invalid civil time accepted");
    postmarkProof(nullptr);
    for (auto mode : {PrintMode::Blank, PrintMode::Overlay, PrintMode::Full}) {
        Bitmap bitmap(1000, 600, PixelFormat32bppARGB);
        Graphics graphics(&bitmap);
        graphics.Clear(Color(0xffffffff));
        graphics.ScaleTransform(10, 10);
        PageRender page{mode};
        page.postmark = postmarks()[0];
        check(renderForm(graphics, form, {}, page).empty(), "postmark page error");
        check(ink(bitmap, 191, 75, 18, 8) == (mode != PrintMode::Blank), "postmark overlay isolation");
    }
    check(paperMatches(102,149,100,150) && !paperMatches(102.1f,150,100,150), "paper tolerance");
    std::cout << "PASS: isolated layers, retired and invalid formats rejected, barcode and size checks\n";
}
} // namespace

int wmain(int argc, wchar_t** argv) {
    GdiplusStartupInput input;
    ULONG_PTR token = 0;
    if (GdiplusStartup(&token, &input, nullptr) != Ok) return 2;
    int result = 0;
    try {
#include "counter033.inc"
        if(argc==2 && !std::wcscmp(argv[1],L"--stamp31")){
            auto f=loadForm(L"atlas/068.cpform");
            for(int i=0;i<7;i++){
                Postmark m;m.style=PostmarkStyle::Custom;m.region=L"风景纪念";m.sequence=L"新天鹅堡";m.office=L"2026.12.23";
                auto& a=m.design;a.content=photoPlate(L"out/qa031/building.jpg",i==1?0:i==2?3:i==3?4:1,0,0,false,68,{});
                a.art=stampArt(a.content,-1);if(i>=4){a.zoom=i==4?60:i==5?100:160;a.dx=i-5;}
                a.whole=i<4;
                PageRender page{};page.postmark=m;
                exportSheet(f,{},page,L"out/qa031/photo"+std::to_wstring(i)+L".png",600,false,true,false);
            }
            int n=0;
            for(int id:{12,13,14,15,27,28,29,30,31,16}){
                Postmark m;m.style=PostmarkStyle(id);auto p=stampPlate(m.style);
                m.region=p->first;m.office=p->second;if(p->third)m.sequence=p->third;
                check(validPostmark(m),"official");
                PageRender page{};page.postmark=m;
                exportSheet(f,{},page,L"out/qa031/official"+std::to_wstring(n++)+L".pdf",0,false,true,false);
            }
            return 0;
        }
        if(argc==2 && !std::wcscmp(argv[1],L"--stamp30")){
            auto f=loadForm(L"atlas/068.cpform");
            std::wstring root=L"out/qa031/";
            const wchar_t* local[]={L"",L"ᠬᠥᠬᠡ",L"ལྷ་ས་",L"ئۈرۈمچى"};
            for(int size:{25,30})for(int language=0;language<=3;language++)for(int pos=0;pos<(language?3:1);pos++){
                Postmark m{PostmarkStyle::Temporary,float(size),L"内蒙古自治区局",L"呼和浩特市东街",L"123",L"2026.12.23.18",0,0};
                m.waist=true;m.script=language;m.local=local[language];m.placement=pos;
                check(validPostmark(m),"font validation");
                PageRender page{};page.postmark=m;
                exportSheet(f,{},page,root+L"arc-"+std::to_wstring(size)+L"-"+std::to_wstring(language)+L"-"+std::to_wstring(pos)+L".svg",0,false,true,true);
            }
            for(int k=0;k<5;k++){
                Postmark m{PostmarkStyle::Park,30,L"城市风景纪念",L"2026.12.23",L"北京",L"",37,13};
                auto& a=m.design;
                a.whole=(k%2==1);a.tint=(k==3);a.width=19;a.rotation=a.whole?18:0;
                a.rgb=0xc8102e;
                a.content=k==4?greyDesign((root+L"ink.png").c_str(),0,false):encodeAsset(readAsset(root+(k<2?L"ink.svg":L"ink.png")));
                a.art=stampArt(a.content,a.tint?a.rgb:-1);
                PageRender page{};page.postmark=m;
                auto path=root+L"design-"+std::to_wstring(k);
                exportSheet(f,{},page,path+L".pdf",0,false,true,false);
                exportSheet(f,{},page,path+L".png",600,true,true,false);
                if(k<2)exportSheet(f,{},page,path+L".svg",0,false,true,true);
                auto env=loadForm(L"atlas/035.cpform");
                page.postmark->x=40;page.postmark->y=40;
                exportSheet(env,{},page,path+L"-sheet.pdf",0,false,false,false);
            }
            for(int k=0;k<2;k++){
                Postmark m{PostmarkStyle::Park,30,L"城市风景纪念",L"2026.12.23",L"北京",L"",0,0};
                check(makeSketch((root+(k?L"photo.jpg":L"ink.png")).c_str(),k,m.sketch),"sketch");
                PageRender page{};page.postmark=m;
                exportSheet(f,{},page,root+L"photo-"+std::to_wstring(k)+L".png",600,false,true,false);
            }
            return 0;
        }
        if(argc==4 && std::wcscmp(argv[1],L"--paper")==0){
            auto form=loadForm(argv[2]);
            for(int b=0;b<=int(form.hasBack());++b){
                PageRender p{};
                p.mode=PrintMode::Blank;p.back=b!=0;
                std::wstring base=std::wstring(argv[3])+(b?L"b":L"");
                check(p.placement.paperInk,"paper default");
                exportSheet(form,{},p,base+L".pdf",0,false,false,false);
                exportSheet(form,{},p,base+L".png",300,false,false,false);
                exportSheet(form,{},p,base+L"-alpha.png",300,true,false,false);
                p.placement.paperInk=false;
                exportSheet(form,{},p,base+L"-ink.pdf",0,false,false,false);
                for(const auto& n:form.side(p.back).at("fill_layer")){
                    if(n.at("type")!="barcode")continue;
                    Values values{{"tracking_number",n.at("postal_rule")=="insured"?"VV00000901CN":
                        n.at("postal_rule")=="s9"?"CNBJSAUSNYCAAA160001001100010":"RR00000901CN"}};
                    auto full=p;full.mode=PrintMode::Full;
                    exportSheet(form,values,full,base+L"-code-ink.pdf",0,false,false,false);
                    full.placement.paperInk=true;
                    exportSheet(form,values,full,base+L"-code.pdf",0,false,false,false);
                }
                p.preview=true;
                Bitmap bmp(int(form.width()*6),int(form.height()*6));
                {Graphics g(&bmp);g.Clear(Color::White);g.ScaleTransform(6,6);
                 check(renderForm(g,form,{},p).empty(),"preview");}
                CLSID png{};
                CLSIDFromString(L"{557CF406-1A04-11D3-9A73-0000F81EF32E}",&png);
                check(bmp.Save((base+L"-preview.png").c_str(),&png,nullptr)==Ok,"preview save");
            }
            return 0;
        }
        if(argc==2 && std::wcscmp(argv[1],L"--exports")==0){
            auto f=loadForm(L"atlas/048.cpform");
            PageRender page{};
            Values v{{"tracking_number","RR00000901CN"}};
            CreateDirectoryW(L"out/qa027",nullptr);
            exportSheet(f,v,page,L"out/one.pdf",0,false,false,false);
            exportSheet(f,v,page,L"out/one.png",300,true,false,false);
            page.placement={2,0,0,5,2,40,true,false};
            page.sheetWidth=210;page.sheetHeight=297;
            page.offsetX=29;page.offsetY=65.5f;page.serial=true;
            exportSheet(f,v,page,L"out/ten.pdf",0,false,false,false);
            exportSheet(f,v,page,L"out/qa027/serial.pdf",0,false,false,false,3);
            page.serial=false;
            std::vector<Values> rows;
            for(int i=0;i<25;i++)rows.push_back(numbered(f,v,i));
            exportSheet(f,v,page,L"out/qa027/csv25.pdf",0,false,false,false,1,false,&rows);
            page={};
            exportSheet(f,{{"tracking_number","RR000009013ZZ"},{"__custom","1"}},page,L"out/qa027/custom.png",300,false,false,false);
            auto both=loadForm(L"atlas/188.cpform");
            exportSheet(both,{},page,L"out/qa027/both.pdf",0,false,false,false,1,true);
            exportSheet(loadForm(L"templates/batch2/you-1128/you-1128.cpform"),{},page,L"out/qa027/form.svg",0,false,false,true);
            page.postmark=postmarks()[0];
            exportSheet(f,v,page,L"out/qa027/ordinary.png",600,false,true,false);
            page.postmark->style=PostmarkStyle::Temporary;
            exportSheet(f,v,page,L"out/qa027/temp.png",600,false,true,false);
            page={};page.postmark=postmarks()[0];page.postmark->waist=true;
            exportSheet(f,v,page,L"out/stamp.svg",0,false,true,true);
            exportSheet(f,v,page,L"out/stamp.png",600,true,true,false);
            f=loadForm(L"atlas/068.cpform");
            page={};page.mode=PrintMode::Blank;
            page.placement.paperInk=false;
            exportSheet(f,{},page,L"out/ink.pdf",0,false,false,false);
            page.placement.paperInk=true;
            exportSheet(f,{},page,L"out/tint.pdf",0,false,false,false);
            CreateDirectoryW(L"out/qa028",nullptr);
            f=loadForm(L"atlas/093.cpform");
            page.mode=PrintMode::Full;
            Values insured{{"tracking_number","VV00000901CN"}};
            exportSheet(f,insured,page,L"out/qa028/cp74-pink.pdf",0,false,false,false);
            page.placement.paperInk=false;
            exportSheet(f,insured,page,L"out/qa028/cp74-ink.pdf",0,false,false,false);
            page.mode=PrintMode::Overlay;page.placement.paperInk=true;
            exportSheet(f,insured,page,L"out/qa028/cp74-overlay.pdf",0,false,false,false);
        }else if(argc==2 && std::wcscmp(argv[1],L"--rules")==0){
            check(postalNumber("ems","EE123456785CN")=="EE123456785CN","EMS CN");
            check(postalNumber("ems","EE12345678CS")=="EE123456785CS","EMS CS");
            for(auto p:{"10","11","12","13","50","51"})check(postalNumber("ems",std::string(p)+"12345678901").size()==13,"numeric EMS");
            for(auto p:{"EE12345678531","EE123456780CN","EE123456785ZZ"}){
                bool rejected=false;try{postalNumber("ems",p);}catch(...){rejected=true;}check(rejected,"invalid EMS accepted");
            }
            check(postalNumber("insured","VV/901/CN")=="VV000009013CN","insured");
            check(postalNumber("custom","RX/901/DE")=="RX000009013DE","custom");
            check(postalNumber("custom","RX/901/31")=="RX00000901331","province");
            for(int i=0;i<100;i++)check(validS10(nextNumber("cn04-s10","RR00000901CN",i)),"serial");
            std::cout<<"EMS, S10, custom and 100 serials passed";
        }else if (argc == 5 && std::wcscmp(argv[1], L"--three-modes") == 0) {
            const auto form = loadForm(argv[2]);
            const auto values = loadValues(argv[3]);
            const std::wstring output(argv[4]);
            exportFormPreview(form, values, PrintMode::Blank, output + L"\\blank.png");
            exportFormPreview(form, values, PrintMode::Overlay, output + L"\\overlay.png");
            exportFormPreview(form, values, PrintMode::Full, output + L"\\full.png");
            if (form.hasBack()) {
                exportFormPreview(form, values, PrintMode::Blank, output + L"\\back-blank.png", true);
                exportFormPreview(form, values, PrintMode::Overlay, output + L"\\back-overlay.png", true);
                exportFormPreview(form, values, PrintMode::Full, output + L"\\back-full.png", true);
            }
        } else if (argc == 3 && std::wcscmp(argv[1], L"--catalog") == 0) {
            auto start=GetTickCount();
            auto catalog = scanForms(argv[2]);
            std::cerr<<"catalog ms "<<(GetTickCount()-start)<<" entries "<<catalog.forms.size()<<" rejected "<<catalog.rejected.size()<<std::endl;
            for(auto& f:catalog.forms){
                f.ready();f.artwork(false);if(f.hasBack())f.artwork(true);
                f.original.reset();f.reverse.reset();
            }
            for (const auto& issue : catalog.rejected) std::cerr << utf8(issue) << '\n';
            check(catalog.rejected.empty(), "catalogue rejected templates");
            Json rows = Json::array();
            for (const auto& form : catalog.forms)
                rows.push_back({{"id",form.document.at("id")},{"printable",form.allowsPrint(PrintMode::Full)},
                                {"overlay",form.allowsPrint(PrintMode::Overlay)},{"back",form.hasBack()}});
            std::cout << rows.dump() << '\n';
        } else if (argc == 4 && std::wcscmp(argv[1], L"--export-batch") == 0) {
            std::ifstream in(argv[2]);
            check(bool(in), "cannot open export manifest");
            const std::wstring outDir(argv[3]);
            CreateDirectoryW(outDir.c_str(), nullptr);
            std::string line;
            size_t count = 0;
            while (std::getline(in, line)) {
                if (!line.empty() && line.back() == '\r') line.pop_back();
                if (line.empty()) continue;
                const auto tab = line.find('\t');
                check(tab != std::string::npos, "bad manifest line");
                const std::wstring stem = wide(line.substr(0, tab));
                const std::wstring cpPath = wide(line.substr(tab + 1));
                auto form = loadForm(cpPath);
                if (form.document.contains("standard")) {
                    form.document["standard"]["print_policy"] = "all";
                    form.document["standard"]["physical_verified"] = true;
                    form.document["standard"]["reference_back"] = false;
                }
                const auto id = form.document.value("id", "");
                PageRender p{};
                const bool sampleFill = (id == "hd-017" || id == "hd-318" || id == "hd-319");
                p.mode = sampleFill ? PrintMode::Full : PrintMode::Blank;
                p.placement.paperInk = true;
                Values v{};
                if (id == "hd-017") {
                    for (const auto& n : form.side(false).at("fill_layer")) {
                        if (n.value("type", "") == "barcode") v[n.at("field").get<std::string>()] = "7012345678901";
                    }
                } else if (id == "hd-318") {
                    v = {
                        {"tracking_number", "XA77905204533"},
                        {"destination", "海淀区"},
                        {"recipient", "测试甲"},
                        {"weight", "20克"},
                        {"fee", "3.80元"},
                        {"accepting_clerk", "测试员"},
                        {"query", "http://yjcx.chinapost.com.cn/"},
                    };
                } else if (id == "hd-319") {
                    v = {{"tracking_number", "8810120728152"}};
                }
                exportSheet(form, v, p, outDir + L"\\" + stem + L"-front.pdf", 0, false, false, false);
                if (form.hasBack()) {
                    p.mode = PrintMode::Blank;
                    p.back = true;
                    exportSheet(form, {}, p, outDir + L"\\" + stem + L"-back.pdf", 0, false, false, false);
                }
                ++count;
                if (count % 50 == 0) std::cerr << "exported " << count << std::endl;
            }
            std::cerr << "export-batch done: " << count << " forms\n";
        } else if (argc == 3 && std::wcscmp(argv[1], L"--postmark-proof") == 0) postmarkProof(argv[2]);
        else if (argc == 3) exportOriginalPreview(loadForm(argv[1]), argv[2]);
        else if (argc == 1) tests();
        else throw std::invalid_argument("Expected a template and proof path, or --three-modes FORM VALUES OUTPUT");
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        result = 1;
    }
    GdiplusShutdown(token);
    return result;
}
