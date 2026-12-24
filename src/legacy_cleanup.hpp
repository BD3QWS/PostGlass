#pragma once
#include <windows.h>
#include <string>
#include <set>
#include <algorithm>

// Only exact, unedited payloads from the 0.9.25 installer are eligible.
inline int cleanLegacyCatalog(){
    wchar_t exe[MAX_PATH]{};
    auto n=GetModuleFileNameW(nullptr,exe,MAX_PATH);
    if(!n||n>=MAX_PATH)return 2;
    std::wstring root(exe);
    root.resize(root.rfind(L'\\'));
    struct Entry{const wchar_t* name;DWORD size,crc;};
    static const Entry entries[]={
#include "legacy025.inc"
    };
    DWORD table[256];
    for(unsigned i=0;i<256;i++){
        DWORD x=i;
        for(int j=0;j<8;j++)x=(x>>1)^((x&1)?0xedb88320u:0u);
        table[i]=x;
    }
    std::set<std::wstring,std::greater<std::wstring>> dirs;
    int failed=0;
    for(auto& e:entries){
        std::wstring path=root+L"/"+e.name;
        std::replace(path.begin(),path.end(),L'/',L'\\');
        bool safe=true;
        for(size_t k=root.size();k!=std::wstring::npos;k=path.find(L'\\',k+1)){
            auto parent=path.substr(0,k);
            DWORD attr=GetFileAttributesW(parent.c_str());
            if(attr==INVALID_FILE_ATTRIBUTES||!(attr&FILE_ATTRIBUTE_DIRECTORY)||(attr&FILE_ATTRIBUTE_REPARSE_POINT)){
                safe=false;break;
            }
            if(k>root.size())dirs.insert(parent);
        }
        if(!safe)continue;
        HANDLE f=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,
                            FILE_FLAG_OPEN_REPARSE_POINT|FILE_FLAG_SEQUENTIAL_SCAN,nullptr);
        if(f==INVALID_HANDLE_VALUE){
            if(GetLastError()!=ERROR_FILE_NOT_FOUND)++failed;
            continue;
        }
        BY_HANDLE_FILE_INFORMATION info{};
        bool ok=GetFileInformationByHandle(f,&info)&&!(info.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT)&&
            !info.nFileSizeHigh&&info.nFileSizeLow==e.size;
        DWORD crc=~0u,left=e.size;
        unsigned char buf[32768];
        while(ok&&left){
            DWORD count=0;
            ok=ReadFile(f,buf,(std::min)(left,DWORD(sizeof buf)),&count,nullptr)&&count;
            if(!ok)break;
            for(DWORD i=0;i<count;++i)crc=(crc>>8)^table[(crc^buf[i])&255];
            left-=count;
        }
        CloseHandle(f);
        if(ok&&~crc==e.crc&&!DeleteFileW(path.c_str()))++failed;
    }
    for(auto& d:dirs)RemoveDirectoryW(d.c_str()); // never recursive
    return failed?1:0;
}
