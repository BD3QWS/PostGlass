#include "ui.hpp"
#include "panel.hpp"
#include "original.hpp"
#include <commctrl.h>
#include "fill_io.hpp"
#include "barcode.hpp"
#include "history.hpp"
#include "backup.hpp"
#include "storage.hpp"
#include "../resources/editor_ids.h"

#include <algorithm>
#include <cwctype>
#include <iterator>
#include <cmath>
#include <stdexcept>
#include <string>
#include <shellapi.h>
#include <commdlg.h>

using namespace Gdiplus;

namespace {

constexpr DWORD transitionDuration = 210;

struct Page {
    Action action;
    const wchar_t* name;
};

constexpr Page pages[]{
    {Action::Library, L"面单库"}, {Action::Workbench, L"套打工作台"},
    {Action::History, L"历史记录"}, {Action::Calibration, L"模板标定器"},
    {Action::Settings, L"设置"}
};

struct CatalogGroup {
    Action action;
    const char* key;
    const wchar_t* label;
};
constexpr CatalogGroup catalogGroups[]{
    {Action::CatalogDomestic, "domestic", L"现行国内"},
    {Action::CatalogInternational, "international", L"国际及台港澳"},
    {Action::CatalogSpecial, "special", L"金融 / 特殊"},
    {Action::CatalogHistorical, "historical", L"稀有历史"}
};

std::wstring searchKey(std::wstring value) {
    value.erase(std::remove_if(value.begin(), value.end(), [](wchar_t c) { return std::iswspace(c) != 0; }), value.end());
    for (auto& character : value) character = static_cast<wchar_t>(std::towlower(character));
    return value;
}

// Legacy job IDs retain their saved coordinate systems for replay.
struct AtlasAlias { const char* legacy; const char* plate; };
constexpr AtlasAlias atlasAliases[] = {
    {"hui-dui-001","hd-188"},
    {"hui-dui-002","hd-190"},
    {"hui-dui-003","hd-192"},
    {"int-2022-cn04","hd-048"},
    {"int-2022-ibrs-dl","hd-055"},
    {"int-2022-insured","hd-049"},
    {"int-2022-postage-due","hd-053"},
    {"int-2022-sal","hd-046"},
    {"int-2022-ships","hd-051"},
    {"int-2022-you-2111","hd-043"},
    {"int-2022-you-2122","hd-042"},
    {"seal-insured-parcel","hd-014"},
    {"stamp-postage-due","hd-013"},
    {"stamp-soldier","hd-015"},
    {"you-1402","hd-162"},
    {"you-1403","hd-164"},
    {"you-1404","hd-166"},
    {"you-1407","hd-039"},
    {"you-1410","hd-040"},
    {"you-1113","hd-032"},
    {"you-1126","hd-038"},
    {"you-1126-a","hd-160"},
    {"you-1101-a","hd-018"},
    {"you-1101-b","hd-020"},
    {"you-1101-c","hd-022"},
    {"you-1106-a","hd-026"},
    {"you-1106-b-express","hd-029"},
    {"you-1106-b-parcel","hd-028"},
    {"you-1117","hd-033"},
    {"you-1120-dl","hd-035"},
    {"you-1222","hd-037"},
    {"you-te-2001","hd-041"},

    {"you-1103-c","hd-157"}, {"you-1112","hd-159"}, {"you-1401","hd-161"},
    {"you-1405","hd-167"}, {"you-1601","hd-168"}, {"you-1603","hd-170"},
    {"you-1604","hd-171"}, {"you-1614","hd-172"}, {"you-1616","hd-174"},
    {"you-1602","hd-209"}, {"you-1125","hd-218"}, {"you-1126-b","hd-219"},
    {"you-1127","hd-220"}, {"you-1128","hd-221"}, {"you-1129","hd-222"},
    {"you-1130","hd-223"}, {"you-1131","hd-224"}, {"pb-hui-06","hd-238"},
    {"you-1409","hd-295"}, {"you-1431","hd-296"}, {"you-1605","hd-298"},
    {"you-1607","hd-299"}, {"you-1612","hd-300"}
};

bool catalogMatch(const postal::Form& form, Action group, const std::wstring& term) {
    if(group==Action::None&&term.empty())return true;
    const auto category = form.document.at("category").get<std::string>();
    const auto metadata = form.document.value("catalog", postal::Json::object());
    const auto fallback = category.find("UPU") != std::string::npos || category.find("国际") != std::string::npos ? "international" :
        category.find("历史") != std::string::npos ? "historical" :
        category.find("金融") != std::string::npos || category.find("特殊") != std::string::npos ? "special" : "domestic";
    const auto formGroup = metadata.value("group", fallback);
    for (const auto& item : catalogGroups) if (group == item.action && formGroup != item.key) return false;
    if (term.empty()) return true;
    for (const auto& value : {form.name(), postal::wide(form.document.at("category").get<std::string>()),
                              postal::wide(form.document.at("id").get<std::string>()),
                              postal::wide(metadata.value("era", ""))}) {
        if (searchKey(value).find(term) != std::wstring::npos) return true;
    }
    for (const auto& prefix : metadata.value("number_prefixes", postal::Json::array())) {
        const auto key = searchKey(postal::wide(prefix.get<std::string>()));
        if (key.compare(0, term.size(), term) == 0 || term.compare(0, key.size(), key) == 0) return true;
    }
    return false;
}

INT_PTR CALLBACK measureDialog(HWND d,UINT msg,WPARAM w,LPARAM l){
    if(msg==WM_INITDIALOG){
        SetWindowLongPtrW(d,DWLP_USER,l);
        return TRUE;
    }
    if(msg!=WM_COMMAND)return FALSE;
    if(LOWORD(w)==IDCANCEL){panel::finish(d,IDCANCEL);return TRUE;}
    if(LOWORD(w)!=IDOK)return FALSE;
    auto read=[&](int id){
        wchar_t buf[64],*end=nullptr;
        GetDlgItemTextW(d,id,buf,64);
        float v=std::wcstof(buf,&end);
        return end!=buf && !*end && v>=10 && v<=1000?v:0.f;
    };
    auto width=read(IDC_DX),height=read(IDC_DY);
    if(!width||!height){panel::notify(d,L"请填写实测宽高（10–1000 mm）",L"实测尺寸",MB_ICONWARNING);return TRUE;}
    *reinterpret_cast<std::pair<float,float>*>(GetWindowLongPtrW(d,DWLP_USER))={width,height};
    panel::finish(d,IDOK);
    return TRUE;
}

struct PlacementDialog {
    postal::SheetPlacement choice;
    postal::PrintTarget& printer;
    int diagnosticCase=0;
};
INT_PTR CALLBACK placementDialog(HWND d,UINT msg,WPARAM w,LPARAM l){
    auto send=[&](int id,UINT m,WPARAM n=0,LPARAM data=0){return SendDlgItemMessageW(d,id,m,n,data);};
    if(msg==WM_INITDIALOG){
        SetWindowLongPtrW(d,DWLP_USER,l);
        auto state=reinterpret_cast<PlacementDialog*>(l);
        auto p=state->choice;
        for(auto s:{L"匹配单式纸张（默认）",L"大纸 1:1 · 左上角",L"大纸 1:1 · 居中"})
            send(IDC_ANCHOR,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(s));
        for(auto s:{L"当前驱动纸张",L"A4 纵向",L"A4 横向",L"A3 纵向",L"A3 横向",L"自定义毫米纸张"})
            send(IDC_PAPER,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(s));
        send(IDC_ANCHOR,CB_SETCURSEL,p.anchor);
        send(IDC_PAPER,CB_SETCURSEL,p.stock?p.stock:state->printer.ready()?0:1);
        for(int id:{IDC_STOCK_WIDTH,IDC_STOCK_HEIGHT}){
            wchar_t val[32];swprintf(val,32,L"%.1f",id==IDC_STOCK_WIDTH?(p.width?p.width:210.f):(p.height?p.height:297.f));
            SetDlgItemTextW(d,id,val);
        }
        SetDlgItemInt(d,1193,p.rows,FALSE);SetDlgItemInt(d,1194,p.cols,FALSE);
        wchar_t gap[40];swprintf(gap,40,L"%.1f",p.gap/10.);
        SetDlgItemTextW(d,1195,gap);
        CheckDlgButton(d,1196,p.cuts);CheckDlgButton(d,1197,!p.paperInk);
        for(int id:{IDC_DX,IDC_DY}){
            wchar_t v[32];swprintf(v,32,L"%.1f",(id==IDC_DX?p.x:p.y)/10.);
            SetDlgItemTextW(d,id,v);
            send(id,EM_SETLIMITTEXT,10);
        }
        if(state->diagnosticCase)PostMessageW(d,WM_APP+57,state->diagnosticCase,0);
    }else if(msg==WM_APP+57){
        if(!reinterpret_cast<PlacementDialog*>(GetWindowLongPtrW(d,DWLP_USER))->diagnosticCase)return FALSE;
        send(IDC_ANCHOR,CB_SETCURSEL,w==1?1:2);
        SendMessageW(d,WM_COMMAND,IDC_ANCHOR,0);
        send(IDC_PAPER,CB_SETCURSEL,w<=3?(w==1?2:w==2?1:4):w-3);
        if(w>=4){
            SetDlgItemTextW(d,IDC_STOCK_WIDTH,L"240.5");SetDlgItemTextW(d,IDC_STOCK_HEIGHT,L"350.2");
            if(w==4){
                SetDlgItemInt(d,1193,5,FALSE);SetDlgItemInt(d,1194,2,FALSE);
                SetDlgItemTextW(d,1195,L"4.0");CheckDlgButton(d,1196,BST_CHECKED);
            }
        }
        SetDlgItemTextW(d,IDC_DX,w==3?L"12.3":L"0");
        SetDlgItemTextW(d,IDC_DY,w==3?L"-5.7":L"0");
        SendMessageW(d,WM_COMMAND,IDOK,0);
        return TRUE;
    }else if(msg==WM_COMMAND){
        if(LOWORD(w)==IDCANCEL){panel::finish(d,IDCANCEL);return TRUE;}
        if(LOWORD(w)==IDC_ANCHOR){
            for(int id:{IDC_PAPER,IDC_DX,IDC_DY})EnableWindow(GetDlgItem(d,id),send(IDC_ANCHOR,CB_GETCURSEL)>0);
            return TRUE;
        }
        if(LOWORD(w)!=IDOK)return FALSE;
        auto& state=*reinterpret_cast<PlacementDialog*>(GetWindowLongPtrW(d,DWLP_USER));
        try{
            auto read=[&](int id){
                wchar_t v[32],*end=nullptr;
                GetDlgItemTextW(d,id,v,32);
                double x=std::wcstod(v,&end)*10;
                if(end==v||*end||!std::isfinite(x)||std::abs(x)>9999||std::abs(x-std::round(x))>1e-6)
                    throw std::runtime_error("偏移范围 ±999.9 mm，最多一位小数");
                return int(std::round(x));
            };
            int a=int(send(IDC_ANCHOR,CB_GETCURSEL)),paper=int(send(IDC_PAPER,CB_GETCURSEL));
            postal::SheetPlacement p{a,read(IDC_DX),read(IDC_DY)};
            if(a && !paper && !state.printer.ready())throw std::runtime_error("请指定 A4 或 A3 纸张");
            if(a&&paper){
                p.stock=paper;
                p.width=paper==5?read(IDC_STOCK_WIDTH)/10.f:paper<=2?210.f:297.f;
                p.height=paper==5?read(IDC_STOCK_HEIGHT)/10.f:paper<=2?297.f:420.f;
                if(paper==2||paper==4)std::swap(p.width,p.height);
                if(p.width<10||p.height<10)throw std::runtime_error("承印纸宽高至少 10 mm");
            }
            p.paperInk=IsDlgButtonChecked(d,1197)!=BST_CHECKED;
            if(a){
                p.gap=read(1195);p.rows=GetDlgItemInt(d,1193,nullptr,FALSE);p.cols=GetDlgItemInt(d,1194,nullptr,FALSE);
                p.cuts=IsDlgButtonChecked(d,1196)==BST_CHECKED;
                if(p.gap<0||p.rows<0||p.cols<0||p.rows>50||p.cols>50||(p.cuts&&p.gap<10))
                    throw std::runtime_error("行列范围 0–50，裁切线需要至少 1 mm 间距");
            }
            state.choice=p;
            panel::finish(d,IDOK);
        }catch(const std::exception& e){
            if(state.diagnosticCase)panel::finish(d,IDCANCEL);
            else panel::notify(d,postal::wide(e.what()).c_str(),L"纸张定位",MB_ICONWARNING);
        }
        return TRUE;
    }else return FALSE;
    auto enabled=send(IDC_ANCHOR,CB_GETCURSEL)>0;
    for(int id:{IDC_PAPER,IDC_DX,IDC_DY})EnableWindow(GetDlgItem(d,id),enabled);
    return TRUE;
}

struct FillEditor {
    const postal::Form& form;
    postal::Values values;
    const std::wstring& data;
    std::vector<const postal::Json*> nodes;
    int active=-1;
    int initial=0;
    std::vector<postal::Values> batch{};
    bool back=false;
    int previewWidth=0;
    int numberIndex() const {
        for(size_t i=0;i<nodes.size();++i)
            if(!nodes[i]->value("postal_rule","").empty())return int(i);
        return -1;
    }
    void save(HWND d){
        if(active<0)return;
        const auto& n=*nodes.at(active);
        auto key=n.at("field").get<std::string>();
        std::string value;
        if(n.at("type")=="check"){
            if(IsDlgButtonChecked(d,IDC_FILL_CHECK)==BST_CHECKED)value="1";
        }else{
            auto edit=GetDlgItem(d,IDC_FILL_VALUE);
            int length=GetWindowTextLengthW(edit);
            std::wstring raw(length+1,0);
            raw.resize(GetWindowTextW(edit,raw.data(),length+1));
            auto rule=n.value("postal_rule","");
            if(values.count("__custom")&&!rule.empty()&&rule!="s8"&&rule!="s9"&&rule!="pb10")rule="custom";
            value=postal::postalNumber(rule,postal::utf8(raw));
            if(!value.empty() && n.contains("digit_pitch")){
                const auto count=n.value("cell_count",6u);
                auto valid=count==18?"0123456789Xx":"0123456789";
                if(value.size()!=count||value.find_first_not_of(valid)!=std::string::npos||value.substr(0,count-1).find_first_not_of("0123456789")!=std::string::npos)
                    throw std::runtime_error("请按提示输入完整的分格内容，或留空。");
            }
        }
        if(value.empty())values.erase(key);else values[key]=value;
    }
    void show(HWND d,int idx){
        active=idx;
        SendDlgItemMessageW(d,IDC_FILL_NAMES,LB_SETCURSEL,idx,0);
        const auto& n=*nodes.at(idx);
        auto key=n.at("field").get<std::string>();
        auto label=postal::wide(form.document.at("fields").at(key).get<std::string>());
        label=std::to_wstring(idx+1)+L" / "+std::to_wstring(nodes.size())+L"    "+label;
        SetDlgItemTextW(d,IDC_FILL_TITLE,label.c_str());
        const auto it=values.find(key);
        auto value=it==values.end()?std::string{}:it->second;
        bool box=n.at("type")=="check";
        ShowWindow(GetDlgItem(d,IDC_FILL_VALUE),box?SW_HIDE:SW_SHOW);
        ShowWindow(GetDlgItem(d,IDC_FILL_CHECK),box?SW_SHOW:SW_HIDE);
        CheckDlgButton(d,IDC_FILL_CHECK,value=="1"||value=="true"?BST_CHECKED:BST_UNCHECKED);
        SetDlgItemTextW(d,IDC_FILL_VALUE,postal::wide(value).c_str());
        std::wstring hint=L"未填写的项目将留空。请核对预览后再打印。";
        if(n.contains("digit_pitch")){
            hint=L"输入 "+std::to_wstring(n.value("cell_count",6))+L" 位，逐格打印。";
            if(n.value("cell_count",6)==18)hint+=L"允许末位 X。";
        }else if(key=="batch_code")hint=L"可选印制批号（如 XY12109 062 010628 / SY08013 144 010307 / XD11055  275  010603）。留空为纯色边条。";
        else if(key=="local_note"||key=="back_note")hint=L"固定图样无原生填写栏。可在预留空处套印简短标记，建议先核对位置。";
        if(n.at("type")=="barcode")hint=L"输入条码号码，应用后请核对预览。";
        const auto pRule=n.value("postal_rule","");
        if(pRule=="letter")hint=L"国内挂号信函：支持 XA–XZ 开头+8位流水+校验位+省码（如 XA/XB/XC/XD），或 59 开头 15 位数字。";
        else if(pRule=="print")hint=L"国内挂号印刷品：支持 SA–SZ 开头+8位流水+校验位+省码（常用 SA 营业、SB 大宗）。";
        else if(pRule=="cn04-s10")hint=L"国际挂号函件（UPU S10）：支持 RA–RZ 开头+8位流水+校验位+CN（常用 RR/RA/RC 等）。";
        const bool number=!n.value("postal_rule","").empty();
        const bool available=numberIndex()>=0;
        SetDlgItemTextW(d,1191,number?L"生成单号":available?L"转到单号栏":L"无单号规则");
        EnableWindow(GetDlgItem(d,1191),available);
        CheckDlgButton(d,1192,values.count("__custom")?BST_CHECKED:BST_UNCHECKED);
        if(n.at("type")=="datamatrix")hint=L"输入已取得的 S28 数据。生成符号不会签发邮资。";
        if(n.at("type")=="qr")hint=L"输入二维码内容，应用后请核对预览。";
        SetDlgItemTextW(d,IDC_FILL_HINT,hint.c_str());
        auto input=GetDlgItem(d,box?IDC_FILL_CHECK:IDC_FILL_VALUE);
        SetFocus(input);
        if(!box)SendMessageW(input,EM_SETSEL,0,-1);
    }
};
INT_PTR CALLBACK fillDialog(HWND d,UINT msg,WPARAM w,LPARAM l){
    auto state=reinterpret_cast<FillEditor*>(GetWindowLongPtrW(d,DWLP_USER));
    try{
        if(msg==WM_INITDIALOG){
            state=reinterpret_cast<FillEditor*>(l);
            SetWindowLongPtrW(d,DWLP_USER,l);
            for(auto n:state->nodes){
                auto name=postal::wide(state->form.document.at("fields").at(n->at("field").get<std::string>()).get<std::string>());
                SendDlgItemMessageW(d,IDC_FILL_NAMES,LB_ADDSTRING,0,reinterpret_cast<LPARAM>(name.c_str()));
            }
            if(state->form.previewSizeOnly()||state->form.document.at("id")=="hd-017")
                ShowWindow(GetDlgItem(d,IDC_FILL_EXTRA),SW_HIDE);
            state->show(d,state->initial);
            return FALSE;
        }
        if(state&&msg==WM_DRAWITEM&&w==1290){
            auto item=(DRAWITEMSTRUCT*)l;
            Graphics g(item->hDC);
            g.Clear(panel::dark?Color(0xff25272c):Color(0xfff4f6f8));
            g.SetSmoothingMode(SmoothingModeAntiAlias);
            auto& f=state->form;
            float width=float(item->rcItem.right),height=float(item->rcItem.bottom);
            roundFill(g,{0,0,width,height},12,panel::dark?Color(0xff65696f):Color(0xffe8eaec));
            float scale=(std::min)((width-14)/f.width(),(height-14)/f.height());
            g.TranslateTransform((width-f.width()*scale)/2,(height-f.height()*scale)/2);
            g.ScaleTransform(scale,scale);
            SolidBrush paper(Color::White);
            if(!f.artwork(false).drawPaper(g,f.width(),f.height(),paper))g.FillRectangle(&paper,0.f,0.f,f.width(),f.height());
            auto values=state->values;
            if(state->active>=0){
                auto& n=*state->nodes.at(state->active);
                wchar_t value[4096]{};GetDlgItemTextW(d,IDC_FILL_VALUE,value,4096);
                values[n.at("field").get<std::string>()]=n.at("type")=="check"?(IsDlgButtonChecked(d,IDC_FILL_CHECK)?"1":""):postal::utf8(value);
            }
            postal::PageRender p{};p.preview=true;p.mode=postal::PrintMode::Full;p.back=state->back;
            postal::renderForm(g,f,values,p);
            return TRUE;
        }
        if(!state||msg!=WM_COMMAND)return FALSE;
        if(GetDlgItem(d,1290))InvalidateRect(GetDlgItem(d,1290),nullptr,FALSE);
        switch(LOWORD(w)){
        case IDCANCEL: panel::finish(d,IDCANCEL);return TRUE;
        case IDOK: state->save(d);panel::finish(d,IDOK);return TRUE;
        case 1210:case 1212:case 1213:{
            state->save(d);
            const bool contacts=LOWORD(w)!=1210,loading=LOWORD(w)==1213;
            auto dir=state->data;
            if(contacts){
                dir+=L"\\AddressBook";
                if(!CreateDirectoryW(dir.c_str(),nullptr)&&GetLastError()!=ERROR_ALREADY_EXISTS)throw std::runtime_error("无法打开地址簿");
            }
            auto path=postal::chooseFormFile(d,!loading,L"JSON (*.json)\0*.json\0\0",L"json",dir);
            if(path.empty())return TRUE;
            if(loading){
                auto book=postal::Json::parse(postal::readAsset(path,2*1024*1024)).get<postal::Values>();
                int matched=0;
                for(auto& kv:book){
                    auto& fields=state->form.document.at("fields");
                    for(auto it=fields.begin();it!=fields.end();++it)
                        if(it.value()==kv.first){state->values[it.key()]=kv.second;++matched;}
                }
                if(!matched)throw std::invalid_argument("此联系人没有匹配的收寄件栏目");
                state->show(d,state->active);
            }else if(contacts){
                postal::Values book;
                for(auto& kv:state->values){
                    auto& fields=state->form.document.at("fields");
                    if(!fields.contains(kv.first))continue;
                    auto name=fields.at(kv.first).get<std::string>();
                    for(auto word:{"寄件人","收件人","发件人","收寄人","寄达地址","邮编","邮政编码","联系电话","收款人","汇款人"})
                        if(name.find(word)!=std::string::npos)book[name]=kv.second;
                }
                if(book.empty())throw std::invalid_argument("请先填写收寄件人、地址或电话");
                postal::writeFields(path,book);
            }else postal::writeFields(path,state->values);
            return TRUE;
        }
        case 1211:
            state->values.clear();state->batch.clear();state->show(d,0);
            SetDlgItemTextW(d,1215,L"已清空，取消可放弃更改");return TRUE;
        case 1214:{
            auto path=postal::chooseFormFile(d,false,L"UTF-8 CSV\0*.csv\0\0",L"csv",state->data);
            if(path.empty())return TRUE;
            auto rows=postal::csvValues(postal::readAsset(path,16*1024*1024),state->form);
            state->values=rows.front();state->batch=std::move(rows);state->show(d,0);
            SetDlgItemTextW(d,1215,(L"已导入 "+std::to_wstring(state->batch.size())+L" 条，预览首条。清空可退出批量。").c_str());
            return TRUE;
        }
        case 1192:
            if(IsDlgButtonChecked(d,1192)==BST_CHECKED)state->values["__custom"]="1";
            else state->values.erase("__custom");
            SetDlgItemTextW(d,IDC_FILL_HINT,L"前缀/流水/国码或省码，例如 RX/123/DE。仅用于自定义排版。");
            return TRUE;
        case 1191:{
            if(state->nodes.at(state->active)->value("postal_rule","").empty()){
                const int target=state->numberIndex();
                if(target>=0){state->save(d);state->show(d,target);}
                return TRUE;
            }
            const auto& node=*state->nodes.at(state->active);
            auto rule=node.value("postal_rule","");
            wchar_t buf[128]{};GetDlgItemTextW(d,IDC_FILL_VALUE,buf,128);
            auto input=postal::utf8(buf);
            if(state->values.count("__custom")&&rule!="s8"&&rule!="s9"&&rule!="pb10")rule="custom";
            if(input.empty()){
                if(rule=="s8"||rule=="s9"||rule=="pb10")
                    throw std::invalid_argument("请先输入分段数据或已签发号码，不自动分配业务号段");
                static unsigned seq = 0;
                if(rule=="plain"||rule=="appointment"){
                    const unsigned long long num = (static_cast<unsigned long long>(GetTickCount()) * 100ULL + (++seq % 100ULL)) % 10000000000ULL;
                    std::string ten = std::to_string(num);
                    ten.insert(0, 10 - ten.size(), '0');
                    input = postal::completeDomestic13((rule=="plain"?"70":"88") + ten, "mod10-31");
                }else{
                    auto start=std::to_string(100000000+(GetTickCount()+seq++)%100000000).substr(1);
                    const auto fid=state->form.document.value("id","");
                    auto prefix=fid=="hd-322"?"XB":fid=="hd-323"?"SB":rule=="ems"?"EE":rule=="insured"?"VV":rule=="print"?"SA":rule=="parcel"?"PA":rule=="letter"?"XA":"RR";
                    input=prefix+start+((rule=="print"||rule=="letter"||rule=="parcel")?"11":"CN");
                }
            }
            auto code=postal::postalNumber(rule,input);
            SetDlgItemTextW(d,IDC_FILL_VALUE,postal::wide(code).c_str());
            SetDlgItemTextW(d,IDC_FILL_HINT,L"校验完成。自动生成的示例号仅用于排版，正式交寄请使用已分配号码。");
            return TRUE;
        }
        case IDC_FILL_EXTRA:state->save(d);panel::finish(d,IDC_FILL_EXTRA);return TRUE;
        case IDC_FILL_IMPORT:{
            const auto path=postal::chooseFormFile(d,false,L"填单数据 (*.json)\0*.json\0\0",L"json",state->data);
            if(!path.empty()){
                state->values=postal::loadValues(path);state->batch.clear();SetDlgItemTextW(d,1215,L"");
                state->show(d,state->active);
            }
            return TRUE;
        }
        case 1291:{
            HWND preview=GetDlgItem(d,1290);
            RECT bounds{},paper{};
            GetWindowRect(d,&bounds);GetWindowRect(preview,&paper);
            if(!state->previewWidth)state->previewWidth=bounds.right-bounds.left;
            bool collapse=IsWindowVisible(preview);
            int width=collapse?paper.left-bounds.left:state->previewWidth;
            SetWindowPos(d,nullptr,bounds.right-width,bounds.top,width,bounds.bottom-bounds.top,SWP_NOZORDER|SWP_NOACTIVATE);
            panel::follow(GetWindow(d,GW_OWNER));
            ShowWindow(preview,collapse?SW_HIDE:SW_SHOW);
            SetDlgItemTextW(d,1291,collapse?L"展开预览":L"收起预览");
            return TRUE;
        }
        case IDC_FILL_NAMES:
            if(HIWORD(w)!=LBN_SELCHANGE)return FALSE;
            state->save(d);
            state->show(d,static_cast<int>(SendDlgItemMessageW(d,IDC_FILL_NAMES,LB_GETCURSEL,0,0)));
            return TRUE;
        case IDC_FILL_NEXT:
            state->save(d);
            state->show(d,(state->active+1)%state->nodes.size());
            return TRUE;
        }
    }catch(const std::exception& e){
        if(state)SendDlgItemMessageW(d,IDC_FILL_NAMES,LB_SETCURSEL,state->active,0);
        panel::notify(d,postal::wide(e.what()).c_str(),L"填写单据",MB_ICONWARNING);
    }catch(...){panel::notify(d,L"读取失败，请检查文件。",L"填写单据",MB_ICONWARNING);}
    return FALSE;
}

namespace {
struct StampDraft {std::wstring path;std::string sketch;postal::Design design{};std::vector<PointF> strokes{};};
thread_local StampDraft draft;
#include "studio031.inc"
thread_local std::vector<std::pair<int,std::wstring>> stampLayers;
int selectedStyle031(HWND d){
    int i=int(SendDlgItemMessageW(d,IDC_MARK_STYLE,CB_GETCURSEL,0,0));
    return i==0?int(postal::PostmarkStyle::Custom):i>int(postal::PostmarkStyle::Custom)?i:i-1;
}
void extraControls(HWND d,postal::PostmarkStyle style){
    using S=postal::PostmarkStyle;
    bool bilingual=style==S::Acceptance||style==S::Delivery||style==S::Temporary||style==S::Waves;
    bool art=(style>=S::Loulan && style<=S::Taiwan)||style==S::Custom;
    for(int id:{1180,1181,1182})ShowWindow(GetDlgItem(d,id),bilingual?SW_SHOW:SW_HIDE);
    for(int id:{1184,1185,1186})ShowWindow(GetDlgItem(d,id),art?SW_SHOW:SW_HIDE);
    for(int id:{1321,1322})ShowWindow(GetDlgItem(d,id),art?SW_HIDE:SW_SHOW);
    for(int id=1300;id<=1313;++id)ShowWindow(GetDlgItem(d,id),art?SW_SHOW:SW_HIDE);
    for(int i=1330;i<=1336;i++)ShowWindow(GetDlgItem(d,i),art?SW_SHOW:SW_HIDE);
    ShowWindow(GetDlgItem(d,1169),art?SW_HIDE:SW_SHOW);
    bool active=bilingual && SendDlgItemMessageW(d,1180,CB_GETCURSEL,0,0)>0;
    for(int id:{1181,1182})EnableWindow(GetDlgItem(d,id),active);

    if(bilingual)EnableWindow(GetDlgItem(d,IDC_MARK_SIZE),style!=S::Waves);
    SetDlgItemTextW(d,1183,art?L"载入线稿或自绘图案后可缩放、旋转和调整墨色。":
        bilingual?L"选择当地文字后输入局所简称对应译名，建议用 30 mm 日戳。蒙文竖排，维、哈、柯文从右向左。位置请按实物核对。":
        L"双语日戳请选普通收寄、投递、临时邮局或水波纹。图片转线稿请选文化戳或纪念戳。");
}
void readExtra(HWND d,postal::Postmark& m){
    using S=postal::PostmarkStyle;
    m.sketch=m.style>=S::Loulan&&m.style<=S::Taiwan?draft.sketch:std::string{};
    m.design={};
    if(((m.style>=S::Loulan&&m.style<=S::Taiwan)||m.style==S::Custom) && draft.design.art){
        auto& a=draft.design;
        bool tint=IsDlgButtonChecked(d,1302)==BST_CHECKED;
        int rgb=SendDlgItemMessageW(d,IDC_MARK_INK,CB_GETCURSEL,0,0)==2||
            (SendDlgItemMessageW(d,IDC_MARK_INK,CB_GETCURSEL,0,0)==0&&m.style==S::Taiwan)?0xc8102e:0x111111;
        wchar_t hex[12]{};GetDlgItemTextW(d,1313,hex,12);
        if(wcslen(hex)==6 && wcsspn(hex,L"abcdefABCDEF0123456789")==6)rgb=int(wcstol(hex,nullptr,16));
        if(a.tint!=tint||(tint&&a.rgb!=rgb)){
            a.art=postal::stampArt(a.content,tint?rgb:-1);a.rgb=rgb;a.tint=tint;
        }
        m.design=a;
        m.design.mask=int(SendDlgItemMessageW(d,1336,CB_GETCURSEL,0,0));
        m.design.whole=IsDlgButtonChecked(d,1301)==BST_CHECKED;
        int* props[]={&m.design.width,&m.design.zoom,&m.design.rotation,&m.design.dx,&m.design.dy};
        for(int i=0;i<5;++i)*props[i]=int(GetDlgItemInt(d,1305+i,nullptr,TRUE));
    }
    m.script=m.placement=0;m.local.clear();
    if(m.style==S::Acceptance||m.style==S::Delivery||m.style==S::Temporary||m.style==S::Waves){
        m.script=int(SendDlgItemMessageW(d,1180,CB_GETCURSEL,0,0));
        if(m.script>0){
            m.placement=int(SendDlgItemMessageW(d,1181,CB_GETCURSEL,0,0));
            wchar_t buf[64]{};GetDlgItemTextW(d,1182,buf,64);m.local=buf;
        }
    }
}
}
struct StampDefaults {std::wstring region,office,sequence;};
static StampDefaults lastStamp[2]={{L"北京",L"学院路",L"1"},{L"中国",L"BEIJING",L"1"}};
void postmarkControls(HWND dialog, postal::PostmarkStyle style,bool changed=false) {
    struct Refresh { HWND d; ~Refresh(){InvalidateRect(GetDlgItem(d,1165),nullptr,TRUE);} } refresh{dialog};
    using postal::PostmarkStyle;
    auto ink=GetDlgItem(dialog,IDC_MARK_INK);
    if(style>=PostmarkStyle::Letter && SendMessageW(ink,CB_GETCOUNT,0,0)==3)SendMessageW(ink,CB_ADDSTRING,0,(LPARAM)L"蓝色");
    if(style<PostmarkStyle::Letter && SendMessageW(ink,CB_GETCOUNT,0,0)>3){
        if(SendMessageW(ink,CB_GETCURSEL,0,0)==3)SendMessageW(ink,CB_SETCURSEL,0,0);
        SendMessageW(ink,CB_DELETESTRING,3,0);
    }
    const auto p=postal::stampPlate(style);
    extraControls(dialog,style);
    const bool due=style==PostmarkStyle::Due;
    SetDlgItemTextW(dialog,1160,p?L"上部文字":L"行政区划");
    SetDlgItemTextW(dialog,1161,p?(p->third?L"日期文字":L"下部文字"):L"机构简称");
    SetDlgItemTextW(dialog,1162,p?L"地名机构":L"日戳序号");
    ShowWindow(GetDlgItem(dialog,1198),!p&&style!=PostmarkStyle::Machine?SW_SHOW:SW_HIDE);
    bool ethnic=style==PostmarkStyle::Hohhot;
    ShowWindow(GetDlgItem(dialog,1168),ethnic?SW_SHOW:SW_HIDE);
    ShowWindow(GetDlgItem(dialog,IDC_MARK_DATE),ethnic?SW_HIDE:SW_SHOW);
    bool paid=style==PostmarkStyle::Prepaid;
    for(int id:{1170,1171,1172})ShowWindow(GetDlgItem(dialog,id),paid?SW_SHOW:SW_HIDE);
    ShowWindow(GetDlgItem(dialog,1169),paid||(style>=PostmarkStyle::Loulan&&style<=PostmarkStyle::Taiwan)||style==PostmarkStyle::Custom?SW_HIDE:SW_SHOW);
    SetDlgItemTextW(dialog,1169,ethnic?L"蒙文留空保留原图，输入传统蒙文后按整词竖排。":L"确认后在纸面按住拖动。再次打开可换字，留在原位。");
    bool foreign=style==PostmarkStyle::ForeignDue;
    SetDlgItemTextW(dialog,1163,ethnic?L"蒙文竖排":paid?L"登记号码":L"日期时间");
    // Validate after entry. EDIT limits can silently truncate a pasted name.
    if(ethnic)SetDlgItemTextW(dialog,1169,L"留空保留原稿，蒙文最长 24 个字符，整词竖排。");
    if(paid)SetDlgItemTextW(dialog,1170,L"徽旁中英文");
    if(paid||foreign){
        SetDlgItemTextW(dialog,1161,L"下部文字");
        SetDlgItemTextW(dialog,1162,paid?L"竖排文字":L"左侧文字");
    }
    EnableWindow(GetDlgItem(dialog,IDC_MARK_DATE),!p||paid);
    if(changed && paid)SetDlgItemTextW(dialog,IDC_MARK_DATE,L"");
    ShowWindow(GetDlgItem(dialog,IDC_MARK_SIZE),p?SW_HIDE:SW_SHOW);
    if(p){
        EnableWindow(GetDlgItem(dialog,IDC_MARK_REGION),style<PostmarkStyle::Rice||style==PostmarkStyle::Custom);
        EnableWindow(GetDlgItem(dialog,IDC_MARK_OFFICE),style<PostmarkStyle::Rice||style==PostmarkStyle::Custom);
        EnableWindow(GetDlgItem(dialog,IDC_MARK_SEQUENCE),due||p->third);
        if(changed){
            SetDlgItemTextW(dialog,IDC_MARK_REGION,p->first);
            SetDlgItemTextW(dialog,IDC_MARK_OFFICE,p->second);
            SetDlgItemTextW(dialog,IDC_MARK_SEQUENCE,p->third?p->third:L"");
        }
        return;
    }
    if(changed){
        auto& prior=*reinterpret_cast<postal::Postmark*>(GetWindowLongPtrW(dialog,DWLP_USER));
        if(prior.style==PostmarkStyle::Prepaid || prior.date.empty()){
            SYSTEMTIME now{};GetLocalTime(&now);
            wchar_t date[32]{};
            swprintf_s(date,L"%04u.%02u.%02u.%02u",now.wYear,now.wMonth,now.wDay,now.wHour);
            SetDlgItemTextW(dialog,IDC_MARK_DATE,date);
        }else SetDlgItemTextW(dialog,IDC_MARK_DATE,prior.date.c_str());
        const auto& def=lastStamp[style==PostmarkStyle::Exchange];
        bool reset=postal::stampPlate(prior.style)||prior.office.empty()||((prior.style==PostmarkStyle::Exchange)!=(style==PostmarkStyle::Exchange));
        SetDlgItemTextW(dialog,IDC_MARK_REGION,style==PostmarkStyle::Exchange?L"中国":reset?def.region.c_str():prior.region.c_str());
        SetDlgItemTextW(dialog,IDC_MARK_OFFICE,reset?def.office.c_str():prior.office.c_str());
        SetDlgItemTextW(dialog,IDC_MARK_SEQUENCE,reset?def.sequence.c_str():prior.sequence.c_str());
    }
    const bool machine = style == PostmarkStyle::Machine;
    const bool exchange = style == PostmarkStyle::Exchange;
    const bool fixedSize = machine || exchange || style == PostmarkStyle::Waves;
    if (fixedSize) SendDlgItemMessageW(dialog, IDC_MARK_SIZE, CB_SETCURSEL, machine ? 0 : 1, 0);
    EnableWindow(GetDlgItem(dialog, IDC_MARK_SIZE), !fixedSize);
    extraControls(dialog,style);
    EnableWindow(GetDlgItem(dialog, IDC_MARK_REGION), !machine);
    EnableWindow(GetDlgItem(dialog, IDC_MARK_OFFICE), !machine);
    EnableWindow(GetDlgItem(dialog, IDC_MARK_SEQUENCE), !machine);
}

INT_PTR CALLBACK postmarkDialog(HWND dialog, UINT message, WPARAM wParam, LPARAM lParam) {
    using postal::Postmark;
    using postal::PostmarkStyle;
    if (message == WM_INITDIALOG) {
        SetWindowLongPtrW(dialog, DWLP_USER, lParam);
        const auto& mark = *reinterpret_cast<Postmark*>(lParam);
        for (const auto* item : {L"自定义图案印章 · PNG / SVG / 照片",L"普通收寄 · 黑", L"普通投递 · 红", L"国际邮件互换局 · 黑",
                                 L"临时邮局 · 黑", L"水波纹 · 红", L"邮资机日期戳 · 红",
                                 L"三角戳 · 义务兵免费信件",L"欠资应收戳",L"空运水陆路 · SAL",L"保价 · Insured",L"船上交寄 · Ships",L"进口欠资应收戳",
                                 L"文化戳 · 楼兰故城",L"文化戳 · 大雁塔",L"文化戳 · 高台民屋",L"纪念戳 · 国家考古遗址公园",L"纪念戳 · 台湾光复纪念日",L"日戳 · 呼和浩特",
                                 L"北京 · 学院路",L"山东泗水 · 泉林",L"中国 · 北京互换局",L"北京 · 水鼠峪（临）",
                                 L"内部处理 · 北京封发",L"内部处理 · 合肥转运",L"航空戳 · By Airmail",L"蓝底航空签",L"邮1126 · 总付邮费",L"纪念戳 · 杂交水稻五十周年",L"纪念戳 · 龙年贺岁",L"纪念戳 · 中国现代文学家",L"纪念戳 · 中山大学百年",L"纪念戳 · 亚洲国际集邮展览",L"业务副戳 · 信函",L"业务副戳 · 印刷品",L"业务副戳 · 小包",L"业务副戳 · 盲人邮件",L"业务副戳 · 已验视",L"业务副戳 · 回执",L"业务副戳 · 挂号",L"业务副戳 · 保价",L"业务副戳 · 航空",L"业务副戳 · 已提示用户保价",L"业务副戳 · 用户自愿不保价",L"业务副戳 · 自贴票",L"业务副戳 · 邮资已付 T.P.",L"业务副戳 · 印刷品 (英)",L"业务副戳 · 盲人读物 (法)",L"业务副戳 · 水陆路 Surface",L"业务副戳 · 国际回执 A.R.",L"业务副戳 · 邮政公事",L"业务副戳 · 存局候领",L"业务副戳 · 退回 Retour",L"业务副戳 · 仅供查询使用",L"业务副戳 · 已安检",L"业务副戳 · 红杯 (易碎)",L"业务副戳 · 信箱开出"})
            SendDlgItemMessageW(dialog, IDC_MARK_STYLE, CB_ADDSTRING, 0, reinterpret_cast<LPARAM>(item));
        for (const auto* size : {L"Ø25 mm", L"Ø30 mm"})
            SendDlgItemMessageW(dialog, IDC_MARK_SIZE, CB_ADDSTRING, 0, reinterpret_cast<LPARAM>(size));
        for (const auto* ink : {L"按标准用途",L"黑色",L"红色"})
            SendDlgItemMessageW(dialog,IDC_MARK_INK,CB_ADDSTRING,0,reinterpret_cast<LPARAM>(ink));
        SendDlgItemMessageW(dialog,IDC_MARK_INK,CB_SETCURSEL,static_cast<WPARAM>(mark.ink),0);
        SendDlgItemMessageW(dialog, IDC_MARK_STYLE, CB_SETCURSEL, mark.style==PostmarkStyle::Custom?0:int(mark.style)+(mark.style<PostmarkStyle::Custom), 0);
        SendDlgItemMessageW(dialog, IDC_MARK_SIZE, CB_SETCURSEL, mark.diameter == 30 ? 1 : 0, 0);
        SetDlgItemTextW(dialog, IDC_MARK_REGION, mark.region.c_str());
        SetDlgItemTextW(dialog, IDC_MARK_OFFICE, mark.office.c_str());
        SetDlgItemTextW(dialog, IDC_MARK_SEQUENCE, mark.sequence.c_str());
        SetDlgItemTextW(dialog, IDC_MARK_DATE, mark.date.c_str());
        SetDlgItemTextW(dialog,1171,mark.brand.empty()?L"中国邮政":mark.brand.c_str());
        SetDlgItemTextW(dialog,1172,mark.latinBrand.empty()?L"CHINA POST":mark.latinBrand.c_str());
        SetDlgItemTextW(dialog,1168,mark.mongolian.c_str());
        CheckDlgButton(dialog,1198,mark.waist);
        for(auto& item:stampLayers)
            SendDlgItemMessageW(dialog,1320,CB_ADDSTRING,0,(LPARAM)item.second.c_str());
        SendDlgItemMessageW(dialog,1320,CB_SETCURSEL,0,0);
        draft={L"",mark.sketch,mark.design};studio={};
        if(!draft.sketch.empty()&&!draft.design.art){
            const int n=draft.sketch.size()==224*224/4?224:512;
            if(draft.sketch.size()==size_t(n*n/4)){
                std::string svg="<svg width=\""+std::to_string(n)+"\" height=\""+std::to_string(n)+"\"><path d=\"";
                for(int y=0;y<n;y++){
                    int first=-1;
                    for(int x=0;x<=n;x++){
                        char b=x<n?draft.sketch[(y*n+x)/4]:'0';
                        if((b<='9'?b-'0':b-'a'+10)&(1<<(x%4))){if(first<0)first=x;}
                        else if(first>=0){
                            svg+="M"+std::to_string(first)+" "+std::to_string(y)+"h"+std::to_string(x-first)+"v1H"+std::to_string(first)+"Z";first=-1;
                        }
                    }
                }
                try{
                    auto data=postal::encodeAsset(svg+"\"/></svg>");
                    draft.design.art=postal::stampArt(data,-1);draft.design.content=data;draft.sketch.clear();
                }catch(...){SetDlgItemTextW(dialog,1183,L"保留旧版线稿");}
            }
        }
        studio.base=(WNDPROC)SetWindowLongPtrW(GetDlgItem(dialog,1165),GWLP_WNDPROC,(LONG_PTR)moveDesign);
        const auto& a=mark.design;
        for(auto text:{L"内圆",L"内椭圆",L"内方形"})SendDlgItemMessageW(dialog,1336,CB_ADDSTRING,0,(LPARAM)text);
        SendDlgItemMessageW(dialog,1336,CB_SETCURSEL,a.mask,0);
        CheckDlgButton(dialog,1301,a.whole);CheckDlgButton(dialog,1302,a.tint);
        int props[]={a.width,a.zoom,a.rotation,a.dx,a.dy,0,0};
        for(int i=0;i<7;i++)SetDlgItemInt(dialog,1305+i,props[i],TRUE);
        if(a.tint&&a.rgb>=0){wchar_t hex[10]{};swprintf_s(hex,L"%06X",a.rgb);SetDlgItemTextW(dialog,1313,hex);}
        SendDlgItemMessageW(dialog,1315,TBM_SETRANGE,TRUE,MAKELONG(20,300));
        SendDlgItemMessageW(dialog,1315,TBM_SETPOS,TRUE,100);
        for(auto v:{L"仅中文",L"传统蒙文",L"藏文",L"维吾尔文",L"哈萨克文",L"柯尔克孜文",L"朝鲜文",L"彝文",L"壮文",L"傣文（德宏）",L"新傣文",L"其他横排"})
            SendDlgItemMessageW(dialog,1180,CB_ADDSTRING,0,(LPARAM)v);
        for(auto v:{L"左下",L"右下",L"下部居中"})SendDlgItemMessageW(dialog,1181,CB_ADDSTRING,0,(LPARAM)v);
        for(auto v:{L"高反差黑白",L"主体勾线",L"灰度去白",L"雕版网点",L"铜版雕线"})SendDlgItemMessageW(dialog,1185,CB_ADDSTRING,0,(LPARAM)v);
        SendDlgItemMessageW(dialog,1180,CB_SETCURSEL,mark.script,0);
        SendDlgItemMessageW(dialog,1181,CB_SETCURSEL,mark.placement,0);
        SendDlgItemMessageW(dialog,1185,CB_SETCURSEL,1,0);
        SendDlgItemMessageW(dialog,1330,TBM_SETRANGE,TRUE,MAKELONG(0,100));
        SendDlgItemMessageW(dialog,1330,TBM_SETPOS,TRUE,40);
        SetDlgItemTextW(dialog,1182,mark.local.c_str());
        SetDlgItemInt(dialog,1167,mark.percent,FALSE);
        postmarkControls(dialog, mark.style,mark.style<=PostmarkStyle::Machine&&mark.office.empty());
        SendDlgItemMessageW(dialog,IDC_MARK_INK,CB_SETCURSEL,int(mark.ink),0);
        InvalidateRect(GetDlgItem(dialog,1165),nullptr,TRUE);
        return TRUE;
    }
    if(message==WM_MOUSEWHEEL&&draft.design.art&&IsWindowVisible(GetDlgItem(dialog,1306))){SendDlgItemMessageW(dialog,1165,message,wParam,lParam);return TRUE;}
    if(message==WM_HSCROLL){if((HWND)lParam==GetDlgItem(dialog,1330)&&!draft.path.empty())SetTimer(dialog,1300,150,nullptr);InvalidateRect(GetDlgItem(dialog,1165),nullptr,TRUE);return TRUE;}
    if(message==WM_TIMER&&wParam==1300){KillTimer(dialog,1300);SendMessageW(dialog,WM_COMMAND,MAKEWPARAM(1185,CBN_SELCHANGE),0);return TRUE;}
    if(message==WM_DRAWITEM && wParam==1165){
        const auto& di=*reinterpret_cast<DRAWITEMSTRUCT*>(lParam);
        Graphics g(di.hDC);g.Clear(panel::dark?Color(0xff25272c):Color(0xfff4f6f8));g.SetSmoothingMode(SmoothingModeAntiAlias);
        roundFill(g,{0,0,float(di.rcItem.right),float(di.rcItem.bottom)},12,panel::dark?Color(0xff969ca2):Color(0xffe9edf0));
        SolidBrush dot(Color(32,60,70,80));
        for(int y=14;y<di.rcItem.bottom-8;y+=14)for(int x=14;x<di.rcItem.right-8;x+=14)g.FillEllipse(&dot,x,y,1,1);
        auto read=[&](int id){wchar_t buf[96]{};GetDlgItemTextW(dialog,id,buf,96);return std::wstring(buf);};
        Postmark mark;
        mark.style=PostmarkStyle(selectedStyle031(dialog));
        mark.ink=postal::PostmarkInk(SendDlgItemMessageW(dialog,IDC_MARK_INK,CB_GETCURSEL,0,0));
        if(mark.style==PostmarkStyle::Prepaid){mark.brand=read(1171);mark.latinBrand=read(1172);}
        mark.waist=IsDlgButtonChecked(dialog,1198)==BST_CHECKED;
        readExtra(dialog,mark);
        if(mark.style==PostmarkStyle::Hohhot)mark.mongolian=read(1168);else mark.mongolian.clear();
        mark.percent=GetDlgItemInt(dialog,1167,nullptr,FALSE);
        mark.region=read(IDC_MARK_REGION);mark.office=read(IDC_MARK_OFFICE);
        mark.sequence=read(IDC_MARK_SEQUENCE);mark.date=read(IDC_MARK_DATE);
        mark.diameter=SendDlgItemMessageW(dialog,IDC_MARK_SIZE,CB_GETCURSEL,0,0)==1?30.f:25.f;
        if(mark.style==PostmarkStyle::Machine && mark.date.size()==13)mark.date.resize(10);
        bool example=false;
        mark.percent=std::clamp(mark.percent,20u,200u);
        if(mark.style<PostmarkStyle::Machine){
            const auto& def=lastStamp[mark.style==PostmarkStyle::Exchange];
            if(mark.region.empty()){mark.region=def.region;mark.ghostUpper=true;}
            if(mark.office.empty()){mark.office=def.office;mark.ghostLower=true;}
            example=mark.ghostUpper||mark.ghostLower;
        }
        if(mark.style<=PostmarkStyle::Machine && mark.date.empty()){
            SYSTEMTIME t{};GetLocalTime(&t);wchar_t date[32]{};
            swprintf_s(date,L"%04u.%02u.%02u.%02u",t.wYear,t.wMonth,t.wDay,t.wHour);
            mark.date=date;if(mark.style==PostmarkStyle::Machine)mark.date.resize(10);
            example=true;
        }
        if(mark.style!=PostmarkStyle::Custom||mark.design.art){
            auto b=postal::postmarkBounds(mark);
            const float w=float(di.rcItem.right),h=float(di.rcItem.bottom);
            float z=.0086f*SendDlgItemMessageW(dialog,1315,TBM_GETPOS,0,0)*(std::min)(w/b.Width,h/b.Height);
            if(mark.design.art){
                auto& a=mark.design;
                float r=(std::min)(b.Width,b.Height)*50.f/mark.percent;
                if(a.whole)z=.0086f*SendDlgItemMessageW(dialog,1315,TBM_GETPOS,0,0)*(std::min)(w/a.width,h*a.art->aspect()/a.width);
                studio.pixels=z*mark.percent*.01f;
                studio.cx=w/2+studio.pixels*a.dx*.1f;studio.cy=h/2+studio.pixels*(a.dy*.1f-(a.whole?0.f:r*.075f));
                studio.side=studio.pixels*(a.whole?a.width:r*.95f)*a.zoom*.01f;
                if(a.whole)b=RectF(-a.width*.5f,-a.width*.5f,float(a.width),float(a.width));
            }
            g.TranslateTransform(w/2-z*(b.X+b.Width/2),h/2-z*(b.Y+b.Height/2));g.ScaleTransform(z,z);
            postal::drawPostmark(g,mark);
            wchar_t info[80]{};swprintf_s(info,L"%.1f × %.1f mm",b.Width,b.Height);
            SetDlgItemTextW(dialog,1166,example?L"请补充区划与机构简称（示意预览）":info);
        }else SetDlgItemTextW(dialog,1166,L"请导入自绘图案");
        return TRUE;
    }
    if (message != WM_COMMAND) return FALSE;
    if(HIWORD(wParam)==EN_CHANGE || HIWORD(wParam)==CBN_SELCHANGE)InvalidateRect(GetDlgItem(dialog,1165),nullptr,FALSE);
    const auto id = LOWORD(wParam);
    if(id>=1331&&id<=1334){
        if(id==1334){
            if(!studio.undo.empty()){
                draft.strokes.resize((std::min)(studio.undo.back(),draft.strokes.size()));studio.undo.pop_back();
                if(!draft.path.empty())SetTimer(dialog,1300,1,nullptr);
            }
        }else studio.tool=id-1331;
        SetDlgItemTextW(dialog,1183,studio.tool?(draft.path.empty()?L"画笔适用于照片制戳。":studio.tool==1?L"按住左键擦除背景":L"涂抹保留主体，取消该处背景抑制"):L"拖动平移 · 滚轮缩放 · Shift + 滚轮旋转");return TRUE;
    }
    if(id==1198)InvalidateRect(GetDlgItem(dialog,1165),nullptr,FALSE);
    if(id==1180&&HIWORD(wParam)==CBN_SELCHANGE){
        auto lang=SendDlgItemMessageW(dialog,1180,CB_GETCURSEL,0,0);
        SendDlgItemMessageW(dialog,1181,CB_SETCURSEL,lang==1?0:2,0);
        auto field=GetDlgItem(dialog,1182);
        auto ex=GetWindowLongPtrW(field,GWL_EXSTYLE)&~WS_EX_RTLREADING;
        SetWindowLongPtrW(field,GWL_EXSTYLE,lang>=3&&lang<=5?ex|WS_EX_RTLREADING:ex);
        extraControls(dialog,PostmarkStyle(selectedStyle031(dialog)));
        return TRUE;
    }
    if(id==1320&&HIWORD(wParam)==CBN_SELCHANGE){
        auto sel=SendDlgItemMessageW(dialog,1320,CB_GETCURSEL,0,0);
        if(sel>0&&size_t(sel)<stampLayers.size())panel::finish(dialog,3000+stampLayers[sel].first);
        return TRUE;
    }
    if(id==1321||id==1322){
        SendDlgItemMessageW(dialog,IDC_MARK_STYLE,CB_SETCURSEL,0,0);
        postmarkControls(dialog,PostmarkStyle::Custom,true);
        CheckDlgButton(dialog,1301,id==1321);
        SendMessageW(dialog,WM_COMMAND,id==1321?1300:1184,0);return TRUE;
    }
    if(id==1301||id==1302||id==1336)InvalidateRect(GetDlgItem(dialog,1165),nullptr,TRUE);
    if((id==1310||id==1311||id==1303)&&!draft.path.empty())SetTimer(dialog,1300,180,nullptr);
    if(id==1184||id==1300||id==1186||(id==1185&&HIWORD(wParam)==CBN_SELCHANGE)){
        try{
            if(id==1186){KillTimer(dialog,1300);draft={};studio.undo.clear();}
            else{
                std::wstring path=draft.path;
                if(id==1184||id==1300){
                    wchar_t file[MAX_PATH]{};
                    OPENFILENAMEW of{};of.lStructSize=sizeof(of);of.hwndOwner=dialog;
                    of.lpstrFile=file;of.nMaxFile=MAX_PATH;
                    of.lpstrFilter=id==1300?L"透明 PNG / 轮廓 SVG\0*.png;*.svg\0":L"图片文件\0*.jpg;*.jpeg;*.png;*.bmp;*.tif;*.tiff\0";
                    of.Flags=OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR;
                    if(!GetOpenFileNameW(&of))return TRUE;
                    path=file;draft.strokes.clear();studio.undo.clear();studio.tool=0;
                }
                if(path.empty())return TRUE;
                int mode=int(SendDlgItemMessageW(dialog,1185,CB_GETCURSEL,0,0));
                int bias=std::clamp(int(GetDlgItemInt(dialog,1310,nullptr,TRUE)),-100,100);
                bool invert=IsDlgButtonChecked(dialog,1303)!=0;
                postal::Design a;
                if(id==1300){
                    auto raw=postal::readAsset(path,6000000);
                    a.content=raw.compare(0,4,"\x89PNG")==0?postal::trimPNG(path.c_str()):postal::encodeAsset(raw);
                }
                else if(mode==2)a.content=postal::greyDesign(path.c_str(),bias,invert);
                else{
                    int thick=std::clamp(int(GetDlgItemInt(dialog,1311,nullptr,TRUE)),-3,3);
                    a.content=postal::photoPlate(path.c_str(),mode,bias,thick,invert,int(SendDlgItemMessageW(dialog,1330,TBM_GETPOS,0,0)),draft.strokes,&studio.crop);
                }
                a.art=postal::stampArt(a.content,-1);
                draft.path=id==1300?L"":path;draft.design=a;draft.sketch.clear();
                if(id!=1300)CheckDlgButton(dialog,1302,BST_CHECKED);
                SetDlgItemTextW(dialog,1183,L"勾选独立印章可去掉外框。中心图案按安全区裁切。");
            }
            InvalidateRect(GetDlgItem(dialog,1165),nullptr,TRUE);
        }catch(const std::exception& error){SetDlgItemTextW(dialog,1183,postal::wide(error.what()).c_str());}
        return TRUE;
    }
    if (id == IDC_MARK_STYLE && HIWORD(wParam) == CBN_SELCHANGE) {
        postmarkControls(dialog, static_cast<PostmarkStyle>(selectedStyle031(dialog)),true);
        return TRUE;
    }
    if (id == IDOK || id==IDC_MARK_ADD) {
        const auto read = [&](int control) {
            wchar_t value[96]{};
            GetDlgItemTextW(dialog, control, value, 96);
            return std::wstring(value);
        };
        auto& destination = *reinterpret_cast<Postmark*>(GetWindowLongPtrW(dialog, DWLP_USER));
        auto mark = destination;
        mark.style = static_cast<PostmarkStyle>(selectedStyle031(dialog));
        mark.diameter = SendDlgItemMessageW(dialog, IDC_MARK_SIZE, CB_GETCURSEL, 0, 0) == 1 ? 30.0f : 25.0f;
        if(mark.style==PostmarkStyle::Prepaid){mark.brand=read(1171);mark.latinBrand=read(1172);}
        mark.waist=IsDlgButtonChecked(dialog,1198)==BST_CHECKED;
        readExtra(dialog,mark);
        if(mark.style==PostmarkStyle::Hohhot)mark.mongolian=read(1168);else mark.mongolian.clear();
        mark.percent=GetDlgItemInt(dialog,1167,nullptr,FALSE);
        if(mark.mongolian.size()>24 || (mark.style==PostmarkStyle::Prepaid &&
            (mark.brand.size()>8 || mark.latinBrand.size()>20))){
            panel::notify(dialog,L"文字过长，已保留输入。蒙文最多 24 个字符，徽旁中文最多 8 字、英文最多 20 个字符。",L"印章",MB_OK|MB_ICONWARNING);
            return TRUE;
        }
        if(mark.percent<20 || mark.percent>200){
            panel::notify(dialog,L"印章缩放范围为 20% 到 200%。",L"印章",MB_OK);return TRUE;
        }
        mark.region = read(IDC_MARK_REGION);
        mark.office = read(IDC_MARK_OFFICE);
        mark.sequence = read(IDC_MARK_SEQUENCE);
        mark.date = read(IDC_MARK_DATE);
        mark.ink=static_cast<postal::PostmarkInk>(SendDlgItemMessageW(dialog,IDC_MARK_INK,CB_GETCURSEL,0,0));
        if (mark.style == PostmarkStyle::Machine && mark.date.size() == 13) mark.date.resize(10);
        if (!postal::validPostmark(mark)) {
            panel::notify(dialog, mark.script?L"请核对日期、局所简称、当地文字（1–32 字符）及系统对应语言字体。":mark.style==PostmarkStyle::Hohhot?L"请检查蒙文、字数及 Mongolian Baiti 字体。蒙文留空可恢复原稿。":postal::stampPlate(mark.style)?L"请填写上下两栏。三角戳星内文字和纪念戳地名最多两个字。":L"请核对机构简称、序号及 YYYY.MM.DD.HH 格式。互换局使用连续大写拼音，邮资机日期只填到日。",
                        L"日戳参数", MB_OK | MB_ICONWARNING);
            return TRUE;
        }
        if(mark.style<PostmarkStyle::Machine)lastStamp[mark.style==PostmarkStyle::Exchange]={mark.region,mark.office,mark.sequence};
        destination = std::move(mark);
    } else if (id != IDCANCEL && id != IDC_MARK_REMOVE) return FALSE;
    panel::finish(dialog, id);
    return TRUE;
}

int pageIndex(Action page) {
    if (page == Action::StorageSettings) return 4;
    if (page == Action::Editor) return 3;
    for (int index = 0; index < 5; ++index) {
        if (pages[index].action == page) return index;
    }
    return 1;
}

float ease(float value) {
    const float rest = 1.0f - std::clamp(value, 0.0f, 1.0f);
    return 1.0f - rest * rest * rest;
}

std::wstring paperName(const postal::Form& form) {
    if (form.previewSizeOnly()) return L"实物尺寸待核";
    wchar_t label[64];
    swprintf(label, 64, L"%.6g × %.6g mm · %ls", form.width(), form.height(),
             form.width() > form.height() ? L"横向" : form.width() < form.height() ? L"竖向" : L"方形");
    return label;
}

const wchar_t* modeName(postal::PrintMode mode) {
    switch (mode) {
    case postal::PrintMode::Blank: return L"空白单";
    case postal::PrintMode::Overlay: return L"填空套打";
    case postal::PrintMode::Calibration: return L"校准测试页";
    default: return L"完整合成";
    }
}

std::wstring devicePaper(const std::pair<float, float>& size) {
    wchar_t value[64]{};
    swprintf(value, 64, L"%.1f × %.1f mm", size.first, size.second);
    return value;
}

void label(Graphics& graphics, const wchar_t* value, RectF bounds, float size, Color color,
           bool bold, StringAlignment alignment, const wchar_t* family);

void feedDiagram(Graphics& g, RectF area, const postal::Form& form, const Palette& p) {
    const bool acrossTop = (form.width() <= form.height()) == form.paperGuide().shortEdge;
    const float ratio = (std::min)(46.0f / form.width(), 35.0f / form.height());
    const float w = form.width() * ratio, h = form.height() * ratio;
    const auto x = area.X + 33 - w / 2, y = area.Y + 32 - h / 2;
    roundFill(g, {area.X, area.Y, 66, 59}, 10, p.selected);
    roundFill(g, {x, y, w, h}, 3, p.control);
    roundStroke(g, {x, y, w, h}, 3, p.accent);
    if (acrossTop) {
        const auto center = x + w / 2;
        line(g, p.accent, 1.7f, center, area.Y + 5, center, y + 8);
        line(g, p.accent, 1.7f, center - 3, y + 4, center, y + 8);
        line(g, p.accent, 1.7f, center + 3, y + 4, center, y + 8);
    } else {
        const auto center = y + h / 2;
        line(g, p.accent, 1.7f, area.X + 4, center, x + 8, center);
        line(g, p.accent, 1.7f, x + 4, center - 3, x + 8, center);
        line(g, p.accent, 1.7f, x + 4, center + 3, x + 8, center);
    }
    label(g, form.paperGuide().shortEdge ? L"短边先入" : L"长边先入", {area.X - 7, area.Y + 61, 80, 17},
          11, p.muted, false, StringAlignmentCenter, L"Microsoft YaHei");
}

const wchar_t* uiFont() {
    static const wchar_t* selected = [] {
        for (auto name : {L"Microsoft YaHei UI", L"Microsoft YaHei", L"SimHei", L"SimSun"}) {
            FontFamily family(name);
            if (family.GetLastStatus() == Ok) return name;
        }
        return L"Tahoma";
    }();
    return selected;
}

void label(Graphics& graphics, const wchar_t* value, RectF bounds, float size, Color color,
           bool bold = false, StringAlignment alignment = StringAlignmentNear,
           const wchar_t* family = uiFont()) {
    FontFamily fontFamily(family);
    const auto style = bold && fontFamily.IsStyleAvailable(FontStyleBold) ? FontStyleBold : FontStyleRegular;
    const auto resolved = fontFamily.GetLastStatus() == Ok ? &fontFamily : FontFamily::GenericSansSerif();
    Font face(resolved, size, style, UnitPixel);
    StringFormat format;
    format.SetAlignment(alignment);
    format.SetLineAlignment(StringAlignmentCenter);
    format.SetFormatFlags(StringFormatFlagsNoWrap);
    format.SetTrimming(StringTrimmingEllipsisCharacter);
    SolidBrush brush(color);
    graphics.DrawString(value, -1, &face, bounds, &format, &brush);
}

void icon(Graphics& g, Action action, float x, float y, Color color, bool maximized = false) {
    const wchar_t* code=nullptr;
    switch(action){
        case Action::Library:code=L"\uE8B7";break;
        case Action::Workbench:code=L"\uE749";break;
        case Action::History:code=L"\uE81C";break;
        case Action::Settings:code=L"\uE713";break;
        case Action::Calibration:code=L"\uE9D5";break;
        case Action::Appearance:code=L"\uE706";break;
        default:break;
    }
    static const wchar_t* icons=[]()->const wchar_t*{
        for(auto name:{L"Segoe Fluent Icons",L"Segoe MDL2 Assets"}){
            FontFamily font(name);if(font.GetLastStatus()==Ok)return name;
        }
        return nullptr;
    }();
    if(code&&icons){
        label(g,code,{x-13,y-13,26,26},17,color,false,StringAlignmentCenter,icons);
        return;
    }
    auto segment = [&](float a, float b, float c, float d) { line(g, color, 1.5f, x+a, y+b, x+c, y+d); };
    auto box = [&](float a, float b, float w, float h) { roundStroke(g, {x+a, y+b, w, h}, 2, color, 1.3f); };
    switch (action) {
    case Action::Library:
        box(-7, -4, 14, 10); segment(-7,-4,-4,-6); segment(-4,-6,0,-6); break;
    case Action::Workbench:
        box(-7,-3,14,7); box(-4,-7,8,4); box(-4,1,8,6); break;
    case Action::History: {
        Pen pen(color, 1.5f);pen.SetLineCap(LineCapRound,LineCapRound,DashCapRound);
        g.DrawEllipse(&pen, x-6.5f, y-6.5f, 13.0f, 13.0f);
        segment(0,-3,0,0); segment(0,0,3,2); break;
    }
    case Action::Calibration:
        box(-6,-6,12,12); segment(-3,0,3,0); segment(0,-3,0,3); break;
    case Action::Settings:
        segment(-7,-4,7,-4); segment(-7,4,7,4);
        roundFill(g, {x-4,y-6,4,4}, 2, color); roundFill(g, {x+1,y+2,4,4}, 2, color); break;
    case Action::Appearance: {
        Pen pen(color, 1.5f);pen.SetLineCap(LineCapRound,LineCapRound,DashCapRound);
        g.DrawEllipse(&pen, x-3.5f, y-3.5f, 7.0f, 7.0f);
        segment(-7,0,-6,0); segment(6,0,7,0); segment(0,-7,0,-6); segment(0,6,0,7); break;
    }
    case Action::Grid:
        box(-6,-6,12,12); segment(-6,0,6,0); segment(0,-6,0,6); break;
    case Action::Minimize: case Action::ZoomOut: case Action::CopiesDown:
        segment(-4,0,4,0); break;
    case Action::ZoomIn: case Action::CopiesUp:
        segment(-4,0,4,0); segment(0,-4,0,4); break;
    case Action::Maximize:
        if (maximized) { segment(-2,-5,5,-5); segment(5,-5,5,2); }
        box(-4, maximized ? -2.0f : -4.0f, 8, 8); break;
    case Action::Close:
        segment(-4,-4,4,4); segment(-4,4,4,-4); break;
    default:
        break;
    }
}

void button(Graphics& graphics, RectF rect, Action action, Action hovered, Action pressed,
            const Palette& colors, bool selected = false, bool primary = false) {
    Color fill = selected ? colors.selected : colors.control;
    if (action == hovered) fill = selected ? alpha(colors.selected, 255) : colors.selected;
    if (action == pressed) fill = alpha(colors.accent, 64);
    if (primary) fill = action == hovered ? alpha(colors.accent, 218) : colors.accent;
    roundFill(graphics, rect, 11, fill);
    if (!primary) roundStroke(graphics, rect, 11, alpha(colors.edge, 125));
}

RectF at(RectF base, float x, float y, float width, float height) {
    return {base.X + x, base.Y + y, width, height};
}

}  // namespace

Workspace::Workspace(Preferences preferences)
    : preferences_(preferences) {
    auto root=postal::installedTemplateDirectory()+L"\\..\\atlas";
    const bool compiled=GetFileAttributesW((root+L"\\compiled\\catalog-index.json").c_str())!=INVALID_FILE_ATTRIBUTES;
    auto catalog = compiled ? postal::FormCatalog{} : postal::scanForms(postal::installedTemplateDirectory());
    forms_ = std::move(catalog.forms);
    builtinCount_ = forms_.size();
    catalogRejected_ = catalog.rejected.size();
    auto atlas=postal::scanForms(compiled?root+L"\\compiled":root);
    catalogRejected_+=atlas.rejected.size();
    forms_.insert(forms_.end(),std::make_move_iterator(atlas.forms.begin()),std::make_move_iterator(atlas.forms.end()));
    auto endLegacy=forms_.begin()+builtinCount_;
    auto remove=std::remove_if(forms_.begin(),endLegacy,[&](const auto& form){
        if(compiled && std::any_of(endLegacy,forms_.end(),[&](const auto& other){return other.document.at("id")==form.document.at("id");}))return true;
        for(const auto& a:atlasAliases)if(form.document.at("id")==a.legacy)
            return std::any_of(endLegacy,forms_.end(),[&](const auto& other){return other.document.at("id")==a.plate&&!other.previewSizeOnly();});
        return false;
    });
    builtinCount_=size_t(remove-forms_.begin());
    forms_.erase(remove,endLegacy);
    atlasEnd_=forms_.size();
    // Default to a rich pre-printed form (hd-018) without calling ready() so startup stays lazy.
    size_t fallbackIndex = forms_.size();
    for (size_t i = 0; i < forms_.size(); ++i) {
        const auto id = forms_[i].document.value("id", "");
        if (id == "hd-018") { templateIndex_ = i; fallbackIndex = i; break; }
        if (fallbackIndex == forms_.size() && id == "hd-026") fallbackIndex = i;
    }
    if (fallbackIndex < forms_.size()) templateIndex_ = fallbackIndex;
}

namespace {
struct Catalog031{const char* id;int group,rank;const wchar_t *code,*title,*purpose;};
const wchar_t* groups031[]={L"国内 · 条码签与收据",L"国内 · 信封、回执与封志",L"国内 · 投递、改退与查单",L"国内 · 袋牌、路单与戳记",L"国际及台港澳 · 中国版",L"国际 · CN",L"国际 · CP",L"国际 · 电子邮资",L"金融 · 汇兑",L"报刊",L"机要",L"地方与双语",L"历史档案",L"其他与个人模板"};
const Catalog031& entry031(const postal::Form& f){
 static constexpr Catalog031 items[]={
#include "catalog031.inc"
 };
 static constexpr Catalog031 fallback={"",13,0,L"—",nullptr,L""};
 const auto& id=f.document.at("id").get_ref<const std::string&>();
 if(id.size()==6&&id.compare(0,3,"hd-")==0){
  int i=atoi(id.c_str()+3)-1;
  if(i>=0&&size_t(i)<std::size(items)&&id==items[i].id)return items[i];
 }
 return fallback;
}
}
static bool formHasCounter(const postal::Form& f) {
    return f.document.value("has_counter", false) || f.document.contains("counter");
}
static bool formHasBarcode(const postal::Form& f) {
    if (f.document.contains("has_barcode")) return f.document.value("has_barcode", false);
    for (bool bk : {false, true}) {
        if (bk && !f.document.contains("back")) continue;
        const auto& side = bk ? f.document.at("back") : f.document;
        if (!side.contains("fill_layer") || !side["fill_layer"].is_array()) continue;
        for (const auto& n : side["fill_layer"]) {
            const auto t = n.value("type", "");
            if (t == "barcode" || t == "qr" || t == "datamatrix") return true;
        }
    }
    return false;
}
static bool formIsFillable(const postal::Form& f) {
    if (f.previewSizeOnly()) return false;
    if (f.document.contains("is_fillable")) return f.document.value("is_fillable", false);
    const size_t fallback = f.document.contains("fields") ? f.document["fields"].size() : size_t(0);
    return f.document.value("field_count", fallback) > 0;
}
static const wchar_t* tooltipText(Action a) {
    switch (a) {
    case Action::CounterMode:
        return L"切换规整填表或营业窗口针打样式，支持星号/打叉与轻微偏移模拟";
    case Action::TuneGlobal:
        return L"全局校准：对所有打印机生效的毫米偏移与比例微调";
    case Action::TuneDevice:
        return L"本机校准：仅针对当前选定打印机的进纸偏移与缩放修正";
    case Action::TestPage:
        return L"打印带 1:1 厘米尺规的校准测试页，拿直尺量准后再正式打单";
    case Action::SheetLayout:
        return L"实体纸不够时，可在 A4/A3 大纸上按 1:1 原寸定位或自动多联拼版";
    case Action::PaperInk:
        return L"白纸打印请保持勾选以保留底色；放入邮政预印纸时请取消勾选，仅打印套填内容。";
    case Action::CapFillable:
        return L"筛选含字段模板：可在空白处填字并支持预印纸套打";
    case Action::CapCounter:
        return L"筛选支持营业窗口针打/热敏机打坐标的单式（共 12 款）";
    case Action::CapBarcode:
        return L"筛选含条码/二维码的单式，支持自动校验位与连号批量递增";
    case Action::CapReference:
        return L"显示 27 款仅供查阅尺寸与版式的参考图样（不直接打印）";
    case Action::FirstGuide:
        return L"查看 3 步快速上手指南并一键打印 1:1 尺规校准页";
    default:
        return nullptr;
    }
}
void Workspace::setQaState(bool dark, Action page, const wchar_t* query, CapFilter cap, Overlay ov) {
    preferences_.motion = false;
    preferences_.followSystem = false;
    preferences_.dark = dark;
    preferences_.guideSeen = true;
    transitioning_ = false;
    browsingAtlas_ = false;
    references_ = false;
    printableOnly_ = false;
    catalogGroup_ = Action::None;
    capFilter_ = cap;
    catalogQuery_ = query ? query : L"";
    atlasQuery_.clear();
    catalogStart_ = 0;
    if (page == Action::Workbench && !forms_.empty()) {
        for (size_t i = 0; i < forms_.size(); ++i) {
            if (forms_[i].document.value("id", "") == "hd-018") {
                templateIndex_ = i;
                break;
            }
        }
        mode_ = postal::PrintMode::Full;
        back_ = false;
        zoom_ = 100;
        pan_ = {};
        values_ = {{"tracking_number", "XA77905204533"}, {"batch_code", "XY12109 062 010628"}};
    }
    page_ = page;
    overlay_ = ov;
    if (width_ > 0 && height_ > 0) layout(width_, height_);
}
void Workspace::proofPhoto(HWND d){
    draft.path=L"building.jpg";
    SetDlgItemTextW(d,IDC_MARK_REGION,L"风景纪念");SetDlgItemTextW(d,IDC_MARK_SEQUENCE,L"新天鹅堡");
    SetDlgItemTextW(d,IDC_MARK_OFFICE,L"2026.12.23");
    SendDlgItemMessageW(d,1330,TBM_SETPOS,TRUE,68);
    SendMessageW(d,WM_COMMAND,MAKEWPARAM(1185,CBN_SELCHANGE),0);
}
void Workspace::layout(float width, float height) {
    width_ = width;
    height_ = height;
    const float inset = width < 900 ? 14.0f : 24.0f;
    const float gap = width < 900 ? 10.0f : 16.0f;
    const float navWidth = std::clamp(width * 0.161f, 136.0f, 206.0f);
    const float rightWidth = std::clamp(width * 0.226f, 194.0f, 284.0f);
    const float top = height < 610 ? 93.0f : 112.0f;
    const float panelHeight = (std::max)(0.0f, height - top - 34);
    nav_ = {inset, top, navWidth, panelHeight};
    inspector_ = {width - inset - rightWidth, top, rightWidth, panelHeight};
    main_ = {nav_.GetRight() + gap, top, inspector_.X - nav_.GetRight() - 2 * gap, panelHeight};
    canvas_ = at(main_, 14, 67, main_.Width - 28, main_.Height - 82);

    controls_.clear();
    auto add = [&](Action action, RectF rect) { controls_.push_back({action, rect}); };
    for (int index = 0; index < 5; ++index) {
        add(pages[index].action, at(nav_, 10, 47.0f + index * 47.0f, nav_.Width - 20, 41));
    }
    add(Action::Appearance, at(nav_, 10, nav_.Height - 52, nav_.Width - 20, 36));

    const float content = main_.Width - 40;
    switch (page_) {
    case Action::Workbench: {
        add(Action::Grid, at(main_, main_.Width - 49, 10, 32, 30));
        if(currentForm().document.contains("counter"))add(Action::CounterMode,at(main_,16,10,149,30));
        add(Action::LoadValues, at(main_, main_.Width - 135, 10, 78, 30));
        if (currentForm().hasBack()) add(Action::SwitchSide, at(main_, main_.Width - 206, 10, 64, 30));
        add(Action::PlacePostmark, at(main_, main_.Width - (currentForm().hasBack() ? 276 : 205), 10, 64, 30));
        const float middle = (canvas_.Width+85) / 2, y = canvas_.Height - 42;
        if(!currentForm().previewSizeOnly() && currentForm().document.at("id")!="hd-017")
            add(Action::AddField,at(canvas_,6,y,85,30));
        add(Action::ZoomOut, at(canvas_, middle - 70, y, 34, 30));
        add(Action::ZoomReset, at(canvas_, middle - 35, y, 70, 30));
        add(Action::ZoomIn, at(canvas_, middle + 36, y, 34, 30));
        break;
    }
    case Action::Library: {
        catalogMatches_.clear();
        const auto query = searchKey(browsingAtlas_ ? atlasQuery_ : catalogQuery_);
        for (size_t index = 0; index < forms_.size(); ++index) {
            const bool inAtlas = index >= builtinCount_ && index < atlasEnd_;
            if (browsingAtlas_ && !inAtlas) continue;
            
            const bool wantRef = (browsingAtlas_ && references_) || (!browsingAtlas_ && capFilter_ == CapFilter::Reference);
            if (inAtlas && forms_[index].previewSizeOnly() != wantRef) continue;
            if (!browsingAtlas_ && capFilter_ != CapFilter::All) {
                const auto& cf = forms_[index];
                if (capFilter_ == CapFilter::Fillable && !formIsFillable(cf)) continue;
                if (capFilter_ == CapFilter::Counter && !formHasCounter(cf)) continue;
                if (capFilter_ == CapFilter::Barcode && !formHasBarcode(cf)) continue;
                if (capFilter_ == CapFilter::Reference && !cf.previewSizeOnly()) continue;
            }
            if (!inAtlas && printableOnly_ && forms_[index].document.at("id")!="pb-hui-06" && !forms_[index].allowsPrint(postal::PrintMode::Overlay) &&
                !forms_[index].allowsPrint(postal::PrintMode::Full)) continue;
            // Keep legacy IDs available for saved jobs. Prefer the current
            // atlas plates in both the domestic category and search results.
            size_t selected = index;
            if (index < builtinCount_) {
                const auto& id = forms_[index].document.at("id");
                const char* current = nullptr;
                for (const auto& alias : atlasAliases)
                    if (id == alias.legacy) { current = alias.plate; break; }
                if (current) {
                    for (size_t pos = builtinCount_; pos < atlasEnd_; ++pos)
                        if (forms_[pos].document.at("id") == current && !forms_[pos].previewSizeOnly()) {
                            selected = pos;
                            break;
                        }
                }
            }
            const auto group = browsingAtlas_ ? Action::None : catalogGroup_;
            if ((catalogMatch(forms_[index], group, query) ||
                 (selected != index && catalogMatch(forms_[selected], Action::None, query) &&
                  catalogMatch(forms_[index], group, L""))) &&
                std::find(catalogMatches_.begin(), catalogMatches_.end(), selected) == catalogMatches_.end())
                catalogMatches_.push_back(selected);
        }
        if (catalogStart_ >= catalogMatches_.size()) catalogStart_ = 0;
        for (size_t index = 0; index < 4; ++index) {
            const float cell = (nav_.Width - 26) / 2.0f;
            add(catalogGroups[index].action, at(nav_, 10 + (index % 2) * (cell + 6),
                                                282 + (index / 2) * 24, cell, 22));
        }
        add(Action::FirstGuide, at(main_, main_.Width - 274, 16, 78, 34));
        add(Action::Atlas, at(main_, main_.Width - 190, 16, 83, 34));
        add(browsingAtlas_ ? Action::AtlasPdf : Action::ImportForm, at(main_, main_.Width - 101, 16, 81, 34));
        add(Action::CatalogSearch, at(main_, 20, 57, content - (query.empty() ? 95 : 135), 30));
        if (!query.empty()) add(Action::ClearQuery, at(main_, main_.Width-149, 57, 34, 30));
        add(Action::PrintableOnly, at(main_, main_.Width-109, 57, 89, 30));
        if (!browsingAtlas_) {
            static constexpr Action capActions[]{Action::CapAll, Action::CapFillable, Action::CapCounter, Action::CapBarcode, Action::CapReference};
            const float gap = 6.0f;
            const float pillW = (content - gap * 4.0f) / 5.0f;
            for (int ci = 0; ci < 5; ++ci)
                add(capActions[ci], at(main_, 20 + ci * (pillW + gap), 93, pillW, 25));
        }
        std::stable_sort(catalogMatches_.begin(),catalogMatches_.end(),[&](size_t a,size_t b){
            const auto &u=entry031(forms_[a]),&v=entry031(forms_[b]);
            return u.group!=v.group?u.group<v.group:u.rank<v.rank;
        });
        catalogPageSize_=size_t((std::max)(1.f,std::floor((main_.Height-(browsingAtlas_?150.f:178.f))/59)));
        float y=browsingAtlas_?96.f:126.f;
        for(size_t i=0;i<catalogPageSize_&&catalogStart_+i<catalogMatches_.size();i++){
            auto j=catalogStart_+i;
            if(!i||entry031(forms_[catalogMatches_[j]]).group!=entry031(forms_[catalogMatches_[j-1]]).group)y+=20;
            add(Action(int(Action::CatalogRow)+i),at(main_,20,y,content,36));y+=39;
        }
        if(!catalogMatches_.empty()&&std::find(catalogMatches_.begin()+catalogStart_,catalogMatches_.begin()+(std::min)(catalogStart_+catalogPageSize_,catalogMatches_.size()),detailIndex_)==catalogMatches_.begin()+(std::min)(catalogStart_+catalogPageSize_,catalogMatches_.size()))detailIndex_=catalogMatches_[catalogStart_];
        if (catalogStart_) add(Action::CatalogPrev, at(main_, 20, main_.Height - 43, 70, 31));
        if (catalogStart_ + catalogPageSize_ < catalogMatches_.size())
            add(Action::CatalogNext, at(main_, main_.Width - 90, main_.Height - 43, 70, 31));
        break;
    }
    case Action::Settings:
        {
            const float width=(content-16)/3;
            add(Action::FollowSystem,at(main_,20,110,width,40));
            add(Action::Light,at(main_,28+width,110,width,40));
            add(Action::Dark,at(main_,36+2*width,110,width,40));
        }
        add(Action::Motion, at(main_, 20, 205, content, 40));
        add(Action::StorageSettings, at(main_, 20, 259, content, 40));
        add(Action::DesktopShortcut, at(main_, 20, 308, content, 40));
        break;
    case Action::StorageSettings:
        add(Action::MoveData, at(main_, 20, 116, content, 36));
        add(Action::MoveCache, at(main_, 20, 232, content, 36));
        add(Action::ClearCache, at(main_, 20, 279, content, 36));
        add(Action::Backup, at(main_,20,324,(content-8)/2,36));
        add(Action::Restore, at(main_,24+content/2,324,(content-8)/2,36));
        break;
    case Action::Calibration:
        add(Action::TuneGlobal, at(main_, 20, 104, content, 38));
        add(Action::TuneDevice, at(main_, 20, 152, content, 38));
        add(Action::TestPage, at(main_, 20, 200, content, 38));
        add(Action::Editor, at(main_, 20, 259, content, 38));
        break;
    case Action::Editor: {
        const float cell = content / 3;
        add(Action::ScanImport, at(main_, 20, 15, cell - 4, 31));
        if (editor_.draft()) {
            add(Action::ScanUndo, at(main_, 20 + cell, 15, cell - 4, 31));
            add(Action::ScanSave, at(main_, 20 + cell * 2, 15, cell, 31));
            for (int index = 0; index < 6; ++index) {
                const float step = content / 6;
                add(static_cast<Action>(static_cast<int>(Action::ToolField) + index),
                    at(main_, 20 + index * step, 52, step - 3, 31));
            }
        }
        break;
    }
    default:
        break;
    }

    const float pad = inspector_.Width < 215 ? 14.0f : 19.0f;
    const float rightContent = inspector_.Width - 2 * pad;
    if(page_==Action::Library){
        if(!catalogMatches_.empty())add(Action::DetailsOpen,at(inspector_,pad,inspector_.Height-59,rightContent,41));
    }else if (!forms_.empty()) {
        if (page_==Action::Workbench && currentForm().document.value("catalog",postal::Json::object()).contains("variant_set"))
            add(Action::PaperVariant, at(inspector_, pad, 91, rightContent, 42));
        add(Action::ExportFile, at(inspector_,inspector_.Width-pad-77,13,77,31));
        add(Action::Numbering,at(inspector_,pad,219,inspector_.Width-2*pad,20));
        add(Action::CopiesDown, at(inspector_, pad, 180, 39, 38));
        add(Action::CopiesUp, at(inspector_, inspector_.Width - pad - 39, 180, 39, 38));
        add(Action::PrintReview, at(inspector_, pad, inspector_.Height - 59, rightContent, 41));
    }
    add(Action::Minimize, {width - 127, 12, 32, 30});
    add(Action::Maximize, {width - 90, 12, 32, 30});
    add(Action::Close, {width - 53, 12, 32, 30});

    firstActiveControl_ = overlay_ == Overlay::None ? 0 : controls_.size();
    if (overlay_ == Overlay::Review) {
        overlayBounds_ = {width - 498, (height - 515) / 2, 474, 515};
        if(currentForm().document.at("id")!="hd-017") add(Action::ModeBlank, at(overlayBounds_, 20, 62, 140, 36));
        add(Action::ReviewFill,at(overlayBounds_,329,12,125,39));
        add(Action::ModeOverlay, at(overlayBounds_, 167, 62, 140, 36));
        add(Action::ModeFull, at(overlayBounds_, 314, 62, 140, 36));
        add(Action::ChoosePrinter, at(overlayBounds_, 20, 267, 211, 35));
        add(Action::MatchPaper, at(overlayBounds_, 242, 267, 212, 35));
        add(Action::TuneGlobal, at(overlayBounds_, 20, 312, 140, 34));
        add(Action::TuneDevice, at(overlayBounds_, 167, 312, 140, 34));
        add(Action::TestPage, at(overlayBounds_, 314, 312, 140, 34));
        add(Action::PaperInk, at(overlayBounds_,20,417,434,35));
        add(Action::SheetLayout, at(overlayBounds_,20,378,434,33));
        add(Action::Dismiss, at(overlayBounds_, 20, 462, 82, 36));
        add(Action::SendPrint, at(overlayBounds_, 302, 462, 152, 36));
        if (currentForm().hasBack()) add(Action::PrintSides, at(overlayBounds_, 110, 462, 182, 36));
    } else if (overlay_ == Overlay::Guide) {
        overlayBounds_ = {(width - 520) / 2, (height - 360) / 2, 520, 360};
        add(Action::GuideTestPage, at(overlayBounds_, 24, 298, 224, 38));
        add(Action::GuideClose, at(overlayBounds_, 272, 298, 224, 38));
    }
}

RectF Workspace::bounds(Action action) const {
    for (const auto& item : controls_) {
        if (item.action == action) return item.bounds;
    }
    return {};
}

bool Workspace::contains(Action action) const {
    for (size_t index = firstActiveControl_; index < controls_.size(); ++index) {
        if (controls_[index].action == action) return true;
    }
    return false;
}

RectF Workspace::fieldRect(const postal::Json& node,RectF sheet,const postal::PageRender& page) const {
    const auto& b=node.at("box");
    const float scale=sheet.Width/page.sheetWidth;
    return {sheet.X+scale*(page.offsetX+page.scaleX*b.at(0).get<float>()),
            sheet.Y+scale*(page.offsetY+page.scaleY*b.at(1).get<float>()),
            scale*page.scaleX*b.at(2).get<float>(),scale*page.scaleY*b.at(3).get<float>()};
}

Action Workspace::hit(float x, float y) const {
    if(page_==Action::Workbench && overlay_==Overlay::None && !pendingPostmark_ &&
       mode_!=postal::PrintMode::Calibration && previewArea().Contains(x,y)){
        const auto page=printPage(true);
        if(addField_ || onMark(x,y))return Action::None;
        const auto sheet=paperRect(previewArea());
        const auto& nodes=currentForm().side(back_).at("fill_layer");
        for(size_t i=nodes.size();i-->0;)
            if(!nodes.at(i).value("stamp_param",false)&&fieldRect(nodes.at(i),sheet,page).Contains(x,y))
                return static_cast<Action>(int(Action::FieldBox)+int(i));
    }
    for (size_t index = firstActiveControl_; index < controls_.size(); ++index) {
        const auto& item = controls_[index];
        if (item.bounds.Contains(x, y)) return item.action;
    }
    return Action::None;
}

Action Workspace::moveFocus(Action current, bool backwards) const {
    const auto end = controls_.size();
    const auto begin = firstActiveControl_;
    if (begin == end) return Action::None;
    for (size_t index = begin; index < end; ++index) {
        if (controls_[index].action == current) {
            if (backwards) return controls_[index == begin ? end - 1 : index - 1].action;
            return controls_[index + 1 == end ? begin : index + 1].action;
        }
    }
    return controls_[backwards ? end - 1 : begin].action;
}

bool Workspace::animating(DWORD now) const {
    return transitioning_ && now - transition_ < transitionDuration;
}

void Workspace::select(Action page, DWORD now) {
    if (page == Action::Workbench && forms_.empty()) page = Action::Library;
    if (page == page_) {if(page==Action::Workbench)layout(width_,height_);return;}
    const float current = static_cast<float>(pageIndex(page_));
    const float progress = ease((now - transition_) / static_cast<float>(transitionDuration));
    selectionFrom_ = animating(now) ? selectionFrom_ + (current - selectionFrom_) * progress : current;
    page_ = page;
    transition_ = now;
    transitioning_ = preferences_.motion && systemAllowsAnimation();
    layout(width_, height_);
}

bool Workspace::execute(Action action, DWORD now) {
    if (action >= Action::CatalogRow) {
        const auto row = static_cast<size_t>(static_cast<int>(action) - static_cast<int>(Action::CatalogRow));
        if (page_ != Action::Library || row >= catalogPageSize_ || catalogStart_ + row >= catalogMatches_.size()) return false;
        auto chosen=catalogMatches_[catalogStart_+row];
        if(detailIndex_==chosen)activateForm(chosen,now);else detailIndex_=chosen;
        return true;
    }
    switch (action) {
    case Action::DetailsOpen: if(detailIndex_<forms_.size())activateForm(detailIndex_,now);return true;
    case Action::Library: case Action::Workbench:
    case Action::Calibration: case Action::Settings: case Action::StorageSettings: case Action::Editor:
        select(action, now); break;
    case Action::Appearance: preferences_.followSystem=false; preferences_.dark = !preferences_.dark; savePreferences(preferences_); break;
    case Action::FollowSystem:
        preferences_.followSystem=true;
        syncTheme();
        savePreferences(preferences_);
        break;
    case Action::Light: case Action::Dark:
        preferences_.followSystem=false;
        preferences_.dark = action == Action::Dark;
        savePreferences(preferences_);
        break;
    case Action::Motion:
        preferences_.motion = !preferences_.motion;
        transitioning_ = false;
        savePreferences(preferences_);
        break;
    case Action::Grid: showGrid_ = !showGrid_; break;
    case Action::ZoomOut: zoom_ = (std::max)(50, zoom_ - 10); break;
    case Action::ZoomIn: zoom_ = (std::min)(180, zoom_ + 10); break;
    case Action::ZoomReset: zoom_ = 100;pan_={}; break;
    case Action::Numbering:if(batch_.empty())serial_=!serial_;break;
    case Action::CopiesDown: copies_ = (std::max)(1, copies_ - 1); break;
    case Action::CopiesUp: copies_ = (std::min)(99, copies_ + 1); break;
    case Action::CatalogDomestic: case Action::CatalogInternational: case Action::CatalogSpecial: case Action::CatalogHistorical:
        catalogGroup_ = !browsingAtlas_ && catalogGroup_ == action ? Action::None : action;
        browsingAtlas_ = false;
        catalogStart_ = 0;
        layout(width_, height_);
        break;
    case Action::ClearQuery:
        (browsingAtlas_ ? atlasQuery_ : catalogQuery_).clear();
        catalogStart_ = 0;
        layout(width_,height_);
        break;
    case Action::PrintableOnly:
        if (browsingAtlas_) references_ = !references_;
        else printableOnly_ = !printableOnly_;
        catalogStart_ = 0;
        layout(width_,height_);
        break;
    case Action::CapAll: case Action::CapFillable: case Action::CapCounter: case Action::CapBarcode: case Action::CapReference:
        capFilter_ = action == Action::CapFillable ? CapFilter::Fillable :
                     action == Action::CapCounter ? CapFilter::Counter :
                     action == Action::CapBarcode ? CapFilter::Barcode :
                     action == Action::CapReference ? CapFilter::Reference : CapFilter::All;
        catalogStart_ = 0;
        layout(width_, height_);
        break;
    case Action::FirstGuide:
        overlay_ = Overlay::Guide;
        layout(width_, height_);
        break;
    case Action::GuideClose:
        overlay_ = Overlay::None;
        if (!preferences_.guideSeen) { preferences_.guideSeen = true; savePreferences(preferences_); }
        layout(width_, height_);
        break;
    case Action::GuideTestPage:
        if (!preferences_.guideSeen) { preferences_.guideSeen = true; savePreferences(preferences_); }
        mode_ = postal::PrintMode::Calibration;
        select(Action::Workbench, now);
        overlay_ = Overlay::Review;
        layout(width_, height_);
        break;
    case Action::CatalogPrev: case Action::CatalogNext:
        if (action == Action::CatalogPrev) catalogStart_ -= (std::min)(catalogStart_, catalogPageSize_);
        if (action == Action::CatalogNext && catalogStart_ + catalogPageSize_ < catalogMatches_.size()) catalogStart_ += catalogPageSize_;
        layout(width_, height_);
        break;
    case Action::PrintReview:
        select(Action::Workbench, now);
        overlay_ = Overlay::Review;
        layout(width_, height_);
        break;
    case Action::ModeBlank:
        mode_=currentForm().document.at("id")=="hd-017"?postal::PrintMode::Full:postal::PrintMode::Blank;
        break;
    case Action::ModeOverlay: mode_ = postal::PrintMode::Overlay; break;
    case Action::ModeFull: mode_ = postal::PrintMode::Full; break;
    case Action::SwitchSide:
        back_ = !back_;
        duplex_ = postal::Duplex::None;
        break;
    case Action::PaperInk: placement_.paperInk=!placement_.paperInk; break;
    case Action::PrintSides:
        if (duplex_ == postal::Duplex::ShortEdge) {
            back_ = false;
            duplex_ = postal::Duplex::None;
        } else if (duplex_ == postal::Duplex::LongEdge) {
            duplex_ = postal::Duplex::ShortEdge;
        } else if (!back_) {
            back_ = true;
        } else {
            back_ = false;
            if (currentForm().duplexSheet()) duplex_ = postal::Duplex::LongEdge;
        }
        break;
    case Action::TestPage:
        mode_ = postal::PrintMode::Calibration;
        select(Action::Workbench, now);
        overlay_ = Overlay::Review;
        layout(width_, height_);
        break;
    case Action::Dismiss:
        if (overlay_ == Overlay::None) return false;
        overlay_ = Overlay::None;
        layout(width_, height_);
        break;
    default:
        return false;
    }
    return true;
}

void Workspace::activateForm(size_t index, DWORD now) {
    if (index >= forms_.size()) return;
    if (templateIndex_ < forms_.size() && index != templateIndex_) {
        forms_[templateIndex_].original.reset();
        forms_[templateIndex_].reverse.reset();
    }
    extraDrag_=addField_=false;
    replay_.reset();
    measuredNotice_.reset();
    serial_=false;placement_={};batch_.clear();
    templateIndex_ = index;
    back_ = false;
    duplex_ = postal::Duplex::None;
    values_.clear();
    marks_.clear();postmark_.reset();
    pendingPostmark_.reset();
    zoom_ = 100;pan_={};
    paperRejected_ = false;
    if ((index >= builtinCount_ && index < atlasEnd_) || mode_ == postal::PrintMode::Calibration)
        mode_ = postal::PrintMode::Full;
    if (!currentForm().allowsPrint(mode_) && currentForm().allowsPrint(postal::PrintMode::Overlay))
        mode_ = postal::PrintMode::Overlay;
    select(Action::Workbench, now);
}

void Workspace::openExternalForm(const std::wstring& path, DWORD now) {
    forms_.push_back(postal::loadForm(path));
    activateForm(forms_.size() - 1, now);
}

RectF Workspace::editorArea() const { return at(main_, 20, 93, main_.Width - 40, main_.Height - 109); }

RectF Workspace::previewArea() const { return at(canvas_, 16, 12, canvas_.Width - 32, canvas_.Height - 62); }

postal::PageRender Workspace::printPage(bool preview) const {
    auto p=profiles_.page(mode_,target_.name(),preview);
    const auto& f=currentForm();
    p.serial=serial_&&mode_!=postal::PrintMode::Blank&&mode_!=postal::PrintMode::Calibration;
    if(preview&&!batch_.empty())p.rows=&batch_;
    p.placement.paperInk=placement_.paperInk;
    p.sheetWidth=f.width();p.sheetHeight=f.height();
    if(placement_.anchor && (placement_.stock||target_.ready())){
        p.placement=placement_;
        const auto sheet=placement_.stock?std::make_pair(placement_.width,placement_.height):target_.paper();
        p.sheetWidth=sheet.first;p.sheetHeight=sheet.second;
        p.scaleX=p.scaleY=1;
        p.offsetX+=placement_.x/10.f+(placement_.anchor==2?(sheet.first-f.width()-(placement_.cols-1)*(f.width()+placement_.gap/10.f))/2:0);
        p.offsetY+=placement_.y/10.f+(placement_.anchor==2?(sheet.second-f.height()-(placement_.rows-1)*(f.height()+placement_.gap/10.f))/2:0);
    }
    return p;
}
RectF Workspace::paperRect(RectF area) const {
    const auto paper = printPage(true);
    const float fit = (std::min)((area.Width - 18) / paper.sheetWidth, (area.Height - 14) / paper.sheetHeight);
    const float scale = (std::max)(0.0f, fit) * zoom_ / 100.0f;
    const float width = paper.sheetWidth * scale, height = paper.sheetHeight * scale;
    float dx=(std::max)(0.f,(width-area.Width)/2+10),dy=(std::max)(0.f,(height-area.Height)/2+10);
    return {area.X + (area.Width-width)/2+std::clamp(pan_.X,-dx,dx),area.Y+(area.Height-height)/2+std::clamp(pan_.Y,-dy,dy),width,height};
}

namespace {
struct ExtraInput {
    std::wstring name,value;
    int kind=0;
    bool save=false;
};
INT_PTR CALLBACK extraDialog(HWND d,UINT msg,WPARAM w,LPARAM l){
    if(msg==WM_INITDIALOG){
        SetWindowLongPtrW(d,DWLP_USER,l);
        auto& state=*reinterpret_cast<ExtraInput*>(l);
        SetDlgItemTextW(d,IDC_EXTRA_NAME,state.name.c_str());
        SendDlgItemMessageW(d,IDC_EXTRA_NAME,EM_SETLIMITTEXT,48,0);
        SendDlgItemMessageW(d,IDC_EXTRA_VALUE,EM_SETLIMITTEXT,512,0);
        for(auto label:{L"文字 / 数字",L"勾选标记",L"Code 128 条码",L"二维码"})
            SendDlgItemMessageW(d,IDC_EXTRA_KIND,CB_ADDSTRING,0,(LPARAM)label);
        SendDlgItemMessageW(d,IDC_EXTRA_KIND,CB_SETCURSEL,0,0);
        SetFocus(GetDlgItem(d,IDC_EXTRA_VALUE));return FALSE;
    }
    if(msg!=WM_COMMAND)return FALSE;
    if(LOWORD(w)==IDCANCEL){panel::finish(d,IDCANCEL);return TRUE;}
    auto kind=int(SendDlgItemMessageW(d,IDC_EXTRA_KIND,CB_GETCURSEL,0,0));
    if(LOWORD(w)==IDC_EXTRA_KIND){EnableWindow(GetDlgItem(d,IDC_EXTRA_VALUE),kind!=1);return TRUE;}
    if(LOWORD(w)!=IDOK)return FALSE;
    auto& state=*reinterpret_cast<ExtraInput*>(GetWindowLongPtrW(d,DWLP_USER));
    wchar_t name[49]{},v[513]{};
    GetDlgItemTextW(d,IDC_EXTRA_NAME,name,49);
    GetDlgItemTextW(d,IDC_EXTRA_VALUE,v,513);
    if(!*name)return TRUE;
    state.name=name;state.kind=kind;state.value=kind==1?L"1":v;
    state.save=IsDlgButtonChecked(d,IDC_EXTRA_SAVE)==BST_CHECKED;
    panel::finish(d,IDOK);return TRUE;
}
}
PointF Workspace::markPoint(float x,float y) const {
    auto sheet=paperRect(previewArea());auto p=printPage(true);
    return {((x-sheet.X)*p.sheetWidth/sheet.Width-p.offsetX)/p.scaleX,
            ((y-sheet.Y)*p.sheetHeight/sheet.Height-p.offsetY)/p.scaleY};
}
bool Workspace::onMark(float x,float y) const {
    if(!postmark_ || mode_==postal::PrintMode::Blank || mode_==postal::PrintMode::Calibration)return false;
    auto p=markPoint(x,y);
    for(auto& m:marks_)if(m.back==back_ && postal::postmarkBounds(m).Contains(p.X,p.Y))return true;
    return postmark_->back==back_ && postal::postmarkBounds(*postmark_).Contains(p.X,p.Y);
}
void Workspace::proofTools(HWND d,int index){
    if(index<2){postal::proofEditorPanel(d,index!=0);return;}
    if(index==4){panel::notify(d,L"确定清除本次验收的临时内容？",L"确认操作",MB_YESNO);return;}
    ExtraInput input{L"收件人",L"测试"};std::pair<float,float> size{210,148};
    panel::show(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(index==2?IDD_EXTRA_FIELD:IDD_MEASURE),d,
        index==2?extraDialog:measureDialog,index==2?LPARAM(&input):LPARAM(&size));
}
void Workspace::moveStroke(float x,float y){
    if(panning_){
        auto area=previewArea(),sheet=paperRect(area);
        float dx=(std::max)(0.f,(sheet.Width-area.Width)/2+10),dy=(std::max)(0.f,(sheet.Height-area.Height)/2+10);
        pan_.X=std::clamp(pan_.X+x-lastPan_.X,-dx,dx);pan_.Y=std::clamp(pan_.Y+y-lastPan_.Y,-dy,dy);
        lastPan_={x,y};return;
    }
    if(markDrag_ && postmark_){
        auto p=markPoint(x,y);auto& m=*postmark_;auto b=postal::postmarkBounds(m);
        auto limit=[](float pos,float lo,float hi){return std::clamp(std::round(pos*10)/10,lo,(std::max)(lo,hi));};
        m.x=limit(p.X-grab_.X,m.x-b.X,currentForm().width()-(b.GetRight()-m.x));
        m.y=limit(p.Y-grab_.Y,m.y-b.Y,currentForm().height()-(b.GetBottom()-m.y));
        return;
    }
    if(extraDrag_){
        const auto area=previewArea();
        extraEnd_={std::clamp(x,area.X,area.GetRight()),std::clamp(y,area.Y,area.GetBottom())};
    }
    else editor_.move(editorArea(),x,y);
}
void Workspace::finishStroke(HWND owner){
    if(panning_){panning_=false;return;}
    if(markDrag_){markDrag_=false;oldMark_.reset();oldPending_.reset();return;}
    if(!extraDrag_){editor_.finish(owner);return;}
    extraDrag_=false;
    const auto page=printPage(true);
    auto sheet=paperRect(previewArea());
    const auto& base=currentForm();
    auto convert=[&](Gdiplus::PointF p){
        auto mm=[](float v,float limit){return std::clamp(std::round(v*10)/10,0.f,limit);};
        return Gdiplus::PointF(mm(((p.X-sheet.X)*page.sheetWidth/sheet.Width-page.offsetX)/page.scaleX,base.width()),
            mm(((p.Y-sheet.Y)*page.sheetHeight/sheet.Height-page.offsetY)/page.scaleY,base.height()));
    };
    auto a=convert(extraStart_),b=convert(extraEnd_);
    float x=std::min(a.X,b.X),y=std::min(a.Y,b.Y),w=std::abs(a.X-b.X),h=std::abs(a.Y-b.Y);
    if(!addField_ && (w<1||h<1))return;
    if(w<1||h<1)throw std::runtime_error("请拖动鼠标框选至少 1 × 1 mm 的区域");
    auto form=base;
    auto& doc=form.document;
    auto& fields=doc["fields"];
    if(fields.size()>=256)throw std::runtime_error("此单据已达 256 个栏目上限");
    int index=1;
    while(fields.contains("extra_"+std::to_string(index)))++index;
    const auto key="extra_"+std::to_string(index);
    ExtraInput input;
    input.name=L"补填 "+std::to_wstring(index);
    auto result=panel::show(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(IDD_EXTRA_FIELD),owner,extraDialog,(LPARAM)&input);
    if(result!=IDOK){if(result==-1)throw std::runtime_error("无法打开补填窗口");return;}
    fields[key]=postal::utf8(input.name);
    postal::Json node={{"type",input.kind==0?"field":input.kind==1?"check":input.kind==2?"barcode":"qr"},
                        {"field",key},{"box",{x,y,w,h}}};
    if(!input.kind)node["size"]=std::clamp(h*.67f,.7f,3.5f);
    if(input.kind==2)node["symbology"]="code128";
    (back_?doc["back"]:doc)["fill_layer"].push_back(node);
    if(input.save){
        if(dataPath_.empty())throw std::runtime_error("无法访问个人资料目录");
        auto folder=dataPath_+L"\\Templates";
        if(!CreateDirectoryW(folder.c_str(),nullptr)&&GetLastError()!=ERROR_ALREADY_EXISTS)
            throw std::runtime_error("无法创建个人模板目录");
        FILETIME ft;GetSystemTimeAsFileTime(&ft);
        auto id="personal-"+std::to_string(ft.dwHighDateTime)+"-"+std::to_string(ft.dwLowDateTime);
        doc["id"]=id;
        doc["name"]=postal::utf8(base.name().substr(0,60)+L" · "+input.name);
        auto file=folder+L"\\"+postal::wide(id)+L".cpform";
        postal::saveForm(form,file);
        forms_.push_back(form);
        templateIndex_=forms_.size()-1;
        replay_.reset();
        measuredNotice_.reset();
    }else if(measuredNotice_)measuredNotice_=std::move(form);
    else replay_=std::move(form);
    if(!input.value.empty())values_[key]=postal::utf8(input.value);
    if(mode_==postal::PrintMode::Blank)mode_=postal::PrintMode::Full;
    addField_=false;
    layout(width_,height_);
}
bool Workspace::beginStroke(float x, float y) {
    if(page_==Action::Workbench && overlay_==Overlay::None && !addField_ &&
       previewArea().Contains(x,y) && paperRect(previewArea()).Contains(x,y) &&
       (pendingPostmark_ || onMark(x,y))){
        auto p=markPoint(x,y);
        savedMarks_=marks_;oldMark_=postmark_;oldPending_=pendingPostmark_;
        if(!pendingPostmark_ && (postmark_->back!=back_ || !postal::postmarkBounds(*postmark_).Contains(p.X,p.Y))){
            for(auto it=marks_.rbegin();it!=marks_.rend();++it)
                if(it->back==back_ && postal::postmarkBounds(*it).Contains(p.X,p.Y)){std::swap(*it,*postmark_);break;}
        }
        if(pendingPostmark_){
            if(postmark_)marks_.push_back(*postmark_);
            postmark_=pendingPostmark_;pendingPostmark_.reset();postmark_->back=back_;grab_={0,0};
        }else grab_={p.X-postmark_->x,p.Y-postmark_->y};
        markDrag_=true;moveStroke(x,y);return true;
    }
    if(page_==Action::Workbench && overlay_==Overlay::None && !addField_ && !pendingPostmark_ && zoom_>100 && previewArea().Contains(x,y)){
        panning_=true;lastPan_={x,y};return true;
    }
    if(addField_ && page_==Action::Workbench && overlay_==Overlay::None && !pendingPostmark_ &&
       mode_!=postal::PrintMode::Calibration && !currentForm().previewSizeOnly() &&
       currentForm().document.at("id")!="hd-017" && previewArea().Contains(x,y) &&
       paperRect(previewArea()).Contains(x,y)){
        extraStart_=extraEnd_={x,y};
        extraDrag_=true;
        return true;
    }
    return page_ == Action::Editor && overlay_ == Overlay::None && editor_.begin(editorArea(), x, y);
}

void Workspace::reloadCalibration(const Storage& storage) {
    try {
        profiles_ = postal::loadPrintProfiles(storage);
        calibrationReady_ = true;
    } catch (const std::exception&) { calibrationReady_ = false; }
      catch (DWORD) { calibrationReady_ = false; }
}

namespace {
constexpr UINT clearCsvCommand=12;
HMENU makeExportMenu(size_t count){
    HMENU menu=CreatePopupMenu();
    if(!menu)throw std::runtime_error("无法创建导出菜单");
    const std::wstring suffix=L" · CSV 批次 ("+std::to_wstring(count)+L" 条)";
    int k=0;
    for(auto item:{L"实寸 PDF · 当前单式",L"实寸 PDF · 当前纸张拼版",L"300 DPI PNG · 白底",L"300 DPI PNG · 透明",L"600 DPI PNG · 白底",L"600 DPI PNG · 透明",L"选中印章 · 透明 PNG",L"选中印章 · SVG",L"纸张与拼版设置…",L"当前单式 · 矢量 SVG",L"正反两面 · 实寸 PDF"}){
        ++k;
        std::wstring title=item;
        if(count&&(k==1||k==2||k==11)){
            if(k==1)title=L"实寸 PDF";
            title+=suffix;
        }
        AppendMenuW(menu,MF_STRING,k,title.c_str());
    }
    if(count){
        AppendMenuW(menu,MF_SEPARATOR,0,nullptr);
        AppendMenuW(menu,MF_STRING,clearCsvCommand,L"清除当前 CSV 批次");
    }
    return menu;
}

bool customStockMismatch(const postal::SheetPlacement& layout,const postal::PrintTarget& printer){
    if(!layout.anchor||layout.stock!=5||!printer.ready())return false;
    auto size=printer.paper();
    return !postal::carrierMatches(size.first,size.second,layout.width,layout.height);
}
}

void Workspace::clearCsvBatch(){
    // values_ is the editable first row. Keep it and the user's layout.
    batch_.clear();
    copies_=1;
    serial_=false;
}

bool Workspace::formCommand(HWND owner, Action action, DWORD now, Storage& storage) {
    const int fieldIndex=action>=Action::FieldBox?int(action)-int(Action::FieldBox):-1;
    if(fieldIndex>=0)action=Action::LoadValues;
    switch (action) {
    case Action::Backup: case Action::Restore: {
        const bool save=action==Action::Backup;
        auto path=postal::chooseFormFile(owner,save,L"邮境备份 (*.pgbackup)\0*.pgbackup\0\0",L"pgbackup");
        if(path.empty())return true;
        if(!save && panel::notify(owner,L"仅恢复可信备份。将合并历史、个人模板和打印校准，同名文件会被替换。保留本机目录和其他文件。\n确认继续？",
            L"恢复资料",MB_YESNO|MB_ICONWARNING|MB_DEFBUTTON2)!=IDYES)return true;
        unsigned count=save?postal::backupData(storage,path):postal::restoreData(storage,path);
        if(!save){
            reloadCalibration(storage);
            auto local=postal::scanForms(storage.data(),true);
            for(auto& f:local.forms){
                auto it=std::find_if(forms_.begin()+atlasEnd_,forms_.end(),[&](const auto& old){
                    return old.document.at("id")==f.document.at("id");});
                if(it==forms_.end())forms_.push_back(std::move(f));
                else {
                    if(!replay_ && it==forms_.begin()+templateIndex_)replay_=*it;
                    *it=std::move(f);
                }
            }
            layout(width_,height_);
        }
        auto result=std::wstring(save?L"备份完成，共 ":L"恢复完成，共 ")+std::to_wstring(count)+
            (save?L" 个文件。备份未加密，请妥善保管。":L" 个文件。请从面单库重新选择模板，并核对本机打印机名称。");
        panel::notify(owner,result.c_str(),L"邮境 · 存储管理",MB_ICONINFORMATION);
        return true;
    }
    case Action::History: {
        const auto previous=page_;
        select(Action::History,now);transitioning_=false;
        if(owner){InvalidateRect(owner,nullptr,FALSE);UpdateWindow(owner);}
        auto job=postal::browseHistory(owner,storage);
        if (!job){select(previous,GetTickCount());return true;}
        activateForm(templateIndex_,now);
        replay_=std::move(job->form);
        values_=std::move(job->values);batch_=std::move(job->batch);
        placement_=job->page.placement;
        mode_=job->page.mode;
        back_=job->page.back;
        postmark_=job->page.postmark;marks_=job->page.marks;
        duplex_=job->duplex;
        copies_=job->copies;serial_=job->page.serial;
        reloadCalibration(storage);
        overlay_=Overlay::Review;
        layout(width_,height_);
        return true;
    }
    case Action::Atlas:
        if (atlasEnd_ == builtinCount_) {
            auto atlas = postal::scanForms(postal::installedTemplateDirectory() + L"\\..\\atlas");
            if (atlas.forms.empty()) throw std::runtime_error("缺少高清图鉴，请检查安装目录中的 atlas 文件夹。");
            const bool localSelection = templateIndex_ >= builtinCount_ && templateIndex_ < forms_.size();
            forms_.insert(forms_.begin() + builtinCount_, std::make_move_iterator(atlas.forms.begin()),
                          std::make_move_iterator(atlas.forms.end()));
            if (localSelection) templateIndex_ += atlas.forms.size();
            atlasEnd_ += atlas.forms.size();
            if (!atlas.rejected.empty())
                panel::notify(owner,L"部分图样无法读取，已加载其余项目。",L"高清图鉴",MB_OK | MB_ICONWARNING);
        }
        browsingAtlas_ = !browsingAtlas_;
        references_ = false;
        catalogStart_ = 0;
        layout(width_,height_);
        return true;
    case Action::AtlasPdf: {
        const auto path = postal::installedTemplateDirectory() + L"\\..\\atlas\\atlas.pdf";
        if (GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES) {
            panel::notify(owner,
                          L"为保持安装包精简，完整 328 页矢量《全品类单式图件总册.pdf》作为独立文件随发行包提供。\n"
                          L"您可直接打开该 PDF，或将其重命名为 atlas.pdf 放入安装目录的 atlas 文件夹后再点击此处。",
                          L"原版 PDF", MB_OK | MB_ICONINFORMATION);
            return true;
        }
        if (reinterpret_cast<INT_PTR>(ShellExecuteW(owner,L"open",path.c_str(),nullptr,nullptr,SW_SHOWNORMAL)) <= 32)
            throw std::runtime_error("无法打开原图册，请检查 PDF 阅读器和安装文件。");
        return true;
    }
    case Action::CatalogSearch: return true;
    case Action::ImportForm: {
        const auto path = postal::chooseFormFile(owner, false, L"邮政模板 (*.cpform)\0*.cpform\0\0", L"cpform", dataPath_);
        if (!path.empty()) {
            forms_.push_back(postal::loadForm(path));
            activateForm(forms_.size() - 1, now);
        }
        return true;
    }
    case Action::AddField:
        addField_=!addField_;
        if(addField_){pendingPostmark_.reset();if(mode_==postal::PrintMode::Calibration)mode_=postal::PrintMode::Full;}
        return true;
    case Action::ModeOverlay:
    case Action::ReviewFill:
    case Action::LoadValues: {
        if(action==Action::ModeOverlay){
            mode_=postal::PrintMode::Overlay;
            if(owner)InvalidateRect(owner,nullptr,FALSE);
        }
        FillEditor editor{currentForm(),values_,dataPath_,{}};editor.batch=batch_;editor.back=back_;
        for(const auto& n:currentForm().side(back_).at("fill_layer")){
            auto it=std::find_if(editor.nodes.begin(),editor.nodes.end(),[&](const auto* other){
                return other->at("field")==n.at("field");});
            if(it==editor.nodes.end()) editor.nodes.push_back(&n);
            else if((*it)->value("postal_rule","").empty()&&!n.value("postal_rule","").empty()) *it=&n;
        }
        if(editor.nodes.empty())throw std::runtime_error("这一面没有可填写的栏目");
        if(fieldIndex>=0){
            const auto& key=currentForm().side(back_).at("fill_layer").at(fieldIndex).at("field");
            for(size_t i=0;i<editor.nodes.size();++i)
                if(editor.nodes[i]->at("field")==key){editor.initial=int(i);break;}
        }
        int result=int(panel::show(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(IDD_FILL_FORM),owner,
                           fillDialog,reinterpret_cast<LPARAM>(&editor)));
        if(result==-1)throw std::runtime_error("无法打开填写窗口，请检查程序资源");
        if(result==IDOK || result==IDC_FILL_EXTRA){
            values_=std::move(editor.values);batch_=std::move(editor.batch);
            if(!batch_.empty()){
                batch_[0]=values_;serial_=false;copies_=1;
            }
            if(result==IDC_FILL_EXTRA){
                pendingPostmark_.reset();
                overlay_=Overlay::None;
                addField_=true;
                if(mode_==postal::PrintMode::Calibration)mode_=postal::PrintMode::Full;
                layout(width_,height_);
            }
            if(mode_==postal::PrintMode::Blank)mode_=postal::PrintMode::Full;
        }
        return true;
    }
    case Action::PlacePostmark: {
        addField_=false;
        auto mark = pendingPostmark_.value_or(postmark_.value_or(postal::Postmark{}));
        const auto stampFile=dataPath_+L"\\LastPostmark.json";
        if(!dataPath_.empty()&&GetFileAttributesW(stampFile.c_str())!=INVALID_FILE_ATTRIBUTES){
            try{
                auto v=postal::loadValues(stampFile);
                for(int i=0;i<2;i++){
                    std::string k=i?"exchange":"regular";
                    auto r=postal::wide(v.at(k+"Region")),o=postal::wide(v.at(k+"Office")),n=postal::wide(v.at(k+"Number"));
                    if(r.size()>=2&&r.size()<=14&&!o.empty()&&o.size()<=18&&n.size()<=3)lastStamp[i]={r,o,n};
                }
            }catch(const std::exception&){ /* Invalid preferences must never prevent opening the studio. */ }
        }
        if (mark.date.empty() && mark.style!=postal::PostmarkStyle::Prepaid) {
            SYSTEMTIME now{};
            GetLocalTime(&now);
            wchar_t date[32]{};
            swprintf_s(date, L"%04u.%02u.%02u.%02u", now.wYear, now.wMonth, now.wDay, now.wHour);
            mark.date = date;
        }
        INT_PTR result;
        do {
            stampLayers={{-1,L"当前图层 · "+(mark.region.empty()?L"新印章":mark.region)}};
            if(postmark_&&!pendingPostmark_){
                for(size_t i=0;i<marks_.size();i++)if(marks_[i].back==back_)
                    stampLayers.emplace_back(int(i),std::to_wstring(i+1)+L" · "+marks_[i].region+L" "+marks_[i].office);
            }
            result=panel::show(GetModuleHandleW(nullptr), MAKEINTRESOURCEW(IDD_POSTMARK), owner,
                                           postmarkDialog, reinterpret_cast<LPARAM>(&mark));
            if(result>=3000 && postmark_ && size_t(result-3000)<marks_.size()){
                std::swap(*postmark_,marks_[result-3000]);mark=*postmark_;
            }else break;
        }while(true);
        stampLayers.clear();draft={};
        if(result==IDOK || result==IDC_MARK_ADD){
            if(!dataPath_.empty()&&mark.style<postal::PostmarkStyle::Machine){
                postal::Values v;
                for(int i=0;i<2;i++){
                    std::string k=i?"exchange":"regular";
                    v[k+"Region"]=postal::utf8(lastStamp[i].region);
                    v[k+"Office"]=postal::utf8(lastStamp[i].office);
                    v[k+"Number"]=postal::utf8(lastStamp[i].sequence);
                }
                try{postal::writeFields(stampFile,v);}catch(const std::exception&){ /* Keep session defaults on a read-only volume. */ }
            }
            const auto b=postal::postmarkBounds(mark);
            if(b.Width>currentForm().width() || b.Height>currentForm().height()){
                panel::notify(owner,L"当前纸样装不下这枚印章，请选择更小的印章。",L"印章",MB_OK);return true;
            }
            if(result==IDOK && postmark_ && postmark_->back==back_ && b.X>=0 && b.Y>=0 &&
               b.GetRight()<=currentForm().width() && b.GetBottom()<=currentForm().height()){
                postmark_=mark;pendingPostmark_.reset();
            }else{
                if(result==IDOK && postmark_ && postmark_->back==back_)postmark_.reset();
                pendingPostmark_=mark;
            }
            if(mode_==postal::PrintMode::Blank||mode_==postal::PrintMode::Calibration)mode_=postal::PrintMode::Full;
        }
        if (result == IDC_MARK_REMOVE) {
            if(pendingPostmark_)pendingPostmark_.reset();
            else if(marks_.empty())postmark_.reset();
            else {postmark_=marks_.back();marks_.pop_back();}
        }
        return true;
    }
    case Action::PaperVariant: {
        const auto group = currentForm().document.at("catalog").at("variant_set").get<std::string>();
        const auto menu = CreatePopupMenu();
        if (!menu) return true;
        std::vector<size_t> matches;
        for (size_t i=0;i<forms_.size();++i) {
            const auto meta=forms_[i].document.value("catalog",postal::Json::object());
            if (meta.value("variant_set","")!=group) continue;
            matches.push_back(i);
            const auto entry=postal::wide(meta.at("variant").get<std::string>())+L"　"+paperName(forms_[i]);
            AppendMenuW(menu, MF_STRING | (i==templateIndex_ ? MF_CHECKED : 0), matches.size(), entry.c_str());
        }
        RECT client{};
        GetClientRect(owner,&client);
        const auto control=bounds(Action::PaperVariant);
        POINT anchor{static_cast<LONG>(control.X*client.right/width_),
                     static_cast<LONG>(control.GetBottom()*client.bottom/height_)};
        ClientToScreen(owner,&anchor);
        const auto selected=panel::menu(owner,menu,anchor);
        DestroyMenu(menu);
        if (selected>0 && static_cast<size_t>(selected)<=matches.size() && matches[selected-1]!=templateIndex_) {
            auto values=std::move(values_);
            const auto reverse=back_;
            activateForm(matches[selected-1],now);
            values_=std::move(values);
            back_=reverse && currentForm().hasBack();
        }
        return true;
    }
    case Action::ScanImport:
        if (editor_.importScan(owner)) layout(width_, height_);
        return true;
    case Action::ScanSave: {
        const auto path = postal::chooseFormFile(owner, true, L"邮政模板 (*.cpform)\0*.cpform\0\0", L"cpform", dataPath_);
        if (!path.empty()) {
            forms_.push_back(editor_.save(path));
            activateForm(forms_.size() - 1, now);
        }
        return true;
    }
    case Action::ScanUndo: editor_.undo(); return true;
    case Action::PrintReview: case Action::TestPage:
        if (forms_.empty()) throw std::runtime_error("请先打开原件模板");
        reloadCalibration(storage);
        if (!target_.ready() && !defaultChecked_) {
            defaultChecked_ = true;
            try { target_.choose(owner, true); }
            catch (const std::exception&) { /* The user can still select another device. */ }
        }
        return false; // execute() opens the guidance panel.
    case Action::ChoosePrinter:
        if (target_.choose(owner)) paperRejected_ = false;
        return true;
    case Action::CounterMode: {
        const auto& f=currentForm();const auto& doc=f.document;
        if(!doc.contains("counter"))return true;
        const bool is2102=doc["id"]=="hd-248"||doc["id"]=="hd-317"||doc["id"]=="hd-251";
        bool shift=doc.value("counter_shift",false),star=doc.value("counter_star",is2102),showCode=doc.value("counter_barcode",true);
        auto menu=CreatePopupMenu();
        AppendMenuW(menu,MF_STRING,1,L"常规规整模式");
        AppendMenuW(menu,MF_STRING,2,L"营业柜台机打模式");
        AppendMenuW(menu,MF_STRING,3,shift?L"关闭模拟针打微偏":L"开启模拟针打微偏（贴近窗口机打效果）");
        if(is2102){
            AppendMenuW(menu,MF_STRING,4,star?L"改用手写打叉（×）":L"改用机打星号（*，默认）");
        }
        if(is2102){
            AppendMenuW(menu,MF_STRING,5,showCode?L"隐藏条码标签下联贴纸":L"附带条码标签下联贴纸");
        }
        RECT client{};GetClientRect(owner,&client);
        float scale=client.right/(inspector_.GetRight()+nav_.X);
        auto r=bounds(Action::CounterMode);
        POINT pt{LONG((r.X+210)*scale),LONG(r.GetBottom()*scale)+6};ClientToScreen(owner,&pt);
        int cmd=panel::menu(owner,menu,pt);DestroyMenu(menu);
        if(!cmd)return true;
        auto next=postal::counterForm(f,cmd!=1,cmd==3?!shift:shift,cmd==4?!star:star,cmd==5?!showCode:showCode);
        if(cmd!=1){
            SYSTEMTIME t{};GetLocalTime(&t);char date[32]{};
            sprintf_s(date,"%04d.%02d.%02d.%02d",t.wYear,t.wMonth,t.wDay,t.wHour);
            const char* svc="外埠普通包裹";
            for(auto pair:postal::Values{{"district","北京"},{"branch","学院路"},{"serial_no","1"},{"counter_date",date},
                {"query","https://www.ems.com.cn/"},{"qr_data","http://yjcx.chinapost.com.cn/"},{"transport","航空"},{"payment","自贴票"},{"insured_fee","0.00"},{"insured_value",""},{"volume","0"},
                {"bao_jia_jin_e_ren_min_bi_248_002","0.0元"},{"te_bie_ti_kuan_quan_248_003","0"},
                {"bao_jia_jin_e_ren_min_bi_251_002","0.0元"},{"te_bie_ti_kuan_quan_251_003","0"},{"counter_service",svc},
                {"receipt_code","PH10000000001"},{"accepting_clerk","测试员"},
                {"recipient_phone","13800000000"},{"recipient_postcode","200433"},
                {"sender_phone","13900000000"},{"sender_postcode","100023"},
                {"sender","寄件人"},{"contents","明信片 1件"},{"receipt_weight","537"},{"fee","8.00"},{"receipt_fee","8.00"}})
                if(next.document.at("fields").contains(pair.first)){
                    values_.insert(pair);
                    for(auto& row:batch_)row.insert(pair);
                }
            if(values_.count("han_jian_hao_ma_248_001"))values_.emplace("tracking_number",values_.at("han_jian_hao_ma_248_001"));
            if(values_.count("han_jian_hao_ma_251_001"))values_.emplace("tracking_number",values_.at("han_jian_hao_ma_251_001"));
        }else if(doc["id"]=="hd-248"||doc["id"]=="hd-317"){
            if(values_.count("tracking_number"))values_["han_jian_hao_ma_248_001"]=values_.at("tracking_number");
        }else if(doc["id"]=="hd-251"){
            if(values_.count("tracking_number"))values_["han_jian_hao_ma_251_001"]=values_.at("tracking_number");
        }
        // Keep the catalog form immutable. Only the active job owns the switched layer.
        measuredNotice_=std::move(next);
        layout(width_,height_);
        InvalidateRect(owner,nullptr,FALSE);return true;
    }
    case Action::ExportFile: {
        HMENU menu=makeExportMenu(batch_.size());
        RECT client{};GetClientRect(owner,&client);
        float factor=client.right/(inspector_.GetRight()+nav_.X);
        auto anchor=bounds(Action::ExportFile);
        POINT pt{LONG(anchor.GetRight()*factor),LONG(anchor.GetBottom()*factor)+6};ClientToScreen(owner,&pt);
        int selected=panel::menu(owner,menu,pt);
        DestroyMenu(menu);
        if(!selected)return true;
        if(selected==clearCsvCommand){
            clearCsvBatch();
            return true;
        }
        if(selected==9)return formCommand(owner,Action::SheetLayout,now,storage);
        if(selected==2&&!placement_.anchor){
            formCommand(owner,Action::SheetLayout,now,storage);
            if(!placement_.anchor)return true;
        }
        auto job=printPage(false);
        job.back=back_;job.marks=marks_;job.postmark=postmark_;
        job.scaleX=job.scaleY=1;
        if(selected==1||selected>=10||!job.placement.anchor){
            job.placement.anchor=0;job.offsetX=job.offsetY=0;
        }
        const bool pdf=selected<3||selected==11,svg=selected==8||selected==10;
        auto path=postal::chooseFormFile(owner,true,pdf?L"矢量 PDF\0*.pdf\0\0":svg?L"矢量 SVG\0*.svg\0\0":L"PNG 图像\0*.png\0\0",
            pdf?L"pdf":svg?L"svg":L"png",dataPath_);
        if(!path.empty())postal::exportSheet(currentForm(),values_,job,path,pdf||svg?0:selected<5?300:600,selected==4||selected==6||selected==7,selected==7||selected==8,svg,pdf&&job.serial?copies_:1,selected==11,pdf&&!batch_.empty()?&batch_:nullptr);
        return true;
    }
    case Action::SheetLayout: {
        PlacementDialog state{placement_,target_,pdfCase_};
        if(panel::show(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(IDD_PLACEMENT),owner,
            placementDialog,reinterpret_cast<LPARAM>(&state))==IDOK){
            auto p=state.choice;
            if(p.anchor){
                auto size=p.stock?std::make_pair(p.width,p.height):target_.paper();const auto& f=currentForm();float gap=p.gap/10.f;
                if(!p.cols)p.cols=int((size.first+gap)/(f.width()+gap));
                if(!p.rows)p.rows=int((size.second+gap)/(f.height()+gap));
                if(p.rows<1||p.cols<1||p.rows*p.cols>200||p.cols*(f.width()+gap)>size.first+gap+.01f||p.rows*(f.height()+gap)>size.second+gap+.01f)
                    throw std::runtime_error("拼版超出承印纸，请调整行列或间距");
            }
            placement_=p;
            paperRejected_=false;
        }
        return true;
    }
    case Action::MatchPaper:
        if (!target_.ready()) throw std::runtime_error("请先选择打印机");
        if (currentForm().document.at("id") == "pb-hui-06" && (replay_ || templateIndex_ < builtinCount_)) {
            auto size = target_.paper();
            if(panel::show(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(IDD_MEASURE),owner,
                measureDialog,reinterpret_cast<LPARAM>(&size))!=IDOK)return true;
            auto measured = replay_ ? *replay_ : forms_[templateIndex_];
            const float sx = size.first / measured.width(), sy = size.second / measured.height();
            if (!(sx > 0 && sy > 0 && std::abs(sx/sy-1) < 0.06f))
                throw std::runtime_error("请输入与预印取款通知单比例相符的实测宽高。");
            const auto msg = L"请实测预印取款通知单。宽高是否为 " + devicePaper(size) +
                L"？确认后本次可打印底图或套打。请先用同尺寸白纸测试。";
            if (panel::notify(owner,msg.c_str(),L"核对 PB 汇 06 实物尺寸",MB_YESNO|MB_DEFBUTTON2|MB_ICONQUESTION)!=IDYES)
                return true;
            measured.artwork(false);
            measured.artwork(true);
            auto& doc = measured.document;
            for (auto* side : {&doc,&doc.at("back")}) {
                for (auto& node : side->at("fill_layer")) {
                    for (int j=0;j<4;++j)
                        node["box"][j] = node["box"][j].get<float>() * (j%2 ? sy : sx);
                    if (node.contains("size")) node["size"] = node["size"].get<float>() * (std::min)(sx,sy);
                }
            }
            doc["paper"]["width"]=size.first;
            doc["paper"]["height"]=size.second;
            doc["recommended_paper_size_mm"]=doc["paper"];
            doc["standard"]["physical_verified"]=true;
            doc["standard"]["print_policy"]="all";
            measuredNotice_=std::move(measured);
            paperRejected_=false;
            return true;
        }
        { const bool ink=placement_.paperInk; placement_={}; placement_.paperInk=ink; }
        paperRejected_ = !target_.matchPaper(currentForm());
        return true;
    case Action::TuneGlobal: case Action::TuneDevice: {
        if (action == Action::TuneDevice && !target_.ready()) {
            throw std::runtime_error("请在打印预览中先选择打印机");
        }
        auto updated = postal::loadPrintProfiles(storage);
        auto& setting = action == Action::TuneGlobal ? updated.global : updated.devices[target_.name()];
        const auto scope = action == Action::TuneGlobal ? std::wstring(L"全局 · 所有设备")
                          : L"单打印机 · " + target_.name();
        if (postal::editCalibration(owner, scope, setting)) {
            postal::savePrintProfiles(storage, updated);
            profiles_ = std::move(updated);
            calibrationReady_ = true;
        }
        return true;
    }
    case Action::SendPrint: {
        if(mode_==postal::PrintMode::Overlay && values_.empty() && !postmark_ && !pendingPostmark_)
            return formCommand(owner,Action::ReviewFill,now,storage);
        if (pendingPostmark_) throw std::runtime_error("请先在工作台预览上放置日戳，或移除待放置的日戳");
        if (!currentForm().allowsPrint(mode_)) throw std::runtime_error("此标准图样含示例或缺实物规格，当前模式仅供预览");
        if (!target_.ready()) {
            if (target_.choose(owner)) paperRejected_ = false;
            return true; // Show the reported stock before submitting any job.
        }
        if(customStockMismatch(placement_,target_))
            throw std::runtime_error(postal::customStockHint);
        if(placement_.anchor&&placement_.stock>=1&&placement_.stock<=4)
            target_.selectSheet(placement_.stock<=2?DMPAPER_A4:DMPAPER_A3,placement_.stock%2==0);
        if (!placement_.anchor && !target_.matches(currentForm())) {
            throw std::runtime_error("请先按模板匹配纸张，或在驱动属性中选好尺寸和方向");
        }
        reloadCalibration(storage);
        if (!calibrationReady_) throw std::runtime_error("校准配置暂不可读取，请检查资料目录");
        auto job = printPage(false);
        job.back = back_;
        job.serial=serial_ && mode_!=postal::PrintMode::Blank && mode_!=postal::PrintMode::Calibration;job.postmark = postmark_;job.marks=marks_;
        if(!batch_.empty()){
            if(job.serial||copies_!=1||mode_==postal::PrintMode::Blank||mode_==postal::PrintMode::Calibration)
                throw std::runtime_error("CSV 请使用同号、1 份套打或合成模式");
            if(panel::notify(owner,(L"将按 CSV 顺序打印 "+std::to_wstring(batch_.size())+L" 条记录，是否继续？").c_str(),L"批量打印",MB_YESNO|MB_DEFBUTTON2)!=IDYES)return true;
        }
        target_.submit(currentForm(), values_, job, copies_, pdfOutput_.empty()?nullptr:pdfOutput_.c_str(), duplex_,batch_.empty()?nullptr:&batch_);
        try {
            postal::archiveJob(storage,currentForm(),values_,job,copies_,duplex_,target_.name(),batch_);
        } catch (...) {
            panel::notify(owner,L"打印作业已提交，但历史记录保存失败。请检查资料目录，勿重复提交。",L"打印历史",MB_ICONWARNING);
        }
        if (mode_ == postal::PrintMode::Calibration) mode_ = postal::PrintMode::Full;
        overlay_ = Overlay::None;
        layout(width_, height_);
        return true;
    }
    case Action::DeleteBox:editor_.eraseSelected();return true;
    case Action::ToolField: case Action::ToolBarcode: case Action::ToolQr: case Action::ToolCheck:case Action::ToolMove:
        editor_.tool(static_cast<postal::EditorTool>(static_cast<int>(action) - static_cast<int>(Action::ToolField)));
        return true;
    default: return false;
    }
}

void Workspace::draw(Graphics& g, Action hovered, Action pressed, Action focused,
                     bool maximized, Backdrop backdrop, DWORD now) const {
    const auto p = palette(preferences_.dark);
    const auto titleX = nav_.X;
    roundGradient(g, {titleX, 13, 29, 29}, 9, Color(0xff227d68), Color(0xff0b5248));
    roundStroke(g, {titleX, 13, 29, 29}, 9, alpha(p.sheen, 150));
    roundStroke(g, {titleX + 6, 21, 17, 12}, 2, Color(0xffedfffa), 1.2f);
    line(g, Color(0xffedfffa), 1.2f, titleX + 7, 22, titleX + 14.5f, 27.5f);
    line(g, Color(0xffedfffa), 1.2f, titleX + 14.5f, 27.5f, titleX + 22, 22);
    label(g, L"邮境 (PostGlass)", {titleX + 40, 10, width_ - 201, 35}, 14, p.text, true);

    for (auto action : {Action::Minimize, Action::Maximize, Action::Close}) {
        const auto rect = bounds(action);
        const bool closeHover = action == Action::Close && hovered == action;
        if (hovered == action || pressed == action) {
            roundFill(g, rect, 9, closeHover ? Color(0xffbf404d) : p.control);
        }
        icon(g, action, rect.X + rect.Width / 2, rect.Y + rect.Height / 2,
             closeHover ? Color(0xffffffff) : p.text, maximized);
    }
    line(g, alpha(p.edge, 122), 1, nav_.X, 55, inspector_.GetRight(), 55);
    label(g, page_ == Action::StorageSettings ? L"存储管理" :
          page_ == Action::Editor ? L"底图标定编辑器" : pages[pageIndex(page_)].name,
          {nav_.X + 1, 55, 320, nav_.Y - 57}, 28, p.text, true);

    glassCard(g, nav_, 16, p);
    glassCard(g, main_, 16, p);
    glassCard(g, inspector_, 16, p);
    label(g, L"工作区", at(nav_, 19, 15, nav_.Width - 38, 22), 12, p.muted, true);

    const float progress = ease((now - transition_) / static_cast<float>(transitionDuration));
    const float target = static_cast<float>(pageIndex(page_));
    const float position = animating(now) ? selectionFrom_ + (target - selectionFrom_) * progress : target;
    const auto selected = at(nav_, 10, 47 + position * 47, nav_.Width - 20, 41);
    roundGradient(g, selected, 12, p.selected, alpha(p.selected, 120));
    roundStroke(g, selected, 12, alpha(p.edge, 175));
    roundFill(g, {selected.X + 2, selected.Y + 13, 3, 15}, 1.5f, p.accent);
    for (const auto& page : pages) {
        const auto rect = bounds(page.action);
        if (page.action == hovered && page.action != page_) {
            roundFill(g, rect, 11, alpha(p.control, 150));
        }
        const auto tone = page.action == page_ ? p.accent : p.muted;
        icon(g, page.action, rect.X + 19, rect.Y + 20, tone);
        label(g, page.name, {rect.X + 36, rect.Y, rect.Width - 39, rect.Height}, 14,
              page.action == page_ ? p.accent : p.text, page.action == page_);
    }
    if (page_ == Action::Library) {
        for (const auto& item : catalogGroups) {
            const auto rect = bounds(item.action);
            const bool selectedGroup = !browsingAtlas_ && catalogGroup_ == item.action;
            button(g, rect, item.action, hovered, pressed, p, selectedGroup);
            label(g, item.label, rect, 10, selectedGroup ? p.accent : p.text, false, StringAlignmentCenter);
        }
    }

    const auto theme = bounds(Action::Appearance);
    line(g, p.divider, 1, nav_.X + 14, theme.Y - 7, nav_.GetRight() - 14, theme.Y - 7);
    if (hovered == Action::Appearance) roundFill(g, theme, 11, p.control);
    icon(g, Action::Appearance, theme.X + 18, theme.Y + 18, p.muted);
    label(g, preferences_.followSystem ? L"跟随系统" : preferences_.dark ? L"深色外观" : L"浅色外观",
          {theme.X + 34, theme.Y, theme.Width - 35, theme.Height}, 12, p.muted);

    const auto clip = g.Save();
    g.SetClip(at(main_, 6, 6, main_.Width - 12, main_.Height - 12));
    if (animating(now)) g.TranslateTransform((1 - progress) * 9, 0);
    if (page_ == Action::Workbench) drawWorkbench(g, p, hovered, pressed);
    else drawPage(g, p, hovered, pressed);
    g.Restore(clip);

    if(page_!=Action::History)drawInspector(g, p, hovered, pressed);
    const auto footer = height_ - 31;
    roundFill(g, {nav_.X + 4, footer + 13, 6, 6}, 3, p.accent);
    label(g, L"本地工作区", {nav_.X + 16, footer + 1, 142, 29}, 11, p.muted);
    const wchar_t* material = backdrop == Backdrop::Mica ? L"Mica" :
                              backdrop == Backdrop::Acrylic ? L"Acrylic" : L"软件玻璃";
    label(g, material, {inspector_.GetRight() - 99, footer + 1, 99, 29},
          11, p.muted, false, StringAlignmentFar);

    drawOverlay(g, p, hovered, pressed);
    if (contains(focused)) {
        auto rect = bounds(focused);
        rect.Inflate(-1, -1);
        roundStroke(g, rect, 10, p.focus, 1.6f);
    }
    if (const wchar_t* tip = (hovered != Action::None && contains(hovered)) ? tooltipText(hovered) : nullptr) {
        const auto anchor = bounds(hovered);
        Gdiplus::Font tipFont(L"Microsoft YaHei UI", 11.0f, Gdiplus::FontStyleRegular, Gdiplus::UnitPixel);
        RectF measured{};
        g.MeasureString(tip, -1, &tipFont, Gdiplus::PointF(0, 0), &measured);
        const float maxW = (std::min)(width_ - 28.0f, 480.0f);
        const float tw = (std::min)(maxW, measured.Width + 24.0f);
        const float th = 28.0f;
        float tx = anchor.X + (anchor.Width - tw) / 2.0f;
        tx = (std::max)(12.0f, (std::min)(width_ - tw - 12.0f, tx));
        float ty = anchor.GetBottom() + 7.0f;
        if (ty + th > height_ - 12.0f) ty = (std::max)(12.0f, anchor.Y - th - 7.0f);
        const RectF box{tx, ty, tw, th};
        roundFill(g, {tx, ty + 2, tw, th}, 8, Color(60, 0, 0, 0));
        roundFill(g, box, 8, alpha(preferences_.dark ? Color(0xff1e292c) : Color(0xfffdfefe), 248));
        roundStroke(g, box, 8, alpha(p.accent, 150), 1.0f);
        label(g, tip, {tx + 10, ty + 1, tw - 20, th - 2}, 11, p.text, false, StringAlignmentCenter);
    }
}

static bool annotationOnly(const postal::Form& form){
    const auto& fields=form.document.at("fields");
    return form.document.value("field_count",fields.size())==fields.count("local_note")+fields.count("back_note");
}

static std::wstring plateTitle(const postal::Form& form,bool back){
    const auto& entry = entry031(form);
    std::wstring name;
    if (entry.title && *entry.title) {
        if (entry.code && *entry.code && std::wcscmp(entry.code, L"—") != 0)
            name = std::wstring(entry.code) + L" " + entry.title;
        else
            name = entry.title;
    } else {
        name = form.name();
        const auto pos = name.find(L" · 作用：");
        if (pos != std::wstring::npos) name.resize(pos);
    }
    if(!form.hasBack())return name;
    if(form.referenceBack())return back?L"邮 1224 · 背面展开图 250 × 140 mm · 仅供参考":name;
    if(!form.duplexSheet()){
        auto pos=name.find(L" ｜ ");
        if(pos!=std::wstring::npos)name.resize(pos);
        return name+(back?L" · 第二联":L" · 第一联");
    }
    for(auto tag:{L" · 正面",L" · 正 面",L" · 图1 正面",L"（正面）",L" 正面（"}){
        auto pos=name.find(tag);
        if(pos!=std::wstring::npos)name.resize(pos);
    }
    return name+(back?L" · 背面":L" · 正面");
}

void Workspace::drawWorkbench(Graphics& g, const Palette& p, Action hovered, Action pressed) const {
    const auto title = (currentForm().previewSizeOnly()||(back_&&currentForm().referenceBack())) ? L"仅供预览" : !placement_.paperInk ? L"预印彩纸 · 仅印油墨" : L"点击蓝框填写";
    if(currentForm().document.contains("counter")){
        auto rect=bounds(Action::CounterMode);
        bool active=currentForm().document.value("machine_active",false);
        button(g,rect,Action::CounterMode,hovered,pressed,p,active);
        label(g,active?L"营业柜台机打模式 ▾":L"常规规整模式 ▾",rect,12,p.text,false,StringAlignmentCenter);
    }else label(g, title, at(main_, 19, 11, main_.Width - (currentForm().hasBack() ? 298.0f : 228.0f), 28), 18, p.text, true);
    const auto caption = addField_ ? L"拖动框选要填写的区域，松开后输入内容" : pendingPostmark_ ? L"在纸样上按住拖动放置印章" : plateTitle(currentForm(),back_);
    label(g, caption.c_str(), at(main_, 20, 46, main_.Width - 38, 18), 12, p.muted);
    const auto mark = bounds(Action::PlacePostmark);
    button(g, mark, Action::PlacePostmark, hovered, pressed, p, pendingPostmark_.has_value() || postmark_.has_value());
    label(g, L"日戳/印章", mark, 11, p.text, false, StringAlignmentCenter);
    const auto load = bounds(Action::LoadValues);
    button(g, load, Action::LoadValues, hovered, pressed, p);
    label(g, L"填写单据", load, 12, p.text, false, StringAlignmentCenter);
    if (currentForm().hasBack()) {
        const auto side = bounds(Action::SwitchSide);
        button(g, side, Action::SwitchSide, hovered, pressed, p, back_);
        const auto caption = currentForm().referenceBack()?(back_?L"展开图":L"正面"):currentForm().duplexSheet() ? (back_ ? L"背面" : L"正面") : (back_ ? L"存根联" : L"收据联");
        label(g, caption, side, 12, p.text, false, StringAlignmentCenter);
    }
    const auto grid = bounds(Action::Grid);
    button(g, grid, Action::Grid, hovered, pressed, p, showGrid_);
    icon(g, Action::Grid, grid.X + 16, grid.Y + 16, p.accent);

    roundGradient(g, canvas_, 16, p.canvas, alpha(p.canvas, 226));
    roundStroke(g, canvas_, 16, p.edge);
    if (showGrid_) {
        SolidBrush dot(p.dots);
        for (float y = canvas_.Y + 13; y < canvas_.GetBottom() - 8; y += 13) {
            for (float x = canvas_.X + 13; x < canvas_.GetRight() - 8; x += 13) {
                g.FillEllipse(&dot, x, y, 1.6f, 1.6f);
            }
        }
    }
    drawPaper(g, previewArea(), p);
    if(contains(Action::AddField)){
        auto box=bounds(Action::AddField);
        button(g,box,Action::AddField,hovered,pressed,p,addField_);
        label(g,addField_?L"取消补填":L"＋ 补填",box,13,p.text,true,StringAlignmentCenter);
    }
    if(extraDrag_){
        RectF box{std::min(extraStart_.X,extraEnd_.X),std::min(extraStart_.Y,extraEnd_.Y),
                  std::abs(extraEnd_.X-extraStart_.X),std::abs(extraEnd_.Y-extraStart_.Y)};
        roundFill(g,box,1,Color(55,0,140,150));roundStroke(g,box,1,p.accent,1.4f);
    }
    const auto toolbar = bounds(Action::ZoomReset);
    const RectF capsule{toolbar.X - 35, toolbar.Y - 1, 140, 32};
    roundFill(g, capsule, 11, p.glassTop);
    roundStroke(g, capsule, 11, p.edge);
    for (const auto action : {Action::ZoomOut, Action::ZoomReset, Action::ZoomIn}) {
        const auto rect = bounds(action);
        if (action == hovered || action == pressed) button(g, rect, action, hovered, pressed, p);
        if (action == Action::ZoomReset) {
            const auto value = std::to_wstring(zoom_) + L"%";
            label(g, value.c_str(), rect, 12, p.text, true, StringAlignmentCenter);
        } else {
            icon(g, action, rect.X + rect.Width / 2, rect.Y + rect.Height / 2, p.muted);
        }
    }
}

void Workspace::drawPaper(Graphics& g, RectF area, const Palette& p) const {
    if (area.Width <= 0 || area.Height <= 0) return;
    const auto& paper = currentForm();
    const auto sheet = paperRect(area);
    if (sheet.Width <= 0) return;
    const float scale = sheet.Width / printPage(true).sheetWidth;
    const auto x = sheet.X, y = sheet.Y, w = sheet.Width, h = sheet.Height;
    const auto state = g.Save();
    g.SetClip(area);
    bool contour=false;
    if(!placement_.anchor&&!paper.previewSizeOnly()&&mode_!=postal::PrintMode::Calibration){
        auto st=g.Save();g.TranslateTransform(x,y+3);g.ScaleTransform(scale,scale);
        SolidBrush shadow(alpha(p.shadow,38));
        contour=paper.artwork(back_).drawPaper(g,paper.width(),paper.height(),shadow);
        g.Restore(st);
        if(contour){
            st=g.Save();g.TranslateTransform(x,y);g.ScaleTransform(scale,scale);SolidBrush base(Color::White);
            paper.artwork(back_).drawPaper(g,paper.width(),paper.height(),base);g.Restore(st);
        }
    }
    if(!contour)for (int step = 2; step > 0; --step) {
        const auto spread = static_cast<float>(step*3);
        roundFill(g, {x - spread, y + 4 - spread / 2, w + spread * 2, h + spread * 1.2f},
                  5 + spread, alpha(p.shadow, 15));
    }
    if(!contour)roundFill(g, {x, y, w, h}, 4, Color(0xfffefefd));

    g.TranslateTransform(x, y);
    g.ScaleTransform(scale, scale);
    auto page = printPage(true);
    page.back = back_;
    page.postmark = postmark_;page.marks=marks_;
    const bool edit=overlay_==Overlay::None && !pendingPostmark_ && mode_!=postal::PrintMode::Calibration;
    // Show the stock while editing. Print review and GDI always use the selected mode.
    if(overlay_==Overlay::None && page.mode==postal::PrintMode::Overlay)page.mode=postal::PrintMode::Full;
    postal::renderForm(g, paper, values_, page);
    g.Restore(state);
    if(edit){
        auto saved=g.Save();
        g.SetClip(area,CombineModeIntersect);
        if(postmark_ && postmark_->back==back_ && mode_!=postal::PrintMode::Blank){
            auto b=postal::postmarkBounds(*postmark_);
            Pen selection(Color(185,0,133,144),1);selection.SetDashStyle(DashStyleDash);
            g.DrawRectangle(&selection,fieldRect({{"box",{b.X,b.Y,b.Width,b.Height}}},sheet,page));
        }
        SolidBrush tint(Color(32,0,153,160));
        Pen line(Color(160,0,133,144),.85f);
        for(const auto& node:paper.side(back_).at("fill_layer")){
            if(node.value("stamp_param",false))continue;
            auto box=fieldRect(node,sheet,page);
            g.FillRectangle(&tint,box);
            g.DrawRectangle(&line,box);
            const auto type = node.value("type", "");
            if (type == "barcode" || type == "qr" || type == "datamatrix") {
                const auto fieldKey = node.value("field", "");
                const auto it = values_.find(fieldKey);
                if (it == values_.end() || it->second.empty()) {
                    const auto& fields = paper.document.at("fields");
                    const int rotation = node.value("rotation", 0);
                    const auto savedPh = rotation ? g.Save() : 0;
                    RectF localBox = box;
                    if (rotation) {
                        g.TranslateTransform(box.X + box.Width / 2, box.Y + box.Height / 2);
                        g.RotateTransform(static_cast<float>(rotation));
                        localBox = {-box.Height / 2, -box.Width / 2, box.Height, box.Width};
                    }
                    if (type == "barcode") {
                        SolidBrush bar(Color(55, 60, 85, 90));
                        const float barX0 = localBox.X + localBox.Width * 0.08f;
                        const float barW = localBox.Width * 0.84f;
                        const float barY = localBox.Y + localBox.Height * 0.14f;
                        const float barH = localBox.Height * 0.50f;
                        static constexpr float pattern[] = {0.0f,0.03f,0.07f,0.10f,0.14f,0.19f,0.23f,0.27f,0.32f,0.35f,0.40f,0.44f,0.49f,0.53f,0.57f,0.62f,0.66f,0.71f,0.75f,0.80f,0.84f,0.89f,0.93f,0.97f};
                        for (size_t k = 0; k < std::size(pattern); ++k) {
                            const float bw = barW * ((k % 3 == 0) ? 0.024f : (k % 2 == 0) ? 0.015f : 0.010f);
                            g.FillRectangle(&bar, barX0 + barW * pattern[k], barY, bw, barH);
                        }
                        std::wstring hint = L"点击此处输入条码号码";
                        if (fields.contains(fieldKey) && fields.at(fieldKey).is_string()) {
                            const auto raw = postal::wide(fields.at(fieldKey).get<std::string>());
                            if (!raw.empty()) hint = L"点击输入：" + raw;
                        }
                        const float fontSize = std::clamp(localBox.Height * 0.14f, 8.5f, 13.0f);
                        label(g, hint.c_str(), {localBox.X + 4, localBox.Y + localBox.Height * 0.68f, localBox.Width - 8, localBox.Height * 0.28f},
                              fontSize, Color(195, 32, 74, 80), false, StringAlignmentCenter);
                    } else {
                        const float fontSize = std::clamp(std::min(localBox.Width, localBox.Height) * 0.16f, 9.0f, 12.5f);
                        label(g, L"点击输入二维码内容", localBox, fontSize, Color(195, 32, 74, 80), false, StringAlignmentCenter);
                    }
                    if (rotation) g.Restore(savedPh);
                }
            }
        }
        g.Restore(saved);
    }
}

void Workspace::drawPage(Graphics& g, const Palette& p, Action hovered, Action pressed) const {
    const float width = main_.Width - 40;
    auto drawButton = [&](Action action, const wchar_t* caption, bool selected = false) {
        const auto rect = bounds(action);
        button(g, rect, action, hovered, pressed, p, selected);
        label(g, caption, rect, 13, selected ? p.accent : p.text, selected, StringAlignmentCenter);
    };
    switch (page_) {
    case Action::Library: {
        const auto atlasSize = std::count_if(forms_.begin()+builtinCount_,forms_.begin()+atlasEnd_,[](const auto& f){return f.previewSizeOnly();});
        const auto sectionCount = std::count_if(forms_.begin()+builtinCount_, forms_.begin()+atlasEnd_,
            [this](const auto& entry){ return entry.previewSizeOnly()==references_; });
        auto heading = browsingAtlas_ ? (references_ ? L"资料 · " : L"图鉴 · ") + std::to_wstring(sectionCount) + L" 张"
            : L"已加载 " + std::to_wstring(forms_.size()-atlasSize) + L" 个版面（含图鉴）";
        if (catalogRejected_ && !browsingAtlas_) heading += L"  ·  " + std::to_wstring(catalogRejected_) + L" 项无法加载";
        label(g, heading.c_str(), at(main_, 20, 16, main_.Width - 298, 34), 15, p.text, true);
        drawButton(Action::FirstGuide, L"新手引导");
        drawButton(Action::Atlas, browsingAtlas_ ? L"返回单式" : L"高清图鉴");
        if (browsingAtlas_) drawButton(Action::AtlasPdf, L"原版 PDF");
        else drawButton(Action::ImportForm, L"打开模板");
        const auto& term = browsingAtlas_ ? atlasQuery_ : catalogQuery_;
        const std::wstring search = term.empty() ? L"搜索单式编号、名称或用途（如 邮1101、CN22）" : L"搜索 · " + term;
        drawButton(Action::CatalogSearch, L"");
        if (contains(Action::ClearQuery)) drawButton(Action::ClearQuery,L"×");
        drawButton(Action::PrintableOnly, browsingAtlas_ ? (references_ ? L"返回图鉴" : L"参考资料") : L"仅可打印", browsingAtlas_ ? references_ : printableOnly_);
        if (!browsingAtlas_) {
            struct CapPill { Action action; CapFilter filter; const wchar_t* title; };
            static constexpr CapPill pills[]{
                {Action::CapAll, CapFilter::All, L"全部"},
                {Action::CapFillable, CapFilter::Fillable, L"可填空套打"},
                {Action::CapCounter, CapFilter::Counter, L"支持柜台机打"},
                {Action::CapBarcode, CapFilter::Barcode, L"支持连号条码"},
                {Action::CapReference, CapFilter::Reference, L"仅底图参考"},
            };
            for (const auto& cp : pills) {
                const auto r = bounds(cp.action);
                const bool sel = capFilter_ == cp.filter;
                button(g, r, cp.action, hovered, pressed, p, sel);
                label(g, cp.title, r, 11, sel ? p.accent : p.muted, sel, StringAlignmentCenter);
            }
        }
        if (catalogMatches_.empty()) {
            const auto empty = forms_.empty() ? L"暂无通过原件验收的中国邮政模板" : L"当前筛选条件下没有匹配项";
            label(g, empty, at(main_, 20, browsingAtlas_ ? 92.f : 126.f, width, 39), 14, p.muted);
        }
        for (size_t index = 0; index < catalogPageSize_ && catalogStart_ + index < catalogMatches_.size(); ++index) {
            const auto action = static_cast<Action>(static_cast<int>(Action::CatalogRow) + index);
            const auto rect = bounds(action);
            const auto formIndex = catalogMatches_[catalogStart_ + index];
            const auto& form = forms_[formIndex];
            button(g, rect, action, hovered, pressed, p, formIndex == detailIndex_);
            const auto& item=entry031(form);
            if(!index||item.group!=entry031(forms_[catalogMatches_[catalogStart_+index-1]]).group)
                label(g,groups031[item.group],at(rect,8,-20,rect.Width-12,19),11,p.muted,true);
            auto capsule=at(rect,7,5,104,26);
            roundFill(g,capsule,6,p.control);
            label(g,item.code,capsule,12,p.accent,true,StringAlignmentCenter);
            struct Badge { const wchar_t* text; Color bg, fg; float w; };
            std::vector<Badge> badges;
            if (form.previewSizeOnly()) {
                badges.push_back({L"仅参考", alpha(p.muted, 42), p.muted, 48.0f});
            } else {
                if (formHasCounter(form)) badges.push_back({L"机打", alpha(p.accent, 42), p.accent, 38.0f});
                if (formHasBarcode(form)) badges.push_back({L"条码", Color(48, 22, 118, 178), preferences_.dark ? Color(0xff7ec3f7) : Color(0xff145c96), 38.0f});
                if (formIsFillable(form)) badges.push_back({L"可套打", Color(44, 188, 112, 16), preferences_.dark ? Color(0xfff0b95e) : Color(0xff9a5a00), 48.0f});
            }
            float bx = rect.GetRight() - 8.0f;
            for (auto it = badges.rbegin(); it != badges.rend(); ++it) {
                bx -= it->w;
                RectF br{bx, rect.Y + 8.0f, it->w, 20.0f};
                roundFill(g, br, 5, it->bg);
                label(g, it->text, br, 10, it->fg, true, StringAlignmentCenter);
                bx -= 4.0f;
            }
            const float titleW = (std::max)(40.0f, bx - (rect.X + 122.0f) - 4.0f);
            label(g,item.title?item.title:form.name().c_str(),at(rect,122,0,titleW,36),14,p.text);
        }
        if (contains(Action::CatalogPrev)) drawButton(Action::CatalogPrev, L"上一页");
        if (contains(Action::CatalogNext)) drawButton(Action::CatalogNext, L"下一页");
        if (!catalogMatches_.empty()) {
            const auto range = std::to_wstring(catalogStart_ + 1) + L"–" +
                std::to_wstring((std::min)(catalogStart_ + catalogPageSize_, catalogMatches_.size())) +
                L" / " + std::to_wstring(catalogMatches_.size());
            label(g, range.c_str(), at(main_, 100, main_.Height - 43, main_.Width - 200, 31),
                  11, p.muted, false, StringAlignmentCenter);
        }
        break;
    }
    case Action::Settings:
        label(g, L"外观与动效", at(main_, 20, 16, width, 34), 19, p.text, true);
        label(g, L"界面主题", at(main_, 20, 77, width, 25), 13, p.muted);
        drawButton(Action::FollowSystem,L"跟随系统",preferences_.followSystem);
        drawButton(Action::Light, L"浅色", !preferences_.followSystem && !preferences_.dark);
        drawButton(Action::Dark, L"深色", !preferences_.followSystem && preferences_.dark);
        label(g, L"页面切换动画", at(main_, 20, 172, width, 25), 13, p.muted);
        drawButton(Action::Motion, preferences_.motion ? L"已开启" : L"已关闭", preferences_.motion);
        drawButton(Action::StorageSettings, L"存储管理");
        drawButton(Action::DesktopShortcut, L"创建桌面快捷方式");
        break;
    case Action::StorageSettings:
        label(g, L"资料存储目录", at(main_, 20, 29, width, 30), 18, p.text, true);
        label(g, dataPath_.c_str(), at(main_, 20, 69, width, 28), 12, p.muted);
        drawButton(Action::MoveData, L"更改目录并迁移资料");
        label(g, L"缓存目录", at(main_, 20, 158, width, 30), 18, p.text, true);
        label(g, cachePath_.c_str(), at(main_, 20, 193, width, 28), 12, p.muted);
        drawButton(Action::MoveCache, L"更改缓存目录");
        drawButton(Action::ClearCache, L"清理当前缓存");
        drawButton(Action::Backup,L"备份资料…");
        drawButton(Action::Restore,L"恢复资料…");
        break;
    case Action::Calibration: {
        label(g, L"打印校准", at(main_, 20, 16, width, 34), 19, p.text, true);
        label(g, L"先用测试页测量，再调整偏移和缩放", at(main_, 20, 54, width, 32), 12, p.muted);
        drawButton(Action::TuneGlobal, L"全局偏移与缩放");
        drawButton(Action::TuneDevice, L"单打印机偏移与缩放");
        drawButton(Action::TestPage, L"预览套打校准测试页");
        drawButton(Action::Editor, L"打开底图标定编辑器");
        break;
    }
    case Action::Editor:
        drawButton(Action::ScanImport, L"导入底图");
        if (editor_.draft()) {
            drawButton(Action::ScanUndo, L"撤销绘制");
            drawButton(Action::ScanSave, L"保存模板");
            const wchar_t* tools[]{L"字段", L"条码", L"二维码",L"勾选",L"选移",L"删除"};
            for (int index = 0; index < 6; ++index) {
                const auto action = static_cast<Action>(static_cast<int>(Action::ToolField) + index);
                drawButton(action, tools[index], index == static_cast<int>(editor_.tool()));
            }
            editor_.draw(g, editorArea(), p);
        } else {
            label(g, L"导入裁切至纸边的扫描件，再确认实物宽高", at(main_, 20, 62, width, 35), 13, p.muted);
        }
        break;
    default:
        break;
    }
}

void Workspace::drawInspector(Graphics& g, const Palette& p, Action hovered, Action pressed) const {
    if (forms_.empty()) {
        label(g, L"打印设置", at(inspector_, 17, 13, inspector_.Width - 34, 31), 18, p.text, true);
        label(g, L"打开原件模板后可打印", at(inspector_, 17, 58, inspector_.Width - 34, 30), 12, p.muted);
        return;
    }
    if(page_==Action::Library){
        if(catalogMatches_.empty()||detailIndex_>=forms_.size())return;
        auto& f=forms_[detailIndex_];auto& item=entry031(f);
        float w=inspector_.Width-32,y=12;
        auto row=[&](std::wstring t,bool bold=false){
            if(y+23<inspector_.Height-62)label(g,t.c_str(),at(inspector_,16,y,w,23),bold?14:12,bold?p.text:p.muted,bold);
            y+=24;
        };
        row(L"单式详情",true);row(item.code,true);
        auto wrap=[&](std::wstring t){
            // Visual-width wrapping with basic CJK kinsoku (never orphan closing punctuation on a new line).
            auto isNoBreakStart=[](wchar_t ch){
                return wcschr(L")）]】。，；、：.,;",ch)!=nullptr;
            };
            auto charWidth=[](wchar_t ch)->float{
                if(ch<0x80)return (ch==L'i'||ch==L'l'||ch==L'I'||ch==L' '||ch==L'.'||ch==L','||ch==L':'||ch==L';')?0.36f:0.56f;
                return 1.0f;
            };
            const float limit=w/12.2f;
            size_t pos=0;
            while(pos<t.size()){
                float used=0.0f;
                size_t end=pos;
                while(end<t.size() && used+charWidth(t[end])<=limit){
                    used+=charWidth(t[end]);
                    ++end;
                }
                if(end==pos)++end;
                if(end<t.size() && isNoBreakStart(t[end])){
                    if(end+1==t.size() || !isNoBreakStart(t[end+1]))++end;
                    else if(end>pos+1)--end;
                }
                row(t.substr(pos,end-pos));
                pos=end;
            }
        };
        wrap(item.title?item.title:f.name());
        if(*item.purpose){row(L"业务用途",true);wrap(item.purpose);}
        row(L"出处与规格",true);wrap(postal::wide(f.document.value("category","")));
        row(paperName(f)+(f.hasBack()?L" · 双面 / 联次":L" · 单面"));
        wrap(f.paperGuide().material);
        if(f.document.contains("standard"))wrap(postal::wide(f.document["standard"].value("print_colors","")));
        row(L"支持能力",true);
        if(f.previewSizeOnly())wrap(L"仅底图参考（不可直接套打）");
        else{
            std::wstring caps;
            if(formHasCounter(f))caps+=L"柜台机打 · ";
            if(formHasBarcode(f))caps+=L"连号条码 · ";
            if(formIsFillable(f))caps+=L"可填空套打 · ";
            if(caps.size()>=3)caps.resize(caps.size()-3);
            wrap(caps.empty()?L"原版 1:1 矢量底图":caps);
        }
        row(L"填写规范",true);
        if(!wcscmp(item.code,L"CN 06")||!wcscmp(item.code,L"CP 74"))wrap(L"S10 · V 系列保价邮件号");
        if(!wcscmp(item.code,L"CN 04")||!wcscmp(item.code,L"邮 2107"))wrap(L"S10 · R 系列挂号邮件号");
        if(!wcscmp(item.code,L"S28"))wrap(L"DataMatrix · ECC200");

        if(f.document.contains("fields")&&!f.document["fields"].empty()){
            for(auto& field:f.document["fields"])if(field.is_string()&&y<inspector_.Height-85)wrap(postal::wide(field.get<std::string>()));
        }else row(f.previewSizeOnly()?L"仅供参考":L"进入工作台查看字段");
        auto box=bounds(Action::DetailsOpen);button(g,box,Action::DetailsOpen,hovered,pressed,p);
        label(g,L"打开工作台",box,14,p.accent,true,StringAlignmentCenter);return;
    }
    const float left = inspector_.Width < 215 ? 14.0f : 19.0f;
    const float width = inspector_.Width - left * 2;
    const auto paper = at(inspector_, left, 91, width, 42);
    label(g, L"打印设置", at(inspector_, left, 13, width, 31), 18, p.text, true);
    label(g,L"导出 ▾",bounds(Action::ExportFile),13,p.accent,true,StringAlignmentCenter);
    label(g, L"模板物理尺寸", at(inspector_, left, 63, width, 23), 12, p.muted);
    if (contains(Action::PaperVariant)) button(g,paper,Action::PaperVariant,hovered,pressed,p);
    else roundFill(g, paper, 11, p.control);
    const auto size = paperName(currentForm()) + (contains(Action::PaperVariant) ? L"  ▾" : L"");
    label(g, size.c_str(), at(paper, 12, 0, paper.Width - 24, paper.Height), 14, p.text, true);

    label(g, batch_.empty()?L"打印份数":(L"CSV · "+std::to_wstring(batch_.size())+L" 条").c_str(), at(inspector_, left, 152, width, 23), 12, p.muted);
    label(g,serial_?L"连号递增  /  点击切换":L"同号复打  /  点击切换",bounds(Action::Numbering),11,p.accent,true,StringAlignmentCenter);
    const auto copies = std::to_wstring(copies_);
    roundFill(g, at(inspector_, left, 180, width, 38), 11, p.control);
    roundStroke(g, at(inspector_, left, 180, width, 38), 11, p.edge);
    label(g, copies.c_str(), at(inspector_, left + 39, 180, width - 78, 38),
          14, p.text, true, StringAlignmentCenter);
    for (const auto action : {Action::CopiesDown, Action::CopiesUp}) {
        const auto rect = bounds(action);
        if (action == hovered || action == pressed) button(g, rect, action, hovered, pressed, p);
        icon(g, action, rect.X + rect.Width / 2, rect.Y + rect.Height / 2, p.muted);
    }

    const auto review = bounds(Action::PrintReview);
    line(g, p.divider, 1, paper.X, inspector_.Y + 240, paper.GetRight(), inspector_.Y + 240);
    label(g, L"打印机", at(inspector_, left, 250, width, 22), 12, p.muted);
    label(g, target_.ready() ? target_.name().c_str() : L"打印时选择", at(inspector_, left, 272, width, 25), 14, p.text, true);
    label(g, modeName(mode_), at(inspector_, left, 301, width, 23), 12, p.accent);
    button(g, review, Action::PrintReview, hovered, pressed, p, false, true);
    icon(g, Action::Workbench, review.X + 20, review.Y + 20, p.accentText);
    label(g, L"打印预览与纸张", at(review, 32, 0, width - 36, 41),
          14, p.accentText, true, StringAlignmentCenter);
}

void Workspace::drawOverlay(Graphics& g, const Palette& p, Action hovered, Action pressed) const {
    if (overlay_ == Overlay::None) return;
    const RectF panel = overlayBounds_;
    roundFill(g, {0, 0, width_, height_}, 18, Color(44, 12, 31, 36));
    roundGradient(g, panel, 15, alpha(p.glassTop, 255), alpha(p.glassBottom, 255));
    glassCard(g, panel, 15, p);
    if (overlay_ == Overlay::Guide) {
        label(g, L"首次打印快速引导 · 三步上手 1:1 实寸", at(panel, 24, 18, panel.Width - 48, 30), 19, p.text, true);
        label(g, L"邮境默认按物理毫米 1:1 输出，无需担心缩放漂移。", at(panel, 24, 50, panel.Width - 48, 22), 12, p.muted);
        struct StepCard { const wchar_t* num; const wchar_t* title; const wchar_t* desc; };
        static constexpr StepCard steps[]{
            {L"1", L"选择用途", L"空白单（打空白原件）/ 填空套打（往预印纸套字）/ 完整合成（白纸直出成品）"},
            {L"2", L"核对纸张", L"实体原寸直打，或使用 A4/A3 大纸按 1:1 原寸自动居中、多联拼版"},
            {L"3", L"打印 1:1 尺规测试页", L"先用普通白纸核对直尺刻度；如有偏差，在“本机校准”中输入毫米修正"},
        };
        float sy = 86.0f;
        for (const auto& s : steps) {
            const RectF card = at(panel, 24, sy, panel.Width - 48, 58);
            roundFill(g, card, 10, p.control);
            roundStroke(g, card, 10, alpha(p.edge, 110));
            const RectF dot = at(card, 12, 15, 28, 28);
            roundFill(g, dot, 14, p.accent);
            label(g, s.num, dot, 14, p.accentText, true, StringAlignmentCenter);
            label(g, s.title, at(card, 50, 8, card.Width - 62, 22), 14, p.text, true);
            label(g, s.desc, at(card, 50, 30, card.Width - 62, 22), 11, p.muted);
            sy += 68.0f;
        }
        const auto testBtn = bounds(Action::GuideTestPage);
        button(g, testBtn, Action::GuideTestPage, hovered, pressed, p, false, true);
        label(g, L"打印 1:1 尺规测试页", testBtn, 14, p.accentText, true, StringAlignmentCenter);
        const auto closeBtn = bounds(Action::GuideClose);
        button(g, closeBtn, Action::GuideClose, hovered, pressed, p, false, false);
        label(g, L"我知道了，开始使用", closeBtn, 14, p.text, true, StringAlignmentCenter);
        return;
    }
    const auto& form = currentForm();
    const auto guide = form.paperGuide();
    label(g, replay_ ? L"打印预览 · 核对纸张" : L"打印预览", at(panel, 20, 11, 287, 29), 20, p.text, true);
    label(g, plateTitle(form,back_).c_str(), at(panel, 21, 38, 286, 18), 12, p.muted);
    const auto chip = [&](Action action, const wchar_t* title, bool selected = false) {
        const auto bounds = this->bounds(action);
        button(g, bounds, action, hovered, pressed, p, selected);
        label(g, title, bounds, 13, selected ? p.accent : p.text, selected, StringAlignmentCenter);
    };
    if(form.document.at("id")!="hd-017") chip(Action::ModeBlank, L"空白单", mode_ == postal::PrintMode::Blank);
    chip(Action::ReviewFill,L"填写 / 修改",true);
    chip(Action::ModeOverlay, L"填空套打", mode_ == postal::PrintMode::Overlay);
    chip(Action::ModeFull, form.document.at("id")=="hd-017"?L"条码本体":L"完整合成", mode_ == postal::PrintMode::Full);
    roundFill(g, at(panel, 20, 109, 434, 94), 13, p.control);
    const auto size = paperName(form);
    label(g, size.c_str(), at(panel, 32, 113, 318, 26), 18, p.accent, true);
    label(g, guide.material.c_str(), at(panel, 32, 141, 320, 22), 13, p.text, true);
    label(g, guide.printer.c_str(), at(panel, 32, 165, 320, 19), 12, p.muted);
    label(g, form.allowsPrint(mode_) ? L"二次进纸保持同一纸面和进纸边" : L"此图样在当前模式仅供预览",
          at(panel, 32, 183, 320, 15), 11, p.muted);
    feedDiagram(g, at(panel, 368, 117, 70, 77), form, p);
    const auto placementPage=printPage(true);
    const bool stockWarning=customStockMismatch(placement_,target_);
    const bool warning = stockWarning || (target_.ready() && (placementPage.placement.anchor ?
        (placementPage.offsetX < -0.025f || placementPage.offsetY < -0.025f ||
         placementPage.offsetX+form.width()>placementPage.sheetWidth+0.025f ||
         placementPage.offsetY+form.height()>placementPage.sheetHeight+0.025f) : !target_.matches(form)));
    chip(Action::PaperInk,placement_.paperInk ? L"☑ 默认：含原始纸底色（白纸打印 / 电子导出）" : L"□ 已取消底色：仅印油墨（适用于邮政预印彩纸）",!placement_.paperInk);
    chip(Action::SheetLayout,placement_.anchor==2?L"大纸 1:1 居中 / 调整定位":
         placement_.anchor?L"大纸 1:1 左上角 / 调整定位":L"用大纸原寸打印 / 居中等比",placement_.anchor!=0);
    label(g, target_.ready() ? target_.name().c_str() : L"先选择打印机以核对当前纸张",
          at(panel, 21, 214, 431, 21), 13, p.text, true);
    std::wstring printer = target_.ready() ? L"设备纸张 " + devicePaper(target_.paper()) : L"驱动纸张未读取";
    if(stockWarning)printer=postal::wide(postal::customStockHint);
    else if(warning && placement_.anchor) printer+=L" · 超出纸面，请调整定位";
    else if (warning) printer += paperRejected_ ? L" · 驱动未接受匹配" : L" · 尺寸或方向相差超过 2 mm";
    else if (target_.ready()) printer += L" · 尺寸匹配";
    if (warning) roundFill(g, at(panel, 19, 237, 436, 24), 7, Color(100, 228, 161, 63));
    label(g, printer.c_str(), at(panel, 25, 237, 426, 24), 12, p.text);
    chip(Action::ChoosePrinter, L"选择打印机／属性");
    chip(Action::MatchPaper, form.document.at("id") == "pb-hui-06" ? L"确认实物尺寸" : L"一键匹配纸张", warning);
    chip(Action::TuneGlobal, L"全局校准");
    chip(Action::TuneDevice, L"本机校准");
    chip(Action::TestPage, L"校准测试页", mode_ == postal::PrintMode::Calibration);
    const auto page = printPage(true);
    wchar_t calibration[160]{};
    swprintf(calibration, 160, L"%ls · %d 份 · X %+.1f / Y %+.1f mm · 缩放 %.1f%% / %.1f%%",
             modeName(mode_), mode_ == postal::PrintMode::Calibration ? 1 : copies_,
             page.offsetX, page.offsetY, page.scaleX * 100, page.scaleY * 100);
    label(g, calibrationReady_ ? calibration : L"校准配置暂不可读取", at(panel, 21, 351, 416, 22), 11, p.muted);
    chip(Action::Dismiss, L"返回");
    if (form.hasBack()) {
        const wchar_t* caption = duplex_ == postal::Duplex::LongEdge ? L"双面 · 长边翻转" :
            duplex_ == postal::Duplex::ShortEdge ? L"双面 · 短边翻转" :
            form.referenceBack()?(back_?L"展开图仅预览":L"仅正面"):form.duplexSheet() ? (back_ ? L"仅背面" : L"仅正面") : (back_ ? L"仅存根联" : L"仅收据联");
        chip(Action::PrintSides, caption);
    }
    const auto send = bounds(Action::SendPrint);
    button(g, send, Action::SendPrint, hovered, pressed, p, false, true);
    label(g, !form.allowsPrint(mode_) ? L"仅供预览" : !target_.ready() ? L"先选择打印机" :
          mode_ == postal::PrintMode::Calibration ? L"打印测试页" : L"确认打印",
          send, 14, p.accentText, true, StringAlignmentCenter);
}

// Repeatable virtual-printer diagnostic. No live profile, physical device or user data.
namespace {
// Diagnostics exercise the same owned popup dispatch without activating the live installation.
struct PlacementTestHost {
    HWND hwnd=CreateWindowExW(WS_EX_TOOLWINDOW,L"STATIC",L"",WS_POPUP,0,0,1600,1100,nullptr,nullptr,GetModuleHandleW(nullptr),nullptr);
    ~PlacementTestHost(){if(hwnd)DestroyWindow(hwnd);}
};
}
int Workspace::checkWorkflow(){
    wchar_t cwd[MAX_PATH]{};
    if(!GetCurrentDirectoryW(MAX_PATH,cwd))return 2;
    auto dir=std::wstring(cwd)+L"\\workflow-"+std::to_wstring(GetCurrentProcessId());
    if(!CreateDirectoryW(dir.c_str(),nullptr))return 3;
    try{
        Storage store(dir);
        Workspace ui(Preferences{});
        const bool systemDark=systemAppDark();
        ui.preferences_.dark=!systemDark;
        if(!ui.syncTheme() || ui.dark()!=systemDark || ui.syncTheme())return 31;
        ui.preferences_.followSystem=false;
        ui.preferences_.dark=!systemDark;
        if(ui.syncTheme() || ui.dark()==systemDark)return 32;
        ui.preferences_={};
        ui.layout(1260,840);
        for(auto i:ui.catalogMatches_){
            if(ui.forms_[i].document.at("id")=="hd-188"){
                const auto& f=ui.forms_[i];
                if(annotationOnly(f)||plateTitle(f,true).find(L"正面")!=std::wstring::npos||plateTitle(f,true)==plateTitle(f,false))return 12;
            }
        }
        for(auto i:ui.catalogMatches_){
            if(ui.forms_[i].document.at("id")!="hd-048")continue;
            ui.activateForm(i,GetTickCount());ui.layout(1260,840);
            ui.overlay_=Overlay::None;
            {
                postal::Form sample;
                sample.document=ui.currentForm().document;
                sample.document["fields"]["sender"]="寄件人";
                const postal::Json sender={{"field","sender"},{"type","field"}};
                FillEditor editor{sample,{},dir,{&sender,&sample.document.at("fill_layer").at(0)}};
                HWND dlg=CreateDialogParamW(GetModuleHandleW(nullptr),MAKEINTRESOURCEW(IDD_FILL_FORM),
                    nullptr,fillDialog,reinterpret_cast<LPARAM>(&editor));
                if(!dlg)return 33;
                auto button=GetDlgItem(dlg,1191);
                SetDlgItemTextW(dlg,IDC_FILL_VALUE,L"寄件测试");
                SendMessageW(button,BM_CLICK,0,0);
                if(editor.active!=1||editor.values.at("sender")!="寄件测试")return 34;
                SendMessageW(button,BM_CLICK,0,0);
                if(GetWindowTextLengthW(GetDlgItem(dlg,IDC_FILL_VALUE))!=13)return 35;
                editor.nodes.resize(1);
                editor.show(dlg,0);
                if(IsWindowEnabled(button))return 36;
                DestroyWindow(dlg);
            }
            auto area=ui.previewArea();auto x=area.X+area.Width/2,y=area.Y+area.Height/2;
            ui.zoom_=100;
            if(ui.beginStroke(x,y))return 5;
            ui.zoom_=160;
            if(!ui.beginStroke(x,y)||!ui.panning_)return 6;
            ui.moveStroke(x+8,y+5);ui.cancelStroke();
            auto& f=ui.currentForm();
            auto rows=postal::csvValues("tracking_number\r\n\"RR000009013CN\"\r\nRR000009027CN\r\n",f);
            if(rows.size()!=2)return 7;
            // Exercise the placement dialog and PDF path before opening any printer.
            if(ui.target_.ready())return 15;
            const float sizes[][2]={{210,297},{297,210},{297,420},{420,297},{240.5f,350.2f}};
            for(int t=0;t<5;++t){
                ui.placement_={};ui.pdfCase_=4+t;
                {PlacementTestHost host;ui.formCommand(host.hwnd,Action::SheetLayout,GetTickCount(),store);}
                auto sheet=ui.printPage(false);
                if(sheet.sheetWidth!=sizes[t][0]||sheet.sheetHeight!=sizes[t][1]||ui.target_.ready())return 16;
                if(!t){
                    std::string input="tracking_number\r\n";
                    for(int k=0;k<25;++k)input+=postal::numbered(f,rows.front(),k).at("tracking_number")+"\r\n";
                    auto records=postal::csvValues(input,f);
                    ui.batch_=records;ui.values_=records.front();
                    auto menu=makeExportMenu(ui.batch_.size());
                    wchar_t caption[128]{};
                    GetMenuStringW(menu,1,caption,128,MF_BYCOMMAND);
                    bool valid=std::wstring(caption)==L"实寸 PDF · CSV 批次 (25 条)" &&
                               GetMenuState(menu,clearCsvCommand,MF_BYCOMMAND)!=UINT(-1);
                    DestroyMenu(menu);
                    ui.clearCsvBatch();
                    menu=makeExportMenu(ui.batch_.size());
                    GetMenuStringW(menu,1,caption,128,MF_BYCOMMAND);
                    valid=valid&&std::wstring(caption)==L"实寸 PDF · 当前单式"&&
                          GetMenuState(menu,clearCsvCommand,MF_BYCOMMAND)==UINT(-1);
                    DestroyMenu(menu);
                    if(!valid||!ui.batch_.empty()||ui.values_!=records.front()||ui.placement_.rows!=5)return 17;
                    sheet.mode=postal::PrintMode::Full;
                    postal::exportSheet(f,records.front(),sheet,dir+L"\\offline.pdf",0,false,false,false,1,false,&records);
                }
            }
            ui.pdfCase_=0;
            ui.target_.connectPdf();ui.target_.selectSheet(DMPAPER_A4,false);
            if(!customStockMismatch(ui.placement_,ui.target_))return 18;
            try{
                ui.formCommand(nullptr,Action::SendPrint,GetTickCount(),store);
                return 19;
            }catch(const std::runtime_error& e){if(std::string(e.what())!=postal::customStockHint)throw;}
            ui.placement_.width=210;ui.placement_.height=297;
            if(customStockMismatch(ui.placement_,ui.target_))return 20;
            ui.placement_={2,0,0};
            auto job=ui.printPage(false);job.mode=postal::PrintMode::Full;
            ui.target_.submit(f,rows.front(),job,1,(dir+L"\\csv.pdf").c_str(),postal::Duplex::None,&rows);
            std::string csv="tracking_number\r\n";
            for(int i=0;i<100;i++)csv+=postal::numbered(f,rows.front(),i).at("tracking_number")+"\r\n";
            rows=postal::csvValues(csv,f);
            job.placement={2,0,0,5,2,40,true,false};
            job.offsetX=29;job.offsetY=65.5f;
            ui.target_.submit(f,rows.front(),job,1,(dir+L"\\hundred.pdf").c_str(),postal::Duplex::None,&rows);
            auto book=store.data()+L"\\AddressBook";
            CreateDirectoryW(book.c_str(),nullptr);
            postal::writeFields(book+L"\\test.json",rows[0]);
            postal::archiveJob(store,f,rows.front(),job,1,postal::Duplex::None,ui.target_.name(),rows);
            auto file=dir+L"\\save.pgbackup";
            auto n=postal::backupData(store,file);
            auto dest=dir+L"\\new";CreateDirectoryW(dest.c_str(),nullptr);
            Storage fresh(dest);
            if(n!=2||postal::restoreData(fresh,file)!=n)return 8;
            WIN32_FIND_DATAW info{};
            auto folder=fresh.data()+L"\\PrintHistory\\";
            HANDLE h=FindFirstFileW((folder+L"*.pgjob").c_str(),&info);
            if(h==INVALID_HANDLE_VALUE)return 13;
            FindClose(h);
            auto restored=postal::readArchived(folder+info.cFileName);
            if(restored.batch!=rows||restored.page.placement.rows!=5||restored.page.placement.cols!=2)return 14;
            return postal::readAsset(fresh.data()+L"\\AddressBook\\test.json",4096)==postal::readAsset(book+L"\\test.json",4096)?0:9;
        }
        return 10;
    }catch(const std::exception& e){
        if(auto log=_wfopen((dir+L"\\error.txt").c_str(),L"wb")){fputs(e.what(),log);fclose(log);}
        return 11;
    }
}
int Workspace::checkStartup(){
    LARGE_INTEGER hz,a,b;
    QueryPerformanceFrequency(&hz);QueryPerformanceCounter(&a);
    Workspace ui(Preferences{});
    ui.layout(1260,840);
    QueryPerformanceCounter(&b);
    double ms=1000.0*(b.QuadPart-a.QuadPart)/hz.QuadPart;
    size_t eager=0;
    for(const auto& f:ui.forms_)if(f.original||f.reverse)++eager;
    size_t visible=ui.catalogMatches_.size();
    bool search=true;
    for(auto term:{L"邮1101",L"邮 1101",L"CN08",L"CN 08"}){
        ui.catalogQuery_=term;ui.layout(1260,840);
        if(ui.catalogMatches_.empty())search=false;
    }
    auto file=_wfopen(L"startup.json",L"wb");
    if(!file)return 2;
    fprintf(file,"{\"catalog_ms\":%.3f,\"total\":%zu,\"visible\":%zu,\"rejected\":%zu,\"eager\":%zu,\"search\":%s}",ms,ui.forms_.size(),visible,ui.catalogRejected_,eager,search?"true":"false");
    fclose(file);
    return ui.catalogRejected_||visible==0||ms>=15||eager||!search?1:0;
}
int Workspace::checkPdf(bool all,bool stamps){
    wchar_t path[MAX_PATH]{};
    if(!GetCurrentDirectoryW(MAX_PATH,path))return 2;
    std::wstring dir=std::wstring(path)+L"\\PostGlass-PDF-"+std::to_wstring(GetCurrentProcessId());
    if(!CreateDirectoryW(dir.c_str(),nullptr))return 3;
    FILE* out=_wfopen((dir+L"\\result.txt").c_str(),L"wb");
    if(!out)return 4;
    try{
        Storage store(dir);
        Workspace ui(Preferences{});
        if(all)ui.storagePaths(std::wstring(path)+L"\\personal",store.cache());
        ui.layout(1260,840);
        fprintf(out,"catalog=%zu rejected=%zu\n",ui.catalogMatches_.size(),ui.catalogRejected_);
        ui.target_.connectPdf();
        int checked=0,failed=0;
        auto entries=ui.catalogMatches_;
        if(stamps){
            ui.target_.selectSheet(DMPAPER_A3,true);
            for(auto i:entries){
                auto& f=ui.forms_[i];f.ready();
                if(f.document.at("id")!="hd-123")continue;
                ui.activateForm(i,GetTickCount());
                ui.placement_={2,0,0};
                ui.target_.beginProof(dir+L"\\stamps.pdf");
                wchar_t photo[MAX_PATH]{};
                auto photoLength=GetEnvironmentVariableW(L"POSTGLASS_PROOF_IMAGE",photo,MAX_PATH);
                if(photoLength && photoLength<MAX_PATH){
                    const wchar_t* samples[]={L"ᠮᠣᠩᠭᠣᠯ",L"ལྷ་ས་",L"ئۇيغۇر",L"قازاق",L"قىرغىز",L"연길",L"ꆈꌠ",L"Cuengh",L"ᥖᥭᥰ",L"ᦑᦺ",L"Sample"};
                    ui.mode_=postal::PrintMode::Overlay;
                    auto page=ui.printPage(false);
                    for(int n=0;n<11;n++){
                        postal::Postmark m;
                        m.diameter=30;m.region=L"排版测试";m.office=L"样张";m.date=L"2026.12.22.09";
                        m.x=30+(n%4)*50;m.y=30+(n/4)*55;
                        m.script=n+1;m.local=samples[n];m.placement=n?2:0;
                        if(!postal::validPostmark(m)){fprintf(out,"Missing script %d\n",n+1);continue;}
                        page.marks.push_back(m);
                    }
                    for(int n=0;n<3;n++){
                        postal::Postmark m;
                        m.style=postal::PostmarkStyle::Park;m.region=L"风景线稿测试";m.office=L"2026.12.22";m.sequence=L"样张";
                        m.x=30+n*65;m.y=205;
                        if(!postal::makeSketch(photo,n,m.sketch))throw std::runtime_error("sketch");
                        page.marks.push_back(m);
                    }
                    ui.target_.preflight(f,{},page);ui.target_.submit(f,{},page,1);
                    postal::archiveJob(store,f,{},page,1,postal::Duplex::None,ui.target_.name());
                    WIN32_FIND_DATAW fd{};
                    auto folder=store.data()+L"\\PrintHistory\\";
                    auto h=FindFirstFileW((folder+L"*.pgjob").c_str(),&fd);
                    if(h==INVALID_HANDLE_VALUE)throw std::runtime_error("proof history");
                    FindClose(h);
                    auto restored=postal::readArchived(folder+fd.cFileName);
                    if(restored.page.marks.size()!=page.marks.size())throw std::runtime_error("mark count");
                    page.marks=std::move(restored.page.marks);
                    ui.target_.submit(restored.form,{},page,1);
                    fprintf(out,"Restored %zu multilingual/art stamps from history\n",page.marks.size());
                }
                std::array<std::array<postal::Postmark,2>,27> cases{};
                for(int start:{0,9,18})for(bool changed:{false,true}){
                    ui.mode_=postal::PrintMode::Overlay;
                    auto page=ui.printPage(false);
                    for(int j=0;j<9;++j){
                        using Style=postal::PostmarkStyle;
                        postal::Postmark m;
                        m.style=Style(start+j);
                        const auto p=postal::stampPlate(m.style);
                        m.region=changed?L"成都":L"北京";
                        m.office=changed?L"锦江":L"学院路";m.sequence=changed?L"2":L"1";
                        m.date=changed?L"2026.12.22.09":L"2020.03.01.00";
                        if(m.style==Style::Exchange){m.region=changed?L"成都":L"中国";m.office=changed?L"CHENGDU":L"BEIJING";}
                        if(m.style==Style::Waves||m.style==Style::Exchange)m.diameter=30;
                        if(m.style==Style::Machine)m.date.resize(10);
                        if(p){
                            m.region=p->first;m.office=p->second;m.sequence=p->third?p->third:L"";
                            if(m.style==Style::Prepaid)m.date=changed?L"2026—02":L"2020—07";
                            if(changed){
                                m.region=L"成都";m.office=L"锦江";
                                if(p->third){m.office=L"2026.12.22";m.sequence=L"四川";}
                                if(m.style>=Style::Hohhot && m.style<=Style::Transfer){
                                    m.office=L"2026.12.22.09";m.sequence=L"锦江2";
                                }
                                switch(m.style){
                                case Style::Triangle:m.region=L"八二";m.office=L"印章换字测试";break;
                                case Style::Due:m.region=L"补资";m.office=L"应付";m.sequence=L"成都";break;
                                case Style::SAL:m.region=L"空运测试";m.office=L"SAL TEST";break;
                                case Style::Insured:m.region=L"保价测试";m.office=L"Insured Test";break;
                                case Style::Ships:m.region=L"Ship Mail";m.office=L"邮船";break;
                                case Style::ForeignDue:m.region=L"欠资 5 元";m.office=L"处理费 2 元";m.sequence=L"合计";break;
                                case Style::Loulan:m.region=L"古城遗址";break;
                                case Style::Pagoda:m.region=L"古塔";m.sequence=L"四川成都";break;
                                case Style::Houses:m.region=L"传统民居";break;
                                case Style::Park:m.region=L"考古遗址纪念";break;
                                case Style::Taiwan:m.region=L"文化交流纪念";break;
                                case Style::Hohhot:m.mongolian=L"ᠮᠣᠩᠭᠣᠯ";break;
                                case Style::ExchangePlate:m.region=L"中 国";m.sequence=L"CHENGDU2";break;
                                case Style::TemporaryPlate:m.sequence=L"锦江(临)";break;
                                case Style::Dispatch:m.sequence=L"封发2";break;
                                case Style::Transfer:m.sequence=L"转运2";break;
                                case Style::Air:case Style::AirBlue:m.region=L"航空测试";m.office=L"Air Mail";break;
                                case Style::Prepaid:m.brand=L"邮境测试";m.latinBrand=L"POSTGLASS";m.region=L"总付邮费测试";m.office=L"登记测试";m.sequence=L"编号";break;
                                default:break;
                                }
                            }
                        }
                        auto box=postal::postmarkBounds(m);
                        m.x=35+70*(j%3)-box.X-box.Width/2;m.y=40+75*(j/3);
                        fprintf(out,"stamp %d %d %.2f %.2f %.2f %.2f\n",start+j,changed,m.x+box.X,m.y+box.Y,box.Width,box.Height);
                        cases[start+j][changed]=m;
                        page.marks.push_back(m);
                    }
                    ui.target_.preflight(f,{},page);ui.target_.submit(f,{},page,1);
                }
                ui.target_.finishProof();
                ui.target_.beginProof(dir+L"\\individual.pdf");
                for(auto& pair:cases){
                    auto page=ui.printPage(false);
                    for(int side=0;side<2;++side){
                        auto m=pair[side];auto bounds=postal::postmarkBounds(m);
                        m.x+=53+104*side-(bounds.X+bounds.Width/2);
                        m.y+=148.5f-(bounds.Y+bounds.Height/2);
                        page.marks.push_back(m);
                    }
                    ui.target_.preflight(f,{},page);
                    ui.target_.submit(f,{},page,1);
                }
                ui.target_.finishProof();
                ui.target_.beginProof(dir+L"\\envelope.pdf");
                for(auto t:entries)if(ui.forms_[t].document.at("id")=="hd-035"){
                    ui.activateForm(t,GetTickCount());ui.placement_={2,0,0};ui.layout(1260,840);
                    ui.mode_=postal::PrintMode::Full;
                    auto sheet=ui.paperRect(ui.previewArea());
                    auto page=ui.printPage(true);
                    auto point=[&](float x,float y){
                        return PointF{sheet.X+sheet.Width*(page.offsetX+x)/page.sheetWidth,
                                      sheet.Y+sheet.Height*(page.offsetY+y)/page.sheetHeight};
                    };
                    auto drag=[&](PointF a,PointF b){
                        if(!ui.beginStroke(a.X,a.Y))throw std::runtime_error("stamp drag failed");
                        ui.moveStroke(b.X,b.Y);ui.finishStroke(nullptr);
                    };
                    postal::Postmark m;
                    m.style=postal::PostmarkStyle::Triangle;m.region=L"八一";m.office=L"义务兵免费信件";
                    ui.pendingPostmark_=m;drag(point(85,32),point(90,25));
                    m.style=postal::PostmarkStyle::Acceptance;m.region=L"成都";m.office=L"测试";m.sequence=L"1";m.date=L"2026.12.22.12";
                    ui.pendingPostmark_=m;drag(point(112,25),point(122,22));
                    drag(point(90,25),point(80,24));
                    if(ui.marks_.size()!=1||!ui.postmark_||ui.postmark_->x!=80||ui.postmark_->y!=24)
                        throw std::runtime_error("reselect or position mismatch");
                    for(auto mode:{postal::PrintMode::Blank,postal::PrintMode::Overlay,postal::PrintMode::Full}){
                        ui.mode_=mode;
                        auto job=ui.printPage(false);job.marks=ui.marks_;job.postmark=ui.postmark_;
                        ui.target_.preflight(ui.currentForm(),{},job);
                        ui.target_.submit(ui.currentForm(),{},job,1);
                    }
                    fprintf(out,"drag and reselect 80,24 OK; envelope 3 modes OK");
                    break;
                }
                ui.target_.finishProof();fclose(out);return 0;
            }
            throw std::runtime_error("missing hd-123");
        }
        if(all){
            int batch=0,count=0;
            for(bool portrait:{false,true}){
                ui.target_.selectSheet(DMPAPER_A3,!portrait);
                for(size_t pos=0;pos<entries.size();++pos){
                    auto i=entries[pos];
                    auto& f=ui.forms_[i];f.ready();
                    if((f.height()>297.02f)!=portrait)continue;
                    ui.activateForm(i,GetTickCount());
                    auto id=f.document.at("id").get<std::string>();
                    ui.placement_={2,0,0};
                    ui.values_=postal::loadValues(std::wstring(path)+L"\\values\\"+postal::wide(id)+L".json");
                    for(int b=0;b<=int(f.hasBack()&&!f.referenceBack());++b){
                        ui.back_=b;
                        for(int m:{0,1,2}){
                            ui.mode_=postal::PrintMode(m);
                            auto page=ui.printPage(false);page.back=b;
                            try{ui.target_.preflight(f,ui.values_,page);}
                            catch(const std::exception& e){
                                fprintf(out,"SKIP %zu %s %d %d %s\n",pos+1,id.c_str(),b,m,e.what());++failed;continue;
                            }
                            if(!count)ui.target_.beginProof(dir+L"\\job"+std::to_wstring(++batch)+L".pdf");
                            ui.target_.submit(f,ui.values_,page,1);
                            fprintf(out,"PAGE %zu %s %d %d %d %d %.4f %.4f %.4f %.4f\n",
                                pos+1,id.c_str(),b,m,batch,++count,page.offsetX,page.offsetY,f.width(),f.height());
                            fflush(out);++checked;
                        }
                    }
                    if(count>=48){ui.target_.finishProof();count=0;}
                }
                ui.target_.finishProof();count=0;
            }
            fprintf(out,"done %d skipped %d\n",checked,failed);
            fclose(out);return 0;
        }
        for(auto i:entries){
            ui.activateForm(i,GetTickCount());
            auto& f=ui.currentForm();
            auto id=f.document.at("id").get<std::string>();
            if(!f.allowsPrint(postal::PrintMode::Full)){fprintf(out,"requires measurement %s\n",id.c_str());continue;}
            auto size=ui.target_.paper();
            if(f.width()>size.first+.02f||f.height()>size.second+.02f)
                ui.target_.selectSheet(DMPAPER_A3,f.width()>f.height());
            for(int b=0;b<=int(f.hasBack()&&!f.referenceBack());b++){
                ui.back_=b;
                ui.values_.clear();
                for(auto& n:f.side(b).at("fill_layer")){
                    const auto encoding=n.value("encoding",n.value("format",""));
                    auto key=n.at("field").get<std::string>();
                    static const postal::Values samples={
                        {"s10","RR00000901CN"},{"cn04-s10","RR00000901CN"},{"insured","VV00000901CN"},
                        {"s8","CNBJSAUSNYCAAA160001"},{"s9","CNBJSAUSNYCAAA160001001100010"},
                        {"letter","XA1234567811"},{"print","SA1234567811"},{"plain","7000388454303"},
                        {"parcel","9512345678901"},{"appointment","8812345678901"},{"ems","1112345678901"},{"pb10","1234567890"}};
                    auto example=samples.find(n.value("postal_rule",""));
                    if(example!=samples.end()){ui.values_[key]=example->second;continue;}
                    ui.values_[key]=encoding=="domestic13"?"7000388454303":
                        encoding=="cn04-s10"||encoding=="s10"?"RR00000901CN":
                        encoding=="ibrs-licence"?"000-000000":n.contains("digit_pitch")?
                        std::string(n.value("cell_count",6),'0'):key.find("postcode")!=std::string::npos?"100000":"1";
                }
                for(int a:{1,2})for(int m:{0,1,2}){
                    if(id=="hd-017"&&!m)continue;
                    ui.mode_=postal::PrintMode(m);
                    ui.placement_={a,0,0};
                    auto page=ui.printPage(false);page.back=b;
                    try{ui.target_.preflight(f,ui.values_,page);++checked;}
                    catch(const std::exception& e){++failed;fprintf(out,"FAIL %s %d %d %d %s\n",id.c_str(),b,a,m,e.what());}
                }
            }
        }
        fprintf(out,"preflights=%d\n",checked);fflush(out);
        for(int k:{1,2,3}){
            std::string id="hui-dui-00"+std::to_string(k);
            auto canonical=id;
            for(const auto& alias:atlasAliases)if(id==alias.legacy)canonical=alias.plate;
            auto f=std::find_if(ui.forms_.begin(),ui.forms_.end(),[&](auto& x){return x.document.at("id")==canonical;});
            if(f==ui.forms_.end())throw std::runtime_error("missing form");
            ui.activateForm(f-ui.forms_.begin(),GetTickCount());
            ui.pdfCase_=k;
            ui.placement_={};
            ui.execute(Action::PrintReview,GetTickCount());
            if(!ui.contains(Action::PaperInk)||!ui.printPage(false).placement.paperInk)throw std::runtime_error("paper default");
            ui.execute(Action::PaperInk,GetTickCount());
            if(ui.printPage(false).placement.paperInk)throw std::runtime_error("paper toggle");
            ui.execute(Action::PaperInk,GetTickCount());
            if(!ui.contains(Action::SheetLayout))throw std::runtime_error("missing placement button");
            {PlacementTestHost host;ui.formCommand(host.hwnd,Action::SheetLayout,GetTickCount(),store);}
            if(ui.placement_.anchor!=(k==1?1:2))throw std::runtime_error("placement dialog failed");
            for(auto& n:f->side(false).at("fill_layer"))
                if(n.at("type")=="field"&&!n.contains("digit_pitch"))ui.values_[n.at("field").get<std::string>()]="QA";
            for(int m:{0,1,2}){
                ui.execute(Action::PrintReview,GetTickCount());
                ui.execute(m==0?Action::ModeBlank:m==1?Action::ModeOverlay:Action::ModeFull,GetTickCount());
                ui.pdfOutput_=dir+L"\\"+postal::wide(id)+L"-"+std::to_wstring(m)+L".pdf";
                ui.formCommand(nullptr,Action::SendPrint,GetTickCount(),store);
                auto p=ui.printPage(false);
                fprintf(out,"%s %d %.3f %.3f %.3f %.3f\n",id.c_str(),int(p.mode),p.sheetWidth,p.sheetHeight,p.offsetX,p.offsetY);
                fflush(out);
            }
        }
        fclose(out);return failed||ui.catalogRejected_?5:0;
    }catch(const std::exception& e){fprintf(out,"ERROR %s\n",e.what());}
    catch(...){fprintf(out,"ERROR system\n");}
    fclose(out);return 1;
}
