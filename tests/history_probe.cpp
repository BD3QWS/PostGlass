#include "history.hpp"
#include "backup.hpp"
namespace postal {void verifyHistoryDialog(Storage&,const std::wstring&,bool);}
#include "storage.hpp"
#include <iostream>
#include <stdexcept>
namespace postal {
struct PdfProbe {
    static void connect(PrintTarget& t) {
        t.name_=L"Microsoft Print to PDF";
        t.dc_=CreateDCW(L"WINSPOOL",t.name_.c_str(),nullptr,nullptr);
        if (!t.ready()) throw std::runtime_error("PDF device unavailable");
    }
};
}
using namespace postal;
int wmain(int argc,wchar_t** argv){
    if(argc!=4) return 2;
    Gdiplus::GdiplusStartupInput startup;
    ULONG_PTR token=0;
    if(Gdiplus::GdiplusStartup(&token,&startup,nullptr)!=Gdiplus::Ok) return 3;
    try {
        if(std::wstring(argv[1])==L"--backup-test"){
            Storage s(argv[2]);
            auto path=std::wstring(argv[3]);
            if(backupData(s,path)!=6)return 12;
            Storage fresh(std::wstring(argv[2])+L"-fresh");
            if(restoreData(fresh,path)!=6)return 13;
            if(loadPrintProfiles(fresh).devices.at(L"Microsoft Print to PDF").xTenths!=2)return 14;
            if(scanForms(fresh.data()).forms.size()!=2)return 15;
            verifyHistoryDialog(fresh,path+L".csv",false);
            if(restoreData(fresh,path)!=6)return 16;
            verifyHistoryDialog(fresh,path+L".csv",true);
            if(restoreData(fresh,path)!=6)return 17;
            std::cout<<"PASS clear + backup + restore + repeat + dates + query + export + single/multi deletion\n";
        }else if(std::wstring(argv[1])==L"--restore-check"){
            Storage s(argv[2]);
            std::cout<<restoreData(s,argv[3])<<" restored\n";
        }else if(std::wstring(argv[1])==L"--make-backup"){
            Storage s;
            std::cout<<backupData(s,argv[3])<<" archived\n";
        }else         if(std::wstring(argv[1])==L"--check-saved"){
            auto job=readArchived(argv[2]);
            if(job.form.document!=loadForm(argv[3]).document) return 9;
            std::cout<<"snapshot OK, mode="<<int(job.page.mode)<<" fields="<<job.values.size()<<" copies="<<job.copies<<"\n";
        } else {
        Storage s(argv[1]);
        PrintTarget t;
        PdfProbe::connect(t);
        auto form=loadForm(argv[2]);
        auto size=t.paper();
        std::cout<<"device "<<size.first<<" x "<<size.second<<"\n";
        auto profiles=loadPrintProfiles(s);
        profiles.devices[t.name()]={2,1,998,998};
        savePrintProfiles(s,profiles);
        profiles=loadPrintProfiles(s);
        for(int i=0;i<3;++i){
            Values values{{"tracking_number","PG09600000001"},{"cell_002","TEST096"}};
            auto page=profiles.page(PrintMode(i),t.name(),false);
            auto path=std::wstring(argv[3])+L"\\job"+std::to_wstring(i)+L".pdf";
            t.submit(form,values,page,1,path.c_str());
            archiveJob(s,form,values,page,1,Duplex::None,t.name());
            std::cout<<"submitted "<<i<<"\n";
        }
        WIN32_FIND_DATAW fd{};
        auto base=s.data()+L"\\PrintHistory\\";
        auto find=FindFirstFileW((base+L"*.pgjob").c_str(),&fd);
        if(find==INVALID_HANDLE_VALUE) return 4;
        int count=0;
        do {
            auto j=readArchived(base+fd.cFileName);
            if(j.form.document!=form.document || j.copies!=1) return 5;
            if(j.page.mode==PrintMode::Full){
                if(j.values.at("tracking_number")!="PG09600000001")return 6;
                auto path=std::wstring(argv[3])+L"\\reprint.pdf";
                t.submit(j.form,j.values,profiles.page(j.page.mode,t.name(),false),j.copies,path.c_str());
            }
            ++count;
        }while(FindNextFileW(find,&fd));
        FindClose(find);
        if(count!=3)return 7;
        }
    }catch(std::exception& e){std::cerr<<e.what();return 1;}catch(DWORD e){std::cerr<<e;return 8;}
    Gdiplus::GdiplusShutdown(token);
    return 0;
}
