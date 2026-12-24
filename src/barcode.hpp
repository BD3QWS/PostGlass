#pragma once
#include <string>
#include <vector>

namespace postal {
std::string postalNumber(const std::string& rule, std::string input);
std::vector<std::string> dataMatrix(const std::string&,bool);
std::string nextNumber(const std::string&,std::string,unsigned);
struct LinearSymbol {
    std::vector<int> runs; // alternating black and white widths, starting black
    int quiet = 10;
    bool bearer = false;
    std::string value;
};
LinearSymbol linearBarcode(const std::string& kind, std::string value);
std::string completeS10(const std::string& service, const std::string& serial, const std::string& country);
bool validS10(const std::string& value);
char modulo10(const std::string& digits);
std::string completeDomestic13(const std::string& body, const std::string& profile);
bool validDomestic13(const std::string& value, const std::string& profile);
} // namespace postal
