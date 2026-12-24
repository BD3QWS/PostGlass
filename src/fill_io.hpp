#pragma once
#include "forms.hpp"
#include <set>

namespace postal {
inline void writeFields(const std::wstring& path,const Values& values){
    auto data=Json(values).dump(2);
    auto temp=path+L".tmp."+std::to_wstring(GetCurrentProcessId());
    HANDLE f=CreateFileW(temp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(f==INVALID_HANDLE_VALUE)throw std::runtime_error("无法新建数据文件");
    DWORD n=0;
    bool ok=WriteFile(f,data.data(),DWORD(data.size()),&n,nullptr)&&n==data.size()&&FlushFileBuffers(f);
    CloseHandle(f);
    if(!ok||!MoveFileExW(temp.c_str(),path.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)){
        DeleteFileW(temp.c_str());throw std::runtime_error("保存失败，原文件未替换");
    }
}

inline std::vector<Values> csvValues(std::string text,const Form& form){
    if(text.substr(0,3)=="\xef\xbb\xbf")text.erase(0,3);
    if(text.find('\0')!=std::string::npos||utf8(wide(text))!=text)throw std::invalid_argument("CSV 请使用 UTF-8 编码");
    text+='\n';
    std::vector<Values> rows;
    std::vector<std::string> columns,cells;
    std::string cell;
    bool quoted=false,closed=false;
    auto& fields=form.document.at("fields");
    for(size_t i=0;i<text.size();i++){
        char c=text[i];
        if(quoted){
            if(c!='"')cell+=c;
            else if(i+1<text.size()&&text[i+1]=='"'){++i;cell+='"';}
            else {quoted=false;closed=true;}
            continue;
        }
        if(c==','||c=='\r'||c=='\n'){
            if(cell.size()>8192||cells.size()>=256)throw std::invalid_argument("CSV 字段过长或列数过多");
            cells.push_back(cell);cell.clear();closed=false;
            if(c==',')continue;
            if(cells.size()==1&&cells[0].empty()){cells.clear();continue;}
            if(columns.empty()){
                std::set<std::string> seen;
                for(auto& name:cells){
                    std::string key;
                    if(fields.contains(name))key=name;
                    else for(auto it=fields.begin();it!=fields.end();++it)if(it.value()==name){
                        if(!key.empty())throw std::invalid_argument("同名栏目请使用 JSON 字段键");
                        key=it.key();
                    }
                    if(key.empty()||!seen.insert(key).second)throw std::invalid_argument("CSV 中未知或重复的列名："+name);
                    columns.push_back(key);
                }
            }else{
                if(cells.size()!=columns.size()||rows.size()>=1000)throw std::invalid_argument("CSV 列数不一致或超过 1000 条");
                Values row;
                for(size_t j=0;j<cells.size();j++)if(!cells[j].empty())row[columns[j]]=cells[j];
                if(row.empty())throw std::invalid_argument("CSV 中有空数据行");
                rows.push_back(std::move(row));
            }
            cells.clear();
        }else if(closed)throw std::invalid_argument("CSV 引号后有非法字符");
        else if(c=='"'){
            if(!cell.empty())throw std::invalid_argument("CSV 引号格式错误");
            quoted=true;
        }else cell+=c;
    }
    if(quoted||rows.empty())throw std::invalid_argument("CSV 引号未闭合或没有记录");
    return rows;
}
}