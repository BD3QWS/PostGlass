if(argc==2&&(!std::wcscmp(argv[1],L"--counter33")||!std::wcscmp(argv[1],L"--counter34")||!std::wcscmp(argv[1],L"--counter35")||!std::wcscmp(argv[1],L"--counter36")||!std::wcscmp(argv[1],L"--counter37")||!std::wcscmp(argv[1],L"--counter38")||!std::wcscmp(argv[1],L"--counter39")||!std::wcscmp(argv[1],L"--counter40")||!std::wcscmp(argv[1],L"--counter41")||!std::wcscmp(argv[1],L"--counter43")||!std::wcscmp(argv[1],L"--counter44")||!std::wcscmp(argv[1],L"--counter45"))){
    const bool v45=!std::wcscmp(argv[1],L"--counter45");
    const bool v44=!std::wcscmp(argv[1],L"--counter44")||v45;
    const bool v43=!std::wcscmp(argv[1],L"--counter43")||v44;
    const bool v41=!std::wcscmp(argv[1],L"--counter41")||v43;
    const bool v40=!std::wcscmp(argv[1],L"--counter40")||v41;
    const bool v39=!std::wcscmp(argv[1],L"--counter39")||v40;
    const bool v38=!std::wcscmp(argv[1],L"--counter38")||v39;
    const bool v37=!std::wcscmp(argv[1],L"--counter37")||v38;
    const bool v36=!std::wcscmp(argv[1],L"--counter36")||v37;
    const bool v35=!std::wcscmp(argv[1],L"--counter35")||v36;
    const bool v34=!std::wcscmp(argv[1],L"--counter34")||v35;
    const std::wstring outDir=v45?L"out/qa045/":v44?L"out/qa044/":v43?L"out/qa043/":v41?L"out/qa041/":v40?L"out/qa040/":v39?L"out/qa039/":v38?L"out/qa038/":v37?L"out/qa037/":v36?L"out/qa036/":v35?L"out/qa035/":v34?L"out/qa034/":L"out/qa033/";
    const std::vector<int> list=v45
        ? std::vector<int>{17,18,20,22,48,322,323,248,251,317,26,321,188,242,320}
        : v43
        ? std::vector<int>{17,18,20,22,248,251,317,26,321,188,242,320}
        : v40
        ? std::vector<int>{248,317,251,26,321,242,188,320,18,20,22}
        : v39
        ? std::vector<int>{248,317,251,290,18,20,22,26,321,320}
        : v38
        ? std::vector<int>{248,317,251,290,18,20,22,26,188,242,318,319,320,218,220,221,222,223,224,209,210,111,274}
        : std::vector<int>{248,317,290,18,20,22,26,188,242,318,319,320};
    for(int i:list){
        fprintf(stderr,"proof %d\n",i);
        auto key=(i<100?L"0":L"")+std::to_wstring(i);
        auto form=loadForm(L"atlas/"+key+L".cpform");
        auto root=outDir+key;
        PageRender p{};
        p.mode=(i==17)?PrintMode::Full:PrintMode::Blank;
        Values bv0{};
        if(i==17)bv0["tracking_number"]="7000388454303";
        exportSheet(form,bv0,p,root+L"-blank.pdf",0,false,false,false);
        if(v38&&(i==218||i==220||i==221||i==222||i==223||i==224||i==209||i==210||i==111||i==274))continue;
        if(i==248||i==317||(v39&&(i==251||i==26||i==321))||(v44&&(i==18||i==20||i==22))){
            p.back=true;
            Values bv{};
            if(i==26)bv["service_qr"]="https://weixin.qq.com/r/ChinaPost11183";
            if(i==321)bv["service_qr"]="https://weixin.qq.com/r/ChinaPost11185";
            if(v44&&(i==18||i==20||i==22))bv["qr_data"]="http://yjcx.chinapost.com.cn/";
            p.mode=(i==26||i==321||(v44&&(i==18||i==20||i==22)))?PrintMode::Full:PrintMode::Blank;
            exportSheet(form,bv,p,root+L"-back.pdf",0,false,false,false);
            p.back=false;
        }
        p.mode=PrintMode::Full;
        if(i==290){
            if(v39){
                // Page 1: first 12 business stamps (4 rows x 3 cols)
                for(int j=0;j<12;j++){
                    Postmark m;m.style=PostmarkStyle(int(PostmarkStyle::Letter)+j);
                    auto a=stampPlate(m.style);m.region=a->first;m.office=a->second;
                    m.x=26+(j%3)*41;m.y=24+int(j/3)*16;
                    m.ink=m.style==PostmarkStyle::InsuredNotice||m.style==PostmarkStyle::NoInsureNotice||m.style==PostmarkStyle::SelfStamp?PostmarkInk::Red:PostmarkInk(1+j%3);
                    if(!validPostmark(m))throw std::runtime_error("invalid business mark p1");
                    p.marks.push_back(m);
                }
                exportSheet(form,{},p,root+L"-all.pdf",0,false,false,false);
                // Page 2: remaining 12 new business stamps (4 rows x 3 cols)
                p.marks.clear();
                for(int j=12;j<24;j++){
                    Postmark m;m.style=PostmarkStyle(int(PostmarkStyle::Letter)+j);
                    auto a=stampPlate(m.style);m.region=a->first;m.office=a->second;
                    int k=j-12;
                    m.x=26+(k%3)*41;m.y=24+int(k/3)*16;
                    m.ink=PostmarkInk::Automatic;
                    if(!validPostmark(m))throw std::runtime_error("invalid business mark p2");
                    p.marks.push_back(m);
                }
                exportSheet(form,{},p,root+L"-extra.pdf",0,false,false,false);
                continue;
            }
            const int count=v38?10:v35?9:6;
            for(int j=0;j<count;j++){
                Postmark m;m.style=PostmarkStyle(int(PostmarkStyle::Letter)+j);
                auto a=stampPlate(m.style);m.region=a->first;m.office=a->second;
                if(v38){
                    m.x=26+(j%3)*41;m.y=27+int(j/3)*15;
                }else{
                    m.x=28+(j%3)*41;m.y=(v35?38:47)+int(j/3)*(v35?16:18);
                }
                m.ink=m.style==PostmarkStyle::InsuredNotice?PostmarkInk::Red:PostmarkInk(1+j%3);
                if(!validPostmark(m))throw std::runtime_error("invalid business mark");
                p.marks.push_back(m);
            }
            exportSheet(form,{},p,root+L"-all.pdf",0,false,false,false);
            p.marks={p.marks[0],p.marks[3]};p.marks[1].x=96;p.marks[1].y=55;
            exportSheet(form,{},p,root+L"-full.pdf",0,false,false,false);
            continue;
        }
        const bool is2102=i==248||i==317||(v38&&i==251);
        if(i!=319&&i!=17&&i!=48&&i!=322&&i!=323)form=counterForm(form,true,false,v41?is2102:v40?!(i==26||i==321):(v35&&is2102),true);
        Values v={{"recipient","测试甲"},{"recipient_phone","13800000000"},{"recipient_postcode","100000"},{"recipient_address","北京市海淀区学院路测试地址"},
          {"sender","测试寄件人"},{"sender_phone","13900000000"},{"sender_address","北京市朝阳区建国门外大街测试寄件地址"},
          {"tracking_number",v45&&i==17?"7000740212651":v45&&i==18?"XA77905204533":v45&&i==20?"SA01591203023":v45&&i==22?"8810120728152":v45&&i==48?"RC238336013CN":v45&&i==322?"XB19740001513":v45&&i==323?"SB69809281331":i==17?"7000388454303":is2102?"RD893919020CN":i==22||i==319?"8812345678901":i==20?"SA1234567811":i==320?"PH10000000001":"XA1234567811"},
          {"batch_code",v45?(i==18?"XY12109 062 010628":i==20?"SY08013 144 010307":i==322?"XD11055  275  010603":i==323?"SD12053  024  010628":""):""},
          {"district","北京"},{"branch","学院路"},{"serial_no","1"},{"counter_date","2026.12.24.10"},{"destination",is2102?"哈萨克斯坦":"海淀区"},
          {"weight","20"},{"fee",i==320?"8.00":"3.80"},{"accepting_clerk","测试员"},{"payment","自贴票"},{"insured_fee","0.00"},
          {"bao_jia_jin_e_ren_min_bi_248_002","0.0元"},{"te_bie_ti_kuan_quan_248_003","0"},{"zi_fei_248_004","21.0元"},{"shou_ji_ren_yuan_qian_ming_248_005","测试员"},
          {"gua_hao_248_006","1"},{"xin_han_248_008","1"},{"hang_kong_248_013","1"},
          {"bao_jia_jin_e_ren_min_bi_251_002","0.0元"},{"te_bie_ti_kuan_quan_251_003","0"},{"zi_fei_251_004","21.0元"},{"shou_ji_ren_yuan_qian_ming_251_005","测试员"},
          {"gua_hao_251_006","1"},{"xin_han_251_008","1"},{"hang_kong_251_013","1"},
          {"query","https://www.ems.com.cn/"},
          {"receipt_weight","250"},{"receipt_fee","9.00"},{"volume","0"},{"service_express_parcel","1"},{"counter_service","外埠普通包裹"},{"contents","邮品 1件"},
          {"date","20261224"},{"money_order","00000000001"},{"amount","100.00"},{"handling","0.00"},{"operator","00001"},{"office","100000"},{"receipt_address","北京市海淀区学院路测试街道第一号收件地址换行演示"}};
        if(v41&&i==188){
            v["cash"]="1";v["by_address"]="1";v["ack"]="1";v["has_message"]="1";
        }else if(v41&&i==242){
            v["yan_shi_fou_242_025"]="1";v["bao_jia_fou_242_027"]="1";v["tui_hui_ji_jian_ren_242_028"]="1";
        }
        if(v36&&i==248){
            v["district"]="河北石家庄";v["branch"]="桥西新站";v["counter_date"]="2025.10.27.11";
            v["destination"]="日本";v["transport"]="航空";v["zi_fei_248_004"]="22.0元";
            v["weight"]="24";v["shou_ji_ren_yuan_qian_ming_248_005"]="测试员";
        }else if(v36&&i==317){
            v["district"]="河北石家庄";v["branch"]="桥西新站";v["counter_date"]="2025.10.27.11";
            v["destination"]="朝鲜";v["transport"]="水陆路";v["zi_fei_248_004"]="20.5元";
            v["weight"]="21";v["shou_ji_ren_yuan_qian_ming_248_005"]="测试员";
        }else if(v38&&i==251){
            v["district"]="河北石家庄";v["branch"]="桥西新站";v["counter_date"]="2025.10.27.11";
            v["destination"]="台湾";v["transport"]="航空";v["zi_fei_251_004"]="22.0元";
            v["weight"]="24";v["shou_ji_ren_yuan_qian_ming_251_005"]="测试员";
        }else if(!v35)v["transport"]="航空";
        if(v38&&(i==26||i==320||i==321)){
            // Sanitized Slip 1 (non-insured): 示例件 / 明信片 1件 / 8.00元 自贴票
            Values s1=v;
            s1["tracking_number"]="PH10000000001";s1["receipt_code"]="PH10000000001";
            s1["counter_service"]="外埠普通包裹";
            s1["service_parcel"]="1";s1["service_express_parcel"]="0";s1["service_ems"]="0";
            s1["recipient"]="收件测试";s1["recipient_phone"]="13800000000";s1["recipient_postcode"]="200433";
            s1["recipient_address"]="上海市杨浦区示例路100号";
            s1["sender"]="寄件测试";s1["sender_phone"]="13900000000";s1["sender_postcode"]="100023";
            s1["sender_address"]="北京市海淀区示例路1号";
            s1["contents"]="明信片 1件";s1["volume"]="0";s1["receipt_weight"]="537";
            s1["fee"]="8.00";s1["insured_fee"]="0.00";s1["insured_value"]="";
            s1["receipt_fee"]="8.00";s1["payment"]="自贴票";
            s1["district"]="河北张家口";s1["branch"]="桥西";s1["serial_no"]="1";s1["counter_date"]="2025.09.14.15";
            s1["accepting_clerk"]="测试员";
            p.marks.clear();
            p.mode=PrintMode::Full;exportSheet(form,s1,p,root+L"-full.pdf",0,false,false,false);
            p.mode=PrintMode::Overlay;exportSheet(form,s1,p,root+L"-overlay.pdf",0,false,false,false);
            // Sanitized Slip 2 (insured + red slim 36x8mm [已提示用户保价] business stamp)
            Values s2=s1;
            s2["tracking_number"]="PH10000000002";s2["receipt_code"]="PH10000000002";
            s2["recipient"]="售后测试";s2["recipient_phone"]="13700000000";s2["recipient_postcode"]="518101";
            s2["recipient_address"]="广东省深圳市宝安区示例大道88号";
            s2["contents"]="遥控器 1件";s2["volume"]="5000";s2["receipt_weight"]="1899";
            s2["fee"]="11.00";s2["insured_fee"]="50.00";s2["insured_value"]="5000.00";s2["insured_yes"]="1";
            s2["receipt_fee"]="61.00";s2["payment"]="自贴票";
            s2["counter_date"]="2025.09.06.12";
            Postmark notice;notice.style=PostmarkStyle::InsuredNotice;
            auto a=stampPlate(notice.style);notice.region=a->first;notice.office=a->second;
            notice.ink=PostmarkInk::Red;notice.x=(i==320?32.0f:172.5f);notice.y=(i==320?118.0f:128.0f);
            if(!validPostmark(notice))throw std::runtime_error("invalid InsuredNotice mark");
            p.marks={notice};p.mode=PrintMode::Full;
            exportSheet(form,s2,p,root+L"-insured.pdf",0,false,false,false);
            p.marks.clear();
            continue;
        }
        for(auto mode:{PrintMode::Full,PrintMode::Overlay}){
            p.mode=mode;exportSheet(form,v,p,root+(mode==PrintMode::Full?L"-full.pdf":L"-overlay.pdf"),0,false,false,false);
        }
        if(v44&&i==18){
            Values vx=v;
            if(v45){vx["tracking_number"]="XD1234567811";vx["batch_code"]="";}
            else vx["tracking_number"]="XC0000000437";
            p.mode=PrintMode::Full;
            exportSheet(form,vx,p,root+L"-xc.pdf",0,false,false,false);
        }
        if(v45&&i==20){
            Values vsf=v;vsf["tracking_number"]="SF1234567823";vsf["batch_code"]="SY08013 144 010307";
            p.mode=PrintMode::Full;
            exportSheet(form,vsf,p,root+L"-sf.pdf",0,false,false,false);
        }
        if(i==248){
            p.mode=PrintMode::Full;
            if(v40){
                exportSheet(counterForm(form,true,false,false,true),v,p,root+L"-cross.pdf",0,false,false,false);
                exportSheet(counterForm(form,true,true,true,true),v,p,root+L"-shift.pdf",0,false,false,false);
                exportSheet(counterForm(form,true,false,true,false),v,p,root+L"-nobarcode.pdf",0,false,false,false);
            }else if(v36){
                exportSheet(counterForm(form,true,true,true,true),v,p,root+L"-shift.pdf",0,false,false,false);
                exportSheet(counterForm(form,true,false,false,true),v,p,root+L"-check.pdf",0,false,false,false);
                exportSheet(counterForm(form,true,false,true,false),v,p,root+L"-nobarcode.pdf",0,false,false,false);
            }else if(v35){
                exportSheet(counterForm(form,true,true,true,true),v,p,root+L"-shift.pdf",0,false,false,false);
                exportSheet(counterForm(form,true,false,false,true),v,p,root+L"-check.pdf",0,false,false,false);
                exportSheet(counterForm(form,true,false,true,false),v,p,root+L"-nobarcode.pdf",0,false,false,false);
                Values vf=v;vf["transport"]="航空";
                exportSheet(form,vf,p,root+L"-framed.pdf",0,false,false,false);
            }else{
                exportSheet(counterForm(form,true,true,true),v,p,root+L"-star.pdf",0,false,false,false);
                if(v34)exportSheet(counterForm(form,true,false,false,false),v,p,root+L"-nobarcode.pdf",0,false,false,false);
            }
        }
    }
    return 0;
}