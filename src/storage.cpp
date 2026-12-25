#include "storage.hpp"

#include <shlobj.h>
#include <algorithm>
#include <cwchar>
#include <map>
#include <vector>

namespace {

constexpr wchar_t marker[] = L".postal-storage";
constexpr wchar_t dataId[] = L"PostGlass.data.v1";
constexpr wchar_t cacheId[] = L"PostGlass.cache.v1";
constexpr wchar_t legacyDataId[] = L"PostalLabelStudio.data.v1";
constexpr wchar_t legacyCacheId[] = L"PostalLabelStudio.cache.v1";

std::wstring join(const std::wstring& base, const wchar_t* name) {
    return base + (base.back() == L'\\' ? L"" : L"\\") + name;
}

[[noreturn]] void fail(DWORD error = GetLastError()) { throw error ? error : DWORD{ERROR_GEN_FAILURE}; }

class File {
public:
    explicit File(HANDLE handle) : handle_(handle) { if (handle == INVALID_HANDLE_VALUE) fail(); }
    ~File() { CloseHandle(handle_); }
    operator HANDLE() const { return handle_; }
    File(const File&) = delete;
    File& operator=(const File&) = delete;
private:
    HANDLE handle_;
};

bool directory(const std::wstring& path) {
    const DWORD attrs = GetFileAttributesW(path.c_str());
    if (attrs == INVALID_FILE_ATTRIBUTES) {
        const DWORD error = GetLastError();
        if (error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND) return false;
        fail(error);
    }
    if (!(attrs & FILE_ATTRIBUTE_DIRECTORY) || (attrs & FILE_ATTRIBUTE_REPARSE_POINT)) fail(ERROR_ACCESS_DENIED);
    return true;
}

std::wstring normalize(const std::wstring& input) {
    wchar_t full[MAX_PATH]{};
    if (input.size() < 3 || input[1] != L':' || input[2] != L'\\' ||
        input.find_first_of(L"\r\n*?\"<>|", 2) != std::wstring::npos || input.find(L':', 2) != std::wstring::npos) {
        fail(ERROR_INVALID_NAME);
    }
    const DWORD length = GetFullPathNameW(input.c_str(), MAX_PATH, full, nullptr);
    if (length < 3 || length >= MAX_PATH) fail(ERROR_FILENAME_EXCED_RANGE);
    std::wstring result(full);
    while (result.size() > 3 && result.back() == L'\\') result.pop_back();
    const auto kind = GetDriveTypeW(result.substr(0, 3).c_str());
    if (kind != DRIVE_FIXED && kind != DRIVE_REMOVABLE) fail(ERROR_INVALID_DRIVE);
    wchar_t expanded[MAX_PATH]{};
    const auto expandedLength = GetLongPathNameW(result.c_str(), expanded, MAX_PATH);
    if (expandedLength >= MAX_PATH) fail(ERROR_FILENAME_EXCED_RANGE);
    if (expandedLength) return expanded;
    return result;
}

void checkAncestors(const std::wstring& path) {
    for (size_t pos = path.find(L'\\', 3); pos != std::wstring::npos; pos = path.find(L'\\', pos + 1)) {
        if (!directory(path.substr(0, pos))) fail(ERROR_PATH_NOT_FOUND);
    }
    if (!directory(path)) fail(ERROR_PATH_NOT_FOUND);
}

void ensureDirectory(const std::wstring& path) {
    if (!CreateDirectoryW(path.c_str(), nullptr) && GetLastError() != ERROR_ALREADY_EXISTS) fail();
    if (!directory(path)) fail(ERROR_PATH_NOT_FOUND);
}

void ensureParents(const std::wstring& path) {
    for (size_t pos = path.find(L'\\', 3); pos != std::wstring::npos; pos = path.find(L'\\', pos + 1))
        ensureDirectory(path.substr(0, pos));
}

std::wstring readText(const std::wstring& path, bool optional = false, DWORD limit = 8192) {
    HANDLE handle = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                                FILE_FLAG_OPEN_REPARSE_POINT, nullptr);
    if (handle == INVALID_HANDLE_VALUE && optional && GetLastError() == ERROR_FILE_NOT_FOUND) return {};
    File file(handle);
    BY_HANDLE_FILE_INFORMATION info{};
    if (!GetFileInformationByHandle(file, &info)) fail();
    if (info.dwFileAttributes & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY)) fail(ERROR_ACCESS_DENIED);
    const DWORD bytes = info.nFileSizeLow;
    if (!bytes || info.nFileSizeHigh || bytes > limit || bytes % sizeof(wchar_t)) fail(ERROR_INVALID_DATA);
    std::wstring value(bytes / sizeof(wchar_t), L'\0');
    DWORD count = 0;
    if (!ReadFile(file, value.data(), bytes, &count, nullptr) || count != bytes) fail(ERROR_READ_FAULT);
    return value;
}

void writeText(const std::wstring& path, const std::wstring& value) {
    wchar_t temp[MAX_PATH]{};
    if (!GetTempFileNameW(path.substr(0, path.find_last_of(L'\\')).c_str(), L"pls", 0, temp)) fail();
    try {
        {
            File file(CreateFileW(temp, GENERIC_WRITE, 0, nullptr, OPEN_EXISTING,
                                  FILE_FLAG_OPEN_REPARSE_POINT, nullptr));
            const auto bytes = static_cast<DWORD>(value.size() * sizeof(wchar_t));
            DWORD count = 0;
            if (!WriteFile(file, value.data(), bytes, &count, nullptr) || count != bytes || !FlushFileBuffers(file)) fail();
        }
        if (!MoveFileExW(temp, path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) fail();
    } catch (...) {
        DeleteFileW(temp);
        throw;
    }
}

std::wstring parentOf(const std::wstring& path) {
    const auto split = path.find_last_of(L'\\');
    return path.substr(0, split == 2 ? 3 : split);
}

bool below(const std::wstring& path, const std::wstring& root) {
    return path.size() >= root.size() &&
        (path.size() == root.size() || root.back() == L'\\' || path[root.size()] == L'\\') &&
        CompareStringW(LOCALE_INVARIANT, NORM_IGNORECASE, path.c_str(), static_cast<int>(root.size()),
                       root.c_str(), static_cast<int>(root.size())) == CSTR_EQUAL;
}

using Entries = std::map<std::wstring, bool>;

void listTree(const std::wstring& root, const std::wstring& relative, Entries& entries) {
    const auto path = relative.empty() ? root : join(root, relative.c_str());
    if (!directory(path)) fail(ERROR_PATH_NOT_FOUND);
    WIN32_FIND_DATAW data{};
    HANDLE search = FindFirstFileW(join(path, L"*").c_str(), &data);
    if (search == INVALID_HANDLE_VALUE) {
        if (GetLastError() == ERROR_FILE_NOT_FOUND) return;
        fail();
    }
    try {
        do {
            if (wcscmp(data.cFileName, L".") == 0 || wcscmp(data.cFileName, L"..") == 0) continue;
            if (data.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) fail(ERROR_ACCESS_DENIED);
            const auto entry = relative.empty() ? std::wstring(data.cFileName) : join(relative, data.cFileName);
            const bool folder = (data.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
            entries.emplace(entry, folder);
            if (folder) listTree(root, entry, entries);
        } while (FindNextFileW(search, &data));
        if (GetLastError() != ERROR_NO_MORE_FILES) fail();
    } catch (...) {
        FindClose(search);
        throw;
    }
    FindClose(search);
}

void compareFiles(const std::wstring& source, const std::wstring& target) {
    constexpr DWORD flags = FILE_FLAG_SEQUENTIAL_SCAN | FILE_FLAG_OPEN_REPARSE_POINT;
    File left(CreateFileW(source.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, flags, nullptr));
    File right(CreateFileW(target.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, flags, nullptr));
    std::vector<char> a(65536), b(a.size());
    for (;;) {
        DWORD leftSize = 0, rightSize = 0;
        if (!ReadFile(left, a.data(), static_cast<DWORD>(a.size()), &leftSize, nullptr) ||
            !ReadFile(right, b.data(), static_cast<DWORD>(b.size()), &rightSize, nullptr)) fail();
        if (leftSize != rightSize || !std::equal(a.begin(), a.begin() + leftSize, b.begin())) fail(ERROR_CRC);
        if (!leftSize) return;
    }
}

void verifyOwner(const std::wstring& path, const wchar_t* id, const wchar_t* legacyId = nullptr) {
    checkAncestors(path);
    const auto found = readText(join(path, marker));
    if (found != id && (!legacyId || found != legacyId)) fail(ERROR_INVALID_DATA);
}

void createOwned(const std::wstring& path, const wchar_t* id, bool acceptEmpty = false) {
    checkAncestors(parentOf(path));
    if (!directory(path)) {
        if (!CreateDirectoryW(path.c_str(), nullptr)) fail();
        try { writeText(join(path, marker), id); }
        catch (...) { RemoveDirectoryW(path.c_str()); throw; }
    } else if (acceptEmpty) {
        Entries contents;
        listTree(path, {}, contents);
        if (contents.empty()) writeText(join(path, marker), id);
    }
    const auto legacyId = wcscmp(id, dataId) == 0 ? legacyDataId : wcscmp(id, cacheId) == 0 ? legacyCacheId : nullptr;
    verifyOwner(path, id, legacyId);
}

void cleanOwned(const std::wstring& path, const wchar_t* id, bool removeRoot) {
    const auto legacyId = wcscmp(id, dataId) == 0 ? legacyDataId : wcscmp(id, cacheId) == 0 ? legacyCacheId : nullptr;
    verifyOwner(path, id, legacyId);
    Entries entries;
    listTree(path, {}, entries);
    for (auto item = entries.rbegin(); item != entries.rend(); ++item) {
        if (item->first == marker) continue;
        const auto full = join(path, item->first.c_str());
        checkAncestors(parentOf(full));
        if (item->second) {
            if (!directory(full) || !RemoveDirectoryW(full.c_str())) fail();
        } else {
            const auto attrs = GetFileAttributesW(full.c_str());
            if (attrs == INVALID_FILE_ATTRIBUTES || attrs & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY) ||
                !DeleteFileW(full.c_str())) fail();
        }
    }
    if (removeRoot && (!DeleteFileW(join(path, marker).c_str()) || !RemoveDirectoryW(path.c_str()))) fail();
}

void cleanOwnedCache(const std::wstring& path) { cleanOwned(path, cacheId, false); }

int CALLBACK browseCallback(HWND window, UINT message, LPARAM, LPARAM data) {
    if (message == BFFM_INITIALIZED && data) SendMessageW(window, BFFM_SETSELECTIONW, TRUE, data);
    return 0;
}

std::wstring userFolder(int kind) {
    wchar_t local[MAX_PATH]{};
    if (FAILED(SHGetFolderPathW(nullptr, kind | CSIDL_FLAG_CREATE, nullptr, 0, local))) fail(ERROR_PATH_NOT_FOUND);
    return normalize(local);
}

std::wstring defaultBootstrap() {
    const auto local = userFolder(CSIDL_LOCAL_APPDATA);
    const auto legacy = join(local, L"PostalLabelStudio");
    const auto current = join(local, L"PostGlass");
    if (!directory(current) || GetFileAttributesW(join(current, L"paths.v1").c_str()) == INVALID_FILE_ATTRIBUTES) {
        if (directory(legacy) && GetFileAttributesW(join(legacy, L"paths.v1").c_str()) != INVALID_FILE_ATTRIBUTES)
            return legacy;
    }
    return current;
}

std::wstring installerPath(const wchar_t* name, const wchar_t* fallback) {
    wchar_t module[MAX_PATH]{}, buffer[MAX_PATH]{};
    const auto length = GetModuleFileNameW(nullptr, module, MAX_PATH);
    if (!length || length >= MAX_PATH) fail(ERROR_BAD_PATHNAME);
    const auto ini = join(parentOf(module), L"StorageDefaults.ini");
    if (GetPrivateProfileStringW(L"Storage", name, fallback, buffer, MAX_PATH, ini.c_str()) >= MAX_PATH - 1)
        fail(ERROR_FILENAME_EXCED_RANGE);
    std::wstring setting(buffer);
    for (auto folder : {std::make_pair(L"%APPDATA%", CSIDL_APPDATA),
                        std::make_pair(L"%LOCALAPPDATA%", CSIDL_LOCAL_APPDATA)}) {
        const size_t size = std::wcslen(folder.first);
        if (setting.size() > size && setting[size] == L'\\' && _wcsnicmp(setting.c_str(), folder.first, size) == 0)
            return normalize(userFolder(folder.second) + setting.substr(size));
    }
    return normalize(setting);
}

} // namespace

Storage::Storage() : Storage(defaultBootstrap(), true) {}

Storage::Storage(const std::wstring& bootstrapDirectory) : Storage(bootstrapDirectory, false) {}

Storage::Storage(const std::wstring& bootstrapDirectory, bool installedDefaults) {
    bootstrap_ = normalize(bootstrapDirectory);
    checkAncestors(parentOf(bootstrap_));
    ensureDirectory(bootstrap_);
    File lock(CreateFileW(join(bootstrap_, L"session.lock").c_str(), GENERIC_READ | GENERIC_WRITE, 0,
                          nullptr, OPEN_ALWAYS, FILE_FLAG_OPEN_REPARSE_POINT, nullptr));
    const auto saved = readText(join(bootstrap_, L"paths.v1"), true);
    if (saved.empty()) {
        data_ = installedDefaults ? installerPath(L"Data", L"%APPDATA%\\PostGlass\\Data") : join(bootstrap_, L"Data");
        cache_ = installedDefaults ? installerPath(L"Cache", L"%LOCALAPPDATA%\\PostGlass\\Cache") : join(bootstrap_, L"Cache");
        if (data_.size() == 3 || cache_.size() == 3 || below(data_, cache_) || below(cache_, data_) ||
            below(bootstrap_, data_) || below(bootstrap_, cache_)) fail(ERROR_INVALID_NAME);
        ensureParents(data_);
        ensureParents(cache_);
        createOwned(data_, dataId, installedDefaults);
        createOwned(cache_, cacheId, installedDefaults);
        savePaths(data_, cache_);
    } else {
        const auto split = saved.find(L'\n');
        if (split == std::wstring::npos || split == 0 || split + 1 == saved.size()) fail(ERROR_INVALID_DATA);
        data_ = normalize(saved.substr(0, split));
        cache_ = normalize(saved.substr(split + 1));
        if (below(data_, cache_) || below(cache_, data_)) fail(ERROR_INVALID_DATA);
    }
    // Transfer the exclusive user-session lock to Storage only after initialization.
    if (!DuplicateHandle(GetCurrentProcess(), lock, GetCurrentProcess(), &lock_, 0, FALSE, DUPLICATE_SAME_ACCESS)) fail();
}

void Storage::removeCurrentProfile() {
    const auto bootstrap = defaultBootstrap();
    if (!directory(bootstrap) || GetFileAttributesW(join(bootstrap, L"paths.v1").c_str()) == INVALID_FILE_ATTRIBUTES)
        return;
    {
        Storage paths(bootstrap);
        for (const auto& root : {paths.data(), paths.cache()}) {
            if (below(bootstrap, root)) fail(ERROR_INVALID_DATA);
            Entries check;
            if (directory(root)) listTree(root, {}, check);
        }
        if (directory(paths.data())) verifyOwner(paths.data(), dataId, legacyDataId);
        if (directory(paths.cache())) verifyOwner(paths.cache(), cacheId, legacyCacheId);
        if (directory(paths.data())) cleanOwned(paths.data(), dataId, true);
        if (directory(paths.cache())) cleanOwned(paths.cache(), cacheId, true);
        if (!DeleteFileW(join(bootstrap, L"paths.v1").c_str())) fail();
    }
    DeleteFileW(join(bootstrap, L"session.lock").c_str());
    RemoveDirectoryW(bootstrap.c_str());
}

Storage::~Storage() { if (lock_ != INVALID_HANDLE_VALUE) CloseHandle(lock_); }

void Storage::savePaths(const std::wstring& data, const std::wstring& cache) const {
    checkAncestors(bootstrap_);
    writeText(join(bootstrap_, L"paths.v1"), data + L"\n" + cache);
}

void Storage::moveData(const std::wstring& parent) {
    const auto destination = join(normalize(parent), L"PostGlass.data");
    if (_wcsicmp(destination.c_str(), data_.c_str()) == 0) return;
    if (below(destination, data_) || below(data_, destination) || below(destination, cache_) || below(cache_, destination)) {
        fail(ERROR_INVALID_PARAMETER);
    }
    verifyOwner(data_, dataId, legacyDataId);
    checkAncestors(parentOf(destination));
    Entries source;
    listTree(data_, {}, source);
    // A prior interrupted copy has a separate staging name. An already-published
    // destination is reusable only if its complete tree still matches the source.
    if (!directory(destination)) {
        wchar_t temp[MAX_PATH]{};
        if (!GetTempFileNameW(parentOf(destination).c_str(), L"mig", 0, temp)) fail();
        if (!DeleteFileW(temp) || !CreateDirectoryW(temp, nullptr)) fail();
        const std::wstring stage(temp);
        for (const auto& item : source) {
            const auto from = join(data_, item.first.c_str());
            const auto to = join(stage, item.first.c_str());
            if (item.second) ensureDirectory(to);
            else {
                if (!CopyFileW(from.c_str(), to.c_str(), TRUE)) fail();
                compareFiles(from, to);
            }
        }
        Entries after;
        listTree(data_, {}, after);
        if (after != source) fail(ERROR_CRC);
        if (!MoveFileExW(stage.c_str(), destination.c_str(), MOVEFILE_WRITE_THROUGH)) fail();
    }
    verifyOwner(destination, dataId, legacyDataId);
    Entries copied;
    listTree(destination, {}, copied);
    if (source != copied) fail(ERROR_CRC);
    for (const auto& item : source) {
        if (!item.second) compareFiles(join(data_, item.first.c_str()), join(destination, item.first.c_str()));
    }
    savePaths(destination, cache_);
    data_ = destination;
}

bool Storage::changeCache(const std::wstring& parent, bool clearPrevious) {
    const auto destination = join(normalize(parent), L"PostGlass.cache");
    if (below(destination, data_) || below(data_, destination)) fail(ERROR_INVALID_PARAMETER);
    if (_wcsicmp(destination.c_str(), cache_.c_str()) == 0) return true;
    if (below(destination, cache_) || below(cache_, destination)) fail(ERROR_INVALID_PARAMETER);
    createOwned(destination, cacheId);
    const auto previous = cache_;
    savePaths(data_, destination);
    cache_ = destination;
    if (clearPrevious) {
        try { cleanOwnedCache(previous); }
        catch (DWORD) { return false; }
    }
    return true;
}

void Storage::clearCache() { cleanOwnedCache(cache_); }

std::wstring Storage::availableCache() const {
    try { verifyOwner(cache_, cacheId, legacyCacheId); }
    catch (DWORD) { return {}; }
    return cache_;
}

std::pair<int, int> Storage::calibration() const {
    verifyOwner(data_, dataId);
    const auto saved = readText(join(data_, L"calibration.v1"), true);
    if (saved.empty()) return {0, 0};
    int x = 0, y = 0;
    if (swscanf(saved.c_str(), L"%d %d", &x, &y) != 2 ||
        x < -20 || x > 20 || y < -20 || y > 20) fail(ERROR_INVALID_DATA);
    return {x, y};
}

void Storage::saveCalibration(int x, int y) const {
    verifyOwner(data_, dataId);
    writeText(join(data_, L"calibration.v1"), std::to_wstring(x) + L" " + std::to_wstring(y));
}

std::wstring Storage::printProfiles() const {
    verifyOwner(data_, dataId);
    return readText(join(data_, L"print-calibration.v2"), true, 262144);
}

void Storage::savePrintProfiles(const std::wstring& settings) const {
    verifyOwner(data_, dataId);
    if (settings.size() > 262144 / sizeof(wchar_t)) fail(ERROR_FILE_TOO_LARGE);
    writeText(join(data_, L"print-calibration.v2"), settings);
}

std::wstring browseStorageFolder(HWND owner, const wchar_t* title, const std::wstring& initial) {
    BROWSEINFOW info{};
    info.hwndOwner = owner;
    info.lpszTitle = title;
    info.ulFlags = BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE | BIF_EDITBOX;
    info.lpfn = browseCallback;
    const auto parent = parentOf(initial);
    info.lParam = reinterpret_cast<LPARAM>(parent.c_str());
    LPITEMIDLIST item = SHBrowseForFolderW(&info);
    if (!item) return {};
    wchar_t path[MAX_PATH]{};
    const BOOL valid = SHGetPathFromIDListW(item, path);
    CoTaskMemFree(item);
    if (!valid) fail(ERROR_INVALID_NAME);
    return path;
}
