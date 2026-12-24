"""Build the reusable transparent plates directly from the atlas vectors."""
from pathlib import Path
import json,re,base64
from promote_hd import promote

def close_tip(svg):
    # GDI+ can bevel a join at the start of a closed Bezier path.
    # Preserve vertices and move the seam to the middle of a straight segment.
    def fix(m):
        pts=m[1].rstrip('Z')[1:].split('L')
        if pts[0]!=pts[-1]:return m[0]
        a,b=([float(t) for t in v.split()] for v in pts[:2])
        mid=' '.join(str((x+y)/2) for x,y in zip(a,b))
        return 'd="M'+mid+'L'+'L'.join(pts[1:])+'Z"'
    return re.sub(r'd="(M[^"]+)"',fix,svg,count=4)

def scenic():
    from import_hd_atlas import fitz,ET,NS,LINK,shape
    doc=fitz.open('docs/postal_hd_remaster_truescale_1to1.pdf')
    k=72/25.4
    for i,cx,cy,w,h,a,b in [(10,18,19,36,36,4,10),(10,56,19,37,38,3,10),(10,93.5,19,37,32,4,10),(187,29,28,38,38,8,10),(187,81,28,38,38,7,10),(7,18,18,32,32,4,13),(6,17,17,30,30,2,13),(6,53,17,30,30,4,13),(8,18,18,31,31,2,13),(9,18,18,31,31,2,13),(11,17,17,30,30,2,13),(11,53,17,30,30,2,13)]:
        f=json.loads(Path(f'atlas/{i:03}.cpform').read_bytes())
        p=doc[int(f['provenance']['sources'][1].split('=')[-1])-1]
        svg=ET.fromstring(p.get_svg_image())
        defs={e.get('id'):e for e in svg.iter() if e.get('id')}
        rect=fitz.Rect(cx-w/2,cy-h/2,cx+w/2,cy+h/2)*fitz.Matrix(k,k)
        paths=ET.Element('g')
        drawings=p.get_drawings()[3:]
        for d in (drawings[:1] if i==7 else drawings):
            if rect.contains(d['rect']):shape(paths,d)
        uses=[]
        for g in svg.iter(NS+'use'):
            if 'data-text' not in g.attrib:continue
            t=g.get('transform')
            x,y=map(float,t[7:-1].replace(',',' ').split()[-2:])
            if fitz.Point(x,y) in rect and y>1.5:
                uses.append(g)
        print(i,''.join(g.get('data-text') for g in uses))
        parts=[]
        for n,group in enumerate([[],uses[:a],uses[a:a+b],uses[a+b:]]):
            s=ET.Element('svg',xmlns=NS[1:-1],width=f'{w}mm',height=f'{h}mm',viewBox=f'0 0 {w} {h}')
            r=ET.SubElement(s,'g',transform=f'scale({1/k} {1/k}) translate({-rect.x0} {-rect.y0})')
            if not n:r.append(paths)
            for g in group:
                for line in defs[g.get(LINK)[1:]].iter(NS+'path'):
                    ET.SubElement(r,'path',d=line.get('d'),transform=g.get('transform')+' '+line.get('transform',''),fill=g.get('fill','#000000'))
            raw=ET.tostring(s,encoding='unicode')
            assert '<path' in raw
            raw=re.sub('#(?!ffffff)[0-9a-fA-F]{6}','#111111',raw)
            parts.append('R"stamp('+raw+')stamp"')
        if i==7:
            assert len(drawings)==3
            r.clear()
            r.set('transform',f'scale({1/k} {1/k}) translate({-rect.x0} {-rect.y0})')
            for d in drawings[1:]:shape(r,d)
            raw=ET.tostring(s,encoding='unicode')
            Path('src/stamp_mongol.inc').write_text('R"stamp('+raw+')stamp"','utf8')
        yield '{'+','.join(parts)+'}'

def build():
    out=[]
    for i in (15,16,13,46,49,51,53,44,43,38):
        if i==44:out.extend(scenic())
        p=Path(f'atlas/{i:03}.cpform')
        f=json.loads(p.read_bytes())
        layer=f['blank_layer']
        svg=base64.b64decode(layer['content']).decode()
        if i in (15,16):
            svg=close_tip(svg)
            layer['content']=base64.b64encode(svg.encode()).decode()
            p.write_text(json.dumps(f,ensure_ascii=False),'utf8')
            if i==16:continue
        # Keep the original contours for unchanged text. Remove stock, never overpaint the envelope.
        paths=re.findall(r'<path [^>]*>',svg)
        fixed=[x for x in paths if 'transform=' not in x and 'fill="#ffffff" stroke="none"' not in x]
        if i==15:
            # Open the inner baseline at the original caption knockout.
            coords=re.findall(r'[\d.]+',fixed[1].split('"')[1])
            c,d,e,h,a,b=coords[2:8]
            l,_,r=re.findall(r'[\d.]+',paths[2].split('"')[1])[:3]
            fixed[1]=re.sub('d="[^"]+"',f'd="M{l} {d}L{c} {d}L{a} {b}L{e} {h}L{r} {h}"',fixed[1])
        glyph=[x for x in paths if 'transform=' in x]
        split={15:2,13:3,46:5,49:2,51:5,53:2,44:2,43:2,38:8}[i]
        groups=[fixed,glyph[:split],glyph[split:]] if i!=53 else [fixed+glyph[:2],glyph[2:8],glyph[8:]]
        if i==53:groups=[fixed,glyph[2:8],glyph[8:],glyph[:2]]
        if i==38:
            assert len(fixed)==6
            label=svg[:svg.index('<path')]+fixed.pop()+svg[svg.rindex('/>')+2:]
            Path('src/stamp_wordmark.inc').write_text('R"stamp('+label+')stamp"','utf8')
            groups=[fixed,glyph[:7],glyph[10:],glyph[7:10]]
        parts=[]
        for group in groups:
            s=svg[:svg.index('<path')]+''.join(group)+svg[svg.rindex('/>')+2:]
            parts.append('R"stamp('+s+')stamp"')
        out.append('{'+','.join(parts)+'}')
    Path('src/stamp_assets.inc').write_text(',\n'.join(out)+'\n','utf8')
    promote()
if __name__=='__main__':build()

