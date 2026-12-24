from pathlib import Path
import pymupdf as pdf, zxingcpp as zx, json,csv
from PIL import Image
from fields020 import SAMPLES
expected=dict(letter='XA74638078533',print='SA07811558433',parcel='KH04561924442',s10='CP322428063CN',
 **{'cn04-s10':'RR000009013CN'},s8='CHZRHAAUSYDLACP60117',s9='CNNKGAGBCVTABCN60117001110035',pb10='1000880150')
rows={}
for p in sorted(Path('out').glob('run20?/Post*/result.txt')):
 for line in p.read_text('utf8').splitlines():
  if not line.startswith('PAGE '):continue
  _,pos,k,side,m,j,num,x,y,w,h=line.split()
  if m=='0':continue
  rows[k,side,m]=(p.parent/f'job{j}.pdf',int(num)-1,float(x),float(y))
out=Path('out/qa020')
docs={};result=[]
for (key,side,m),(p,num,x,y) in sorted(rows.items()):
 f=json.loads(Path('atlas/'+key[3:]+'.cpform').read_bytes())
 for n in (f if side=='0' else f['back'])['fill_layer']:
  if n['type'] not in ('barcode','qr'):continue
  if p not in docs:
   if not p.exists() or not p.stat().st_size:continue
   try:docs[p]=pdf.open(p)
   except Exception:continue
  if num>=len(docs[p]):continue
  b,c,w,h=n['box'];clip=pdf.Rect(x+b-.4,y+c-.4,x+b+w+.4,y+c+h+.4)*pdf.Matrix(72/25.4,72/25.4)
  rule=n.get('postal_rule','')
  raw=json.loads((p.parent.parent/'values'/(key+'.json')).read_bytes())[n['field']]
  target=expected.get(rule,raw)
  for dpi in (600,300,900):
   pix=docs[p][num].get_pixmap(dpi=dpi,clip=clip,colorspace=pdf.csGRAY)
   im=Image.frombytes('L',(pix.width,pix.height),pix.samples)
   got=[z.text for z in zx.read_barcodes(im)]
   if target in got:break
  result.append([key,side,m,rule,n['field'],raw,target,' '.join(got),int(target in got)])
  if target not in got:
   print(key,n['field'],target,got)
   im.save(out/f'{key}-{m}.png')
with (out/'barcode.csv').open('w',encoding='utf-8-sig',newline='') as fp:
 writer=csv.writer(fp);writer.writerow(['编号','背面','模式','规则','键','输入','期望','反扫','一致']);writer.writerows(result)
print(len(result),sum(x[-1] for x in result))
