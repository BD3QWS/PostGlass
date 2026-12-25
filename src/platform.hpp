#pragma once

#include <windows.h>

enum class Backdrop { Layered, Software, Acrylic, Mica };

struct Preferences {
    bool dark = false;
    bool motion = true;
    bool followSystem = true;
    bool guideSeen = false;
};

bool systemAppDark();
Preferences loadPreferences();
void savePreferences(const Preferences& preferences);
bool systemAllowsAnimation();

class Platform {
public:
    Platform();
    ~Platform();
    Platform(const Platform&) = delete;
    Platform& operator=(const Platform&) = delete;

    unsigned dpi(HWND window) const;
    Backdrop backdrop(HWND window, bool dark, bool forceSoftware) const;
    static void useLayeredStyle(HWND window, bool useLayered);

private:
    using GetWindowDpi = UINT(WINAPI*)(HWND);
    using SetDwmAttribute = HRESULT(WINAPI*)(HWND, DWORD, LPCVOID, DWORD);
    using ExtendDwmFrame = HRESULT(WINAPI*)(HWND, const void*);
    using SetComposition = BOOL(WINAPI*)(HWND, void*);

    HMODULE dwm_ = nullptr;
    GetWindowDpi getDpi_ = nullptr;
    SetDwmAttribute setDwm_ = nullptr;
    ExtendDwmFrame extendFrame_ = nullptr;
    SetComposition setComposition_ = nullptr;
    DWORD build_ = 0;
};
