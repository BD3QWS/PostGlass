"""Produce a read-only QA map, never used as a print layer."""
from pathlib import Path
import json,io
import pymupdf as pdf
from PIL import Image
Path('out/qa014').mkdir(parents=True,exist_ok=True)
Path('out/qa014').mkdir(parents=True,exist_ok=True)
doc=pdf.open()
toc=[]
def text(x,y,s,size=12,color=(.09,.2,.25)):
    page.insert_text((x,y),s,fontname='china-s',fontsize=size,color=color)
import sys
if len(sys.argv)<2:sys.argv.append(str(next(Path('out/proof14a').glob('PostGlass-PDF-*'))))
import catalog_proof as cp
lookup={(k,b):r for (_,k,b),r in cp.groups().items()}
def sheets():
    for p in sorted(Path('atlas').glob('*.cpform'))+sorted(Path('templates').rglob('*.cpform')):
        f=json.loads(p.read_bytes())
        if f.get('standard',{}).get('print_policy','all')!='all':continue
        yield p,f,0
        if p.parent.name!='atlas' and 'back' in f:yield p,f,1
for p,f,back in sheets():
    nodes=(f['back'] if back else f)['fill_layer']
    if p.parent.name=='atlas':im=Image.open(Path('out/hdqa')/p.stem/'blank.png').convert('RGB')
    else:
        rec=lookup[f['id'],back][0]
        with pdf.open(cp.root/f'job{rec[0]}.pdf') as printed:
            im=Image.fromarray(cp.render(printed,rec,180))
    im.thumbnail((2050,2200))
    buf=io.BytesIO()
    im.save(buf,format='JPEG',quality=94,subsampling=0)
    title=f['id']+'   '+f['name']+('（背面）' if back else '')
    toc.append([1,title,len(doc)+1])
    ref=0
    for start in range(0,len(nodes),48):
        page=doc.new_page(width=1320,height=1020)
        text(28,36,title[:79],15)
        text(28,62,'输入框位置核对   /   蓝框为输入区，橙框为勾选区。多页表格分组显示。仅供核对，请从邮境打印。',12)
        w,h=f['paper']['width'],f['paper']['height']
        z=min(845/w,888/h)
        x,y=450-z*w/2,538-z*h/2
        area=pdf.Rect(x,y,x+w*z,y+h*z)
        ref=page.insert_image(area,xref=ref,stream=buf.getvalue(),keep_proportion=False)
        page.draw_rect(area,color=(.6,.7,.73),width=.4)
        text(908,60,f'{w:g} × {h:g} mm     第 {start+1} 至 {min(start+48,len(nodes))} 项，共 {len(nodes)} 项',10)
        for j,n in enumerate(nodes[start:start+48]):
            a,b,c,d=n['box']
            r=pdf.Rect(x+a*z,y+b*z,x+(a+c)*z,y+(b+d)*z)
            col=(.85,.3,.04) if n['type']=='check' else (.01,.36,.78)
            page.draw_rect(r,fill=col,fill_opacity=.14,color=col,width=.65)
            size=min(11,r.height*.72,r.width/(len(str(start+j+1))*.63))
            page.insert_text((r.x0+.3,r.y0+size),str(start+j+1),fontsize=size,color=col)
            text(908,95+19*j,str(start+j+1).zfill(3)+'   '+f['fields'][n['field']],10,col)
doc.set_toc(toc)
doc.save('out/qa014/FieldMap.pdf',garbage=3,deflate=True)
print(len(doc),len(toc))
doc[toc[-1][2]-1].get_pixmap(matrix=pdf.Matrix(.6,.6)).save('out/qa014/guide.png')

