// The asset is already base64. Pack repeated runs with a 4095-byte LZSS window.
// PNG normally stays in its original compressed form. Backreferences are bounded.
static std::string packArt(const std::string& src){
    if(src.size()<256)return src;
    std::vector<int> last(65536,-1);
    std::string result;
    for(size_t i=0;i<src.size();){
        size_t flags=result.size();result+=char(0);
        for(int bit=0;bit<8 && i<src.size();++bit){
            size_t count=0,offset=0;
            if(i+3<=src.size()){
                unsigned hash=(src[i]*251u*251u+src[i+1]*251u+src[i+2])&65535;
                int prev=last[hash];last[hash]=int(i);
                if(prev>=0 && i-prev<4096){
                    offset=i-prev;
                    while(count<18 && i+count<src.size() && src[i+count]==src[prev+count])++count;
                }
            }
            if(count<3){result+=src[i++];continue;}
            result[flags]|=char(1<<bit);
            result+=char(offset>>4);result+=char((offset<<4)|(count-3));
            i+=count;
        }
        if(result.size()*4>=src.size()*3)return src;
    }
    auto encoded="lz1:"+encodeAsset(result);
    return encoded.size()<src.size()?encoded:src;
}
static std::string unpackArt(const std::string& encoded){
    check(encoded.size()<=8500000);
    if(encoded.compare(0,4,"lz1:")!=0)return encoded;
    const auto data=decodeAsset(encoded.substr(4));
    std::string out;
    for(size_t i=0;i<data.size();){
        unsigned flags=BYTE(data[i++]);
        for(int bit=0;bit<8 && i<data.size();++bit){
            if(flags&(1u<<bit)){
                check(i+2<=data.size());
                unsigned a=BYTE(data[i]),b=BYTE(data[i+1]);i+=2;
                unsigned distance=(a<<4)|(b>>4);
                check(distance && distance<=out.size());
                for(unsigned k=0;k<3+(b&15);++k)out+=out[out.size()-distance];
            }else out+=data[i++];
            check(out.size()<=8500000);
        }
    }
    return out;
}