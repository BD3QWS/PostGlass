// Stored documents use dictionary references only inside the SVG string.
// Expand before exposing a form to history, editing or printing.
static std::string unpackPaths(const std::string& svg,const Json& paths){
    std::string out;
    size_t from=0;
    while(true){
        auto at=svg.find('@',from);
        if(at==std::string::npos)break;
        out.append(svg,from,at-from);
        auto end=svg.find_first_not_of("0123456789",at+1);
        if(end!=std::string::npos && end>at+1 && end-at<=8 && svg[end]==';'){
            auto id=std::stoul(svg.substr(at+1,end-at-1));
            out+=paths.at(size_t(id)).get_ref<const std::string&>();
            from=end+1;
        }else{out+='@';from=at+1;}
        require(out.size()<=maxJson,"expanded SVG too large");
    }
    out.append(svg,from);
    require(out.size()<=maxJson,"expanded SVG too large");
    return out;
}

const Form& Form::ready() const {
    if(pack.empty())return *this;
    struct File { HANDLE h; ~File(){if(h!=INVALID_HANDLE_VALUE)CloseHandle(h);} };
    File f{CreateFileW((pack+L"\\catalog-art.dat").c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr)};
    require(f.h!=INVALID_HANDLE_VALUE && length>0 && length<=maxJson &&
            SetFilePointer(f.h,offset,nullptr,FILE_BEGIN)==offset,"cannot open catalog art");
    std::string data(length,'\0');
    DWORD read=0;
    require(ReadFile(f.h,data.data(),length,&read,nullptr) && read==length,"short catalog read");
    static thread_local std::wstring cached;
    static thread_local Json paths;
    if(pack!=cached){
        paths=parse(readAsset(pack+L"\\catalog-paths.dat"));
        cached=pack;
    }
    Json real=parse(data);
    require(real.at("id")==document.at("id"),"catalog index mismatch");
    for(bool back:{false,true}){
        if(back&&!real.contains("back"))continue;
        auto& b=(back?real.at("back"):real).at("blank_layer");
        b["content"]=encodeAsset(unpackPaths(b.at("content").get_ref<const std::string&>(),paths));
    }
    validate(real);
    document=std::move(real);
    pack.clear();
    return *this;
}

static void addPack(const std::wstring& root,FormCatalog& catalog,std::set<std::string>& ids){
    auto path=root+L"\\catalog-index.json";
    if(GetFileAttributesW(path.c_str())==INVALID_FILE_ATTRIBUTES)return;
    try{
        const auto bytes=readAsset(path,4*1024*1024);
        // Reject deeply nested untrusted indexes before constructing the DOM.
        // The callback parser otherwise allocates a second stack for every key.
        unsigned depth=0;
        bool quoted=false,escaped=false;
        for(char ch:bytes){
            if(quoted){
                if(escaped)escaped=false;
                else if(ch=='\\')escaped=true;
                else if(ch=='"')quoted=false;
            }else if(ch=='"')quoted=true;
            else if(ch=='['||ch=='{')require(++depth<32,"catalog nesting limit");
            else if(ch==']'||ch=='}'){require(depth>0,"invalid catalog");--depth;}
        }
        require(!depth&&!quoted,"incomplete catalog index");
        auto index=Json::parse(bytes);
        require(index.is_array() && index.size()<=10000,"invalid catalog");
        WIN32_FILE_ATTRIBUTE_DATA data{};
        require(GetFileAttributesExW((root+L"\\catalog-art.dat").c_str(),GetFileExInfoStandard,&data)
                && GetFileAttributesW((root+L"\\catalog-paths.dat").c_str())!=INVALID_FILE_ATTRIBUTES,"missing catalog data");
        catalog.forms.reserve(index.size());
        for(auto& entry:index){
            Form form{};
            form.document=std::move(entry.at(0));
            form.pack=root;form.offset=entry.at(1).get<DWORD>();form.length=entry.at(2).get<DWORD>();
            require(form.length && form.length<=maxJson && form.offset<data.nFileSizeLow &&
                    form.length<=data.nFileSizeLow-form.offset,"invalid catalog offset");
            require(ids.insert(form.document.at("id").get<std::string>()).second,"duplicate catalog entry");
            catalog.forms.push_back(std::move(form));
        }
    }catch(const std::exception& e){catalog.rejected.push_back(path+L" · "+wide(e.what()));}
}