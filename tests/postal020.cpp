#include "../src/barcode.hpp"
#include <cassert>
#include <stdexcept>
#include <iostream>
using postal::postalNumber;
int main(){
    assert(postalNumber("letter","XA/74638078/33")=="XA74638078533");
    assert(postalNumber("letter","xa 7463 8078 33")=="XA74638078533");
    assert(postalNumber("letter","XD/74638078/33")=="XD74638078533");
    assert(postalNumber("letter","XE/74638078/33")=="XE74638078533");
    assert(postalNumber("letter","XF/74638078/33")=="XF74638078533");
    assert(postalNumber("letter","XM/74638078/33")=="XM74638078533");
    assert(postalNumber("letter","XN/74638078/33")=="XN74638078533");
    assert(postalNumber("letter","XZ/74638078/33")=="XZ74638078533");
    assert(postalNumber("print","SA/7811558/33")=="SA07811558433");
    assert(postalNumber("print","SB/69809281/31")=="SB69809281331");
    assert(postalNumber("print","SC/7811558/33")=="SC07811558433");
    assert(postalNumber("print","SD/7811558/33")=="SD07811558433");
    assert(postalNumber("print","SE/7811558/33")=="SE07811558433");
    assert(postalNumber("print","SF/7811558/33")=="SF07811558433");
    assert(postalNumber("print","SZ/7811558/33")=="SZ07811558433");
    assert(postalNumber("cn04-s10","ra/901/cn")=="RA000009013CN");
    assert(postalNumber("cn04-s10","rb/901/cn")=="RB000009013CN");
    assert(postalNumber("cn04-s10","rc/23833601/cn")=="RC238336013CN");
    assert(postalNumber("cn04-s10","rd/901/cn")=="RD000009013CN");
    assert(postalNumber("cn04-s10","rr/901/cn")=="RR000009013CN");
    assert(postalNumber("cn04-s10","rs/901/cn")=="RS000009013CN");
    assert(postalNumber("cn04-s10","rz/901/cn")=="RZ000009013CN");
    assert(postalNumber("s10","CP/32242806/CN")=="CP322428063CN");
    assert(postalNumber("s8","CHZRHA/AUSYDL/A/CP/6/117")=="CHZRHAAUSYDLACP60117");
    assert(postalNumber("s9","CNNKGA/GBCVTA/B/CN/6/117/1/1/1/3.5")=="CNNKGAGBCVTABCN60117001110035");
    assert(postalNumber("pb10","1000/880150")=="1000880150");
    assert(postalNumber("ems","1081606261422")=="1081606261422");
    assert(postalNumber("s10","RR/0/CN")=="RR000000005CN");
    assert(postalNumber("s10","RR/8/CN")=="RR000000080CN");
    auto fails=[](const std::string& rule,const std::string& data){
        try{postalNumber(rule,data);}catch(const std::invalid_argument&){return true;}return false;
    };
    assert(fails("letter","XA74638078933"));
    assert(fails("letter","YA/74638078/33"));
    assert(fails("print","TA/7811558/33"));
    assert(fails("letter","XA/74638078/99"));
    assert(fails("s9","CNNKGA/GBCVTA/B/CN/6/117/1/1/1/3.55"));
    assert(fails("ems","108160626142"));
    assert(fails("s8","CHZRHA/AUSYDL/Z/CP/6/117"));
    assert(fails("cn04-s10","RR/901/US"));
    assert(fails("cn04-s10","CA/901/CN"));
    std::cout<<"OK"<<std::endl;
}