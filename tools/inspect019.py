import base64
from pathlib import Path
import pymupdf as pdf,json
from import_208 import idx
d=pdf.open('docs/postal_hd_remaster_truescale_1to1.pdf')
F={idx(o):json.loads(Path(f'atlas/{idx(o):03}.cpform').read_bytes()) for o in range(1,317)}
P={idx(o):d[o+6] for o in range(1,317)}

out=Path('out/qa019')
import numpy as np,cv2
from PIL import Image
cv2.setNumThreads(2)
scale=300/25.4
report={}
for i,f in sorted(F.items()):
 if i==17 or f['standard']['print_policy']!='all':continue
 p=P[i]
 pix=p.get_pixmap(dpi=300)
 orig=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3)
 folder=out/'render'/f'{i:03}'
 folder.mkdir(parents=True,exist_ok=True)
 with pdf.open(stream=base64.b64decode(f['blank_layer']['content']),filetype='svg') as svg:
  svg[0].get_pixmap(dpi=300).save(folder/'blank.png')
 base=np.asarray(Image.open(f'out/qa019/render/{i:03}/blank.png').convert('RGB'))
 ink=255-base.min(axis=2)
 boxes=[n['box'] for n in f['fill_layer']]
 lines=(ink>45).astype('uint8')
 edges=cv2.morphologyEx(lines,cv2.MORPH_OPEN,np.ones((1,27),np.uint8))|cv2.morphologyEx(lines,cv2.MORPH_OPEN,np.ones((27,1),np.uint8))
 candidates=[]
 for c in cv2.findContours(cv2.morphologyEx(edges,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8)),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0]:
  x,y,w,h=cv2.boundingRect(c)
  if cv2.contourArea(c,oriented=True)<.91*w*h or min(w,h)<29 or h>1100:continue
  if w<58 and not .83<w/h<1.18:continue
  if ink[y+6:y+h-6,x+6:x+w-6].std()>5:continue
  a,b,r,s=[round(v/scale,2) for v in (x,y,w,h)]
  if any(a-1<X+W/2<a+r+1 and b-1<Y+H/2<b+s+1 for X,Y,W,H in boxes):continue
  candidates.append([a,b,r,s])
 diff=[]
 if i not in (35,36,120):
  ref=cv2.resize(orig,(base.shape[1],base.shape[0]))
  delta=(cv2.absdiff(ref,base).max(axis=2)>100).astype('uint8')
  for x,y,w,h in boxes:
   delta[max(0,int(y*scale)-12):int((y+h)*scale)+12,max(0,int(x*scale)-12):int((x+w)*scale)+12]=0
  for c in cv2.findContours(cv2.dilate(delta,np.ones((9,9),np.uint8)),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
   x,y,w,h=cv2.boundingRect(c)
   if w>65 and h>24 and delta[y:y+h,x:x+w].mean()>.13:diff.append([round(v/scale,1) for v in (x,y,w,h)])
 report[i]=dict(page=p.number+1,words=len(p.get_text('words')),pixels=orig.shape[:2],cells=candidates,diff=diff)
(out/'candidates.json').write_text(json.dumps(report))
print(len(report))
