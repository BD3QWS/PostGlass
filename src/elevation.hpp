#pragma once
#include <windows.h>

bool isAdministrator();
bool setupInProgress();
DWORD checkUpgradeProcesses(bool requestClose);
DWORD runInDesktopAccount(const wchar_t* argument, bool wait);
DWORD createDesktopShortcut();
