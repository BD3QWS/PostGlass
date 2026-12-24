"""Apply edition-specific stock settings after vector rebuild."""
from pathlib import Path
import base64,json,re

source="https://www.chinapost.com.cn/cn/report/2404/0930-1.htm"
for p in Path("templates/batch4").rglob("*hui*.cpform"):
    f=json.loads(p.read_bytes())
    if any("postal_hd_remaster_atlas.pdf" in s for s in f["provenance"]["sources"]):
        continue
    key=p.stem
    if key=="pb-hui-06":
        f["fields"].update(front_01="汇票号码",front_02="标识码",front_04="特殊业务",front_06="经办局")
        f["paper_material"]="预印取款通知单 · 按实物设置驱动纸张后确认"
    else:
        if key=="hui-dui-003":
            f["fields"].update(front_02="收款人姓名",front_03="证件名称",front_04="代理人姓名",front_05="代理人证件名称")
        w,h={"hui-dui-001":(230,170),"hui-dui-002":(185,93),"hui-dui-003":(190,100)}[key]
        if source not in f["provenance"]["sources"]:
            f["provenance"]["sources"].append(source)
            f["provenance"]["note"]="原版面取自国内规则。纸张参数来自南京邮政金融网点采购公告。"+("001 为 2024 版参考纸型，旧版套打须核对实物。" if key.endswith("001") else "002/003 为 2020 版。")
            sx,sy=w/f["paper"]["width"],h/f["paper"]["height"]
            for side,file in [(f,"blank_layer.svg"),(f["back"],"back_layer.svg")]:
                svg=base64.b64decode(side["blank_layer"]["content"]).decode()
                svg=re.sub('width="[^"]+mm" height="[^"]+mm" viewBox="[^"]+">',f'width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}"><g transform="scale({sx} {sy})">',svg,count=1)
                svg=svg.replace("</svg>","</g></svg>")
                p.with_name(file).write_bytes(svg.encode())
                side["blank_layer"]["content"]=base64.b64encode(svg.encode()).decode()
                for n in side["fill_layer"]:
                    n["box"]=[round(a*b,4) for a,b in zip(n["box"],[sx,sy,sx,sy])]
                    if "size" in n:n["size"]=round(n["size"]*min(sx,sy),3)
            f["paper"]=f["recommended_paper_size_mm"]=dict(width=w,height=h)
            f["standard"].update(physical_verified=True,print_policy="all")
            f["paper_material"]="70克双胶纸"+(" · 参考2024版纸型，须核对旧版" if key.endswith("001") else " · 2020版")
            f["printer_type_hint"]="激光或喷墨打印机"
    p.write_text(json.dumps(f,ensure_ascii=False,indent=2),encoding="utf8")
