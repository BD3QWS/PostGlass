#pragma once
#include "forms.hpp"

class Storage;
namespace postal {
enum class Duplex { None, LongEdge, ShortEdge };

struct Calibration {
    int xTenths = 0, yTenths = 0, xScaleTenths = 1000, yScaleTenths = 1000;
};

struct PrintProfiles {
    Calibration global;
    std::map<std::wstring, Calibration> devices;
    PageRender page(PrintMode mode, const std::wstring& printer, bool preview) const;
};

PrintProfiles loadPrintProfiles(const Storage& storage);
void savePrintProfiles(const Storage& storage, const PrintProfiles& profiles);
bool editCalibration(HWND owner, const std::wstring& scope, Calibration& settings);

class PrintTarget {
public:
    PrintTarget() = default;
    ~PrintTarget();
    PrintTarget(const PrintTarget&) = delete;
    PrintTarget& operator=(const PrintTarget&) = delete;

    bool choose(HWND owner, bool defaultOnly = false);
    void connectPdf();
    void beginProof(const std::wstring& file);
    void finishProof();
    void selectSheet(short code,bool landscape);
    void preflight(const Form& form,const Values& data,const PageRender& page) const;
    bool matchPaper(const Form& form);
    bool ready() const { return dc_ != nullptr; }
    const std::wstring& name() const { return name_; }
    std::pair<float, float> paper() const;
    bool matches(const Form& form) const;
    void submit(const Form& form, const Values& values, const PageRender& page,
                int copies, const wchar_t* output = nullptr, Duplex duplex = Duplex::None,const std::vector<Values>* batch=nullptr) const;

private:
#ifdef POSTAL_HISTORY_PROBE
    friend struct PdfProbe;
#endif
    bool proof_=false;
    HDC dc_ = nullptr;
    std::wstring name_, port_;
    std::vector<BYTE> mode_, names_;
};
} // namespace postal
