#pragma once
#include "glass.hpp"
#include <string>

namespace postal {
enum class PostmarkStyle { Acceptance, Delivery, Exchange, Temporary, Waves, Machine, Triangle, Due, SAL, Insured, Ships, ForeignDue, Loulan, Pagoda, Houses, Park, Taiwan, Hohhot, College, Sishui, ExchangePlate, TemporaryPlate, Dispatch, Transfer, Air, AirBlue, Prepaid, Rice, Dragon, Writers, University, Exhibition, Custom, Letter, Printed, Packet, Blind, Inspected, ReturnReceipt, Registered, InsuredBox, AirmailBox, InsuredNotice, NoInsureNotice, SelfStamp, PaidTP, PrintedEn, BlindFr, SurfaceMail, ReturnAR, OfficialMail, PosteRestante, ReturnMail, QueryOnly, SecurityChecked, FragileCup, LetterboxOut };
enum class PostmarkInk { Automatic, Black, Red, Blue };

class OriginalArtwork;
struct Design {
    std::string content;
    std::shared_ptr<OriginalArtwork> art;
    bool whole=false,tint=false;
    int mask=0;
    int width=30,rotation=0,zoom=100,dx=0,dy=0,rgb=-1;
};
struct Postmark {
    PostmarkStyle style = PostmarkStyle::Acceptance;
    float diameter = 25.0f;
    std::wstring region, office, sequence, date;
    float x = 0, y = 0;
    bool back = false;
    PostmarkInk ink = PostmarkInk::Automatic;
    unsigned percent=100;
    std::wstring brand{},latinBrand{};
    bool waist=false;
    int script=0, placement=0;
    std::wstring local{};
    std::string sketch{};
    Design design{};
    bool legacyPlate=false; bool ghostUpper=false,ghostLower=false;
    std::wstring mongolian{}; // empty preserves source outlines
};

struct StampPlate {
    float width,height;
    const wchar_t *first,*second;
    RectF top,bottom;
    bool red;
    const wchar_t* third=nullptr;
};
const StampPlate* stampPlate(PostmarkStyle style);
bool makeSketch(const wchar_t*,int,std::string&,int bias=0,int thickness=0,bool invert=false);
std::string photoPlate(const wchar_t*,int,int,int,bool,int,const std::vector<Gdiplus::PointF>&,RectF* crop=nullptr);
std::string trimPNG(const wchar_t*);
std::string greyDesign(const wchar_t*,int,bool);
bool validPostmark(const Postmark& mark);
RectF postmarkBounds(const Postmark& mark);
void drawPostmark(Graphics& g, const Postmark& mark);
} // namespace postal
