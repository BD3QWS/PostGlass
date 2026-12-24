from pathlib import Path
from PIL import Image
import pymupdf as fitz, zxingcpp, json, subprocess
from xml.etree import ElementTree as E
subprocess.run(['out/phase6-x64/PostalFormChecks.exe','--exports'],check=True)
report={}
for name,w,h,count in [('one',74,30,1),('ten',210,297,10)]:
    d=fitz.open('out/'+name+'.pdf')
    p=d[0]
    assert len(d)==1 and not p.get_images() and p.get_drawings()
    err=max(abs(p.rect.width*25.4/72-w),abs(p.rect.height*25.4/72-h))
    assert err<.05
    im=p.get_pixmap(dpi=300)
    codes=[b.text for b in zxingcpp.read_barcodes(Image.frombytes('RGB',(im.width,im.height),im.samples))]
    def expected(i):
        s=f'{901+i:08}'
        v=11-sum(int(n)*k for n,k in zip(s,[8,6,4,2,3,5,9,7]))%11
        return 'RR'+s+str({10:0,11:5}.get(v,v))+'CN'
    assert sorted(codes)==[expected(i) for i in range(count)],codes
    report[name]=dict(max_error_mm=err,codes=sorted(codes),images=0)
for file,dpi in [('one',300),('stamp',600)]:
    im=Image.open('out/'+file+'.png')
    assert abs(im.info['dpi'][0]-dpi)<.1 and im.getchannel('A').getextrema()==(0,255)
assert len(E.parse('out/stamp.svg').getroot())>2
def color(name):
    d=fitz.open('out/'+name+'.pdf')
    return d[0].get_pixmap().pixel(75,12)
assert color('ink')==(255,255,255) and color('tint')!=(255,255,255)
Path('out/exports26.json').write_text(json.dumps(report,indent=2))
print(report)