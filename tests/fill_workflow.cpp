#include "ui.hpp"
#include "storage.hpp"
#include "editor_ids.h"
#include <iostream>
#define VERIFY(x) if(!(x)){std::cerr<<"failed at line "<<__LINE__<<std::endl;ExitProcess(1);}
static int step=0;
static void CALLBACK drive(HWND,UINT,UINT_PTR id,DWORD){
    KillTimer(nullptr,id);
    auto d=GetActiveWindow();
    VERIFY(d && GetDlgItem(d,IDC_FILL_NAMES));
    auto e=GetDlgItem(d,IDC_FILL_VALUE);
    VERIFY(IsWindowVisible(e));
    if(!step){
        VERIFY(GetFocus()==e);
        SetWindowTextW(e,L"123456");
        SendMessageW(d,WM_COMMAND,IDC_FILL_NEXT,0);
        SetWindowTextW(e,L"56.00");
    }else{
        wchar_t text[80]{};
        GetWindowTextW(e,text,80);
        VERIFY(std::wstring(text)==(step==1?L"56.00":step==3?L"99":L"123456"));
        SetWindowTextW(e,L"99");
    }
    SendMessageW(d,WM_COMMAND,step==1?IDCANCEL:step==3?IDC_FILL_EXTRA:IDOK,0);
    ++step;
}
static void CALLBACK extra(HWND,UINT,UINT_PTR id,DWORD){
    KillTimer(nullptr,id);
    auto d=GetActiveWindow();
    VERIFY(d && GetDlgItem(d,IDC_EXTRA_NAME));
    SetDlgItemTextW(d,IDC_EXTRA_NAME,L"自定义备注");
    SetDlgItemTextW(d,IDC_EXTRA_VALUE,L"不写入模板的数据");
    CheckDlgButton(d,IDC_EXTRA_SAVE,BST_CHECKED);
    SendMessageW(d,WM_COMMAND,IDOK,0);
}
struct FillWorkflowTest {
    static void run(Storage& s){
        Workspace ui(Preferences{});
        ui.layout(1260,840);
        size_t index=0;
        while(index<ui.forms_.size()&&ui.forms_[index].document.at("id")!="hui-dui-001")++index;
        VERIFY(index<ui.forms_.size());
        ui.activateForm(index,0);
        ui.execute(Action::PrintReview,0);
        auto click=[&](RectF box,Action expected){
            auto a=ui.hit(box.X+box.Width/2,box.Y+box.Height/2);
            VERIFY(a==expected);
            VERIFY(SetTimer(nullptr,0,150,drive));
            VERIFY(ui.formCommand(nullptr,a,0,s));
        };
        click(ui.bounds(Action::ModeOverlay),Action::ModeOverlay);
        VERIFY(ui.mode_==postal::PrintMode::Overlay);
        auto& nodes=ui.currentForm().side(false).at("fill_layer");
        auto first=nodes.at(0).at("field").get<std::string>();
        auto second=nodes.at(1).at("field").get<std::string>();
        VERIFY(ui.values_[first]=="123456"&&ui.values_[second]=="56.00");
        ui.execute(Action::Dismiss,0);
        auto box=ui.fieldRect(nodes[1],ui.paperRect(ui.previewArea()),ui.printPage(true));
        click(box,static_cast<Action>(int(Action::FieldBox)+1));
        VERIFY(ui.values_[second]=="56.00");
        ui.execute(Action::PrintReview,0);
        click(ui.bounds(Action::ReviewFill),Action::ReviewFill);
        VERIFY(ui.values_[first]=="99"&&step==3);
        for(int m=0;m<3;m++)
            postal::exportFormPreview(ui.currentForm(),ui.values_,postal::PrintMode(m),s.data()+L"\\mode"+std::to_wstring(m)+L".png");
        ui.execute(Action::Dismiss,0);
        ui.storagePaths(s.data(),s.cache());
        auto original=ui.currentForm().document;
        auto sheet=ui.paperRect(ui.previewArea());
        auto x=sheet.X+sheet.Width*.2f,y=sheet.Y+sheet.Height*.35f;
        ui.execute(Action::PrintReview,0);
        click(ui.bounds(Action::ReviewFill),Action::ReviewFill);
        VERIFY(ui.addField_ && ui.overlay_==Workspace::Overlay::None);
        VERIFY(ui.hit(x,y)==Action::None && ui.beginStroke(x,y));
        ui.moveStroke(x+sheet.Width*.2f,y+sheet.Height*.05f);
        VERIFY(SetTimer(nullptr,0,150,extra));
        ui.finishStroke(nullptr);
        auto& saved=ui.currentForm().document;
        VERIFY(saved["fill_layer"].size()==original["fill_layer"].size()+1);
        VERIFY(saved["blank_layer"]==original["blank_layer"]);
        VERIFY(saved.at("fields").at("extra_1")=="自定义备注");
        VERIFY(ui.values_.at("extra_1")=="不写入模板的数据");
        VERIFY(ui.hit(x+3,y+3)>=Action::FieldBox);
        auto restored=postal::scanForms(s.data());
        VERIFY(!restored.forms.empty() && restored.rejected.empty());
        for(const auto& f:restored.forms)VERIFY(f.document.dump().find("不写入模板的数据")==std::string::npos);
        std::cout<<"PASS new field + personal template reload + value isolation\n";
        std::cout<<"PASS overlay + next + canvas field + cancel + review edit + 3 previews\n";
    }
};
int wmain(int,wchar_t**argv){
    Gdiplus::GdiplusStartupInput in;
    ULONG_PTR token{};
    Gdiplus::GdiplusStartup(&token,&in,nullptr);
    Storage s(argv[1]);FillWorkflowTest::run(s);
    Gdiplus::GdiplusShutdown(token);
}
