"""Rebuild batch 1 in millimetres from reviewed drawings and original ink outlines."""
import argparse
from base64 import b64encode
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from copy import deepcopy
import re
import xml.etree.ElementTree as ET

import cv2
import numpy as np
from PIL import Image
import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(__file__).with_name("vector_forms_source.json")
NS = "http://www.w3.org/2000/svg"
BLACK, RED, GREEN = "#000000", "#C8102E", "#007A3D"
spec = spec_from_file_location("prepare_original", ROOT / "scripts/prepare-original.py")
original = module_from_spec(spec)
spec.loader.exec_module(original)
FONT = Path("C:/Windows/Fonts/simhei.ttf")


def fmt(value):
    return f"{value:.3f}".rstrip("0").rstrip(".") or "0"


def node(parent, kind, **props):
    return ET.SubElement(parent, kind, {key.replace("_", "-"): fmt(val) if isinstance(val,(int,float)) else val
                                        for key,val in props.items()})


def line(svg, x1, y1, x2, y2, width=.18, dash=None, color=BLACK):
    props = dict(x1=x1,y1=y1,x2=x2,y2=y2,stroke=color,stroke_width=width)
    if dash:
        props["stroke_dasharray"] = dash
    node(svg,"line",**props)


def rect(svg, x, y, w, h, width=.18):
    node(svg,"rect",x=x,y=y,width=w,height=h,fill="none",stroke=BLACK,stroke_width=width)


def pixels(page, box):
    pix = page.get_pixmap(clip=fitz.Rect(box), matrix=fitz.Matrix(6,6), alpha=False)
    return np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3).copy()


def extract_rect(image, region):
    h,w = image.shape[:2]
    x1,y1,x2,y2 = [round(v * bound) for v,bound in zip(region,(w,h,w,h))]
    return image[y1:y2,x1:x2]


def ink_paths(svg, rgb, target, *, color=BLACK, spot=None, threshold=205):
    """Fit compact contours to reviewed source ink. Colours are separate spot layers."""
    gray = cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    all_ink = gray < threshold
    plates = [(all_ink,color)]
    if spot:
        channels = rgb.astype(np.int16)
        r,g,b = channels.transpose(2,0,1)
        chroma = ((g-r > 12) & (g-b > 6)) if spot == GREEN else ((r-g > 45) & (b-g > 8))
        plates = [(all_ink & ~chroma,color),(all_ink & chroma,spot)]
    xx,yy,ww,hh = target
    h,w = gray.shape
    for mask,paint in plates:
        contours,_ = cv2.findContours(mask.astype(np.uint8),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
        paths = []
        for contour in contours:
            if cv2.contourArea(contour) < 2.2:
                continue
            poly = cv2.approxPolyDP(contour,.33,True).reshape(-1,2)
            if len(poly) < 3:
                continue
            coords = [f"{fmt(xx+x*ww/w)} {fmt(yy+y*hh/h)}" for x,y in poly]
            paths.append("M"+"L".join(coords)+"Z")
        if paths:
            node(svg,"path",d=" ".join(paths),fill=paint,fill_rule="evenodd")


def type_labels(svg, labels, w, h):
    """Export outlined glyphs from Windows SimHei using the specified mm baselines."""
    if not labels:
        return
    with fitz.open() as font_page:
        page = font_page.new_page(width=w,height=h)
        for x,y,size,value in labels:
            page.insert_text((x,y),value,fontname="PostalHei",fontfile=str(FONT),fontsize=size)
        glyphs = ET.fromstring(original.outlines(page.get_svg_image(text_as_path=True)))
        for child in glyphs:
            for part in child.iter():
                part.tag = part.tag.split("}")[-1]
                part.attrib.pop("data-text",None)
            svg.append(child)


def native_pdf_shapes(svg, page, crop, w, h, key, face):
    """Carry real PDF rules and glyph paths over directly where they exist."""
    clip=fitz.Rect(crop)
    sx=(w-.75)/clip.width
    sy=(h-.75)/clip.height
    top=.375
    if key=="you-1101-b" and face=="back":
        sy=sx
        top=(h-clip.height*sy)/2
    color=RED if key=="you-1117" else BLACK
    perforated=key=="you-1117" and face=="front"

    def point(p):
        x=.375+(p[0]-clip.x0)*sx
        if perforated:
            x=10*(p[0]-clip.x0)/(83.8661-clip.x0) if p[0]<=83.8661 else 10+(p[0]-83.8661)*(w-10.375)/(clip.x1-83.8661)
        return (x,top+(p[1]-clip.y0)*sy)

    def coordinates(p):
        return " ".join(map(fmt,point(p)))

    for shape in page.get_drawings():
        bounds=shape["rect"]
        if not clip.contains(bounds) or (bounds.width==0 and bounds.height==0):
            continue
        fill=shape.get("fill")
        stroke=shape.get("color")
        if not stroke and (not fill or min(fill) > .9):
            continue
        if perforated and bounds.width < .01 and abs(bounds.x0-83.8661)<.1:
            continue
        if (key.startswith("you-1101-") or key=="you-1117") and len(shape["items"])>100 and .9<bounds.width/bounds.height<1.1:
            center=point(((bounds.x0+bounds.x1)/2,(bounds.y0+bounds.y1)/2))
            node(svg,"circle",cx=center[0],cy=center[1],r=bounds.width*sx/2,fill="none",stroke=color,stroke_width=.18)
            continue
        parts=[]
        previous=None
        for item in shape["items"]:
            kind,*args=item
            if kind=="re":
                r,orientation=args
                corners=[r.tl,r.tr,r.br,r.bl]
                if orientation!=1: corners.reverse()
                parts.append("M"+"L".join(map(coordinates,corners))+"Z")
                previous=None
            elif kind in {"l","c"}:
                if previous!=args[0]: parts.append("M"+coordinates(args[0]))
                parts.append(("L" if kind=="l" else "C")+" ".join(map(coordinates,args[1:])))
                previous=args[-1]
            elif kind=="qu":
                quad=args[0]
                parts.append("M"+"L".join(map(coordinates,(quad.ul,quad.ur,quad.lr,quad.ll)))+"Z")
                previous=None
        if not parts: continue
        if shape.get("closePath"): parts.append("Z")
        paint=dict(d=" ".join(parts),fill=color if fill and min(fill)<.9 else "none")
        if shape.get("even_odd"): paint["fill_rule"]="evenodd"
        if stroke:
            paint.update(stroke=color,stroke_width=max(.12,shape["width"]*min(sx,sy)))
            dash=re.search(r"\[(.*?)\]",shape.get("dashes") or "")
            if dash and dash[1].strip(): paint["stroke_dasharray"]=" ".join(fmt(float(a)*sx) for a in dash[1].split())
        node(svg,"path",**paint)
    source=ET.fromstring(page.get_svg_image(text_as_path=True))
    definitions={item.get("id"):item for defs in source.findall(f"{{{NS}}}defs") for item in defs if item.get("d")}
    for glyph in source.iter(f"{{{NS}}}use"):
        original_path=definitions.get(glyph.get(original.XLINK,"")[1:])
        match=re.fullmatch(r"matrix\(([^)]+)\)",glyph.get("transform",""))
        if original_path is None or match is None: continue
        a,b,c,d,x,y=map(float,match[1].split(","))
        if not (clip.x0<x<clip.x1 and clip.y0<y<clip.y1): continue
        if glyph.get("fill","").lower()=="#ffffff": continue
        xx,yy=point((x,y))
        k=min(sx,sy)
        transform="matrix("+" ".join(map(fmt,(a*k,b*k,c*k,d*k,xx,yy)))+")"
        node(svg,"path",d=original_path.get("d"),fill=color,transform=transform)
    if perforated:
        line(svg,10,.8,10,h-.8,.17,"0.75 0.45",RED)


def field(key, label, x,y,w,h,size=2.8):
    return label,dict(type="field",field=key,box=[x,y,w,h],size=size)


def code(key,label,x,y,w,h, *, qr=False, rotation=0):
    data=dict(type="qr" if qr else "barcode",field=key,box=[x,y,w,h])
    if not qr:
        data.update(symbology="code128",encoding="raw",minModule=.19)
        if rotation:
            data.update(rotation=rotation)
    return label,data


def check(key,label,x,y):
    return label,dict(type="check",field=key,box=[x,y,2.6,2.6])


def thermal(svg, key, rgb):
    if key == "you-te-2001":
        ink_paths(svg,extract_rect(rgb,(.038,.037,.229,.093)),(3.1,3.6,13.6,4.1),threshold=180)
        type_labels(svg,[(22,7.45,4.3,"标准快递"),(48.5,7.45,4.0,"寄付"),
                         (60.2,5.3,1.53,"客服电话：11183"),(61.4,7.65,1.3,"www.ems.com.cn")],76,100)
        for y in (26,35,49,57,70,73,94,97):
            line(svg,2,y,74,y,.13,"0.45 0.28")
        line(svg,51,73,51,94,.15)
        return [code("tracking_number","运单号码",3,9,70,16),
                field("sorting_code","分拣码",3,27,70,7,3.53),field("recipient","收件人及地址",3,36,70,12,3.53),
                field("sender","寄件人及地址",3,50,70,6,2.12),field("contents","内件及保价信息",3,58,70,11,3.53),
                field("weight_fee","重量与资费",3,70.5,70,2,2.12),field("routing_info","路由及业务信息",3,74,47,19,2.12),
                code("service_qr","业务二维码内容",53,74.5,19,19,qr=True),field("remarks","备注",3,94.5,70,2,2.12)]
    express = key.endswith("express")
    ink_paths(svg,extract_rect(rgb,(.048,.045,.130,.105)),(3.2,3.2,6.3,6.35),spot=GREEN,threshold=173)
    type_labels(svg,[(10.7,6.4,3.15,"中国邮政"),(10.7,9.25,1.96,"CHINA POST"),
                     (57,7.8,2.7,"快递包裹" if express else "普通包裹"),
                     (15,97.6,1.4,"客服电话：11183　网址：www.chinapost.com.cn")],76,99)
    rect(svg,1.15,1.15,73.7,96.7,.24)
    if not express:
        for y in (12,33,52,79):
            line(svg,1.15,y,74.85,y)
        for y in (43.4,68.1,95):
            line(svg,1.15,y,74.85,y,.13,"0.4 0.28")
        line(svg,57.3,79,57.3,95)
        return [code("tracking_number","普通包裹单号",4,13,68,19),
                field("recipient","收件人及地址",3,34,70,8),field("recipient_more","收件人备注",3,44,70,7),
                field("sender","寄件人及地址",3,53,70,13),field("sender_more","寄件人备注",3,69,70,9),
                field("contents","邮件内件或资费",3,80,53,13),code("service_qr","二维码内容",58.5,79.65,15,15,qr=True)]
    for y in (11,33,44,53,70,82,96):
        line(svg,1.15,y,74.85,y)
    line(svg,57.5,82,57.5,96)
    type_labels(svg,[(3,56.8,2.3,"收件人："),(3,63,2.3,"地址："),(3,73.8,2.3,"寄件人："),
                     (3,79.5,2.3,"地址："),(4.5,91.5,4,"已验视"),(23,87.3,2.65,"计费重量："),
                     (23,93,2.65,"内件信息：")],76,99)
    return [code("tracking_number","快递包裹单号",4,12,68,20),field("sorting_code","分拣码",3,34,70,9,5),
            field("routing_code","路由分区",3,45,70,7,4),field("recipient","收件人／电话",14,54,59,5),
            field("recipient_address","收件地址",12,59.6,61,9),field("sender","寄件人／电话",14,70.5,59,5),
            field("sender_address","寄件地址",12,76,61,5),field("weight","计费重量",37,83,19,5),
            field("contents","内件信息",37,89,19,6),code("service_qr","二维码内容",59,83,12,12,qr=True)]


def envelope(svg, side, w, h, rgb):
    if side == "back":
        labels=[(w*.38,15,3.5,"寄件人注意事项"),(w*.234,23,3.4,"1. 请到营业窗口交寄保价信函。"),
                (w*.234,31,3.4,"2. 寄保价信函时，请填写内件清单，交邮局人员"),
                (w*.275,39,3.4,"当面核点内件并封固。"),(w*.34,54,3.5,"收件人注意事项"),
                (w*.248,62,3.4,"邮局投交保价信函时要会同收件人当面开拆，"),
                (w*.207,70,3.4,"按内装详情单点验内件。")]
        labels += [(11.5,38+i*5,3.4,c) for i,c in enumerate("请从此边开拆")]
        labels += [(w-18.5,43+i*5.2,3.3,c) for i,c in enumerate("保价封志")]
        labels += [(w-79,76+i*6,3.25,s) for i,s in enumerate(("印刷单位、数量、","出厂日期、监制","信息及执行标准号"))]
        rect(svg,w-24,35,15,33,.24)
        rect(svg,w-82,70,43,22,.24)
        type_labels(svg,labels,w,h)
        return []
    for i in range(6):
        rect(svg,12+i*6.15,17,5,7,.55)
    left = w-49
    rect(svg,left,10,46,27,.22)
    line(svg,left+10,10,left+10,37,.19)
    line(svg,left+37,10,left+37,37,.19)
    line(svg,left+10,21,left+46,21,.19)
    type_labels(svg,[(left+2.7,18.7,3.3,"保"),(left+2.7,32.3,3.3,"价"),(left+11.8,18.7,3,"号码："),
                     (left+11.8,31.5,3,"重量："),(left+31.9,31.5,2.8,"克"),(w-51,h-10,3,"邮政编码：")],w,h)
    postcode=field("recipient_postcode","收件人六位邮编",12.65,17.4,34.45,6.1,3.5)
    postcode[1]["digit_pitch"]=6.15
    return [postcode,
            field("recipient","收件人",36,30,min(120,w-105),8,3.4),
            field("recipient_address","收件地址",36,40,min(130,w-90),18,3.4),
            field("insured_number","保价号码",left+37.5,10.7,8,9.2,2.5),
            field("weight","重量（克）",left+21,23,10,10,2.5),
            field("sender_postcode","寄件人邮编",w-33,h-15,29,6,2.8)]


def stamp_crop(key, face, rgb, w, h, svg, fallback):
    color = RED if key == "you-1117" else BLACK
    spot = RED if key == "you-1101-c" and face == "front" else GREEN if key == "you-1222" else None
    if key.startswith("you-1101-") and face == "front":
        start,end = (.635,.947) if key.endswith("-c") else (.668,.995)
        extract_rect(rgb,(start,.009,end,.988))[:] = 255
        fields = [(label,n) for label,n in fallback if n["type"] not in {"barcode","qr"}]
        fields.append(code("tracking_number","收寄条码",w*(start+.025),h*.079,w*(end-start-.055),h*.83,rotation=270))
    else:
        fields = fallback
    if key == "you-1117" and face == "front":
        split = .077
        first = extract_rect(rgb,(0,0,split,1))
        second = extract_rect(rgb,(split,0,1,1))
        first[:,-5:] = 255
        second[:,:5] = 255
        ink_paths(svg,first,(.35,.35,9.65,h-.7),color=color)
        ink_paths(svg,second,(10,.35,w-10.35,h-.7),color=color)
        line(svg,10,.8,10,h-.8,.17,"0.75 0.45",RED)
        return fields
    ink_paths(svg,rgb,(.38,.38,w-.76,h-.76),color=color,spot=spot,threshold=198)
    return fields


def face_art(page, key, face, crop, w, h, fallback):
    svg = ET.Element("svg",dict(xmlns=NS,width=f"{fmt(w)}mm",height=f"{fmt(h)}mm",
                                viewBox=f"0 0 {fmt(w)} {fmt(h)}"))
    rgb = pixels(page,crop)
    if key.startswith("you-1120-"):
        fields = envelope(svg,face,w,h,rgb)
    elif key == "you-te-2001" or key.startswith("you-1106-b-"):
        fields = thermal(svg,key,rgb)
    elif key in {"you-1101-a","you-1101-b","you-1117"}:
        native_pdf_shapes(svg,page,crop,w,h,key,face)
        fields=list(fallback)
        if key.startswith("you-1101-") and face == "front":
            fields.append(code("tracking_number","收寄条码",w*.693,h*.079,w*.272,h*.83,rotation=270))
        if key=="you-1117" and face=="front":
            fields=[field("sender_address","寄件人详细地址",50.5,33.8,53.5,4.8,2.8),
                    field("sender","寄件人姓名",43,54.9,61,4.5,2.8)]
            postcode=field("sender_postcode","寄件人六位邮编",16.76,15.91,34.40,4.0,3.15)
            postcode[1]["digit_pitch"]=6.36
            fields.append(postcode)
        if key=="you-1117" and face=="back":
            fields=[field("posting_office","收寄局名",21.4,19.55,13.2,3.9,2.3),
                    field("destination_office","寄达局名",43.2,19.55,13.5,3.9,2.3),
                    field("tracking_number","邮件号码",67,19.55,13.8,3.9,1.95),
                    field("signature","收件人签章",115,58.5,21,5,2.7)]
    else:
        fields = stamp_crop(key,face,rgb,w,h,svg,fallback)
        if key=="you-1106-a" and face=="front":
            for _,n in fields:
                if n["field"].endswith("_phone"):
                    n["size"]=2.55
                if n["field"]=="sender_address":
                    n["box"][1]=107
            fields.extend([check("service_express_parcel","业务种类：快递包裹",31.8,22.7),
                           check("service_parcel","业务种类：普通包裹",52.55,22.7),
                           check("service_ems","业务种类：标准特快",73.15,22.7),
                           check("return_to_sender","无法投递：退寄件人",105.35,27.6),
                           check("abandon_item","无法投递：抛弃处理",123.65,27.6),
                           field("sender_signature","寄件人签字",115,44.8,21,5,2.7),
                           check("insured_yes","是否保价：是",124.1,81.65),
                           check("insured_no","是否保价：否",131.15,81.65),
                           field("insured_value","保价金额",119,87.5,14.5,4.5,2.55)])
    return ET.tostring(svg,encoding="utf-8",xml_declaration=True),fields


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--destination",type=Path,default=ROOT/"templates/batch1")
    parser.add_argument("--references",type=Path,default=ROOT/"tools/ref_blueprints")
    args=parser.parse_args()
    args.references.mkdir(parents=True,exist_ok=True)
    source_hash=sha256(args.source.read_bytes()).hexdigest()
    records=json.loads(SOURCE.read_text(encoding="utf-8"))
    evidence={}
    with fitz.open(args.source) as document:
        if len(document)!=274 or "国内邮件业务单式目录" not in document[225].get_text():
            raise ValueError("Expected the 274-page July 2021 China Post rulebook")
        for record in records:
            form=deepcopy(record["document"])
            key=form["id"]
            if key=="you-1106-b-express":
                form["name"]="邮 1106 乙 快递包裹标签"
            w,h=(form["paper"][axis] for axis in ("width","height"))
            path=args.destination/key
            path.mkdir(parents=True,exist_ok=True)
            labels=form["fields"].copy()
            form["fields"]={}
            form["standard"].update(print_policy="all",physical_verified=True)
            form["provenance"].update(source_sha256=source_hash,note=(
                "附录二十三样张的纯矢量重建。原页可见印刷轮廓与按图标注重建的网格混合使用。"
                "示例单号与制版说明不进入印刷层，颜色按可核规范和原样记录。实物套印待校准。"))
            evidence[key]={"width_mm":w,"height_mm":h,"sides":[]}
            for face,source in zip(("front","back"),record["sides"]):
                page=document[source["pdf_page"]-1]
                crop=source["clip_pt"]
                if key.startswith("you-1120-"):
                    crop=(67,101,325,258) if face=="front" else (67,276,316,425)
                if key=="you-1117" and face=="back":
                    crop=(62,228,337,370)
                tag=key+"-"+face
                ref=args.references/f"{tag}.png"
                raw=pixels(page,crop)
                Image.fromarray(raw).save(ref,optimize=True)
                side=form if face=="front" else form["back"]
                fallback=[(labels[n["field"]],n) for n in side["fill_layer"]]
                svg,fields=face_art(page,key,face,crop,w,h,fallback)
                svg_path=path/("blank_layer.svg" if face=="front" else "back_layer.svg")
                svg_path.write_bytes(svg)
                side["blank_layer"]=dict(format="svg",content=b64encode(svg).decode("ascii"))
                side["fill_layer"]=[n for _,n in fields]
                form["fields"].update({n["field"]:label for label,n in fields})
                evidence[key]["sides"].append(dict(face=face,page=source["pdf_page"],clip_pt=crop,reference=ref.name))
            if key == "you-1117":
                form.update(paper_material="180 克双胶纸，白纸红字，左留 10 mm 并设轧印线")
                form["standard"]["print_colors"]="邮政红 #C8102E"
            if key.startswith("you-1120-"):
                variant=key.rsplit("-",1)[-1].upper()
                form["catalog"].update(variant_set="you-1120",variant=variant,variant_order=("DL","C5","C4").index(variant))
            (path/f"{key}.cpform").write_text(json.dumps(form,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            print(key,len(form["fields"]))
    (args.references/"manifest.json").write_text(json.dumps({"source_sha256":source_hash,"forms":evidence},
                                                             ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
