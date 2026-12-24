#include "glass.hpp"

#include <algorithm>
#include <cmath>
#include <vector>

using namespace Gdiplus;

namespace {

void roundedPath(GraphicsPath& path, RectF rect, float radius) {
    const float diameter = (std::min)({radius * 2, rect.Width, rect.Height});
    if (diameter <= 0) {
        path.AddRectangle(rect);
        return;
    }
    path.AddArc(rect.X, rect.Y, diameter, diameter, 180, 90);
    path.AddArc(rect.GetRight() - diameter, rect.Y, diameter, diameter, 270, 90);
    path.AddArc(rect.GetRight() - diameter, rect.GetBottom() - diameter, diameter, diameter, 0, 90);
    path.AddArc(rect.X, rect.GetBottom() - diameter, diameter, diameter, 90, 90);
    path.CloseFigure();
}

struct Rgb {
    float r, g, b;
    Rgb operator+(const Rgb& other) const { return {r + other.r, g + other.g, b + other.b}; }
    Rgb operator*(float weight) const { return {r * weight, g * weight, b * weight}; }
};

void blur(const std::vector<Rgb>& source, std::vector<Rgb>& target,
          int width, int height, bool horizontal) {
    constexpr float weights[]{1.0f / 16, 4.0f / 16, 6.0f / 16, 4.0f / 16, 1.0f / 16};
    for (int y = 0; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            Rgb value{};
            for (int tap = -2; tap <= 2; ++tap) {
                const int sx = horizontal ? std::clamp(x + tap, 0, width - 1) : x;
                const int sy = horizontal ? y : std::clamp(y + tap, 0, height - 1);
                value = value + source[sy * width + sx] * weights[tap + 2];
            }
            target[y * width + x] = value;
        }
    }
}

float glow(float x, float y, float centerX, float centerY, float radiusX, float radiusY) {
    const float dx = (x - centerX) / radiusX, dy = (y - centerY) / radiusY;
    return std::exp(-2.0f * (dx * dx + dy * dy));
}

}  // namespace

Palette palette(bool dark) {
    if (dark) {
        return {
            Color(0xfff4f5f7), Color(0xffb6bbc1), Color(0xff90e9ce), Color(0xff102a24),
            Color(232, 48, 50, 55), Color(224, 34, 36, 40), Color(130, 132, 181, 181),
            Color(105, 181, 222, 225), Color(105, 5, 17, 24), Color(175, 14, 32, 39),
            Color(95, 121, 167, 167), Color(170, 66, 69, 74), Color(160, 42, 105, 90),
            Color(78, 155, 190, 192), Color(0xff8fead3)
        };
    }
    return {
        Color(0xff152d30), Color(0xff47646b), Color(0xff006857), Color(0xfff4fffb),
        Color(239, 253, 255, 255), Color(213, 240, 242, 245), Color(222, 250, 255, 255),
        Color(255, 255, 255, 255), Color(46, 45, 94, 114), Color(145, 216, 220, 225),
        Color(90, 83, 127, 141), Color(152, 250, 255, 255), Color(222, 208, 242, 230),
        Color(90, 141, 175, 180), Color(0xff087964)
    };
}

Color alpha(Color color, BYTE opacity) {
    return Color(opacity, color.GetR(), color.GetG(), color.GetB());
}

void roundFill(Graphics& graphics, RectF rect, float radius, Color color) {
    GraphicsPath path;
    roundedPath(path, rect, radius);
    SolidBrush brush(color);
    graphics.FillPath(&brush, &path);
}

void roundGradient(Graphics& graphics, RectF rect, float radius, Color top, Color bottom) {
    if (rect.Width <= 0 || rect.Height <= 0) return;
    GraphicsPath path;
    roundedPath(path, rect, radius);
    LinearGradientBrush brush(rect, top, bottom, LinearGradientModeForwardDiagonal);
    graphics.FillPath(&brush, &path);
}

void roundStroke(Graphics& graphics, RectF rect, float radius, Color color, float width) {
    GraphicsPath path;
    roundedPath(path, rect, radius);
    Pen pen(color, width);
    graphics.DrawPath(&pen, &path);
}

void line(Graphics& graphics, Color color, float width, float x, float y, float x2, float y2) {
    Pen pen(color, width);
    pen.SetStartCap(LineCapRound);
    pen.SetEndCap(LineCapRound);
    graphics.DrawLine(&pen, x, y, x2, y2);
}

void glassCard(Graphics& graphics, RectF rect, float radius, const Palette& colors) {
    for (int step = 2; step > 0; --step) {
        const auto spread = static_cast<float>(step*3);
        roundFill(graphics, {rect.X - spread, rect.Y + 4 - spread / 2,
                            rect.Width + spread * 2, rect.Height + spread * 1.4f},
                  radius + spread, alpha(colors.shadow, static_cast<BYTE>(colors.shadow.GetA() / 7)));
    }
    roundGradient(graphics, rect, radius, colors.glassTop, colors.glassBottom);
    roundStroke(graphics, rect, radius, colors.edge);
    const RectF inset{rect.X + 1, rect.Y + 1, rect.Width - 2, rect.Height - 2};
    GraphicsPath highlight;
    roundedPath(highlight, inset, radius - 1);
    LinearGradientBrush shimmer(inset, colors.sheen, alpha(colors.sheen, 0), LinearGradientModeVertical);
    Pen pen(&shimmer, 1);
    graphics.DrawPath(&pen, &highlight);
}

Framebuffer::~Framebuffer() { release(); }

void Framebuffer::release() {
    image_.reset();
    if (oldBitmap_) SelectObject(dc_, oldBitmap_);
    if (pixels_) DeleteObject(pixels_);
    if (dc_) DeleteDC(dc_);
    oldBitmap_ = nullptr;
    pixels_ = nullptr;
    dc_ = nullptr;
    size_ = {};
}

bool Framebuffer::resize(HDC reference, int width, int height) {
    if (image_ && width == size_.cx && height == size_.cy) return true;
    if (width <= 0 || height <= 0) return false;
    release();
    dc_ = CreateCompatibleDC(reference);
    if (!dc_) return false;
    BITMAPINFO info{};
    info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    info.bmiHeader.biWidth = width;
    info.bmiHeader.biHeight = -height;
    info.bmiHeader.biPlanes = 1;
    info.bmiHeader.biBitCount = 32;
    info.bmiHeader.biCompression = BI_RGB;
    void* bits = nullptr;
    pixels_ = CreateDIBSection(dc_, &info, DIB_RGB_COLORS, &bits, nullptr, 0);
    if (!pixels_) {
        release();
        return false;
    }
    oldBitmap_ = SelectObject(dc_, pixels_);
    image_ = std::make_unique<Bitmap>(width, height, width * 4, PixelFormat32bppPARGB,
                                      static_cast<BYTE*>(bits));
    if (image_->GetLastStatus() != Ok) {
        release();
        return false;
    }
    size_ = {width, height};
    return true;
}

void GlassScene::rebuild(int width, int height, bool dark) {
    const auto file = cache_.empty() ? std::wstring{} :
        cache_ + (dark ? L"\\glass-dark-v1.bmp" : L"\\glass-light-v1.bmp");
    if (!file.empty()) {
        const auto attrs = GetFileAttributesW(file.c_str());
        if (attrs != INVALID_FILE_ATTRIBUTES && !(attrs & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY))) {
            Bitmap saved(file.c_str());
            if (saved.GetLastStatus() == Ok && saved.GetWidth() == static_cast<UINT>(width) &&
                saved.GetHeight() == static_cast<UINT>(height)) {
                auto copy = std::unique_ptr<Bitmap>(saved.Clone(0, 0, width, height, PixelFormat32bppARGB));
                if (copy && copy->GetLastStatus() == Ok) {
                    scene_ = std::move(copy);
                    dark_ = dark;
                    return;
                }
            }
        }
    }
    std::vector<Rgb> values(static_cast<size_t>(width) * height);
    std::vector<Rgb> scratch(values.size());
    for (int y = 0; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            const float u = x / static_cast<float>(width - 1);
            const float v = y / static_cast<float>(height - 1);
            const Rgb base=dark?Rgb{29,31,35}:Rgb{233,236,239};
            values[y*width+x]=base+Rgb{9,9,9}*glow(u,v,.35f,.1f,.9f,.8f);
        }
    }
    // Repeated separable binomial kernels approximate a Gaussian on the small scene.
    for (int pass = 0; pass < 3; ++pass) {
        blur(values, scratch, width, height, true);
        blur(scratch, values, width, height, false);
    }
    auto bitmap = std::make_unique<Bitmap>(width, height, PixelFormat32bppARGB);
    for (int y = 0; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            const auto value = values[y * width + x];
            bitmap->SetPixel(x, y, Color(static_cast<BYTE>(value.r), static_cast<BYTE>(value.g),
                                         static_cast<BYTE>(value.b)));
        }
    }
    scene_ = std::move(bitmap);
    dark_ = dark;
    if (!file.empty()) {
        const CLSID bmpEncoder{0x557cf400, 0x1a04, 0x11d3, {0x9a, 0x73, 0, 0, 0xf8, 0x1e, 0xf3, 0x2e}};
        wchar_t temp[MAX_PATH]{};
        if (GetTempFileNameW(cache_.c_str(), L"gls", 0, temp)) {
            if (scene_->Save(temp, &bmpEncoder, nullptr) == Ok) {
                MoveFileExW(temp, file.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
            }
            DeleteFileW(temp);
        }
    }
}

void GlassScene::draw(Graphics& graphics, RectF area, bool dark, bool systemMaterial, float radius) {
    const int width = std::clamp(static_cast<int>(area.Width / 9), 2, 192);
    const int height = std::clamp(static_cast<int>(area.Height / 9), 2, 128);
    if (!scene_ || dark_ != dark || scene_->GetWidth() != static_cast<UINT>(width) ||
        scene_->GetHeight() != static_cast<UINT>(height)) {
        rebuild(width, height, dark);
    }
    GraphicsPath outline;
    roundedPath(outline, area, radius);
    const auto state = graphics.Save();
    graphics.SetClip(&outline);
    graphics.SetInterpolationMode(InterpolationModeHighQualityBilinear);
    ImageAttributes blend;
    const ColorMatrix matrix{{
        {1, 0, 0, 0, 0}, {0, 1, 0, 0, 0}, {0, 0, 1, 0, 0},
        {0, 0, 0, systemMaterial ? 0.15f : 1.0f, 0}, {0, 0, 0, 0, 1}
    }};
    blend.SetColorMatrix(&matrix);
    blend.SetWrapMode(WrapModeTileFlipXY);
    graphics.DrawImage(scene_.get(), area, 0, 0, static_cast<float>(width),
                       static_cast<float>(height), UnitPixel, &blend);
    graphics.Restore(state);
    if (radius > 0) {
        area.Inflate(-0.7f, -0.7f);
        roundStroke(graphics, area, radius - 1, alpha(palette(dark).edge, 135));
    }
}
