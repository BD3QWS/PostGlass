"""Extract reviewed figures from the user-supplied China Post rules."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import pymupdf as fitz
from jsonschema import Draft202012Validator
from base64 import b64encode
from copy import deepcopy

ROOT = Path(__file__).resolve().parents[2]
MM = 25.4 / 72
DPI = 600
LABELS = (
    "寄件人姓名", "收件人姓名", "收款人姓名", "汇款人姓名", "寄件人地址",
    "收件人地址", "寄件人详细地址", "收件人详细地址", "寄件人名址", "收件人名址",
    "联系电话", "电话号码", "邮政编码", "寄件单位", "单位名称", "登记号码",
    "登记证号码", "登记证号", "寄达地", "领取地址", "领取地点", "领取时间",
    "数量", "重量", "资费", "保价金额", "邮件号码", "申请单位名称", "发单机构",
    "查单号码", "接收号码", "查单寄达机构", "收寄机构名", "详细地址", "收寄日期",
    "申请人姓名", "代理人姓名", "客户签名", "证件名称", "证件号码", "发证机关",
    "汇票号码", "取款金额", "业务流水号", "取款日期", "操作员工号", "申请日期",
    "申请事项", "特殊业务编号", "汇款金额", "收款人地址", "汇款人地址",
    "汇款人电话", "汇款人邮编", "附言", "经办员", "检查员", "内件名称"
)


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def layouts(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        key, bounds, size, policy, stock, colors, title = line.split("|")
        panels = []
        for side in bounds.split(";"):
            page, rect, *rotate = side.split(":")
            panels.append((int(page), list(map(float, rect.split(","))), int(rotate[0]) if rotate else 0))
        yield key, panels, None if size == "?" else list(map(float, size.split(","))), policy, stock, colors, title


def measure(page, window):
    """Find the connected ink envelope in an operator-reviewed search region."""
    region = fitz.Rect(window) & page.rect
    raster = page.get_pixmap(matrix=fitz.Matrix(3, 3), clip=region, alpha=False)
    rgb = np.frombuffer(raster.samples, dtype=np.uint8).reshape(raster.height, raster.width, 3)
    mask = (np.min(rgb, axis=2) < 228).astype(np.uint8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    objects = [row for row in stats[1:] if row[4] >= 7]
    if not objects:
        raise ValueError(f"No original content at page {page.number+1} {window}")
    left = min(row[0] for row in objects)
    top = min(row[1] for row in objects)
    right = max(row[0] + row[2] for row in objects)
    bottom = max(row[1] + row[3] for row in objects)
    box = fitz.Rect((raster.x + left)/3, (raster.y + top)/3,
                    (raster.x + right)/3, (raster.y + bottom)/3)
    box += (-1.1, -1.1, 1.1, 1.1)
    return box & region


def select_dims(document, panels, size):
    if size is not None:
        return size
    n, rect, _ = panels[0]
    # This is explicitly a reference viewing scale and is blocked for printer output.
    bound = measure(document[n-1], rect)
    return [round(bound.width * MM, 3), round(bound.height * MM, 3)]


def source_words(page):
    for block in page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                text = span["text"].strip()
                if text:
                    yield (text, fitz.Rect(span["bbox"]))


def line_rules(gray):
    _, ink = cv2.threshold(gray, 190, 255, cv2.THRESH_BINARY_INV)
    rows = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (27, 1)))
    cols = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 27)))
    return rows, cols


def reviewed_anchors(key, face, plate):
    for line in Path(__file__).with_name("anchors.tsv").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        form_id, side, field, label, percentages = line.split("|")
        if form_id != key or side != face:
            continue
        dimensions = (plate.rect.width, plate.rect.height) * 2
        box = [round(float(axis) * extent * MM / 100,3)
               for axis,extent in zip(percentages.split(","), dimensions)]
        yield label,{"type":"field","field":field,"box":box,"size":round(min(3,box[3]*.72),2)}


def field_nodes(plate, face, key, dpi=144):
    if key.startswith("int-2022-"):
        fields = list(reviewed_anchors(key, face, plate))
        if key == "int-2022-ibrs-dl":
            for _, node in fields:
                node["size"] = 3.71
                node["font"] = "SimSun"
                if node["field"] == "licence":
                    node["format"] = "ibrs-licence"
        if key == "int-2022-cn04":
            for _, node in fields:
                node.update(format="cn04-s10",align="center")
            dimensions = (plate.rect.width, plate.rect.height) * 2
            barcode_box = [round(axis * extent * MM / 100,3)
                           for axis,extent in zip((3.5,37,93,43),dimensions)]
            fields.append((fields[0][0],dict(type="barcode",field="tracking_number",box=barcode_box,
                           symbology="code128",encoding="cn04-s10",humanReadable=False)))
        if key == "int-2022-postage-due":
            for _, node in fields:
                node.update(size=1.7)
        return fields
    pixel = plate.get_pixmap(dpi=dpi, alpha=False)
    gray = cv2.cvtColor(np.frombuffer(pixel.samples, dtype=np.uint8).reshape(pixel.height, pixel.width, 3),
                        cv2.COLOR_RGB2GRAY)
    rows, columns = line_rules(gray)
    scale, mm = dpi / 72, 25.4 / dpi
    result = []
    collision = []
    terms = source_words(plate)
    for text, span in terms:
        for anchor in LABELS:
            if anchor not in text or len(text) > len(anchor) + 5:
                continue
            rects = plate.search_for(anchor)
            match = next((box for box in rects if span.contains(box) or (span & box).get_area() > .8*box.get_area()), None)
            if match is None or match.width < match.height:
                continue
            x = round(match.x1 * scale) + 8
            y = round(match.y0 * scale)
            bottom = round(match.y1 * scale) - 2
            if not 2 <= y < bottom < gray.shape[0] - 2 or (bottom-y) * mm < 1:
                continue
            # Advance past the label punctuation; stop at the next printed glyph or vertical grid line.
            end = min(gray.shape[1] - 2, x + round(65 / mm))
            next_ink = (gray[y+1:bottom, x:end] < 205).sum(axis=0) > 0
            vertical = (columns[y:bottom, x:end] > 0).sum(axis=0) >= max(2, (bottom-y)//2)
            hit = np.flatnonzero(next_ink | vertical)
            if len(hit) and hit[0] < 4:
                start_clear = next((ix for ix in range(1, min(14, len(next_ink)-8)) if not next_ink[ix:ix+8].any()), None)
                if start_clear is None:
                    continue
                x += start_clear
                hit = np.flatnonzero(next_ink[start_clear:] | vertical[start_clear:])
            if len(hit):
                end = x + int(hit[0]) - 3
            if (end - x) * mm < 7:
                continue
            if np.mean(gray[y:bottom, x:end] < 185) > .009:
                continue
            # Neighbours with matching labels can share this printed cell only once.
            if any(l < end and x < r and t < bottom and y < b for l,t,r,b in collision):
                continue
            collision.append((x,y,end,bottom))
            node = {"type":"field","field":f"{face}_{len(result)+1:02d}",
                    "box":[round(n*mm,3) for n in (x,y,end-x,bottom-y)],
                    "size":round(min(3, max(1, (bottom-y)*mm*.73)),2)}
            result.append((anchor,node))
            break
    tables = {"you-1103-c","you-1106-a","you-1112","you-1117","you-1126-a","you-1126-b","you-1127",
              "you-1128","you-1129","you-1131","you-1401","you-1409","you-1431","you-1601","you-1602",
              "you-1603","you-1604","you-1605","you-1607","you-1612","you-1614","you-1616",
              "hui-dui-001","pb-hui-06","hui-dui-002","hui-dui-003"}
    if key in tables:
        grid = cv2.bitwise_or(rows, columns)
        grid = cv2.morphologyEx(grid, cv2.MORPH_CLOSE, np.ones((3,3),np.uint8))
        _, _, components, _ = cv2.connectedComponentsWithStats(255-grid)
        blanks = []
        for x,y,w,h,area in components[1:]:
            if w*mm < 7 or not 2.5 <= h*mm <= 26 or area/(w*h) < .88:
                continue
            if x <= 2 or y <= 2 or (x+w) >= grid.shape[1]-2 or (y+h) >= grid.shape[0]-2:
                continue
            l,t,r,b = int(x+3),int(y+2),int(x+w-3),int(y+h-2)
            if np.mean(gray[t:b,l:r] < 147) > .004:
                continue
            if any(left < r and l < right and top < b and t < bottom for left,top,right,bottom in collision):
                continue
            blanks.append((l,t,r,b))
        for l,t,r,b in sorted(blanks,key=lambda box: (round(box[1]/6),box[0]))[:64]:
            number=len(result)+1
            result.append((f"第 {number} 个空白格",{"type":"field","field":f"{face}_{number:02d}",
                "box":[round(n*mm,3) for n in (l,t,r-l,b-t)],
                "size":round(min(3.1,max(1.1,(b-t)*mm*.65)),2)}))
    if face == "front":
        # Source figures 6 and 39 show the boundaries of the preassigned barcode area.
        # It is only exposed in overlay printing because the unaltered blank artwork contains a sample.
        if key == "you-te-2001":
            result.extend([
                ("邮件条码", {"type":"barcode","field":"tracking_number","box":[2.2,10.9,71.6,18.5],
                             "encoding":"domestic13","symbology":"code128","minModule":0.19}),
                *[(label,{"type":"field","field":field,"box":bounds,"size":font}) for label,field,bounds,font in
                  [("第一区","ems_row_1",[3.3,30.2,69,7.2],3.53),("第二区","ems_row_2",[3.3,39.9,69,11.5],3.53),
                   ("第三区","ems_row_3",[3.3,53.6,69,5.1],2.12),("第四区","ems_row_4",[3.3,61.2,69,10.0],3.53),
                   ("主栏","ems_main",[3.3,76.3,45.5,18.0],2.12),("右栏","ems_right",[52.3,76.3,20.3,18.0],2.12)]]
            ])
        elif key == "you-1106-b-parcel":
            result.extend([
                ("邮件条码", {"type":"barcode","field":"tracking_number","box":[8.1,12.0,60,20.7],
                             "encoding":"raw","symbology":"code128","minModule":0.18}),
                ("收件信息", {"type":"field","field":"recipient","box":[4.0,34.6,68.0,16.5],"size":3.0}),
                ("寄件信息", {"type":"field","field":"sender","box":[4.0,54.0,68.0,19.0],"size":3.0}),
            ])
    for label,node in reviewed_anchors(key, face, plate):
        left,top,width,height=node["box"]
        def overlaps(candidate):
            x,y,w,h=candidate[1]["box"]
            return x<left+width and left<x+w and y<top+height and top<y+h
        result=[pair for pair in result if not overlaps(pair)]
        result.append((label,node))
    return result


def export_side(document, assets, key, face, geometry, size, *, published_page=None):
    number, region, rotation = geometry
    page = document[number - 1]
    crop = measure(page, region)
    with fitz.open() as one:
        dest = one.new_page(width=size[0]/MM, height=size[1]/MM)
        if key == "stamp-postage-due":
            # The dimension arrows share the oval's rectangular bounds. Select the
            # original ellipse paths and lettering without the measuring objects.
            svg = ET.fromstring(page.get_svg_image(text_as_path=True))
            ns = "http://www.w3.org/2000/svg"
            ET.register_namespace("", ns)
            ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
            selection = list(svg)[488:494]
            if len(selection[0]) != 6 or not selection[0][0].get("d","").startswith("M0 0C.005 14.02"):
                raise ValueError("Postage-due source vector objects changed")
            original_clip = selection[0].get("clip-path")
            if original_clip != "url(#clip_3)":
                raise ValueError("Postage-due drawing clip changed")
            geometry_only = deepcopy(svg)
            geometry_only[:] = [deepcopy(svg[0]), *[deepcopy(child) for child in selection]]
            del geometry_only[1][4:]
            geometry_only.set("viewBox", f"{crop.x0} {crop.y0} {crop.width} {crop.height}")
            geometry_only.set("width", str(crop.width))
            geometry_only.set("height", str(crop.height))
            with fitz.open(stream=ET.tostring(geometry_only),filetype="svg") as vector:
                with fitz.open(stream=vector.convert_to_pdf(),filetype="pdf") as pdf_part:
                    dest.show_pdf_page(dest.rect,pdf_part,0,keep_proportion=True)
        else:
            # The IBRS scan is fit to the two nominal envelope dimensions independently.
            dest.show_pdf_page(dest.rect, document, number-1, clip=crop, rotate=-rotation,
                               keep_proportion=not key.startswith("int-2022-"))
        head = assets / f"{key}-{face}"
        one.save(head.with_suffix(".pdf"), deflate=True, garbage=4, no_new_id=True)
        pix = dest.get_pixmap(dpi=DPI, alpha=False)
        bitmap = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        if all(np.array_equal(np.asarray(channel), np.asarray(bitmap.getchannel("R"))) for channel in [bitmap.getchannel("G"), bitmap.getchannel("B")]):
            bitmap = bitmap.convert("L")
        png = head.with_suffix(".png")
        bitmap.save(png, dpi=(DPI,DPI), optimize=True)
        layer = {"format":"png", "content":b64encode(png.read_bytes()).decode("ascii")}
        fields = field_nodes(dest, face, key)
    images = []
    for image in page.get_image_info():
        bbox = fitz.Rect(image["bbox"])
        if (crop & bbox).get_area() > 0:
            images.append({"source_px":[image["width"],image["height"]], "pdf_bbox":list(bbox)})
    return layer, fields, {"pdf_page":number, "printed_page":published_page or page.get_label(), "clip_pt":list(crop),
                           "rotation":rotation, "source_images":images,"dpi":DPI}


def make_entries(source, build, manifest, edition):
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    validator = Draft202012Validator(json.loads((ROOT/"templates/cpform.schema.json").read_text(encoding="utf-8")))
    (build/"assets").mkdir(parents=True, exist_ok=True)
    templates = build/"forms"
    templates.mkdir(exist_ok=True)
    ledger = []
    with fitz.open(source) as document:
        international = edition == "international-2022"
        if international:
            if (len(document) != 150 or "统一编号规定的各种单式" not in document[139].get_text() or
                    "国际商业回函信封" not in document[146].get_text() or document[147].rotation != 90):
                raise ValueError("PDF does not match the supplied 150-page 2022 international rules")
            # Express manifest coordinates in the upright displayed page coordinate system.
            document[147].remove_rotation()
            with fitz.open() as drawing:
                region = fitz.Rect(212,129,681,407)
                drawing.new_page(width=region.width,height=region.height).show_pdf_page(
                    fitz.Rect(0,0,region.width,region.height), document, 147, clip=region)
                drawing.save(build/"ibrs-official-dimension-drawing.pdf",deflate=True,garbage=4)
        elif len(document) != 274 or "国内邮件业务单式目录" not in document[225].get_text():
            raise ValueError("PDF does not match the 274-page 2021 edition of the domestic rules")
        for key, panels, declared, policy, stock, colors, title in layouts(manifest):
            size = select_dims(document, panels, declared)
            category = "金融／特殊" if key.startswith(("hui-","pb-","stamp-","seal-")) else "现行国内"
            group = "special" if category == "金融／特殊" else "domestic"
            era = "2021年7月版"
            code = re.search(r"^(邮(?:特)?\s+\d{4}(?:\s+[甲乙丙])?|汇兑\s+\d+|PB 汇\s+\d+)",title)
            matches = [code.group()] if code else []
            if key.startswith("you-1106-b"):
                matches.extend(["PA","KA","KH"])
            if international:
                category, group, era = "国际及台港澳", "international", "2022版"
                if key == "int-2022-ibrs-dl":
                    matches.append("IBRS")
                elif key == "int-2022-cn04":
                    matches.extend(["CN04","RR"])
            dims = dict(zip(("width","height"),size))
            sheets = [export_side(document, build/"assets", key, name, geometry, size,
                                  published_page=geometry[0]-7 if international else None)
                      for name, geometry in zip(("front","back"), panels)]
            if international:
                for _, _, side in sheets:
                    side["source_page_rotation"] = 90 if side["pdf_page"] == 148 else 0
            front, front_fields, _ = sheets[0]
            fields = dict((node["field"], label) for _, pairs, _ in sheets for label,node in pairs)
            note = ("底图直接取自本地标准，填空区是候选标定；页码为 PDF 页序。"+
                    ("纸张尺寸为来源标注或用户给定。" if declared else "实物尺寸缺失，纸张值仅为浏览比例。"))
            if key=="you-te-2001":
                note += ("原图保留示例运单号与制版文字；四周标注 2 mm。图内各区标注高度为 24、9、14、8、13、3、21、3 mm，"
                         "72 mm 为内栏宽，分栏 49／23 mm；图注黑体 10／6 磅。")
            if key.startswith("you-1106-b"):
                note += "图注横向 76 mm（+1.5/−0.5），纵向 99 mm（±0.5）。"
            source_pages = [p for p,_,_ in panels]
            if key == "int-2022-ibrs-dl":
                source_pages = [147,148,149]
                note = ("附录二十二，书页140–142。DL 220×110 mm（±1.5 mm），70 g/m² A等胶版纸，木浆100%。"
                        "正面取图1信封边界内原图，保留扫描印色与图内制版引线。"
                        "名址位于右侧两条横线下方，填空坐标依据图1和第四节。"
                        "背面只有印刷单位、数量、出厂日期的文字要求，附件无背面图。"
                        "仅供已有正规预印信封的正面套打。")
            elif key == "int-2022-cn04":
                note += "原图含示例号。上下两联在同一正面，分别用于函件和收据。支持 S10 预览，未标真实实物尺寸。"
            elif international and policy == "reference" and declared:
                note += "扫描页的黑白印色原样保留。该图仅供查阅，实物颜色以规范元数据为准。"
            entry = dict(version=2,units="mm",id=key,name=title,category=category,
                         catalog={"group":group,"era":era,
                                  "number_prefixes":matches},
                         paper=dims,recommended_paper_size_mm=dims,paper_material=stock,
                         printer_type_hint="热敏打印机" if "热敏" in stock else "按实际纸材和进纸能力选择",
                         feed_edge="short",provenance={"status":"official-original","operator":"china-post",
                             "source_sha256":sha,"sources":[f"{source.name}#page={page}" for page in source_pages],
                             "note":note},
                         blank_layer=front,fields=fields,fill_layer=[node for _,node in front_fields],
                         standard={"pdf_pages":[p for p,_,_ in panels],"print_colors":colors,
                                   "physical_verified":declared is not None,
                                   "print_policy":policy})
            if len(sheets)==2:
                layer, reverse, _ = sheets[1]
                entry["back"]={"blank_layer":layer,"fill_layer":[node for _,node in reverse]}
                if key=="you-1616":
                    entry["standard"]["separate_leaves"]=True
            validator.validate(entry)
            write(templates/f"{key}.cpform",entry)
            ledger.append({"id":key,"title":title,"paper_mm":size,"policy":policy,"dimensions_documented":declared is not None,
                           "evidence_pdf_pages":source_pages,
                           "sides":[info for _,_,info in sheets],"fields":fields})
            print(key, len(fields), flush=True)
    write(build/"extraction.json",{"source":source.name,"sha256":sha,"edition":edition,"entries":ledger})


def proof(build, native, out):
    extraction=json.loads((build/"extraction.json").read_text(encoding="utf-8"))
    ledger=extraction["entries"]
    proofs=build/"proofs"
    proofs.mkdir(exist_ok=True)
    regular=ImageFont.truetype("C:/Windows/Fonts/msyh.ttc",19)
    title_font=ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc",24)
    international=extraction.get("edition")=="international-2022"
    cell_w, cell_h = 430, 274
    columns=min(4,len(ledger))
    if international:
        columns, cell_w, cell_h = 1, 1480, 365
    sheet=Image.new("RGB",(cell_w*columns,cell_h*((len(ledger)+columns-1)//columns)+74),"#eaf1f2")
    draw=ImageDraw.Draw(sheet)
    heading="国际及台港澳邮件处理规则（2022版）" if international else "国内邮件处理规则（2021年7月版）"
    draw.text((20,14),heading+" · 原页裁切核对",font=title_font,fill="#0d4146")
    hint="附件原页裁切 · 测试内容只用于核对位置。" if international else "每面左为底图、右为动态套打；红色提示表示标准样图或纸张尺寸需复核。"
    draw.text((20,46),hint,font=regular,fill="#35585a")
    results = []
    for i,record in enumerate(ledger):
        form=build/"forms"/(record["id"]+".cpform")
        data=json.loads(form.read_text(encoding="utf-8"))
        folder=proofs/record["id"]
        folder.mkdir(exist_ok=True)
        vals={field:("1234567890123" if field=="tracking_number" else "测试") for field in data["fields"]}
        if record["id"] == "int-2022-ibrs-dl":
            vals.update(licence="000-000000", postcode="0 0 0 0 0 0", address_1="测试地址第一行",
                        address_2="测试地址第二行", organisation="测试单位", recipient="测试姓名",
                        country="P.R. CHINA")
        if record["id"] == "int-2022-cn04":
            vals["tracking_number"]="RR00000901CN"
        if record["id"] == "int-2022-postage-due":
            vals.update(postage_due="12.34", handling_fee="5.00")
        sample=folder/"values.json"
        write(sample,vals)
        subprocess.run([str(native.resolve()),"--three-modes",str(form.resolve()),str(sample.resolve()),str(folder.resolve())],check=True)
        flagged = []
        for name,side_data in [("",data),*([("back-",data["back"])] if "back" in data else [])]:
            def dark(mode):
                with Image.open(folder/f"{name}{mode}.png") as proof_image:
                    return np.asarray(proof_image.convert("L")) < 140
            original_ink, overlay_ink, composite_ink = dark("blank"), dark("overlay"), dark("full")
            if not original_ink.any() or np.count_nonzero((original_ink|overlay_ink)&~composite_ink) > 60:
                raise ValueError(f"{record['id']} {name}: render lost original or overlay content")
            ph,pw = overlay_ink.shape
            for node in side_data["fill_layer"]:
                x,y,w,h=node["box"]
                sx,sy = pw/data["paper"]["width"], ph/data["paper"]["height"]
                left,top,right,bottom = round(x*sx),round(y*sy),round((x+w)*sx),round((y+h)*sy)
                dynamic=overlay_ink[top:bottom,left:right]
                fixed=original_ink[top:bottom,left:right]
                amount=int(np.count_nonzero(dynamic))
                overlap=int(np.count_nonzero(dynamic&fixed))
                if amount == 0 or overlap > amount*.04 + 5:
                    flagged.append({"side":name or "front","field":node["field"],"ink":amount,"overlap":overlap})
        results.append({"id":record["id"],"fields":len(data["fields"]),"sides":len(record["sides"]),
                        "flagged_fields":flagged,"policy":record["policy"]})
        x,y= (i%columns)*cell_w, 74+(i//columns)*cell_h
        draw.rounded_rectangle((x+5,y+4,x+cell_w-6,y+cell_h-5),radius=11,fill="#f8fbfb")
        label=record['title'] if international else record['id']
        draw.text((x+13,y+10),f"{i+1:02}  {label}",font=regular,fill="#103e41")
        if record["policy"]!="all":
            restriction=({"overlay-only":"限正面套打","reference":"仅作参照"}[record["policy"]]
                         if international else "图样限制")
            draw.text((x+cell_w-146,y+10),restriction,font=regular,fill="#a54331")
        sides=("","back-") if len(record["sides"])==2 else ("",)
        h=103 if len(sides)==2 else cell_h-(100 if international else 69)
        modes=("blank","overlay","full") if international else ("blank","overlay")
        panel_width=cell_w//len(modes)-20
        for row,side in enumerate(sides):
            for col,mode in enumerate(modes):
                with Image.open(folder/f"{side}{mode}.png") as open_image:
                    im=open_image.convert("RGB")
                im.thumbnail((panel_width,h))
                left=x+12+col*(panel_width+9)
                top=y+(65 if international else 44)+row*(h+5)
                if international and row == 0:
                    names=("原页底图","动态套打","位置对照") if record["id"] != "int-2022-cn04" else (
                        "原页底图（含示例号）","动态套打","位置对照（只供审校）")
                    draw.text((left,top-26),names[col],font=regular,fill="#35585a")
                draw.rectangle((left,top,left+panel_width,top+h),fill="white",outline="#d4e1e2")
                sheet.paste(im,(left+(panel_width-im.width)//2,top+(h-im.height)//2))
    sheet.save(out,optimize=True)
    write(build/"render-audit.json",results)


def publish(build, review_note):
    """Copy the visually reviewed candidate set and bind both sides to the native proofs."""
    ledger=json.loads((build/"extraction.json").read_text(encoding="utf-8"))["entries"]
    for row in ledger:
        candidate=json.loads((build/"forms"/f"{row['id']}.cpform").read_text(encoding="utf-8"))
        if any(side["blank_layer"]["format"] != "svg" for side in (candidate,candidate.get("back",candidate))):
            raise ValueError("PDF crop proof is reference material; publish active SVGs with tools/rebuild_vector_forms.py")
    audited=json.loads((build/"render-audit.json").read_text(encoding="utf-8"))
    if [x["id"] for x in ledger] != [x["id"] for x in audited] or not review_note.strip():
        raise ValueError("The exact candidate set needs native proofs and a visual review record")
    path=ROOT/"templates/approved-cn.json"
    index=json.loads(path.read_text(encoding="utf-8"))
    existing={entry["id"]:entry for entry in index["entries"]}
    forms=ROOT/"templates/builtin"
    previews=ROOT/"templates/verified-previews"
    previews.mkdir(exist_ok=True)
    def sha(file):
        return hashlib.sha256(file.read_bytes()).hexdigest()
    for entry in ledger:
        key=entry["id"]
        package=build/"forms"/f"{key}.cpform"
        proof_dir=build/"proofs"/key
        review={"id":key,"visual_review":review_note,"template_sha256":sha(package),
                "preview_sha256":sha(proof_dir/"blank.png")}
        if len(entry["sides"])==2:
            review["back_preview_sha256"]=sha(proof_dir/"back-blank.png")
            shutil.copyfile(proof_dir/"back-blank.png",previews/f"{key}-back.png")
        shutil.copyfile(proof_dir/"blank.png",previews/f"{key}.png")
        shutil.copyfile(package,forms/f"{key}.cpform")
        existing[key]=review
    index["entries"]=list(existing.values())
    staged=path.with_suffix(".tmp")
    write(staged,index)
    staged.replace(path)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=["extract","proof","publish"])
    cli.add_argument("build",type=Path)
    cli.add_argument("--source",type=Path)
    cli.add_argument("--layouts",type=Path,default=Path(__file__).with_name("layouts.tsv"))
    cli.add_argument("--edition",choices=["domestic-2021","international-2022"],default="domestic-2021")
    cli.add_argument("--native",type=Path)
    cli.add_argument("--sheet",type=Path,default=ROOT/"tools/qa_preview_sheet.png")
    cli.add_argument("--review",default="")
    args=cli.parse_args()
    if args.action=="extract":
        make_entries(args.source,args.build,args.layouts,args.edition)
    elif args.action=="proof":
        proof(args.build,args.native,args.sheet)
    else:
        publish(args.build,args.review)


if __name__=="__main__":
    main()
