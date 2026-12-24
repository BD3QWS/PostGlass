"""Rebuild reviewed batches 2–4 from the two China Post rulebooks."""
import argparse
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from PIL import Image
import cv2
import numpy as np
import pymupdf as fitz

from rebuild_vector_forms import (BLACK, GREEN, NS, RED, ROOT, extract_rect, fmt, ink_paths, line,
                                  native_pdf_shapes, node, pixels, type_labels)
from pdf_standard_extractor.extract import export_side

MANIFEST = Path(__file__).with_name("vector_forms_remaining.json")
IBRS_BLUE = "#426278"  # RGB simulation; PMS 540U remains the stock-printing specification.
AIRMAIL_BLUE = "#00558C"


def fitted(w, h, crop, rotation):
    width, height = crop.x1-crop.x0, crop.y1-crop.y0
    if rotation:
        width,height=height,width
    scale=min(w/width,h/height)
    width *= scale
    height *= scale
    return ((w-width)/2,(h-height)/2,width,height)


def normalized_pixels(page,crop,rotation):
    rgb=pixels(page,crop)
    return np.rot90(rgb,3).copy() if rotation else rgb


def draw_ibrs(svg,w,h):
    labels=[(13.2,12.8,4.2,"航　空"),(11.5,19.3,3.25,"BY AIRMAIL"),
            (7,27.8,3.0,"许可证号码："),(7,32.1,2.65,"IBRS NUMBER"),
            (187.1,13.3,2.75,"无需交付邮费"),(182.6,30.1,2.4,"NO STAMP REQUIRED"),
            (109,42.0,3.55,"回函邮资已付"),(109,47.8,3.35,"中华人民共和国"),
            (153,42.0,3.25,"REPLY PAID"),(154,47.8,3.1,"P.R. OF CHINA")]
    node(svg,"rect",x=7,y=7,width=40,height=15,fill=IBRS_BLUE)
    node(svg,"rect",x=183,y=7,width=30,height=18,fill="none",stroke=IBRS_BLUE,stroke_width=.43)
    line(svg,183,15,213,15,.38,color=IBRS_BLUE)
    line(svg,183,15,213,25,.70,color=IBRS_BLUE)
    for y in (34.5,51):
        node(svg,"rect",x=105,y=y,width=90,height=2,fill=IBRS_BLUE)
    for group,color in ((labels[:2],"#FFFFFF"),(labels[2:],IBRS_BLUE)):
        text=node(svg,"g")
        type_labels(text,group,w,h)
        for child in text.iter("path"):
            child.set("fill",color)


def draw_postage_example(svg, document, record, rotation, size):
    # The three dimension guides cross the ellipse. Reuse the reviewed PDF path selection.
    with TemporaryDirectory() as tmp:
        export_side(document,Path(tmp),"stamp-postage-due","front",
                    (record["pdf_page"],record["clip_pt"],rotation),size)
        with fitz.open(Path(tmp)/"stamp-postage-due-front.pdf") as cleaned:
            p=cleaned[0]
            ink_paths(svg,pixels(p,p.rect),(.4,.35,size[0]-.8,size[1]-.7),threshold=172)


def build_face(document, form, face, record, reference_path):
    w,h=(form["paper"][axis] for axis in ("width","height"))
    key=form["id"]
    page=document[record["pdf_page"]-1]
    crop=fitz.Rect(record["clip_pt"])
    rot=record["rotation"]
    svg=ET.Element("svg",dict(xmlns=NS,width=f"{fmt(w)}mm",height=f"{fmt(h)}mm",viewBox=f"0 0 {fmt(w)} {fmt(h)}"))
    rgb=normalized_pixels(page,crop,rot)
    Image.fromarray(rgb).save(reference_path,optimize=True)
    x,y,ww,hh=fitted(w,h,crop,rot)
    paper=(x+.17,y+.17,ww-.34,hh-.34)
    if key=="you-1113":
        node(svg,"rect",x=.7,y=.7,width=w-1.4,height=h-1.4,fill="none",stroke=RED,stroke_width=.27)
        # The original title lies left of an intersecting height dimension on its first line.
        # Set the four source characters along their measured vertical centres.
        title=node(svg,"g")
        type_labels(title,[(11.5,17.2+i*13.2,5.5,c) for i,c in enumerate("保价封志")],w,h)
        for child in title.iter("path"): child.set("fill",RED)
    elif key=="you-1126":
        trim=rgb.copy()
        extract_rect(trim,(.19,.38,.94,.79))[:]=255
        ink_paths(svg,trim,paper,spot=GREEN,threshold=206)
    elif key=="int-2022-ibrs-dl":
        draw_ibrs(svg,w,h)
    elif key=="int-2022-cn04":
        # Keep the original registration glyph and the two horizontal tear guides.
        # The original barcode and both printed sample numbers belong to the fill layer.
        px,py,pw,ph=paper
        ink_paths(svg,extract_rect(rgb,(0,0,.115,.22)),(px,py,pw*.115,ph*.22),threshold=158)
        for guide in (.244,.270):
            line(svg,px,py+ph*guide,px+pw,py+ph*guide,.22)
    elif key=="int-2022-you-2122":
        left,top,right,bottom=.045,.045,.960,.958
        art=extract_rect(rgb,(left,top,right,bottom))
        px,py,pw,ph=paper
        mask=np.uint8(cv2.cvtColor(art,cv2.COLOR_RGB2GRAY)<177)
        mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(7,7)))
        count,labels,stats,_=cv2.connectedComponentsWithStats(mask)
        for index in range(1,count):
            if stats[index,cv2.CC_STAT_AREA]<45:
                mask[labels==index]=0
        count,labels,stats,_=cv2.connectedComponentsWithStats(1-mask)
        for index in range(1,count):
            if stats[index,cv2.CC_STAT_AREA]<160:
                mask[labels==index]=1
        solid=np.repeat(np.uint8(255*(1-mask))[:,:,None],3,axis=2)
        ink_paths(svg,solid,(px+pw*left,py+ph*top,pw*(right-left),ph*(bottom-top)),threshold=160)
        node(svg,"rect",x=.75,y=.75,width=w-1.5,height=h-1.5,fill="none",stroke=BLACK,stroke_width=.42)
    elif key=="stamp-postage-due":
        draw_postage_example(svg,document,record,rot,[w,h])
    elif key in {"int-2022-sal","int-2022-insured","seal-insured-parcel","stamp-soldier"}:
        ink_paths(svg,rgb,paper,color=RED,threshold=188)
    elif key=="int-2022-you-2111":
        ink_paths(svg,rgb,paper,color=AIRMAIL_BLUE,threshold=189)
    elif key=="pb-hui-06":
        # Separate dark text/rules from the light scanned anti-copy background.
        trim=rgb.copy()
        if face=="back": extract_rect(trim,(.65,.935,.99,1))[:]=255
        ink_paths(svg,trim,paper,color="#31584B",threshold=153)
    elif not page.get_image_info():
        if not rot:
            transform=f"translate({fmt(x)} {fmt(y)})"
            dw,dh=ww,hh
        else:
            transform=f"translate({fmt(x+ww)} {fmt(y)}) rotate(90)"
            dw,dh=hh,ww
        layer=node(svg,"g",transform=transform)
        native_pdf_shapes(layer,page,list(crop),dw,dh,key,face)
    else:
        spot=GREEN if key.startswith(("hui-dui-","pb-hui-")) else None
        ink_paths(svg,rgb,paper,spot=spot,threshold=190)
    return ET.tostring(svg,encoding="utf-8",xml_declaration=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch",type=int,choices=(2,3,4),required=True)
    parser.add_argument("--domestic",type=Path,required=True)
    parser.add_argument("--international",type=Path)
    args=parser.parse_args()
    if args.batch==4 and not args.international:
        parser.error("batch 4 needs the 2022 international rules PDF")
    sources={"domestic":args.domestic}
    if args.international: sources["international"]=args.international
    docs={key:fitz.open(path) for key,path in sources.items()}
    if len(docs["domestic"])!=274 or "国内邮件业务单式目录" not in docs["domestic"][225].get_text():
        raise ValueError("Expected the July 2021 domestic rulebook")
    if "international" in docs:
        intl=docs["international"]
        if len(intl)!=150 or "国际商业回函信封" not in intl[146].get_text() or intl[147].rotation!=90:
            raise ValueError("Expected the 2022 international rulebook")
        intl[147].remove_rotation()
    hashes={key:sha256(path.read_bytes()).hexdigest() for key,path in sources.items()}
    records=json.loads(MANIFEST.read_text(encoding="utf-8"))
    destination=ROOT/"templates"/f"batch{args.batch}"
    reference=ROOT/"tools/ref_blueprints"/f"batch{args.batch}"
    reference.mkdir(parents=True,exist_ok=True)
    evidence={}
    for record in (row for row in records if row["batch"]==args.batch):
        form=deepcopy(record["document"])
        key=form["id"]
        edition=record["edition"]
        document=docs[edition]
        folder=destination/key
        folder.mkdir(parents=True,exist_ok=True)
        form["provenance"].update(source_sha256=hashes[edition],note=(
            "从所列规则 PDF 的实际版面重建可轮廓化图元；软件印刷层只有 SVG。"
            "书页、角标和制版图量尺为参考材料；局部尺寸沿用标注或量测，实物套准须校准。"))
        if form["standard"]["physical_verified"] and key!="int-2022-ibrs-dl":
            form["standard"]["print_policy"]="all"
        if not form["standard"]["physical_verified"]:
            form["provenance"]["note"] += "附件未给实物尺寸；纸张数值仅作原图浏览比例，须取得实物规格。"
        if key=="int-2022-ibrs-dl":
            form["standard"]["print_colors"]="印刷指定潘通 540U；SVG 使用近似显示色，按色样打样校对"
            form["provenance"]["note"] += "仅有正面工程图，预印信封套打开放；未认证印刷蓝色。"
        elif key=="pb-hui-06":
            form["provenance"]["note"] += "清晰版面与墨迹保留；低清防伪底纹未重建。"
            form["paper_material"]="取款通知单原规范未给实物尺寸及纸材；预览用"
        elif key=="you-1126":
            form["provenance"]["note"] += "原图登记号示例已移出底层，登记号由动态层生成。"
        elif key=="int-2022-cn04":
            form["provenance"]["note"] += "上下联同面，示例单号已清除，保留独立的 S10 字符和条码区域。"
        elif key=="you-1616":
            form["paper_material"]="独立两联，收据用白纸，存根用粉红色纸。两联均黑字。"
        if key=="hui-dui-001":
            for field in form["fill_layer"]:
                if field["field"]=="money_order":
                    field["box"]=[14.531,7.60,10.898,1.60]
        evidence[key]=dict(edition=edition,sides=[])
        for face,side in zip(("front","back"),record["sides"]):
            name=f"{key}-{face}.png"
            data=build_face(document,form,face,side,reference/name)
            scope=form if face=="front" else form["back"]
            scope["blank_layer"]=dict(format="svg",content=b64encode(data).decode("ascii"))
            (folder/("blank_layer.svg" if face=="front" else "back_layer.svg")).write_bytes(data)
            evidence[key]["sides"].append(dict(face=face,page=side["pdf_page"],clip_pt=side["clip_pt"],reference=name))
        (folder/f"{key}.cpform").write_text(json.dumps(form,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        print(key,flush=True)
    (reference/"manifest.json").write_text(json.dumps({"source_sha256":hashes,"forms":evidence},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for doc in docs.values(): doc.close()


if __name__=="__main__":
    main()
