#include "history.hpp"
#include "original.hpp"
#include "panel.hpp"
#include "backup.hpp"
#include <commdlg.h>
#include "storage.hpp"
#include "editor_ids.h"
#include <algorithm>
#include <stdexcept>

namespace postal {
namespace {
struct Handle {
    HANDLE h;
    ~Handle(){ if(h!=INVALID_HANDLE_VALUE) CloseHandle(h); }
};
std::wstring folder(const Storage& s) { return s.data()+L"\\PrintHistory"; }
void check(bool condition) {
    if (!condition) throw std::runtime_error("打印历史文件无效或无法读写");
}
const wchar_t* modes[]={L"空白单",L"填空套打",L"完整合成",L"校准测试"};
const wchar_t* sides[]={L"单面",L"双面长边",L"双面短边"};
std::wstring lower(std::wstring s) {
    if(!s.empty()) CharLowerBuffW(s.data(),static_cast<DWORD>(s.size()));
    return s;
}
constexpr DWORD headerLimit=24*1024*1024;
Json header(HANDLE h) {
    DWORD n=0,got=0;
    check(ReadFile(h,&n,sizeof n,&got,nullptr) && got==sizeof n && n && n<=headerLimit);
    std::string bytes(n,0);
    check(ReadFile(h,bytes.data(),n,&got,nullptr) && got==n);
    auto j=Json::parse(bytes);
    check(j.at("version")==1 && j.at("mode").get<unsigned>()<4 &&
          j.at("duplex").get<unsigned>()<3 && j.at("copies").get<unsigned>()>=1 &&
          j.at("copies").get<unsigned>()<=99);
    return j;
}
Handle openJob(const std::wstring& path) {
    return {CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr)};
}
std::wstring str(const Json& j,const char* key){ return wide(j.at(key).get<std::string>()); }
struct Entry { std::wstring file,line,details,search,date,csv; };
std::wstring quote(std::wstring s){
    auto i=s.find_first_not_of(L" \r\n\t");
    if(i!=s.npos && wcschr(L"=+-@",s[i]))s.insert(0,L"'");
    for(size_t pos=0;(pos=s.find(L'"',pos))!=s.npos;pos+=2)s.insert(pos,1,L'"');
    return L"\""+s+L"\"";
}
bool dateOk(const std::wstring& value){
    if(value.empty())return true;
    if(value.size()!=10 || value[4]!=L'-'||value[7]!=L'-')return false;
    for(size_t i=0;i<10;i++)if(i!=4&&i!=7&&(value[i]<L'0'||value[i]>L'9'))return false;
    SYSTEMTIME t{};
    t.wYear=static_cast<WORD>(_wtoi(value.c_str()));
    t.wMonth=static_cast<WORD>(_wtoi(value.c_str()+5));
    t.wDay=static_cast<WORD>(_wtoi(value.c_str()+8));
    FILETIME ft{};
    return SystemTimeToFileTime(&t,&ft)!=0;
}
bool matches(const Entry& e,const std::wstring& q,const std::wstring& from,const std::wstring& to){
    return e.search.find(q)!=std::wstring::npos && (from.empty()||e.date>=from) && (to.empty()||e.date<=to);
}
std::string csvData(const std::vector<Entry>& rows,const std::vector<int>& ids){
    std::string out="\xef\xbb\xbf时间,单式编号,名称,模式,份数,打印机,纸张,校准,详情\r\n";
    for(auto i:ids)out+=utf8(rows.at(i).csv);
    return out;
}
struct Browser {
    std::vector<Entry> rows;
    unsigned errors=0;
    const Storage* storage=nullptr;
    std::vector<std::wstring> broken;
    std::optional<ArchivedJob> chosen;
    void load(const Storage& s) {
        rows.clear(); errors=0; broken.clear(); storage=&s;
        const auto dir=folder(s);
        const auto attr=GetFileAttributesW(dir.c_str());
        check(attr==INVALID_FILE_ATTRIBUTES || !(attr&FILE_ATTRIBUTE_REPARSE_POINT));
        WIN32_FIND_DATAW fd{};
        HANDLE find=FindFirstFileW((dir+L"\\*.pgjob").c_str(),&fd);
        if(find==INVALID_HANDLE_VALUE) {
            const auto err=GetLastError();
            check(err==ERROR_FILE_NOT_FOUND || err==ERROR_PATH_NOT_FOUND);
            return;
        }
        struct Cursor{HANDLE h; ~Cursor(){FindClose(h);}} cursor{find};
        do {
            if(fd.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)) continue;
            try {
                Entry e;
                e.file=dir+L"\\"+fd.cFileName;
                auto file=openJob(e.file);
                auto j=header(file.h);
                auto mode=j.at("mode").get<unsigned>(), duplex=j.at("duplex").get<unsigned>();
                e.line=str(j,"time")+L"   "+str(j,"name")+L"   "+modes[mode]+L"   "+
                    std::to_wstring(j.at("copies").get<int>())+L" 份   "+str(j,"printer");
                e.details=e.line+L"\r\n已提交 · "+sides[duplex]+(duplex?L"":j.at("back").get<bool>()?L"背面":L"正面")+
                    L" · "+str(j,"id")+L" · "+str(j,"paper")+L"\r\n"+str(j,"calibration");
                auto describe=[&](const Json& m){
                    wchar_t xy[96]{};
                    swprintf_s(xy,L"  X %.1f / Y %.1f mm · %u%%",m.at("x").get<double>(),m.at("y").get<double>(),m.value("percent",100u));
                    e.details+=m.at("back").get<bool>()?L"\r\n背面印章  ":L"\r\n正面印章  ";
                    e.details+=str(m,"region")+L" "+str(m,"office")+L" "+str(m,"sequence");
                    const auto style=PostmarkStyle(m.at("style").get<int>());
                    if(!stampPlate(style)||style==PostmarkStyle::Prepaid)e.details+=L" "+str(m,"date");
                    if(m.contains("local"))e.details+=L" "+str(m,"local");
                    if(m.contains("sketch") && !m.at("sketch").get<std::string>().empty())e.details+=L" 图片线稿";
                    if(style==PostmarkStyle::Hohhot && m.contains("mongolian"))e.details+=L" "+str(m,"mongolian");
                    if(style==PostmarkStyle::Prepaid && m.contains("brand"))e.details+=L" "+str(m,"brand")+L" "+str(m,"latinBrand");
                    e.details+=xy;
                };
                if(j.contains("marks"))for(const auto& m:j.at("marks"))describe(m);
                if(j.contains("mark"))describe(j.at("mark"));
                for(auto& item:j.at("values").items())
                    e.details+=L"\r\n"+wide(j.at("labels").value(item.key(),item.key()))+L"　"+wide(item.value().get<std::string>());
                e.date=str(j,"time").substr(0,10);
                e.csv=quote(str(j,"time"))+L","+quote(str(j,"id"))+L","+quote(str(j,"name"))+L","+
                     modes[mode]+L","+std::to_wstring(j.at("copies").get<int>())+L","+quote(str(j,"printer"))+
                     L","+quote(str(j,"paper"))+L","+quote(str(j,"calibration"))+L","+quote(e.details)+L"\r\n";
                e.search=lower(e.details);
                rows.push_back(std::move(e));
            } catch(...) { ++errors; broken.push_back(dir+L"\\"+fd.cFileName); }
        } while(FindNextFileW(find,&fd));
        std::sort(rows.begin(),rows.end(),[](const Entry& a,const Entry& b){return a.file>b.file;});
    }
    std::vector<int> indices(HWND d,bool all=false) const {
        HWND list=GetDlgItem(d,IDC_HLIST);
        std::vector<int> result;
        int count=static_cast<int>(SendMessageW(list,LB_GETCOUNT,0,0));
        for(int k=0;k<count;k++)if(all||SendMessageW(list,LB_GETSEL,k,0)>0)
            result.push_back(static_cast<int>(SendMessageW(list,LB_GETITEMDATA,k,0)));
        return result;
    }
    int selected(HWND d) const {
        auto ids=indices(d);
        return ids.size()==1?ids.front():-1;
    }
    void detail(HWND d) {
        auto ids=indices(d);
        EnableWindow(GetDlgItem(d,IDOK),ids.size()==1);
        EnableWindow(GetDlgItem(d,IDC_HDELETE),!ids.empty());
        auto info=ids.size()==1?rows.at(ids.front()).details:L"已选 "+std::to_wstring(ids.size())+L" 条，选择一条查看详情。";
        SetDlgItemTextW(d,IDC_HINFO,info.c_str());
    }
    std::vector<std::wstring> deletionSet(HWND d,bool all) const {
        std::vector<std::wstring> files;
        if(all){
            files=broken;
            for(auto& e:rows)files.push_back(e.file);
        }else for(int i:indices(d))files.push_back(rows.at(i).file);
        return files;
    }
    void erase(HWND d,bool all){
        auto files=deletionSet(d,all);
        if(files.empty())return;
        auto question=std::wstring(all?L"清空所有历史（包括未显示的记录）？":L"删除所选打印记录？")+
            L"\n将永久删除 "+std::to_wstring(files.size())+L" 条记录及快照。此操作无法撤销。";
        if(panel::notify(d,question.c_str(),L"确认删除",MB_YESNO|MB_ICONWARNING|MB_DEFBUTTON2)!=IDYES)return;
        eraseConfirmed(d,files);
    }
    void eraseConfirmed(HWND d,const std::vector<std::wstring>& files){
        unsigned failures=0;
        check(!(GetFileAttributesW(folder(*storage).c_str())&FILE_ATTRIBUTE_REPARSE_POINT));
        for(auto& file:files)if(!DeleteFileW(file.c_str()))++failures;
        load(*storage);
        filter(d);
        if(failures)panel::notify(d,L"有文件无法删除，已保留在列表中。",L"打印历史",MB_ICONWARNING);
    }
    void exportRows(HWND d){
        wchar_t name[MAX_PATH]=L"邮境打印历史.csv";
        OPENFILENAMEW file{};
        file.lStructSize=sizeof(file);file.hwndOwner=d;file.lpstrFile=name;file.nMaxFile=MAX_PATH;
        file.lpstrFilter=L"CSV (*.csv)\0*.csv\0\0";file.lpstrDefExt=L"csv";
        file.Flags=OFN_NOCHANGEDIR|OFN_OVERWRITEPROMPT|OFN_PATHMUSTEXIST;
        if(GetSaveFileNameW(&file)){
            saveExport(name,csvData(rows,indices(d,true)));
            panel::notify(d,L"已导出全部匹配记录，文件含填写信息，请妥善保管。",L"打印历史",MB_OK);
        }
    }
    void filter(HWND d) {
        wchar_t text[256]{};
        GetDlgItemTextW(d,IDC_HQUERY,text,256);
        auto q=lower(text);
        HWND list=GetDlgItem(d,IDC_HLIST);
        SendMessageW(list,LB_RESETCONTENT,0,0);
        wchar_t a[12]{},z[12]{};
        GetDlgItemTextW(d,IDC_HFROM,a,12);GetDlgItemTextW(d,IDC_HTO,z,12);
        std::wstring from=a,to=z;
        const bool valid=dateOk(from)&&dateOk(to)&&(to.empty()||from<=to);
        int count=0;
        for(size_t i=0;i<rows.size();++i) if(valid && matches(rows[i],q,from,to)) {
            auto pos=SendMessageW(list,LB_ADDSTRING,0,reinterpret_cast<LPARAM>(rows[i].line.c_str()));
            if(pos>=0){ SendMessageW(list,LB_SETITEMDATA,pos,i); ++count; }
        }
        auto caption=L"匹配 "+std::to_wstring(count)+L" 条，共 "+std::to_wstring(rows.size())+L" 条";
        if(errors) caption+=L"　无法读取 "+std::to_wstring(errors)+L" 条";
        if(!valid)caption=L"请按 YYYY-MM-DD 输入有效日期，开始日期不能晚于截止日期。";
        EnableWindow(GetDlgItem(d,IDC_HEXPORT),count>0);
        EnableWindow(GetDlgItem(d,IDC_HALL),count>0);
        EnableWindow(GetDlgItem(d,IDC_HCLEAR),!rows.empty()||errors);
        SetDlgItemTextW(d,IDC_HCOUNT,caption.c_str());
        if(count) SendMessageW(list,LB_SETSEL,TRUE,0);
        detail(d);
    }
};
INT_PTR CALLBACK historyProc(HWND d,UINT msg,WPARAM w,LPARAM l) {
    try {
        auto b=reinterpret_cast<Browser*>(GetWindowLongPtrW(d,DWLP_USER));
        if(msg==WM_INITDIALOG) {
            SetWindowLongPtrW(d,DWLP_USER,l);
            for(int id:{IDC_HFROM,IDC_HTO})SendDlgItemMessageW(d,id,EM_LIMITTEXT,10,0);
            SendDlgItemMessageW(d,IDC_HQUERY,EM_LIMITTEXT,255,0);
            SendDlgItemMessageW(d,IDC_HLIST,LB_SETHORIZONTALEXTENT,1800,0);
            reinterpret_cast<Browser*>(l)->filter(d);
            return TRUE;
        }
        if(!b || msg!=WM_COMMAND) return FALSE;
        if(LOWORD(w)==IDCANCEL) panel::finish(d,IDCANCEL);
        else if((LOWORD(w)==IDC_HQUERY||LOWORD(w)==IDC_HFROM||LOWORD(w)==IDC_HTO)&&HIWORD(w)==EN_CHANGE)b->filter(d);
        else if(LOWORD(w)==IDC_HRESET){
            for(int id:{IDC_HQUERY,IDC_HFROM,IDC_HTO}) SetDlgItemTextW(d,id,L"");
            b->filter(d);
        }else if(LOWORD(w)==IDC_HALL){
            SendDlgItemMessageW(d,IDC_HLIST,LB_SETSEL,TRUE,-1);b->detail(d);
        }else if(LOWORD(w)==IDC_HDELETE||LOWORD(w)==IDC_HCLEAR)b->erase(d,LOWORD(w)==IDC_HCLEAR);
        else if(LOWORD(w)==IDC_HEXPORT)b->exportRows(d);
        else if(LOWORD(w)==IDC_HLIST && HIWORD(w)==LBN_SELCHANGE) b->detail(d);
        else if(LOWORD(w)==IDOK || (LOWORD(w)==IDC_HLIST && HIWORD(w)==LBN_DBLCLK)) {
            int i=b->selected(d);
            if(i>=0) { b->chosen=readArchived(b->rows.at(i).file); panel::finish(d,IDOK); }
        } else return FALSE;
    } catch(...) { panel::notify(d,L"操作失败，请检查文件、目录权限或模板快照。",L"打印历史",MB_ICONWARNING); }
    return TRUE;
}
}
#ifdef POSTAL_HISTORY_PROBE
void verifyHistoryDialog(Storage& fixture,const std::wstring& csv,bool clear){
    Browser b;
    b.load(fixture);
    check(b.rows.size()==3 && !b.errors);
    HWND d=CreateDialogParamW(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(IDD_HISTORY),nullptr,historyProc,reinterpret_cast<LPARAM>(&b));
    check(d!=nullptr && b.indices(d,true).size()==3);
    SetDlgItemTextW(d,IDC_HQUERY,L"pg09600000001");
    check(b.indices(d,true).size()==2);
    if(clear){
        check(b.deletionSet(d,true).size()==3);
        b.eraseConfirmed(d,b.deletionSet(d,true));
        check(b.rows.empty());
        DestroyWindow(d);
        return;
    }
    SetDlgItemTextW(d,IDC_HFROM,L"2026-02-30");
    check(b.indices(d,true).empty());
    SetDlgItemTextW(d,IDC_HFROM,b.rows[0].date.c_str());
    SetDlgItemTextW(d,IDC_HTO,b.rows[0].date.c_str());
    check(b.indices(d,true).size()==2);
    saveExport(csv,csvData(b.rows,b.indices(d,true)));
    SetDlgItemTextW(d,IDC_HTO,L"2000-01-01");
    check(b.indices(d,true).empty());
    SendMessageW(d,WM_COMMAND,IDC_HRESET,0);
    check(b.indices(d,true).size()==3 && b.indices(d).size()==1);
    b.eraseConfirmed(d,b.deletionSet(d,false));
    check(b.rows.size()==2);
    SendMessageW(d,WM_COMMAND,IDC_HALL,0);
    auto ids=b.indices(d);
    check(ids.size()==2 && b.selected(d)==-1);
    b.eraseConfirmed(d,b.deletionSet(d,false));
    check(b.rows.empty());
    DestroyWindow(d);
}
#endif
std::optional<ArchivedJob> browseHistory(HWND owner,const Storage& s) {
    Browser b;
    b.load(s);
    check(panel::show(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(IDD_HISTORY),owner,historyProc,reinterpret_cast<LPARAM>(&b))!=-1);
    return std::move(b.chosen);
}
#include "job_art.inc"
void archiveJob(const Storage& s,const Form& f,const Values& values,const PageRender& page,int copies,Duplex duplex,const std::wstring& printer,const std::vector<Values>& batch) {
    const auto dir=folder(s);
    check(CreateDirectoryW(dir.c_str(),nullptr) || GetLastError()==ERROR_ALREADY_EXISTS);
    check(!(GetFileAttributesW(dir.c_str())&FILE_ATTRIBUTE_REPARSE_POINT));
    SYSTEMTIME t{}; GetLocalTime(&t);
    wchar_t date[48],id[64],paper[80],cal[128];
    swprintf(date,48,L"%04d-%02d-%02d %02d:%02d:%02d",t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond);
    static volatile LONG sequence=0;
    swprintf(id,64,L"\\%04d%02d%02d-%02d%02d%02d-%03d-%lu-%010ld",t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond,t.wMilliseconds,GetCurrentProcessId(),InterlockedIncrement(&sequence));
    swprintf(paper,80,L"%.2f × %.2f mm",f.width(),f.height());
    swprintf(cal,128,L"偏移 X %+.1f / Y %+.1f mm　缩放 %.1f%% × %.1f%%",page.offsetX,page.offsetY,100*page.scaleX,100*page.scaleY);
    const bool test=page.mode==PrintMode::Calibration;
    Json j={{"version",1},{"time",utf8(date)},{"printer",utf8(printer)},{"name",utf8(f.name())},
        {"id",f.document.at("id")},{"mode",int(page.mode)},{"back",page.back},{"duplex",test?0:int(duplex)},
        {"grid",{page.placement.rows,page.placement.cols,page.placement.gap,page.placement.cuts,page.placement.paperInk}},{"serial",page.serial},{"copies",test?1:copies},{"paper",utf8(paper)},{"calibration",utf8(cal)},{"labels",f.document.at("fields")},
        {"values",Json::object()}};
    if(!batch.empty()){
        check(batch.size()<=1000);
        j["batch"]=batch;
        j["name"]=utf8(f.name())+" · CSV "+std::to_string(batch.size())+" 条";
    }
    if(page.placement.anchor){
        j["stock"]={page.placement.stock,page.sheetWidth,page.sheetHeight};
        j["placement"]={page.placement.anchor,page.placement.x,page.placement.y};
        j["calibration"]=utf8(std::wstring(cal)+(page.placement.anchor==2?L" · 居中 ":L" · 左上 ")+
            std::to_wstring(int(page.sheetWidth+0.5f))+L"×"+std::to_wstring(int(page.sheetHeight+0.5f))+L" mm");
    }
    if(!test && page.mode!=PrintMode::Blank) {
        for(auto& kv:values) if(j["labels"].contains(kv.first) && !kv.second.empty()) j["values"][kv.first]=kv.second;
    }
    if(!test) {
        auto saveMark=[](const Postmark& m)->Json{
            const auto& a=m.design;
            return {{"legacyPlate",m.legacyPlate},{"artwork",packArt(a.content)},{"artSettings",{a.whole,a.tint,a.width,a.rotation,a.zoom,a.dx,a.dy,a.rgb,a.mask}},{"waist",m.waist},{"local",utf8(m.local)},{"script",m.script},{"placement",m.placement},{"sketch",m.sketch},{"brand",utf8(m.brand)},{"latinBrand",utf8(m.latinBrand)},{"mongolian",utf8(m.mongolian)},{"percent",m.percent},{"style",int(m.style)},{"ink",int(m.ink)},{"diameter",m.diameter},{"x",m.x},{"y",m.y},
                {"back",m.back},{"region",utf8(m.region)},{"office",utf8(m.office)},{"sequence",utf8(m.sequence)},{"date",utf8(m.date)}};
        };
        if(values.count("__custom"))j["values"]["__custom"]="1";
        if(page.postmark)j["mark"]=saveMark(*page.postmark);
        for(const auto& m:page.marks)j["marks"].push_back(saveMark(m));
    }
    auto meta=j.dump(),form=f.document.dump();
    check(meta.size()<=headerLimit);
    DWORD length=static_cast<DWORD>(meta.size());
    const auto path=dir+id+L".pgjob",temp=path+L".tmp";
    try {
        {
            Handle h{CreateFileW(temp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr)};
            auto write=[&](const void* bytes,DWORD n){DWORD done=0;check(WriteFile(h.h,bytes,n,&done,nullptr)&&done==n);};
            write(&length,sizeof length); write(meta.data(),length); write(form.data(),static_cast<DWORD>(form.size()));
            check(FlushFileBuffers(h.h));
        }
        check(MoveFileExW(temp.c_str(),path.c_str(),MOVEFILE_WRITE_THROUGH));
    } catch(...) { DeleteFileW(temp.c_str()); throw; }
}
ArchivedJob readArchived(const std::wstring& path) {
    auto h=openJob(path);
    auto j=header(h.h);
    LARGE_INTEGER size{};
    check(GetFileSizeEx(h.h,&size) && size.QuadPart<100*1024*1024);
    DWORD pos=SetFilePointer(h.h,0,nullptr,FILE_CURRENT),got=0;
    check(pos<size.QuadPart);
    std::string bytes(static_cast<size_t>(size.QuadPart)-pos,0);
    check(ReadFile(h.h,bytes.data(),static_cast<DWORD>(bytes.size()),&got,nullptr)&&got==bytes.size());
    ArchivedJob a{parseForm(bytes),j.at("values").get<Values>(),{},j.at("copies").get<int>(),Duplex(j.at("duplex").get<int>())};
    if(j.contains("batch")){
        check(j["batch"].is_array()&&!j["batch"].empty()&&j["batch"].size()<=1000);
        a.batch=j.at("batch").get<std::vector<Values>>();
    }
    if(j.contains("placement")){
        const auto& p=j.at("placement");
        a.page.placement={p.at(0).get<int>(),p.at(1).get<int>(),p.at(2).get<int>()};
        if(j.contains("stock")){
            auto& p=a.page.placement;
            p.stock=j.at("stock").at(0);p.width=j.at("stock").at(1);p.height=j.at("stock").at(2);
            check(p.stock>=0&&p.stock<=5&&p.width>0&&p.height>0);
        }
        check(a.page.placement.anchor>=1 && a.page.placement.anchor<=2);
    }
    a.page.mode=PrintMode(j.at("mode").get<int>());
    a.page.back=j.at("back").get<bool>();
    check(!a.page.back || a.form.hasBack());
    if(j.contains("grid")){
        const auto& grid=j.at("grid");auto& p=a.page.placement;
        p.rows=grid.at(0);p.cols=grid.at(1);p.gap=grid.at(2);p.cuts=grid.at(3);p.paperInk=grid.at(4);
        check(p.rows>=1&&p.cols>=1&&p.rows<=50&&p.cols<=50&&p.rows*p.cols<=200&&p.gap>=0&&p.gap<=9999);
    }
    a.page.serial=j.value("serial",false);
    auto restoreMark=[](const Json& m){
        Postmark mark{PostmarkStyle(m.at("style").get<int>()),m.at("diameter").get<float>(),str(m,"region"),str(m,"office"),
            str(m,"sequence"),str(m,"date"),m.at("x").get<float>(),m.at("y").get<float>(),m.at("back").get<bool>(),PostmarkInk(m.at("ink").get<int>())};
        if(m.contains("brand"))mark.brand=str(m,"brand");
        if(m.contains("latinBrand"))mark.latinBrand=str(m,"latinBrand");
        if(m.contains("mongolian"))mark.mongolian=str(m,"mongolian");
        if(m.contains("local"))mark.local=str(m,"local");
        mark.legacyPlate=m.value("legacyPlate",true);
        mark.waist=m.value("waist",false);
        mark.script=m.value("script",0);
        mark.placement=m.value("placement",0);
        if(m.contains("artwork")&&!m.at("artwork").empty() && m.at("artwork")!=""){
            auto& a=mark.design;
            const auto& x=m.at("artSettings");
            a.whole=x.at(0);a.tint=x.at(1);a.width=x.at(2);a.rotation=x.at(3);
            a.zoom=x.at(4);a.dx=x.at(5);a.dy=x.at(6);a.rgb=x.at(7);a.mask=x.size()>8?x.at(8).get<int>():2;
            a.content=unpackArt(m.at("artwork").get_ref<const std::string&>());
            a.art=stampArt(a.content,a.tint?a.rgb:-1);
        }
        mark.sketch=m.value("sketch",std::string{});
        mark.percent=m.value("percent",100u);
        check(validPostmark(mark));
        return mark;
    };
    if(j.contains("mark"))a.page.postmark=restoreMark(j.at("mark"));
    if(j.contains("marks"))for(const auto& m:j.at("marks"))a.page.marks.push_back(restoreMark(m));
    return a;
}
}
