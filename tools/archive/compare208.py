from import_208 import idx
import pymupdf as pdf
from PIL import Image,ImageDraw
from pathlib import Path
import json,sys
u=pdf.open('docs/postal_hd_remaster_truescale_1to1.pdf')
out=Path('out/qa017')
mapping={idx(o):o+7 for o in range(1,317)}
def render(p,r):
 pix=p.get_pixmap(matrix=pdf.Matrix(256/max(r.width,r.height),256/max(r.width,r.height)),clip=r)
 return Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
def read():
 images={}
 for src in sorted(Path('out').glob('run17*/PostGlass-PDF-*/result.txt')):
  docs={}
  for line in src.read_text().splitlines():
   if not line.startswith('PAGE'):continue
   _,pos,k,b,m,j,p,x,y,w,h=line.split()
   if not k.startswith('hd') or m!='2' or b!='0':continue
   i=int(k[3:])
   if not lo<=i<=hi:continue
   if j not in docs:
    try:docs[j]=pdf.open(src.parent/f'job{j}.pdf')
    except:continue
   x,y,w,h=map(float,(x,y,w,h))
   if int(p)<=len(docs[j]):images[i]=render(docs[j][int(p)-1],pdf.Rect(x,y,x+w,y+h)*pdf.Matrix(72/25.4,72/25.4))
 return images
lo,hi=map(int,sys.argv[1:])
images=read()
for n in range(lo,hi+1,25):
 sheet=Image.new('RGB',(1300,740),'#dde4ec');draw=ImageDraw.Draw(sheet)
 for j in range(25):
  i=n+j
  if i>hi:break
  p=u[mapping[i]-1]
  a=render(p,p.rect)
  b=images.get(i)
  if b is None:
   if json.loads(Path(f'atlas/{i:03}.cpform').read_bytes())['standard']['print_policy']=='all':print('missing',i)
   b=Image.open(f'out/hdqa/{i:03}/blank.png').convert('RGB')
  x=j%5*260;y=j//5*148
  draw.text((x,y),str(i)+(' PDF' if i in images else ' ref'),fill='black')
  for t,im in enumerate([a,b]):
   im.thumbnail((127,129));sheet.paste(im,(x+t*130,y+16))
 sheet.save(out/f'pair{n}.png')
