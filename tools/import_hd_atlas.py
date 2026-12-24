"""Build PostGlass vector plates from the supplied HD atlas, preserving page provenance."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import pymupdf as fitz
import atlas_fields as fields
import atlas_182

ROOT = Path(__file__).resolve().parents[1]
ATLAS = ROOT / 'atlas'
SOURCE = ATLAS / 'atlas.pdf'
NS = '{http://www.w3.org/2000/svg}'
LINK = '{http://www.w3.org/1999/xlink}href'


def color(rgb):
    if rgb is None:
        return 'none'
    return '#%02x%02x%02x' % tuple(round(x * 255) for x in rgb)


def xy(point):
    return f'{point[0]:.4f} {point[1]:.4f}'


def shape(parent, drawing):
    attrs = {'fill': color(drawing['fill']), 'stroke': color(drawing['color'])}
    if drawing['color']:
        attrs['stroke-width'] = str(drawing['width'] or .1)
        dash = re.search(r'\[([^\]]+)\]', drawing['dashes'] or '')
        if dash and dash[1].strip():
            attrs['stroke-dasharray'] = dash[1].strip()
    if drawing.get('even_odd'):
        attrs['fill-rule'] = 'evenodd'
    for key in ('fill','stroke'):
        opacity = drawing.get(key + '_opacity')
        if opacity is not None and opacity < 1:
            attrs[key + '-opacity'] = str(opacity)
    parts = []
    last = None
    for kind, *points in drawing['items']:
        if kind in ('re','qu'):
            r = points[0]
            corners = [r.tl,r.tr,r.br,r.bl] if kind == 're' else [r.ul,r.ur,r.lr,r.ll]
            if kind == 're' and points[1] < 0:
                corners.reverse()
            parts.append('M' + 'L'.join(map(xy,corners)) + 'Z')
            last = None
        else:
            if points[0] != last:
                parts.append('M' + xy(points[0]))
            parts.append(kind.upper() + ' '.join(map(xy,points[1:])))
            last = points[-1]
    if drawing['closePath']:
        parts.append('Z')
    ET.SubElement(parent,'path',d=''.join(parts),**attrs)


def plate(rect, drawings, glyphs, defs, w, h, index):
    svg = ET.Element('svg',xmlns=NS[1:-1],width=f'{w:g}mm',height=f'{h:g}mm',
                     viewBox=f'0 0 {w:g} {h:g}')
    group = ET.SubElement(svg,'g',transform=f'scale({w/rect.width} {h/rect.height}) translate({-rect.x0} {-rect.y0})')
    if index in (30,99,102,121):
        scale=min(w/rect.width,h/rect.height)
        group.set('transform',f'translate({(w-scale*rect.width)/2} {(h-scale*rect.height)/2}) scale({scale} {scale}) translate({-rect.x0} {-rect.y0})')
    bounds = rect + (-.05,-.05,.05,.05)
    for offset,path in enumerate(drawings):
        if index == 48 and offset == 4:  # CN04 example bars
            continue
        if (index>=225 or index in (138,140,150,197,198,199,200,201,202,205,207,208,210,213,214,216,217)) and path['fill'] and path['rect'].width >= rect.width*.98 and path['rect'].height >= rect.height*.98:
            continue
        b=path['rect']
        box=((b.x0-rect.x0)*w/rect.width,(b.y0-rect.y0)*h/rect.height,b.width*w/rect.width,b.height*h/rect.height)
        if index>=225 and atlas_182.bars(index,*(v*450/w for v in box)):continue
        if fields.omit_path(index,box,len(path['items'])):
            continue
        if bounds.contains(path['rect']):
            shape(group,path)
    for use in glyphs:
        transform = use.get('transform','')
        numbers = re.findall(r'[-+.0-9e]+',transform[7:-1])
        if len(numbers)!=6 or fitz.Point(*map(float,numbers[-2:])) not in rect:
            continue
        if index == 48 and float(numbers[-2]) > rect.x0 + rect.width*.2:
            continue
        x=(float(numbers[-2])-rect.x0)*w/rect.width
        y=(float(numbers[-1])-rect.y0)*h/rect.height
        # The lower-right grey annotation documents the reconstruction, not the form.
        if index==189 and use.get('fill')=='#666666' and x>85 and y>130:
            continue
        if index>=225 and atlas_182.omit(index,x*450/w,y*450/w):continue
        if fields.omit_glyph(index,x,y,use.get('data-text')):
            continue
        glyph = defs.get(use.get(LINK,'')[1:])
        if glyph is not None:
            for path in glyph.iter(NS+'path'):
                matrix = transform + ' ' + path.get('transform','')
                ET.SubElement(group,'path',d=path.attrib['d'],transform=matrix,fill=use.get('fill','#000000'))
    return b64encode(ET.tostring(svg,encoding='utf-8')).decode()


def bind_fields(form,index):
    def field(key,label,box,**options):
        form['fields'][key]=label
        form['fill_layer'].append(dict(type='field',field=key,box=box,size=3,**options))

    if index==48:
        for box in ([16,2,53,6],[8,25,58,4.5]):
            field('tracking_number','国际挂号邮件号',box,format='cn04-s10',align='center')
        form['fill_layer'].append(dict(type='barcode',field='tracking_number',encoding='cn04-s10',
                                       symbology='code128',box=[4,11.3,66,10.6],minModule=.19,humanReadable=False))
    if index in range(137,144) or index==148:
        field('destination','接收局',[6,42 if index==148 else 45,20,5])
        field('origin','发出局',[6,73 if index==148 else 82,20,5])
        if index>=139:
            number_y={141:57,143:58,148:52}.get(index,63)
            field('number','号码',[16,number_y,19,5])
        if index in (141,143,148):
            field('quantity',{141:'重量',143:'件数',148:'条数'}[index],[16,61 if index==148 else 67,19,5])
    if index==144:
        field('recipient','收件人姓名',[53,20,38,5])
        field('address','详细地址',[49,30,45,5])
    if index in (151,152,153,155):
        field('destination','接收局',[23,33,33,5])
        field('origin','发出局',[32 if index==153 else 23,53,28,5])
    if index==33:
        field('address','寄件人详细地址',[20,36,83,9])
        field('sender','寄件人姓名',[46,51,55,6])
    if index==26:
        for key,label,y in [('recipient','收件人',30),('sender','寄件人',82)]:
            field(key,label,[30,y,14,6])
            field(key+'_phone',label+'电话',[54,y,14,6])
            field(key+'_postcode',label+'邮编',[77,y,10,6])
            field(key+'_company',label+'单位',[36,y+13,50,6])
            field(key+'_address',label+'地址',[36,y+26,50,8])


def main():
    digest = sha256(SOURCE.read_bytes()).hexdigest()
    doc = fitz.open(SOURCE)
    ordinal = 0
    forms = {}
    chapters = [(n,title.split()[1]) for level,title,n in doc.get_toc() if level==1 and n>=8]
    for page_no in range(10,len(doc)+1):
        page = doc[page_no-1]
        drawings = page.get_drawings()
        tree = ET.fromstring(page.get_svg_image())
        defs = {e.get('id'):e for e in tree.iter() if e.get('id','').startswith('font_')}
        glyphs = [g for g in tree.iter(NS+'use') if 'data-text' in g.attrib]
        chapter = next((title for start,title in reversed(chapters) if start<=page_no),'国内业务')
        for i, background in enumerate(drawings):
            cell = background['rect']
            if not background['fill'] or abs(background['fill'][0]-.9333)>.0001 or cell.width<250 or cell.height<100:
                continue
            ordinal += 1
            inserted=[40,42,*range(58,65),175,*range(204,225)]
            old=ordinal-sum(x<ordinal for x in inserted)
            index=194+inserted.index(ordinal) if ordinal in inserted else (old if old<175 else old+13 if old<=180 else old-6)
            if ordinal>224:index=ordinal
            rect = drawings[i+2]['rect']
            if index in (15,16,113,114,176,178):
                rect = drawings[i+3]['rect']
            assert cell.contains(rect) and rect.width>20 and rect.height>20
            lines = page.get_text(clip=fitz.Rect(cell.x0,cell.y0-43,cell.x1,cell.y0)).strip().splitlines()
            if '材质' in lines:
                lines = lines[lines.index('材质')+2:]
            size = {250:"175×95 mm",266:"52×74 mm",274:"68×60 mm",275:"68×68 mm",280:"115×82 mm",284:"115×95 mm",287:"110×48 mm",288:"110×48 mm",289:"95×60 mm"}.get(index) or next(line for line in lines if re.fullmatch(r'[\d.]+×[\d.]+ mm',line))
            w,h = map(float,size[:-3].split('×'))
            w,h = {13:(36,27),32:(30,70),149:(170,100),167:(95,55),205:(130,190)}.get(index,(w,h))
            # A plate on the atlas page is scaled for display. Its point
            # dimensions never establish the real-world size.
            w,h={69:(37,13),102:(229,324)}.get(index,(w,h))
            w,h=fields.SIZES.get(index,(w,h))
            if index in (35,36):
                # DL seam perimeter, excluding the outer dimension arrows.
                rect = next(d['rect'] for d in drawings[i+2:] if rect.contains(d['rect'])
                            and abs(d['rect'].width-371.8875)<.02 and abs(d['rect'].height-182.368)<.02)
                w,h=220,110
            footer = page.get_text(clip=fitz.Rect(cell.x0,cell.y1,cell.x1,cell.y1+37)).splitlines()
            stock = footer[footer.index('材质')+1] if '材质' in footer[:-1] else '材质详见图鉴原页'
            name = ' '.join(line for line in lines if line!=size and line not in ['汇兑业务','袋牌/套签','面单','邮戳/业务标识','业务单证','封志/批条/信封','条码签/收据'])
            name = re.sub(r'^材质 .*? (?=邮 |UPU |GB/T |Q/YZ |Q/YB 0010\.1 图)','',name)
            if 86<=page_no<=88 or index in (166,167,170,171):
                name = name.split(' · ')[-1]
            paper = dict(width=w,height=h)
            printable = index not in fields.REFERENCE
            svg = plate(rect,drawings[i+2:],glyphs,defs,w,h,index)
            form = dict(version=2,units='mm',id=f'hd-{index:03}',name=name,category=f'P{page_no} · {chapter}',
                        paper=paper,recommended_paper_size_mm=paper,paper_material=stock,
                        printer_type_hint='按纸材选用激光或喷墨打印机',feed_edge='short',
                        provenance=dict(status='user-original',source_sha256=digest,sources=[f'postal_hd_remaster_atlas.pdf#page={page_no}'],
                                        note='用户提供的高清重制图鉴。按图册独立图框提取，示例与尺寸图供查阅。'),
                        standard=dict(pdf_pages=[page_no],print_colors='按原图鉴',physical_verified=printable,
                                      print_policy='all' if printable else 'reference'),
                        fields={},fill_layer=[],blank_layer=dict(format='svg',content=svg))
            bind_fields(form,index)
            if index in (138,140,150):
                stock_fill = next(path['fill'] for path in drawings[i+2:] if path['fill']
                                  and rect.contains(path['rect']) and min(path['fill'])<.9
                                  and path['rect'].width>=rect.width*.98 and path['rect'].height>=rect.height*.98)
                form['standard']['preview_paper_rgb'] = int(color(stock_fill)[1:],16)
            if index in (104,105,120,121):
                form["paper_material"]="白色标签纸（图鉴画幅）" if index<120 else "白色或绿色标签纸（图鉴最小规格）"
            if index<=224:
                fields.finish(form,index)
                from legacy_choices import extend
                extend(form,index,drawings,rect)
            else:
                atlas_182.bind(form,index,page,rect)
            if 188<=index<=193:
                import atlas_remittance
                atlas_remittance.bind(form,index)
            from annotation_boxes import annotate
            annotate(form,f'{index:03}')
            forms[index] = form
    assert ordinal==294,ordinal
    # Keep page-by-page browsing, and let a front plate start a duplex job.
    for front in (239,242,244,248,253,255,257,259,261,277,211,216,18,20,22,26,33,35,73,75,111,115,117,120,131,162,164,168,172,188,190,192):
        obverse,reverse = forms[front],forms[front+1]
        assert obverse['paper']==reverse['paper']
        obverse['back'] = {key:reverse[key] for key in ('blank_layer','fill_layer')}
        obverse['fields'].update(reverse['fields'])
        for source in reverse['provenance']['sources']:
            if source not in obverse['provenance']['sources']:
                obverse['provenance']['sources'].append(source)
                obverse['standard']['pdf_pages'].extend(reverse['standard']['pdf_pages'])
    for number,form in forms.items():
        (ATLAS/f'{number:03}.cpform').write_text(json.dumps(form,ensure_ascii=False),encoding='utf-8')


if __name__=='__main__':
    main()
