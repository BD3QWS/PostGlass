#include "barcode.hpp"
#include <algorithm>
#include <array>
#include <stdexcept>

namespace postal {
#include "datamatrix.inc"
namespace {
constexpr const char* code128[]{
    "212222","222122","222221","121223","121322","131222","122213","122312","132212","221213",
    "221312","231212","112232","122132","122231","113222","123122","123221","223211","221132",
    "221231","213212","223112","312131","311222","321122","321221","312212","322112","322211",
    "212123","212321","232121","111323","131123","131321","112313","132113","132311","211313",
    "231113","231311","112133","112331","132131","113123","113321","133121","313121","211331",
    "231131","213113","213311","213131","311123","311321","331121","312113","312311","332111",
    "314111","221411","431111","111224","111422","121124","121421","141122","141221","112214",
    "112412","122114","122411","142112","142211","241211","221114","413111","241112","134111",
    "111242","121142","121241","114212","124112","124211","411212","421112","421211","212141",
    "214121","412121","111143","111341","131141","114113","114311","411113","411311","113141",
    "114131","311141","411131","211412","211214","211232","2331112"
};
constexpr char code39Characters[] = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. $/+%*";
constexpr int code39Widths[]{
    0x034,0x121,0x061,0x160,0x031,0x130,0x070,0x025,0x124,0x064,
    0x109,0x049,0x148,0x019,0x118,0x058,0x00D,0x10C,0x04C,0x01C,
    0x103,0x043,0x142,0x013,0x112,0x052,0x007,0x106,0x046,0x016,
    0x181,0x0C1,0x1C0,0x091,0x190,0x0D0,0x085,0x184,0x0C4,0x0A8,
    0x0A2,0x08A,0x02A,0x094
};
constexpr const char* itf[]{"11331","31113","13113","33111","11313","31311","13311","11133","31131","13131"};

bool digit(unsigned char c) { return c >= '0' && c <= '9'; }
bool upper(unsigned char c) { return c >= 'A' && c <= 'Z'; }
bool digits(const std::string& s) { return !s.empty() && std::all_of(s.begin(), s.end(), digit); }

int symbolAt(const std::string& value, size_t index, int mode) {
    const auto c = static_cast<unsigned char>(value[index]);
    if (mode == 0) return c >= 32 && c <= 127 ? c - 32 : -1; // B
    if (mode == 1) return c < 32 ? c + 64 : (c <= 95 ? c - 32 : -1); // A
    return index + 1 < value.size() && digit(c) && digit(value[index + 1])
        ? 10 * (c - '0') + value[index + 1] - '0' : -1;
}

std::vector<int> encode128(const std::string& value) {
    constexpr int switches[]{100, 101, 99};
    constexpr int starts[]{104, 103, 105};
    struct Choice { int cost = 10000, mode = -1; };
    std::vector<std::array<Choice, 3>> plan(value.size() + 1);
    for (auto& end : plan.back()) end.cost = 0;
    for (size_t i = value.size(); i-- > 0;) {
        for (int from = 0; from < 3; ++from) {
            for (int to = 0; to < 3; ++to) {
                if (symbolAt(value, i, to) < 0) continue;
                const auto next = i + (to == 2 ? 2 : 1);
                const int cost = plan[next][to].cost + 1 + (to != from);
                if (cost < plan[i][from].cost) plan[i][from] = {cost, to};
            }
        }
    }
    int mode = 0;
    for (int candidate = 1; candidate < 3; ++candidate) {
        if (plan[0][candidate].cost < plan[0][mode].cost) mode = candidate;
    }
    if (plan[0][mode].mode < 0) throw std::invalid_argument("Code 128 needs ASCII");
    std::vector<int> codes{starts[mode]};
    for (size_t index = 0; index < value.size();) {
        const int to = plan[index][mode].mode;
        if (to != mode) codes.push_back(switches[to]);
        codes.push_back(symbolAt(value, index, to));
        index += to == 2 ? 2 : 1;
        mode = to;
    }
    int checksum = codes.front();
    for (size_t index = 1; index < codes.size(); ++index) checksum = (checksum + codes[index] * static_cast<int>(index)) % 103;
    codes.push_back(checksum % 103);
    codes.push_back(106);
    return codes;
}
} // namespace

std::string completeS10(const std::string& service, const std::string& serial, const std::string& country) {
    if (service.size() != 2 || country.size() != 2 || serial.size() != 8 || !digits(serial) ||
        !std::all_of(service.begin(), service.end(), upper) || !std::all_of(country.begin(), country.end(), upper)) {
        throw std::invalid_argument("S10 requires two letters, eight serial digits and two country letters");
    }
    constexpr int weights[]{8, 6, 4, 2, 3, 5, 9, 7};
    int sum = 0;
    for (size_t i = 0; i < 8; ++i) sum += (serial[i] - '0') * weights[i];
    const int check = 11 - sum % 11;
    return service + serial + static_cast<char>('0' + (check == 10 ? 0 : check == 11 ? 5 : check)) + country;
}

bool validS10(const std::string& value) {
    if (value.size() != 13) return false;
    try { return value == completeS10(value.substr(0, 2), value.substr(2, 8), value.substr(11, 2)); }
    catch (const std::invalid_argument&) { return false; }
}

char modulo10(const std::string& value) {
    if (!digits(value)) throw std::invalid_argument("numeric payload required");
    int sum = 0, weight = 3;
    for (auto i = value.rbegin(); i != value.rend(); ++i) {
        sum = (sum + (*i - '0') * weight) % 10;
        weight = 4 - weight;
    }
    return static_cast<char>('0' + (10 - sum) % 10);
}

std::string completeDomestic13(const std::string& body, const std::string& profile) {
    if (profile != "mod10-31" || body.size() != 12) throw std::invalid_argument("domestic profile or length unsupported");
    return body + modulo10(body);
}

bool validDomestic13(const std::string& value, const std::string& profile) {
    if (value.size() != 13 || !digits(value)) return false;
    // An explicit profile is needed. A 13-digit format alone does not define a check rule.
    return profile == "mod10-31" && value == completeDomestic13(value.substr(0, 12), profile);
}

LinearSymbol linearBarcode(const std::string& kind, std::string value) {
    if (value.empty() || value.size() > 256) throw std::invalid_argument("barcode payload length");
    LinearSymbol result;
    if (kind == "code128") {
        for (int code : encode128(value)) {
            for (const char* width = code128[code]; *width; ++width) result.runs.push_back(*width - '0');
        }
    } else if (kind == "code39") {
        const std::string alphabet(code39Characters);
        if (value.find_first_not_of(alphabet.substr(0, 43)) != std::string::npos) throw std::invalid_argument("Code 39 alphabet");
        for (const char c : "*" + value + "*") {
            if (!result.runs.empty()) result.runs.push_back(1);
            const int pattern = code39Widths[alphabet.find(c)];
            for (int bit = 8; bit >= 0; --bit) result.runs.push_back(pattern & (1 << bit) ? 3 : 1);
        }
    } else if (kind == "itf14") {
        if (!digits(value) || (value.size() != 13 && value.size() != 14)) throw std::invalid_argument("ITF-14 length");
        const char digit = modulo10(value.substr(0, 13));
        if (value.size() == 13) value.push_back(digit);
        if (value.back() != digit) throw std::invalid_argument("ITF-14 checksum");
        result.runs = {1, 1, 1, 1};
        for (size_t i = 0; i < 14; i += 2) {
            for (size_t column = 0; column < 5; ++column) {
                result.runs.push_back(itf[value[i] - '0'][column] - '0');
                result.runs.push_back(itf[value[i + 1] - '0'][column] - '0');
            }
        }
        result.runs.insert(result.runs.end(), {3, 1, 1});
        result.bearer = true;
    } else {
        throw std::invalid_argument("unknown barcode symbology");
    }
    result.value = std::move(value);
    return result;
}

// The atlas defines field composition. Only the letter-based family has
// a specified check algorithm. Never invent a checksum for a numeric series.
std::string postalNumber(const std::string& rule, std::string s) {
    if (s.empty() || rule.empty()) return s;
    for(char& c:s) if(c>='a' && c<='z') c=char(c-'a'+'A');
    auto check=[](bool ok,const char* why){ if(!ok) throw std::invalid_argument(why); };
    auto letters=[](const std::string& t){return !t.empty() && std::all_of(t.begin(),t.end(),upper);};
    auto pad=[&](std::string t,size_t width){
        check(digits(t)&&t.size()<=width,"段内请填写数字，长度不能超过规定值");
        return std::string(width-t.size(),'0')+t;
    };
    if (s.find('/')!=std::string::npos){
        std::vector<std::string> parts;
        size_t start=0;
        for(;;){
            size_t end=s.find('/',start);
            parts.push_back(s.substr(start,end-start));
            if(end==std::string::npos)break;
            start=end+1;
        }
        if(rule=="s8"||rule=="s9"){
            check(parts.size()==(rule=="s8"?6:10),"总包请输入6段，袋牌请输入10段，以 / 分隔");
            check(parts[0].size()==6&&parts[1].size()==6&&parts[2].size()==1&&parts[3].size()==2&&parts[4].size()==1,"请核对互换局、类别、子类及年份末位");
            parts[5]=pad(parts[5],4);
            if(rule=="s9"){
                parts[6]=pad(parts[6],3);
                check(parts[7].size()==1&&parts[8].size()==1,"尾袋和挂号标志各为一位");
                auto kg=parts[9]; auto dot=kg.find('.');
                if(dot==std::string::npos)kg+='0';
                else { check(dot>0&&dot+2==kg.size(),"重量单位为千克，保留一位小数"); kg.erase(dot,1); }
                parts[9]=pad(kg,4);
            }
        } else if(rule=="pb10"){
            check(parts.size()==2,"请按批次/流水填写");
            parts[0]=pad(parts[0],4);parts[1]=pad(parts[1],6);
        } else {
            check(parts.size()==3&&parts[0].size()==2&&parts[2].size()==2,"请按前缀/流水/省码或国码填写");
            parts[1]=pad(parts[1],8);
        }
        s.clear();for(auto& part:parts)s+=part;
    }
    s.erase(std::remove(s.begin(),s.end(),' '),s.end());
    if(rule=="pb10"){check(s.size()==10&&digits(s),"凭证条码需要4位批号和6位流水");return s;}
    if(rule=="s8"||rule=="s9"){
        check(s.size()==(rule=="s8"?20:29)&&letters(s.substr(0,12))&&
            (s[12]=='A'||s[12]=='B'||s[12]=='C')&&
            s.substr(13,2).find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")==std::string::npos&&
            digits(s.substr(15)),"总包或袋牌编码的位数、互换局或运输类别不正确");
        if(rule=="s9")check(s[23]<='1'&&s[24]<='1',"尾袋和挂号标志只能是 0 或 1");
        return s;
    }
    if(rule=="s10"||rule=="cn04-s10"||rule=="insured"||rule=="custom"||
        (rule=="ems" && !s.empty() && s.size()>=2 && s[0]=='E' && letters(s.substr(s.size()-2)))){
        if(rule=="custom" && (s.size()==12||s.size()==13) && digits(s.substr(s.size()-2))){
            auto t=completeS10(s.substr(0,2),s.substr(2,8),"CN").substr(0,11)+s.substr(s.size()-2);
            check(s.size()==12||s==t,"自定义号码校验位错误");return t;
        }
        if(s.size()==12)s=completeS10(s.substr(0,2),s.substr(2,8),s.substr(10));
        check(validS10(s),"国际邮件号格式或校验位有误");
        if(rule=="insured")check(s[0]=='V',"保价业务号段应为 VA–VZ");
        if(rule=="ems"){
            static const std::string codes=" AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CS CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW ";
            check(codes.find(" "+s.substr(11)+" ")!=std::string::npos,"EMS 国码无效");
        }
        if(rule=="cn04-s10")check(s[0]=='R'&&upper(static_cast<unsigned char>(s[1]))&&s.substr(11)=="CN","CN04 需要 RA–RZ 开头、CN 结尾的挂号号段");
        return s;
    }
    const auto p=s.substr(0,2);
    if(digits(s)){
        bool ok=(rule=="letter"&&s.size()==15&&p=="59")||
          (s.size()==13&&((rule=="plain"&&s[0]=='7')||(rule=="appointment"&&p=="88")||
          (rule=="ems"&&(p=="10"||p=="11"||p=="12"||p=="13"||p=="50"||p=="51"))||
          (rule=="parcel"&&p>="95"&&p<="99")));
        check(ok,"请填写图册规定号段的完整数字邮件号，含已签发校验位");return s;
    }
    check(s.size()==12||s.size()==13,"请输入两位业务前缀、8位流水、可选校验位和两位省码");
    check((rule=="letter"&&(p[0]=='X'&&upper(static_cast<unsigned char>(p[1]))))||
          (rule=="print"&&(p[0]=='S'&&upper(static_cast<unsigned char>(p[1]))))||
          (rule=="parcel"&&(p=="PA"||p=="KA"||p=="KH")),"业务前缀与单式不符");
    auto province=s.substr(s.size()-2);
    const std::string regions=" 11 12 13 14 15 21 22 23 31 32 33 34 35 36 37 41 42 43 44 45 46 50 51 52 53 54 61 62 63 64 65 ";
    check(regions.find(" "+province+" ")!=std::string::npos,"省码不在图册的31省码表内");
    const auto result=completeS10(p,s.substr(2,8),"CN").substr(0,11)+province;
    check(s.size()==12||s==result,"国内邮件号校验位不正确");return result;
}


std::string nextNumber(const std::string& rule,std::string input,unsigned offset){
    auto v=postalNumber(rule,std::move(input));
    auto increment=[&](size_t pos,size_t len){
        auto part=v.substr(pos,len);
        if(part.size()!=len||!digits(part))throw std::invalid_argument("缺少可递增的流水号");
        auto text=std::to_string(std::stoull(part)+offset);
        if(text.size()>len)throw std::invalid_argument("流水号越界，已取消整批");
        v.replace(pos,len,std::string(len-text.size(),'0')+text);
    };
    if(rule=="s8")increment(16,4);
    else if(rule=="s9")increment(20,3);
    else if(rule=="pb10")increment(4,6);
    else if(v.size()==13 && upper(v[0])&&upper(v[1])){
        increment(2,8);
        v.erase(10,1);
    }else throw std::invalid_argument("没有此数字号段的校验规则，请使用已签发号码同号复打");
    return postalNumber(rule,v);
}
} // namespace postal
