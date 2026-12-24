"""Verify the deployed catalogue and generate 300 DPI three-column acceptance proofs."""
import argparse
from base64 import b64decode
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from jsonschema import Draft202012Validator
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
FONT="C:/Windows/Fonts/msyh.ttc"
VECTOR_TAGS={"svg","g","path","circle","ellipse","rect","line","polyline","polygon"}


def number(text):
    if not text.endswith("mm"):
        raise ValueError(f"SVG physical size must be in mm: {text}")
    return float(text[:-2])


def verify_svg(side, form, source, index):
    layer=side["blank_layer"]
    if layer["format"]!="svg":
        raise ValueError("blank_layer must contain pure SVG; raster or composite PDF is forbidden")
    data=b64decode(layer["content"],validate=True)
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("SVG may not declare external resources")
    svg=ET.fromstring(data)
    for element in svg.iter():
        if element.tag.split("}")[-1] not in VECTOR_TAGS:
            raise ValueError(f"Non-vector SVG element: {element.tag}")
        for key,value in element.attrib.items():
            if key.split("}")[-1] in {"href","src"} or "url(" in value.lower() or "data:image" in value.lower():
                raise ValueError("SVG external resource or embedded raster")
    w,h=(form["paper"][axis] for axis in ("width","height"))
    actual=(number(svg.attrib["width"]),number(svg.attrib["height"]))
    if actual!=(w,h) or list(map(float,svg.attrib["viewBox"].split()))!=[0,0,w,h]:
        raise ValueError(f"SVG size {actual} disagrees with paper {(w,h)}")
    editable=source.with_name("back_layer.svg" if index else "blank_layer.svg")
    if editable.exists() and editable.read_bytes()!=data:
        raise ValueError("Embedded vector and editable SVG differ")
    for field in side["fill_layer"]:
        x,y,b,d=field["box"]
        if x < 0 or y < 0 or x+b > w+.0001 or y+d > h+.0001:
            raise ValueError(f"Field {field['field']} lies outside the paper")


def sample(form):
    values={}
    for side in (form,form.get("back",{"fill_layer":[]})):
        for field in side["fill_layer"]:
            key=field["field"]
            value="测试"
            if field.get("encoding") in ("cn04-s10","s10") or field.get("format") in ("cn04-s10","s10"): value="RR00000901CN"
            elif field.get("encoding")=="domestic13": value="7000388454303"
            elif field.get("format")=="ibrs-licence": value="000-000000"
            elif field["type"]=="barcode": value="TEST000000001"
            elif field["type"]=="qr": value="https://example.invalid/postglass-test"
            elif field["type"]=="check": value="1"
            elif field.get("cell_count"): value="0"*field["cell_count"]
            elif "postcode" in key: value="1 0 0 0 0 0" if form["id"]=="int-2022-ibrs-dl" else "100000"
            elif key=="country" and form["id"]=="int-2022-ibrs-dl": value="P.R. OF CHINA"
            elif "phone" in key: value="01000000000"
            elif "address" in key: value="测试路 1 号"
            elif "weight" in key or "fee" in key or "postage_due" in key: value="12.50"
            elif "number" in key: value="1234"
            elif "code" in key: value="010001"
            values[key]=value
    return values


def img(path):
    with Image.open(path) as source:
        return source.convert("RGB")


def proof_images(form, info, folder, references, target):
    width,height=(form["paper"][axis] for axis in ("width","height"))
    panel_w,panel_h=round(width / 25.4 * 300),round(height / 25.4 * 300)
    gutter=34
    canvas=Image.new("RGB",(3*panel_w+4*gutter, len(info["sides"])*(panel_h+105)+75),"#eaf3ef")
    draw=ImageDraw.Draw(canvas)
    big=ImageFont.truetype(FONT,34)
    small=ImageFont.truetype(FONT,25)
    size_label=f"{width:g}×{height:g} mm" if form.get("standard",{}).get("physical_verified",True) else "仅预览，实物尺寸待核"
    draw.text((gutter,16),f"{form['name']}　{size_label}",font=big,fill="#143f3a")
    errors=[]
    for i,evidence in enumerate(info["sides"]):
        side="back-" if i else ""
        y=75+i*(panel_h+105)
        reference=img(references/evidence["reference"])
        reference.thumbnail((panel_w,panel_h),Image.Resampling.LANCZOS)
        blank,overlay,full=(img(folder/f"{side}{mode}.png") for mode in ("blank","overlay","full"))
        blank_ink=np.min(np.asarray(blank),axis=2)<130
        overlay_ink=np.min(np.asarray(overlay),axis=2)<130
        full_ink=np.min(np.asarray(full),axis=2)<130
        if (not blank_ink.any() or np.count_nonzero((blank_ink|overlay_ink)&~full_ink)>20):
            errors.append(f"{side or 'front'}: lost ink in combined proof")
        fields=form["back" if i else "fill_layer"]
        if i: fields=fields["fill_layer"]
        allowed=np.zeros_like(overlay_ink)
        obs_h,obs_w=overlay_ink.shape
        for field in fields:
            x0,y0,w,h=field["box"]
            bounds=(x0,y0,x0+w,y0+h)
            x1,y1,x2,y2=[round(v*dim/mm) for v,dim,mm in zip(bounds,(obs_w,obs_h)*2,(width,height)*2)]
            region=np.s_[max(0,y1-1):y2+1,max(0,x1-1):x2+1]
            ink=overlay_ink[region]
            count=np.count_nonzero(ink)
            overlap=np.count_nonzero(ink & blank_ink[region])
            if field["field"] in ("local_note","back_note"):
                bg=np.asarray(blank)[region].astype(int)
                fg=np.asarray(full)[region].astype(int)
                if np.ptp(bg,axis=(0,1)).max()<=8 and np.max(np.abs(bg-fg))>30:
                    overlap=0
            if not count or overlap>3:
                errors.append(f"{side or 'front'} {field['field']}: {count} rendered, {overlap} px covering source ink")
            allowed[region]=True
        outside=np.count_nonzero(overlay_ink & ~allowed)
        if outside>3:
            errors.append(f"{side or 'front'}: overlay outside its declared boxes ({outside} px)")
        label="背面" if i else "正面"
        for col,(image,caption) in enumerate(((reference,f"{label} · 原页参考 P{evidence['page']}"),
                                             (blank,f"{label} · 纯矢量空白单"),(full,f"{label} · 模拟套打"))):
            x=gutter+col*(panel_w+gutter)
            draw.text((x,y),caption,font=small,fill="#143f3a")
            draw.rectangle((x,y+52,x+panel_w-1,y+52+panel_h-1),fill="white",outline="#d4e8df")
            canvas.paste(image,(x+(panel_w-image.width)//2,y+52+(panel_h-image.height)//2))
    canvas.save(target,dpi=(300,300),optimize=True)
    return errors


def overview(proofs,target,batch):
    panel_w,panel_h=605,355
    columns=2
    thumb=Image.new("RGB",(panel_w*columns,72+panel_h*((len(proofs)+columns-1)//columns)),"#dcece5")
    draw=ImageDraw.Draw(thumb)
    draw.text((16,15),f"邮境 · 第 {batch} 批矢量单式验收",font=ImageFont.truetype(FONT,30),fill="#143f3a")
    for i,path in enumerate(proofs):
        image=img(path)
        image.thumbnail((panel_w-16,panel_h-12),Image.Resampling.LANCZOS)
        thumb.paste(image,((i%columns)*panel_w+(panel_w-image.width)//2,
                           72+(i//columns)*panel_h+(panel_h-image.height)//2))
    thumb.save(target,optimize=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--native",type=Path,required=True)
    ap.add_argument("--templates",type=Path,default=ROOT/"templates")
    ap.add_argument("--references",type=Path,default=ROOT/"tools/ref_blueprints")
    ap.add_argument("--output",type=Path,default=ROOT/"tools/qa_compare")
    ap.add_argument("--batch",type=int,default=1,choices=(1,2,3,4))
    args=ap.parse_args()
    schema=json.loads((ROOT/"templates/cpform.schema.json").read_text(encoding="utf-8"))
    validator=Draft202012Validator(schema)
    reviewed={}
    for manifest in [args.references/"manifest.json",*sorted(args.references.glob("batch*/manifest.json"))]:
        if manifest.exists(): reviewed.update(json.loads(manifest.read_text(encoding="utf-8"))["forms"])
    refs=args.references if args.batch==1 else args.references/f"batch{args.batch}"
    evidence=json.loads((refs/"manifest.json").read_text(encoding="utf-8"))["forms"]
    args.output.mkdir(parents=True,exist_ok=True)
    work=args.output/"native"
    errors=[]
    forms={}
    for source in sorted(args.templates.rglob("*.cpform")):
        try:
            form=json.loads(source.read_text(encoding="utf-8"))
            validator.validate(form)
            if form["id"] in forms:
                raise ValueError("Duplicate .cpform identity")
            verify_svg(form,form,source,0)
            if "back" in form: verify_svg(form["back"],form,source,1)
            forms[form["id"]]=(source,form)
        except (ValueError,KeyError,ET.ParseError) as error:
            errors.append(f"{source}: {error}")
        except Exception as error:
            errors.append(f"{source}: {type(error).__name__}: {error}")
    if errors:
        raise ValueError("\n".join(errors))
    native=subprocess.run([str(args.native.resolve()),"--catalog",str(args.templates.resolve())],
                          check=True,capture_output=True,text=True,encoding="utf-8")
    rows=json.loads(native.stdout)
    if {r["id"] for r in rows}!=set(forms) or set(reviewed)!=set(forms):
        raise ValueError("Runtime catalogue, on-disk templates, and source review manifest must match")
    printable=sum(r["printable"] for r in rows)
    eligible=sum(r.get("overlay",r["printable"]) for r in rows)
    minimum=50 if args.batch==4 else 10
    if eligible<minimum:
        raise ValueError(f"Only {eligible} templates enable full print or overlay")
    proofs=[]
    for key,info in evidence.items():
        source,form=forms[key]
        folder=work/key
        folder.mkdir(parents=True,exist_ok=True)
        values=folder/"values.json"
        values.write_text(json.dumps(sample(form),ensure_ascii=False),encoding="utf-8")
        subprocess.run([str(args.native.resolve()),"--three-modes",str(source.resolve()),str(values.resolve()),
                        str(folder.resolve())],check=True)
        proof=args.output/f"batch{args.batch}_{key}.png"
        flags=proof_images(form,info,folder,refs,proof)
        errors.extend(f"{key}: {flag}" for flag in flags)
        proofs.append(proof)
    overview(proofs,args.output/f"batch{args.batch}_overview.png",args.batch)
    report={"batch":args.batch,"batch_templates":len(proofs),"runtime_loaded":len(rows),"full_print_enabled":printable,
            "print_enabled":eligible,"batch_verified_faces":sum(len(entry["sides"]) for entry in evidence.values()),
            "verified_faces":sum(1+r["back"] for r in rows),
            "alignment_test":"300 DPI raster proof, not physical printer calibration","templates":rows,"errors":errors}
    output=json.dumps(report,ensure_ascii=False,indent=2)+"\n"
    name="report.json" if args.batch==1 else f"batch{args.batch}_report.json"
    (args.output/name).write_text(output,encoding="utf-8")
    sys.stdout.buffer.write(output.encode("utf-8"))
    return 1 if errors else 0


if __name__=="__main__":
    raise SystemExit(main())
