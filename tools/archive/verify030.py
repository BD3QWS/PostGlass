from pathlib import Path
import pymupdf as pdf, numpy as np, json,re
from PIL import Image,ImageDraw,ImageFont
root=Path('out/qa030')
def pix(svg):
    with pdf.open(stream=svg.encode(),filetype='svg') as d:
        p=d[0].get_pixmap(dpi=600,alpha=True)
        return Image.frombytes("RGBA",(p.width,p.height),p.samples)
def tile(pairs,cols,size,out):
    w,h=size
    result=Image.new('RGB',(cols*w,((len(pairs)+cols-1)//cols)*(h+42)),'#edf1f4')
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',18)
    draw=ImageDraw.Draw(result)
    for i,(label,image) in enumerate(pairs):
        x=i%cols*w;y=i//cols*(h+42)
        draw.text((x+12,y+6),label,font=font,fill='#133b3a')
        bg=Image.new('RGB',image.size,'white')
        bg.paste(image,mask=image.getchannel('A') if 'A' in image.getbands() else None)
        bg.thumbnail((w-10,h),Image.Resampling.LANCZOS)
        result.paste(bg,(x+(w-bg.width)//2,y+36+(h-bg.height)//2))
    result.save(root/(out+'.png'))
arcs=[];checks={}
for f in sorted(root.glob('arc-*.svg')):
    svg=f.read_text()
    a,b=svg.split('>',1)
    groups=re.findall('<g>(.*?)</g>',b,flags=re.S)
    assert len(groups)>=20
    fixed=re.sub('<g>.*?</g>','',b,flags=re.S)
    mask=np.asarray(pix(a+'>'+fixed))[:,:,3]>0
    overlaps=0
    for group in groups:
        ink=np.asarray(pix(a+'>'+group+'</svg>'))[:,:,3]>0
        assert ink.any(),f
        overlaps+=int((mask&ink).sum())
        mask|=ink
    checks[f.stem]=overlaps
    _,s,l,p=f.stem.split('-')
    label=s+' mm  '+['中文','蒙文','藏文','维吾尔文'][int(l)]+('  '+['左','右','居中'][int(p)] if l!='0' else '')
    arcs.append((label,pix(svg)))
assert len(arcs)==20
tile(arcs,5,(480,460),'arc-proof')
examples=[]
for i,title in enumerate(['SVG · 纪念戳','SVG · 独立旋转','透明 PNG · 原色','透明 PNG · 印泥着色','灰度去白']):
    for suffix in ('','-sheet'):
        with pdf.open(root/f'design-{i}{suffix}.pdf') as d:
            assert len(d[0].get_images())==int(i>=2)
            if not suffix:
                pm=d[0].get_pixmap(dpi=450)
                examples.append((title,Image.frombytes('RGB',(pm.width,pm.height),pm.samples)))
tile(examples,3,(540,490),'design-proof')
tile([(t,Image.open(root/k)) for t,k in [('输入 · 透明线稿','ink.png'),('黑白剪影','photo-0.png'),('输入 · 湖畔实景','photo.jpg'),('版画提线','photo-1.png')]],2,(760,640),'sketch-proof')
screens=[(t+' · '+label,Image.open(root/f'{v}-{k}.png')) for k,label in [('library','面单库'),('search','实时搜索'),('workbench','工作台'),('fill','填写'),('stamp','日戳'),('studio','图案'),('history','历史'),('print','打印'),('layout','拼版'),('export','导出菜单')] for v,t in [('light','浅色'),('dark','深色')]]
tile(screens,2,(920,580),'ui-proof')
print(checks)
(root/'collisions.json').write_text(json.dumps(checks,indent=2))
assert not any(checks.values())