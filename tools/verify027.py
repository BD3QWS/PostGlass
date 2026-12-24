"""Check native exports and actual Microsoft Print to PDF output."""
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from PIL import Image
import pymupdf as pdf
import zxingcpp

root=Path('out/qa027')
report={}
def code(n):
    s=f'{n:08d}'
    c=11-sum(int(x)*w for x,w in zip(s,[8,6,4,2,3,5,9,7]))%11
    return f'RR{s}{ {10:0,11:5}.get(c,c)}CN'
for name,rows in [('serial',30),('csv25',25),('offline',25),('hundred',100),('both',0)]:
    pages=[]
    with pdf.open(root/(name+'.pdf')) as doc:
        assert len(doc)==((rows+9)//10 if rows else 2)
        for i,page in enumerate(doc):
            w,h=page.rect.width*25.4/72,page.rect.height*25.4/72
            x,y=(210,297) if rows else (230,170)
            assert abs(w-x)<.05 and abs(h-y)<.05 and not page.get_images()
            if name!='hundred':assert b're W n' in page.read_contents()
            if rows:
                pix=page.get_pixmap(dpi=300,colorspace=pdf.csGRAY)
                codes=zxingcpp.read_barcodes(Image.frombytes('L',(pix.width,pix.height),pix.samples))
                codes=sorted(codes,key=lambda c:(round(c.position.top_left.y/50),c.position.top_left.x))
                found=[c.text for c in codes]
                assert found==[code(901+j) for j in range(i*10,min(i*10+10,rows))],(name,i,found)
                pages.append(len(codes))
            else:
                assert page.get_drawings()
                pages.append(len(page.get_drawings()))
        if not rows:assert doc[0].read_contents()!=doc[1].read_contents()
    report[name]=pages
paths=list(ET.parse(root/'form.svg').iter('{http://www.w3.org/2000/svg}path'))
dashes=[p for p in paths if 'stroke-dasharray' in p.attrib]
assert dashes and all({'stroke-linejoin','stroke-linecap','stroke-dashoffset','stroke-opacity'}<=set(p.attrib) for p in dashes)
assert any('fill-opacity' in p.attrib for p in paths)
report['dashed_paths']=len(dashes)
assert zxingcpp.read_barcode(Image.open(root/'custom.png')).text=='RR000009013ZZ'
for n in ('068','093'):
    nodes=json.loads(Path('atlas',n+'.cpform').read_bytes())['fill_layer']
    assert any(x['type']=='barcode' and x.get('white_background') for x in nodes)
report['history']=json.loads((root/'history.json').read_bytes())
print(report)
(root/'verification.json').write_text(json.dumps(report,indent=2))
