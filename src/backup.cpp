#include "backup.hpp"
#include "history.hpp"
#include <algorithm>
#include <array>
#include <set>
#include <stdexcept>
#include <sstream>

namespace postal {
namespace {
using Path=std::wstring;
void ensure(bool ok) {
    if(!ok) throw std::runtime_error("文件校验或读写失败。请检查文件、磁盘空间和目录权限。");
}
struct File {
    HANDLE h;
    File(const Path& path,bool output=false):h(CreateFileW(path.c_str(),output?GENERIC_WRITE:GENERIC_READ,
        output?0:FILE_SHARE_READ,nullptr,output?CREATE_NEW:OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr)){
        ensure(h!=INVALID_HANDLE_VALUE);
    }
    File(const File&)=delete;
    ~File(){CloseHandle(h);}
    void put(const void* p,DWORD n){
        DWORD done=0;
        ensure(WriteFile(h,p,n,&done,nullptr)&&done==n);
    }
    void get(void* p,DWORD n){
        DWORD done=0;
        ensure(ReadFile(h,p,n,&done,nullptr)&&done==n);
    }
    LONGLONG length(){
        LARGE_INTEGER n{};
        ensure(GetFileSizeEx(h,&n));
        return n.QuadPart;
    }
};
bool suffix(const Path& path,const wchar_t* ext){
    auto n=wcslen(ext);
    return path.size()>=n && !_wcsicmp(path.c_str()+path.size()-n,ext);
}
bool accepted(const Path& rel){
    return (rel.rfind(L"AddressBook\\",0)==0 && rel.find_last_of(L'\\')==11 && suffix(rel,L".json")) ||
        rel==L"print-calibration.v2" || rel==L"calibration.v1" || suffix(rel,L".cpform") ||
        (rel.rfind(L"PrintHistory\\",0)==0 && rel.find_last_of(L'\\')==12 && suffix(rel,L".pgjob"));
}
void validateName(const Path& rel){
    ensure(accepted(rel)&&rel.size()<MAX_PATH && rel.find(L'\0')==Path::npos);
    size_t start=0;
    while(start<=rel.size()){
        auto end=rel.find(L'\\',start);
        auto part=rel.substr(start,end-start);
        ensure(!part.empty() && part.back()!=L'.' && part.back()!=L' ' &&
            part.find_first_of(L"<>:\"/|?*")==Path::npos);
        for(auto c:part) ensure(c>=32);
        auto base=part.substr(0,part.find(L'.'));
        CharUpperBuffW(base.data(),static_cast<DWORD>(base.size()));
        ensure(base!=L"CON"&&base!=L"NUL"&&base!=L"PRN"&&base!=L"AUX" &&
               !(base.size()==4&&(base.substr(0,3)==L"COM"||base.substr(0,3)==L"LPT")));
        if(end==Path::npos) break;
        start=end+1;
    }
}
void directory(const Path& p){
    auto a=GetFileAttributesW(p.c_str());
    ensure(a!=INVALID_FILE_ATTRIBUTES && (a&FILE_ATTRIBUTE_DIRECTORY) && !(a&FILE_ATTRIBUTE_REPARSE_POINT));
}
void collect(const Path& root,const Path& prefix,std::vector<Path>& paths){
    directory(root+prefix);
    WIN32_FIND_DATAW fd{};
    HANDLE find=FindFirstFileW((root+prefix+L"*").c_str(),&fd);
    if(find==INVALID_HANDLE_VALUE){ensure(GetLastError()==ERROR_FILE_NOT_FOUND);return;}
    struct Cursor{HANDLE h;~Cursor(){FindClose(h);}} close{find};
    do{
        Path name=fd.cFileName;
        if(name==L"."||name==L"..")continue;
        ensure(!(fd.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT));
        if(fd.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY)collect(root,prefix+name+L"\\",paths);
        else if(accepted(prefix+name)){validateName(prefix+name);paths.push_back(prefix+name);}
    }while(FindNextFileW(find,&fd));
    ensure(GetLastError()==ERROR_NO_MORE_FILES);
}
template<class F> void atomicWrite(const Path& path,F fn){
    auto tmp=path+L".part-"+std::to_wstring(GetCurrentProcessId())+L"-"+std::to_wstring(GetTickCount());
    bool created=false;
    try{
        {File out(tmp,true);created=true;fn(out);ensure(FlushFileBuffers(out.h));}
        ensure(MoveFileExW(tmp.c_str(),path.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH));
    }catch(...){if(created)DeleteFileW(tmp.c_str());throw;}
}
struct Stream {
    File& f;
    bool reading;
    DWORD crc=0xffffffffu;
    void bytes(void* p,DWORD n){
        if(reading)f.get(p,n);else f.put(p,n);
        static const auto table=[]{
            std::array<DWORD,256> t{};
            for(DWORD i=0;i<256;i++){
                DWORD v=i;
                for(int j=0;j<8;j++)v=(v>>1)^((v&1)?0xedb88320u:0);
                t[i]=v;
            }
            return t;
        }();
        auto data=static_cast<BYTE*>(p);
        for(DWORD i=0;i<n;i++)crc=table[(crc^data[i])&255]^(crc>>8);
    }
    DWORD number(DWORD value=0){bytes(&value,4);return value;}
    DWORD begin(DWORD count=0){
        ensure(number(0x31424750)==0x31424750);
        count=number(count);
        ensure(count<=100000);
        return count;
    }
    void entry(Path& rel,const Path& local){
        auto name=utf8(rel);
        auto len=number(static_cast<DWORD>(name.size()));
        ensure(len>0 && len<4*MAX_PATH);
        name.resize(len);
        bytes(name.data(),len);
        if(reading)rel=wide(name);
        validateName(rel);
        File file(local,reading);
        const auto size=reading?0:file.length();
        ensure(size<=100*1024*1024);
        auto left=number(static_cast<DWORD>(size));
        ensure(left>0 && left<=100*1024*1024);
        std::array<BYTE,32768> buf;
        while(left){
            auto n=(std::min)(left,static_cast<DWORD>(buf.size()));
            if(!reading)file.get(buf.data(),n);
            bytes(buf.data(),n);
            if(reading)file.put(buf.data(),n);
            left-=n;
        }
        if(reading)ensure(FlushFileBuffers(file.h));
    }
    void finish(){
        DWORD sum=~crc;
        if(!reading){f.put(&sum,4);return;}
        DWORD expected=0,got=0;
        BYTE tail{};
        f.get(&expected,4);
        ensure(expected==sum && ReadFile(f.h,&tail,1,&got,nullptr)&&!got);
    }
};
void validateContent(const Path& name,const Path& file){
    if(suffix(name,L".pgjob")){readArchived(file);return;}
    if(suffix(name,L".json")){
        auto data=Json::parse(readAsset(file,1024*1024));
        ensure(data.is_object());
        for(const auto& v:data)ensure(v.is_string());
        return;
    }
    if(suffix(name,L".cpform")){loadForm(file);return;}
    File source(file);
    auto n=source.length();
    ensure(n>0&&n<=262144&&n%2==0);
    Path text(n/2,0);
    source.get(text.data(),static_cast<DWORD>(n));
    if(text.front()==0xfeff)text.erase(0,1);
    if(name==L"calibration.v1"){
        std::wistringstream in(text);
        int x,y;
        ensure(bool(in>>x>>y)&&x>=-20&&x<=20&&y>=-20&&y<=20);
    }else{
        auto doc=Json::parse(utf8(text));
        auto valid=[](const Json& cal){
            for(auto k:{"x","y","sx","sy"}){
                const auto& v=cal.at(k);
                ensure(v.is_number_integer() && (k[0]=='s'?(v>=900&&v<=1100):(v>=-200&&v<=200)));
            }
        };
        valid(doc.at("global"));
        ensure(doc.at("printers").is_object());
        for(auto& c:doc.at("printers"))valid(c);
    }
}
}
void saveExport(const Path& path,const std::string& csv){
    ensure(suffix(path,L".csv")&&csv.size()<MAXDWORD);
    atomicWrite(path,[&](File& f){ f.put(csv.data(),static_cast<DWORD>(csv.size())); });
}
unsigned backupData(const Storage& storage,const Path& path){
    ensure(suffix(path,L".pgbackup"));
    std::vector<Path> paths;
    Path root=storage.data()+L"\\";
    collect(root,L"",paths);
    atomicWrite(path,[&](File& f){
        Stream out{f,false};
        out.begin(static_cast<DWORD>(paths.size()));
        for(auto& rel:paths)out.entry(rel,root+rel);
        out.finish();
    });
    return static_cast<unsigned>(paths.size());
}
unsigned restoreData(const Storage& s,const Path& path){
    File source(path);
    Stream in{source,true};
    auto count=in.begin();
    directory(s.data());
    auto root=s.data()+L"\\";
    auto stage=root+L".restore-"+std::to_wstring(GetCurrentProcessId())+L"-"+std::to_wstring(GetTickCount());
    struct Item{Path rel,tmp,old,dest;bool moved=false,installed=false;};
    std::vector<Item> items;
    std::set<Path> names;
    ensure(CreateDirectoryW(stage.c_str(),nullptr));
    try{
        for(DWORD i=0;i<count;i++){
            auto key=stage+L"\\"+std::to_wstring(i);
            items.push_back({{},key+L".new",key+L".old",{}});
            auto& item=items.back();
            in.entry(item.rel,item.tmp);
            auto folded=item.rel;
            CharUpperBuffW(folded.data(),static_cast<DWORD>(folded.size()));
            ensure(names.insert(folded).second);
            item.dest=root+item.rel;
            ensure(item.dest.size()<MAX_PATH);
        }
        in.finish();
        for(auto& item:items)validateContent(item.rel,item.tmp);
        for(auto& item:items){
            for(auto pos=item.rel.find(L'\\');pos!=Path::npos;pos=item.rel.find(L'\\',pos+1)){
                auto parent=root+item.rel.substr(0,pos);
                if(!CreateDirectoryW(parent.c_str(),nullptr))ensure(GetLastError()==ERROR_ALREADY_EXISTS);
                directory(parent);
            }
            auto attrs=GetFileAttributesW(item.dest.c_str());
            if(attrs!=INVALID_FILE_ATTRIBUTES){
                ensure(!(attrs&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)));
                ensure(MoveFileW(item.dest.c_str(),item.old.c_str()));
                item.moved=true;
            }
            ensure(MoveFileW(item.tmp.c_str(),item.dest.c_str()));
            item.installed=true;
        }
    }catch(...){
        bool ok=true;
        for(auto it=items.rbegin();it!=items.rend();++it){
            if(it->installed&&!DeleteFileW(it->dest.c_str()))ok=false;
            if(it->moved&&!MoveFileW(it->old.c_str(),it->dest.c_str()))ok=false;
            DeleteFileW(it->tmp.c_str());
        }
        RemoveDirectoryW(stage.c_str());
        if(!ok)throw std::runtime_error("恢复中断，部分原文件保存在资料目录 .restore 子目录中，请勿删除。");
        throw;
    }
    for(auto& item:items)if(item.moved)DeleteFileW(item.old.c_str());
    RemoveDirectoryW(stage.c_str());
    return count;
}
}
