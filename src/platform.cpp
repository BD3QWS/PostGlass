#include "platform.hpp"

namespace {

constexpr wchar_t settingsKey[] = L"Software\\PostGlass";
constexpr wchar_t legacySettingsKey[] = L"Software\\PostalLabelStudio";

template<class Function>
Function resolve(HMODULE module, const char* name) {
    return module ? reinterpret_cast<Function>(GetProcAddress(module, name)) : nullptr;
}

bool readBool(HKEY key, const wchar_t* name, bool fallback) {
    DWORD type = 0, value = 0, size = sizeof(value);
    if (RegQueryValueExW(key, name, nullptr, &type, reinterpret_cast<BYTE*>(&value), &size) ==
            ERROR_SUCCESS && type == REG_DWORD && size == sizeof(value)) {
        return value != 0;
    }
    return fallback;
}

// The Windows 10 accent policy is private. Only try the known Windows 10 builds.
struct AccentPolicy { int state, flags; DWORD color; int animation; };
struct CompositionData { int attribute; void* data; SIZE_T size; };
struct Margins { int left, right, top, bottom; };

}  // namespace

bool systemAppDark() {
    HKEY key=nullptr;
    if (RegOpenKeyExW(HKEY_CURRENT_USER,
            L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
            0,KEY_QUERY_VALUE,&key)!=ERROR_SUCCESS) return false;
    const bool dark=!readBool(key,L"AppsUseLightTheme",true);
    RegCloseKey(key);
    return dark;
}

Preferences loadPreferences() {
    Preferences preferences;
    HKEY key = nullptr;
    if (RegOpenKeyExW(HKEY_CURRENT_USER, settingsKey, 0, KEY_QUERY_VALUE, &key) == ERROR_SUCCESS ||
        RegOpenKeyExW(HKEY_CURRENT_USER, legacySettingsKey, 0, KEY_QUERY_VALUE, &key) == ERROR_SUCCESS) {
        preferences.followSystem = readBool(key,L"FollowSystem",true);
        preferences.dark = readBool(key, L"Dark", preferences.dark);
        preferences.motion = readBool(key, L"Motion", preferences.motion);
        preferences.guideSeen = readBool(key, L"GuideSeen", preferences.guideSeen);
        RegCloseKey(key);
    }
    if(preferences.followSystem) preferences.dark=systemAppDark();
    return preferences;
}

void savePreferences(const Preferences& preferences) {
    HKEY key = nullptr;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, settingsKey, 0, nullptr, 0, KEY_SET_VALUE,
                        nullptr, &key, nullptr) != ERROR_SUCCESS) {
        return;
    }
    const DWORD follow=preferences.followSystem;
    RegSetValueExW(key,L"FollowSystem",0,REG_DWORD,reinterpret_cast<const BYTE*>(&follow),sizeof(follow));
    const DWORD dark = preferences.dark;
    const DWORD motion = preferences.motion;
    const DWORD guideSeen = preferences.guideSeen;
    RegSetValueExW(key, L"Dark", 0, REG_DWORD, reinterpret_cast<const BYTE*>(&dark), sizeof(dark));
    RegSetValueExW(key, L"Motion", 0, REG_DWORD, reinterpret_cast<const BYTE*>(&motion), sizeof(motion));
    RegSetValueExW(key, L"GuideSeen", 0, REG_DWORD, reinterpret_cast<const BYTE*>(&guideSeen), sizeof(guideSeen));
    RegCloseKey(key);
}

bool systemAllowsAnimation() {
    BOOL enabled = TRUE;
    constexpr UINT getClientAreaAnimation = 0x1042;
    SystemParametersInfoW(getClientAreaAnimation, 0, &enabled, 0);
    return enabled != FALSE;
}

Platform::Platform() {
    using RtlGetVersion = LONG(WINAPI*)(OSVERSIONINFOW*);
    const auto getVersion = resolve<RtlGetVersion>(GetModuleHandleW(L"ntdll.dll"), "RtlGetVersion");
    OSVERSIONINFOW version{};
    version.dwOSVersionInfoSize = sizeof(version);
    if (getVersion && getVersion(&version) == 0 && version.dwMajorVersion >= 10) {
        build_ = version.dwBuildNumber;
    }

    const auto user = GetModuleHandleW(L"user32.dll");
    getDpi_ = resolve<GetWindowDpi>(user, "GetDpiForWindow");
    // Only resolve undocumented SetWindowCompositionAttribute on Windows 10 (1809..22H2).
    // Windows 11 22H2+ strictly uses the official DwmSetWindowAttribute(DWMWA_SYSTEMBACKDROP_TYPE).
    if (build_ >= 17763 && build_ <= 19045) {
        setComposition_ = resolve<SetComposition>(user, "SetWindowCompositionAttribute");
    }
    if (build_ >= 22000) {
        wchar_t path[MAX_PATH]{};
        const auto length = GetSystemDirectoryW(path, MAX_PATH);
        if (length && length + sizeof(L"\\dwmapi.dll") / sizeof(wchar_t) <= MAX_PATH) {
            lstrcatW(path, L"\\dwmapi.dll");
            dwm_ = LoadLibraryW(path);
        }
        setDwm_ = resolve<SetDwmAttribute>(dwm_, "DwmSetWindowAttribute");
        extendFrame_ = resolve<ExtendDwmFrame>(dwm_, "DwmExtendFrameIntoClientArea");
    }
}

Platform::~Platform() {
    if (dwm_) FreeLibrary(dwm_);
}

unsigned Platform::dpi(HWND window) const {
    if (getDpi_ && window) {
        const auto result = getDpi_(window);
        if (result) return result;
    }
    HDC dc = GetDC(nullptr);
    if (!dc) return 96;
    const int result = GetDeviceCaps(dc, LOGPIXELSX);
    ReleaseDC(nullptr, dc);
    return result > 0 ? static_cast<unsigned>(result) : 96;
}

void Platform::useLayeredStyle(HWND window, bool useLayered) {
    const auto style = GetWindowLongPtrW(window, GWL_EXSTYLE);
    const auto updated = useLayered ? style | WS_EX_LAYERED : style & ~WS_EX_LAYERED;
    if (updated != style) {
        SetWindowLongPtrW(window, GWL_EXSTYLE, updated);
        SetWindowPos(window, nullptr, 0, 0, 0, 0,
                     SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
    }
}

Backdrop Platform::backdrop(HWND window, bool dark, bool forceSoftware) const {
    if (forceSoftware) return Backdrop::Software;

    if (setDwm_) {
        // Official Windows 11 DWM attributes (dwmapi.h):
        constexpr DWORD DWMWA_USE_IMMERSIVE_DARK_MODE_ATTR = 20;
        constexpr DWORD DWMWA_WINDOW_CORNER_PREFERENCE_ATTR = 33;
        constexpr DWORD DWMWA_SYSTEMBACKDROP_TYPE_ATTR = 38;
        constexpr int DWMWCP_ROUND_VAL = 2;
        constexpr int DWMSBT_NONE_VAL = 1;
        constexpr int DWMSBT_MAINWINDOW_VAL = 2; // Mica
        const BOOL darkMode = dark;
        setDwm_(window, DWMWA_WINDOW_CORNER_PREFERENCE_ATTR, &DWMWCP_ROUND_VAL, sizeof(DWMWCP_ROUND_VAL));
        setDwm_(window, DWMWA_USE_IMMERSIVE_DARK_MODE_ATTR, &darkMode, sizeof(darkMode));
        if (build_ >= 22621 && extendFrame_) {
            const Margins clientFrame{-1, -1, -1, -1};
            if (SUCCEEDED(extendFrame_(window, &clientFrame)) &&
                SUCCEEDED(setDwm_(window, DWMWA_SYSTEMBACKDROP_TYPE_ATTR, &DWMSBT_MAINWINDOW_VAL, sizeof(DWMSBT_MAINWINDOW_VAL)))) {
                return Backdrop::Mica;
            }
            const Margins normalFrame{0, 0, 0, 0};
            setDwm_(window, DWMWA_SYSTEMBACKDROP_TYPE_ATTR, &DWMSBT_NONE_VAL, sizeof(DWMSBT_NONE_VAL));
            extendFrame_(window, &normalFrame);
        }
        return Backdrop::Software;
    }

    if (build_ >= 17763 && build_ <= 19045 && setComposition_) {
        AccentPolicy accent{4, 0, dark ? 0x881a211aUL : 0x88f2f4eeUL, 0};
        CompositionData data{19, &accent, sizeof(accent)};
        if (setComposition_(window, &data)) return Backdrop::Acrylic;
        accent.state = 0;
        setComposition_(window, &data);
    }

    return Backdrop::Layered;
}
