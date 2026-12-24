#pragma once
#include <windows.h>
#include <string>
#include <utility>

class Storage {
public:
    Storage();
    explicit Storage(const std::wstring& bootstrapDirectory);
    ~Storage();
    Storage(const Storage&) = delete;
    Storage& operator=(const Storage&) = delete;

    const std::wstring& data() const { return data_; }
    const std::wstring& cache() const { return cache_; }
    std::wstring availableCache() const;
    void moveData(const std::wstring& parent);
    bool changeCache(const std::wstring& parent, bool clearPrevious);
    void clearCache();
    static void removeCurrentProfile();
    std::pair<int, int> calibration() const;
    void saveCalibration(int x, int y) const;
    std::wstring printProfiles() const;
    void savePrintProfiles(const std::wstring& settings) const;

private:
    Storage(const std::wstring& bootstrapDirectory, bool installedDefaults);
    void savePaths(const std::wstring& data, const std::wstring& cache) const;
    std::wstring bootstrap_, data_, cache_;
    HANDLE lock_ = INVALID_HANDLE_VALUE;
};

std::wstring browseStorageFolder(HWND owner, const wchar_t* title, const std::wstring& initial);
