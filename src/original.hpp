#pragma once

#include "glass.hpp"
#include <json.hpp>
#include <string>

namespace postal {
class OriginalArtwork {
public:
    virtual ~OriginalArtwork() = default;
    virtual void draw(Graphics& graphics, float widthMm, float heightMm) const = 0;
    virtual bool drawPaper(Graphics&,float,float,Gdiplus::SolidBrush&) const { return false; }
    virtual float aspect() const=0;
    virtual RectF inkBounds(float widthMm, float heightMm) const = 0;
};

std::shared_ptr<OriginalArtwork> loadOriginal(const nlohmann::json& layer, float widthMm, float heightMm);
std::shared_ptr<OriginalArtwork> stampArt(const std::string&,int ink);
std::string decodeAsset(const std::string&);
std::string encodeAsset(const std::string& bytes);
std::string readAsset(const std::wstring& path, unsigned long limit = 32000000);
} // namespace postal
