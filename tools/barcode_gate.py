"""Independent decoding from the native GDI+ renderer."""
from pathlib import Path
import subprocess,json,collections
import zxingcpp
from PIL import Image
exe=Path('out/phase6-x64/PostalFormChecks.exe')
subprocess.run([exe,'--rules'],check=True)
root=Path('out/codes26')
root.mkdir(exist_ok=True)
checks=collections.Counter()
def decode(file,expected,kind,rect=None):
    im=Image.open(file).convert('L')
    if rect:
        x,y,w,h=rect
        im=im.crop(tuple(round(v*300/25.4) for v in (x,y,x+w,y+h)))
    got=zxingcpp.read_barcodes(im)
    assert got and (not expected or got[0].text==expected),(file,kind,expected,[b.text for b in got])
    checks[kind]+=1

def render(doc,values):
    (root/'test.cpform').write_text(json.dumps(doc),'utf8')
    (root/'values.json').write_text(json.dumps(values),'utf8')
    subprocess.run([exe,'--three-modes',root/'test.cpform',root/'values.json',root],check=True)

for p in sorted(Path('atlas').glob('*.cpform')):
    d=json.loads(p.read_bytes())
    if not any(n['type'] in ('barcode','qr','datamatrix') for face in (d,d.get('back',{})) for n in face.get('fill_layer',[])):continue
    values=json.loads((Path('out/hdqa')/p.stem/'values.json').read_bytes())
    render(d,values)
    for prefix,side in [('',d),('back-',d.get('back',{}))]:
        for n in side.get('fill_layer',[]):
            if n['type'] not in ('barcode','qr','datamatrix'):continue
            for mode in ('full','overlay'):
                decode(root/(prefix+mode+'.png'),None,n.get('symbology',n['type']),n['box'])
doc=json.loads(Path('atlas/048.cpform').read_bytes())
for kind,data in [('code39','POSTGLASS26'),('code128','PG096001'),('itf14','12345678901231'),('qr','邮境 2026')]:
    n=dict(field='tracking_number',type='qr' if kind=='qr' else 'barcode',box=[1,1,72,28])
    if kind!='qr':n.update(symbology=kind,minModule=.14)
    doc['fill_layer']=[n]
    render(doc,{'tracking_number':data})
    decode(root/'overlay.png',data,kind)
for rect,caps in [(False,[3,5,8,12,18,22,30,36,44,62,86,114,144,174]),(True,[5,10,16,22,32,49])]:
    doc['fill_layer']=[dict(type='datamatrix',field='tracking_number',box=[1,1,72,28],rectangular=rect)]
    for cap in caps:
        data='A'*cap
        render(doc,{'tracking_number':data})
        decode(root/'overlay.png',data,'rectangle' if rect else 'square')
print(dict(checks),sum(checks.values()))
(root/'checks.json').write_text(json.dumps(checks))
