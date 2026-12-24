from pathlib import Path
import json,subprocess,sys
from PIL import Image,ImageDraw,ImageFont
import pymupdf
root=Path('out/qa028/paper')
root.mkdir(exist_ok=True,parents=True)
faces={}
for f in sorted(Path('atlas').glob('*.cpform')):
    d=json.loads(f.read_bytes())
    if d.get('catalog',{}).get('merged_into'):continue
    if 'preview_paper_rgb' not in d['standard']:continue
    if '--render' in sys.argv:
        subprocess.run(['out/phase6-x64/PostalFormChecks.exe','--paper',f,root/f.stem],check=True)
    faces[f.stem]=d['standard']['preview_paper_rgb']
    if 'back' in d:faces[f.stem+'b']=d['back']['preview_paper_rgb']

def pdf(k):
    with pymupdf.open(root/(k+'.pdf')) as doc:
        assert not doc[0].get_images()
        pix=doc[0].get_pixmap(dpi=150)
        return Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
def check(im,k,rgb,expect):
    color=tuple(bytes.fromhex('%06x'%(rgb or 0xffffff)))
    im=im.convert('RGB')
    # PDF rasterizers round 8-bit RGB components by up to one step.
    def match(c):
        return all(abs(a-b)<=1 for a,b in zip(c,color)) if k.endswith(('.pdf','.ink')) else c==color
    frac=sum(n for n,c in im.getcolors(1000000) if match(c))/(im.width*im.height)
    if not (frac>.2 if expect else frac==0): fail.append((k,frac,expect))
    if k.split('.')[0] in ['068','069','093','087','089','094','095','096','138','140']:
        for x,y in [(2,2),((im.width-3 if k.startswith(('138','140')) else 2),(2 if k.startswith(('138','140')) else im.height-3))]:
            if match(im.getpixel((x,y))):fail.append((k,'corner'))
fail=[]
for k,v in faces.items():
    check(pdf(k),k+'.pdf',v,True)
    check(pdf(k+'-ink'),k+'.ink',v,v is None)
    for suffix in ['','-preview','-alpha']:
        with Image.open(root/(k+suffix+'.png')) as im:
            if suffix=='-alpha':
                assert im.getchannel('A').histogram()[0]>.2*im.width*im.height
                if not v:continue
            check(im,k+'.png'+suffix,v,suffix!='-alpha')
def sheet(keys,name,w,h,cols):
    out=Image.new('RGB',(cols*w*2,((len(keys)+cols-1)//cols)*(h+56)),'#e8eff2')
    draw=ImageDraw.Draw(out)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',min(22,w//15))
    for j,k in enumerate(keys):
        x=j%cols*2*w;y=j//cols*(h+56)
        for n in range(2):
            img=pdf(k+('-ink' if n else ''))
            img.thumbnail((w-16,h),Image.Resampling.LANCZOS)
            label='预印彩纸 · 仅油墨' if n else 'HD '+k+'   #%06X'%(faces[k] or 0xffffff)
            if name=='five' and not n:label='其 89   第%d联   '%(j+1)+label
            draw.text((x+12,y+10),label,font=font,fill='#18374b')
            out.paste(img,(x+(w-img.width)//2,y+44+(h-img.height)//2))
            x+=w
    out.save(root.parent/(name+'.png'))
sheet(list(faces),'all-paper',295,196,3)
sheet(['068','093','072','072b','087','094','138','150','263','266'],'paper-compare',430,302,2)
sheet(['198','198b','200','200b','202'],'five',570,780,1)
assert not fail,fail
import zxingcpp
for k in ('068','072','087','093','094','095','096'):
    expected='VV000009013CN' if k in ('068','093') else 'RR000009013CN' if k=='072' else 'CNBJSAUSNYCAAA160001001100010'
    for suffix in ('-code','-code-ink'):
        with pymupdf.open(root/(k+suffix+'.pdf')) as doc:
            pix=doc[0].get_pixmap(dpi=600)
            codes=[c.text for c in zxingcpp.read_barcodes(Image.frombytes('RGB',(pix.width,pix.height),pix.samples))]
            assert codes==[expected],(k,suffix,codes)
print('PASS',len(faces),'14 codes')
