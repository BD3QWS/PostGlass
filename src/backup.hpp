#pragma once
#include "storage.hpp"
namespace postal {
unsigned backupData(const Storage&,const std::wstring&);
unsigned restoreData(const Storage&,const std::wstring&);
void saveExport(const std::wstring&,const std::string&);
}
