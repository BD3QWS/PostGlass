#pragma once
#include "printing.hpp"

namespace postal {
struct ArchivedJob {
    Form form;
    Values values;
    PageRender page;
    int copies;
    Duplex duplex;
    std::vector<Values> batch{};
};
void archiveJob(const Storage&,const Form&,const Values&,const PageRender&,int,Duplex,const std::wstring&,const std::vector<Values>& batch={});
ArchivedJob readArchived(const std::wstring& file);
std::optional<ArchivedJob> browseHistory(HWND owner,const Storage&);
}
