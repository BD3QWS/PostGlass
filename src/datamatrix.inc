// ECC 200 ASCII encodation. Classic rectangular symbols and single-block squares.
std::vector<std::string> dataMatrix(const std::string& input,bool rectangle){
    struct Size{int w,h,x,y,cap,parity;};
    static const Size sizes[]={
        {10,10,1,1,3,5},{12,12,1,1,5,7},{14,14,1,1,8,10},
        {16,16,1,1,12,12},{18,18,1,1,18,14},{20,20,1,1,22,18},
        {22,22,1,1,30,20},{24,24,1,1,36,24},{26,26,1,1,44,28},
        {32,32,2,2,62,36},{36,36,2,2,86,42},{40,40,2,2,114,48},
        {44,44,2,2,144,56},{48,48,2,2,174,68},
        {18,8,1,1,5,7},{32,8,2,1,10,11},{26,12,1,1,16,14},
        {36,12,2,1,22,18},{36,16,2,1,32,24},{48,16,2,1,49,28}};
    if(input.empty()||input.size()>348)throw std::invalid_argument("DataMatrix payload length");
    std::vector<int> word;
    for(size_t i=0;i<input.size();++i){
        unsigned c=(unsigned char)input[i];
        if(c>='0'&&c<='9'&&i+1<input.size()&&input[i+1]>='0'&&input[i+1]<='9')
            word.push_back(130+(c-'0')*10+input[++i]-'0');
        else {if(c>=128){word.push_back(235);c-=128;}word.push_back(c+1);}
    }
    const Size* symbol=nullptr;
    for(auto& s:sizes)if((s.w!=s.h)==rectangle&&int(word.size())<=s.cap){symbol=&s;break;}
    if(!symbol)throw std::invalid_argument("DataMatrix exceeds symbol capacity");
    auto s=*symbol;
    if(int(word.size())<s.cap)word.push_back(129);
    while(int(word.size())<s.cap)word.push_back((129+149*(word.size()+1)%253)%254+1);
    auto mul=[](int a,int b){
        int p=0;
        for(;b;b>>=1){if(b&1)p^=a;a<<=1;if(a&256)a^=0x12d;}
        return p;
    };
    std::vector<int> gen{1};
    int power=1;
    for(int i=0;i<s.parity;++i){
        power=mul(power,2);gen.push_back(0);
        for(int j=i+1;j>0;--j)gen[j]^=mul(gen[j-1],power);
    }
    auto coded=word;coded.resize(s.cap+s.parity);
    for(int i=0;i<s.cap;i++){
        int lead=coded[i];
        for(int j=0;j<=s.parity;j++)coded[i+j]^=mul(lead,gen[j]);
    }
    std::copy(word.begin(),word.end(),coded.begin());
    int w=s.w-2*s.x,h=s.h-2*s.y,k=0;
    std::vector<int> cells(w*h,-1);
    auto put=[&](int r,int c){
        if(r<0){r+=h;c+=4-(h+4)%8;}
        if(c<0){c+=w;r+=4-(w+4)%8;}
        cells.at(r*w+c)=(coded.at(k/8)>>(7-k%8))&1;++k;
    };
    int r=4,c=0;
    do{
        if(r==h&&c==0){put(h-1,0);put(h-1,1);put(h-1,2);put(0,w-2);put(0,w-1);put(1,w-1);put(2,w-1);put(3,w-1);}
        if(r==h-2&&c==0&&w%4){put(h-3,0);put(h-2,0);put(h-1,0);for(int t=w-4;t<w;t++)put(0,t);put(1,w-1);}
        if(r==h-2&&c==0&&w%8==4){put(h-3,0);put(h-2,0);put(h-1,0);put(0,w-2);for(int t=0;t<4;t++)put(t,w-1);}
        if(r==h+4&&c==2&&w%8==0){put(h-1,0);put(h-1,w-1);for(int y=0;y<2;y++)for(int x=w-3;x<w;x++)put(y,x);}
        auto utah=[&](){
            if(r<0||r>=h||c<0||c>=w||cells[r*w+c]!=-1)return;
            for(int y=r-2;y<=r;y++)for(int x=c-2;x<=c;x++)if(y!=r-2||x!=c)put(y,x);
        };
        do{utah();r-=2;c+=2;}while(r>=0&&c<w);
        r++;c+=3;
        do{utah();r+=2;c-=2;}while(r<h&&c>=0);
        r+=3;c++;
    }while(r<h||c<w);
    if(k!=int(coded.size())*8)throw std::invalid_argument("ECC200 layout");
    if(cells.back()<0)cells.back()=cells[(h-2)*w+w-2]=1;
    std::vector<std::string> result(s.h,std::string(s.w,'0'));
    int rw=w/s.x,rh=h/s.y;
    for(int y=0;y<s.h;y++)for(int x=0;x<s.w;x++){
        int v=x%(rw+2),u=y%(rh+2);
        bool dark=u==0?v%2==0:u==rh+1||v==0?true:v==rw+1?u%2!=0:
            cells[(y/(rh+2)*rh+u-1)*w+x/(rw+2)*rw+v-1]==1;
        if(dark)result[y][x]='1';
    }
    return result;
}