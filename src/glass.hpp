#pragma once

#include <windows.h>
#include <objidl.h>
#include <gdiplus.h>
#include <memory>
#include <string>

using Gdiplus::Color;
using Gdiplus::Graphics;
using Gdiplus::RectF;

struct Palette {
    Color text, muted, accent, accentText, glassTop, glassBottom, edge, sheen;
    Color shadow, canvas, dots, control, selected, divider, focus;
};

Palette palette(bool dark);
Color alpha(Color color, BYTE opacity);
void roundFill(Graphics& graphics, RectF rect, float radius, Color color);
void roundGradient(Graphics& graphics, RectF rect, float radius, Color top, Color bottom);
void roundStroke(Graphics& graphics, RectF rect, float radius, Color color, float width = 1);
void glassCard(Graphics& graphics, RectF rect, float radius, const Palette& colors);
void line(Graphics& graphics, Color color, float width, float x, float y, float x2, float y2);

class Framebuffer {
public:
    ~Framebuffer();
    Framebuffer() = default;
    Framebuffer(const Framebuffer&) = delete;
    Framebuffer& operator=(const Framebuffer&) = delete;

    bool resize(HDC reference, int width, int height);
    Gdiplus::Bitmap& bitmap() { return *image_; }
    HDC dc() const { return dc_; }
    SIZE size() const { return size_; }

private:
    void release();

    HDC dc_ = nullptr;
    HBITMAP pixels_ = nullptr;
    HGDIOBJ oldBitmap_ = nullptr;
    SIZE size_{};
    std::unique_ptr<Gdiplus::Bitmap> image_;
};

class GlassScene {
public:
    void draw(Graphics& graphics, RectF area, bool dark, bool systemMaterial, float radius);
    void clear() { scene_.reset(); }
    void useCache(std::wstring directory) { cache_ = std::move(directory); clear(); }

private:
    void rebuild(int width, int height, bool dark);

    bool dark_ = false;
    std::unique_ptr<Gdiplus::Bitmap> scene_;
    std::wstring cache_;
};
