from pathlib import Path
import json,csv,base64,pymupdf as pdf
from PIL import Image,ImageDraw
out=Path('out/qa019')
d=pdf.open(next(Path('docs').glob('*1to1.pdf')))
data=list(csv.reader((out/'review-status.csv').read_text('utf-8-sig').splitlines()))
a=Image.new('RGB',(1460,72*120),'white')
draw=ImageDraw.Draw(a)
j=0
risk=json.loads((out/'edges.json').read_bytes())
for row in data[1:]:
 if row[3]=='可选短注' or row[5] not in ('待人工复核','单处放大对照'):continue
 i=int(row[0][-3:])
 f=json.loads(Path(f'atlas/{i:03}.cpform').read_bytes())
 def rank(n):
  return max([r[4] for r in risk if r[0]==i and r[1]==n['field']]+[0]),-n['box'][2]
 n=max(f['fill_layer'],key=rank)
 x,y,w,h=n['box']
 rect=pdf.Rect(x-8,y-1.5,x+11,y+4.5)&(d[int(row[2])-1].rect*pdf.Matrix(25.4/72,25.4/72))
 dx=j%3*486;dy=j//3*120
 for col,doc in enumerate([d,pdf.open(stream=base64.b64decode(f['blank_layer']['content']),filetype='svg')]):
  pix=doc[int(row[2])-1 if not col else 0].get_pixmap(dpi=300,clip=rect*pdf.Matrix(72/25.4,72/25.4))
  im=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
  if col:ImageDraw.Draw(im).rectangle([round(z*300/25.4) for z in (x-rect.x0,y-rect.y0,x+w-rect.x0,y+h-rect.y0)],outline='blue',width=2)
  a.paste(im,(dx+27+col*228,dy))
 draw.text((dx,dy+22),str(i),fill='black')
 j+=1
print(j)
for n in range(8):a.crop((0,1080*n,1460,1080*(n+1))).save(out/f'z{n}.png')