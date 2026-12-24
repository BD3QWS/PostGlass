#include "elevation.hpp"
#include <shellapi.h>
#include <shlobj.h>
#include <tlhelp32.h>
#include <cwchar>
#include <string>

namespace {

std::wstring processPath(DWORD pid) {
    using QueryImage = BOOL(WINAPI*)(HANDLE, DWORD, LPWSTR, PDWORD);
    const auto query = reinterpret_cast<QueryImage>(
        GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "QueryFullProcessImageNameW"));
    wchar_t path[MAX_PATH]{};
    if (query) {
        HANDLE process = OpenProcess(0x1000, FALSE, pid); // PROCESS_QUERY_LIMITED_INFORMATION
        if (!process) return {};
        DWORD length = MAX_PATH;
        const BOOL ok = query(process, 0, path, &length);
        CloseHandle(process);
        return ok ? std::wstring(path, length) : std::wstring{};
    }
    HANDLE modules = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, pid);
    if (modules == INVALID_HANDLE_VALUE) return {};
    MODULEENTRY32W first{};
    first.dwSize = sizeof(first);
    const BOOL ok = Module32FirstW(modules, &first);
    CloseHandle(modules);
    return ok ? std::wstring(first.szExePath) : std::wstring{};
}

BOOL CALLBACK closeWindow(HWND window, LPARAM context) {
    DWORD owner = 0;
    GetWindowThreadProcessId(window, &owner);
    if (owner == static_cast<DWORD>(context) && !GetWindow(window, GW_OWNER)) {
        PostMessageW(window, WM_CLOSE, 0, 0);
    }
    return TRUE;
}

bool sameAccount(HANDLE desktopToken) {
    HANDLE current = nullptr;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &current)) return false;
    alignas(TOKEN_USER) BYTE left[sizeof(TOKEN_USER) + SECURITY_MAX_SID_SIZE]{};
    alignas(TOKEN_USER) BYTE right[sizeof(TOKEN_USER) + SECURITY_MAX_SID_SIZE]{};
    DWORD length = 0;
    const bool same = GetTokenInformation(current, TokenUser, left, sizeof(left), &length) &&
                      GetTokenInformation(desktopToken, TokenUser, right, sizeof(right), &length) &&
                      EqualSid(reinterpret_cast<TOKEN_USER*>(left)->User.Sid, reinterpret_cast<TOKEN_USER*>(right)->User.Sid);
    CloseHandle(current);
    return same;
}

} // namespace

bool isAdministrator() {
    SID_IDENTIFIER_AUTHORITY authority = SECURITY_NT_AUTHORITY;
    PSID administrators = nullptr;
    if (!AllocateAndInitializeSid(&authority, 2, SECURITY_BUILTIN_DOMAIN_RID, DOMAIN_ALIAS_RID_ADMINS,
                                  0, 0, 0, 0, 0, 0, &administrators)) return false;
    BOOL member = FALSE;
    const BOOL checked = CheckTokenMembership(nullptr, administrators, &member);
    FreeSid(administrators);
    return checked && member;
}

bool setupInProgress() {
    HANDLE mutex = OpenMutexW(SYNCHRONIZE, FALSE, L"Global\\PostalLabelStudio.Setup.v1");
    if (!mutex) return GetLastError() == ERROR_ACCESS_DENIED;
    CloseHandle(mutex);
    return true;
}

DWORD checkUpgradeProcesses(bool requestClose) {
    wchar_t self[MAX_PATH]{};
    const DWORD length = GetModuleFileNameW(nullptr, self, MAX_PATH);
    if (!length || length >= MAX_PATH) return ERROR_BAD_PATHNAME;
    const std::wstring path(self, length);
    const auto directory = path.substr(0, path.find_last_of(L'\\'));
    HANDLE snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snapshot == INVALID_HANDLE_VALUE) return GetLastError();
    PROCESSENTRY32W entry{};
    entry.dwSize = sizeof(entry);
    BOOL more = Process32FirstW(snapshot, &entry);
    bool busy = false;
    while (more) {
        if (entry.th32ProcessID != GetCurrentProcessId() &&
            (_wcsicmp(entry.szExeFile, L"PostalLabelStudio.exe") == 0 ||
             _wcsicmp(entry.szExeFile, L"PostalLabelStudioWorker.exe") == 0)) {
            const auto candidate = processPath(entry.th32ProcessID);
            const auto parent = candidate.substr(0, candidate.find_last_of(L'\\'));
            if (candidate.empty() || _wcsicmp(parent.c_str(), directory.c_str()) == 0) {
                busy = true;
                if (requestClose && !candidate.empty()) EnumWindows(closeWindow, entry.th32ProcessID);
            }
        }
        more = Process32NextW(snapshot, &entry);
    }
    const DWORD error = GetLastError();
    CloseHandle(snapshot);
    if (error != ERROR_NO_MORE_FILES) return error;
    return busy ? ERROR_SHARING_VIOLATION : ERROR_SUCCESS;
}

DWORD runInDesktopAccount(const wchar_t* argument, bool wait) {
    DWORD pid = 0;
    GetWindowThreadProcessId(GetShellWindow(), &pid);
    if (!pid) return ERROR_NOT_READY;
    HANDLE process = OpenProcess(0x1000, FALSE, pid); // PROCESS_QUERY_LIMITED_INFORMATION on Vista+
    if (!process) process = OpenProcess(PROCESS_QUERY_INFORMATION, FALSE, pid);
    if (!process) return GetLastError();
    HANDLE source = nullptr, token = nullptr;
    const BOOL opened = OpenProcessToken(process, TOKEN_QUERY | TOKEN_DUPLICATE, &source);
    DWORD result = opened ? ERROR_SUCCESS : GetLastError();
    CloseHandle(process);
    if (!opened) return result;
    const BOOL copied = DuplicateTokenEx(source, TOKEN_QUERY | TOKEN_DUPLICATE | TOKEN_ASSIGN_PRIMARY,
                                         nullptr, SecurityImpersonation, TokenPrimary, &token);
    result = copied ? ERROR_SUCCESS : GetLastError();
    CloseHandle(source);
    if (!copied) return result;

    wchar_t self[MAX_PATH]{};
    const DWORD length = GetModuleFileNameW(nullptr, self, MAX_PATH);
    if (!length || length >= MAX_PATH) {
        CloseHandle(token);
        return ERROR_BAD_PATHNAME;
    }
    auto command = std::wstring(L"\"") + self + L"\" " + argument;
    STARTUPINFOW info{};
    info.cb = sizeof(info);
    info.lpDesktop = const_cast<wchar_t*>(L"winsta0\\default");
    PROCESS_INFORMATION child{};
    using Launch = BOOL(WINAPI*)(HANDLE, DWORD, LPCWSTR, LPWSTR, DWORD, LPVOID, LPCWSTR,
                                 LPSTARTUPINFOW, LPPROCESS_INFORMATION);
    const auto launch = reinterpret_cast<Launch>(GetProcAddress(GetModuleHandleW(L"advapi32.dll"), "CreateProcessWithTokenW"));
    const bool sameUser = sameAccount(token);
    DWORD shellElevated = 0, lengthReturned = 0;
    const bool matchingContext = sameUser && (!launch ||
        (GetTokenInformation(token, static_cast<TOKEN_INFORMATION_CLASS>(20), &shellElevated,
                             sizeof(shellElevated), &lengthReturned) && (shellElevated != 0) == isAdministrator()));
    const BOOL ok = matchingContext ? CreateProcessW(self, command.data(), nullptr, nullptr, FALSE, 0,
                                                        nullptr, nullptr, &info, &child)
                  : launch ? launch(token, 0, self, command.data(), 0, nullptr, nullptr, &info, &child)
                  : CreateProcessAsUserW(token, self, command.data(), nullptr, nullptr, FALSE, 0,
                                         nullptr, nullptr, &info, &child);
    result = ok ? ERROR_SUCCESS : GetLastError();
    CloseHandle(token);
    if (!ok) return result;
    CloseHandle(child.hThread);
    if (wait) {
        if (WaitForSingleObject(child.hProcess, INFINITE) != WAIT_OBJECT_0 || !GetExitCodeProcess(child.hProcess, &result))
            result = GetLastError();
    }
    CloseHandle(child.hProcess);
    return result;
}

DWORD createDesktopShortcut() {
    wchar_t desktop[MAX_PATH]{}, exe[MAX_PATH]{};
    const auto length = GetModuleFileNameW(nullptr, exe, MAX_PATH);
    if (!length || length >= MAX_PATH) return ERROR_BAD_PATHNAME;
    const auto folder = SHGetFolderPathW(nullptr, CSIDL_DESKTOPDIRECTORY | CSIDL_FLAG_CREATE, nullptr, 0, desktop);
    if (FAILED(folder)) return static_cast<DWORD>(folder);
    constexpr CLSID shellLink = {0x00021401,0,0,{0xc0,0,0,0,0,0,0,0x46}};
    constexpr IID shellLinkW = {0x000214f9,0,0,{0xc0,0,0,0,0,0,0,0x46}};
    constexpr IID persistFile = {0x0000010b,0,0,{0xc0,0,0,0,0,0,0,0x46}};
    IShellLinkW* link = nullptr;
    auto status = CoCreateInstance(shellLink,nullptr,CLSCTX_INPROC_SERVER,shellLinkW,reinterpret_cast<void**>(&link));
    if (FAILED(status)) return static_cast<DWORD>(status);
    const auto working = std::wstring(exe).substr(0,std::wstring(exe).find_last_of(L'\\'));
    status=link->SetPath(exe);
    if (SUCCEEDED(status)) status=link->SetWorkingDirectory(working.c_str());
    if (SUCCEEDED(status)) status=link->SetIconLocation(exe,0);
    if (SUCCEEDED(status)) status=link->SetDescription(L"打开邮境 (PostGlass)");
    IPersistFile* persist=nullptr;
    if (SUCCEEDED(status)) status=link->QueryInterface(persistFile,reinterpret_cast<void**>(&persist));
    wchar_t reserved[MAX_PATH]{};
    if (SUCCEEDED(status) && !GetTempFileNameW(desktop,L"pgl",0,reserved)) status=HRESULT_FROM_WIN32(GetLastError());
    const auto pending=reserved[0] ? std::wstring(reserved)+L".lnk" : std::wstring{};
    if (SUCCEEDED(status)) status=persist->Save(pending.c_str(),FALSE);
    if (persist) persist->Release();
    link->Release();
    const auto final=std::wstring(desktop)+L"\\PostGlass.lnk";
    if (SUCCEEDED(status) && !MoveFileExW(pending.c_str(),final.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))
        status=HRESULT_FROM_WIN32(GetLastError());
    if (reserved[0]) DeleteFileW(reserved);
    if (!pending.empty()) DeleteFileW(pending.c_str());
    if (FAILED(status)) return static_cast<DWORD>(status);
    SHChangeNotify(SHCNE_UPDATEITEM,SHCNF_PATHW,final.c_str(),nullptr);
    return ERROR_SUCCESS;
}
