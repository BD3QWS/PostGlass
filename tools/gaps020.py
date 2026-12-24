from pathlib import Path
import pymupdf as pdf,json
from import_208 import idx
d=pdf.open('docs/postal_hd_remaster_truescale_1to1.pdf')
F={idx(o):json.loads(Path(f'atlas/{idx(o):03}.cpform').read_bytes()) for o in range(1,317)}
P={idx(o):d[o+6] for o in range(1,317)}

out=Path('out/qa020')
from PIL import Image
import numpy as np
R=json.loads((out/'candidates.json').read_bytes())
for k in R:
 i=int(k);f=F[i];p=P[i];s=25.4/72
 if i in [35,36]:R[k]['lines']=[];continue
 boxes=[n['box'] for n in f['fill_layer']]
 a=np.asarray(Image.open(f'out/qa020/render/{i:03}/blank.png').convert('L'))
 def clean(x,y,w,h):
  if x<0 or y<0 or w<2 or h<2:return False
  u,v,r,t=[round(z*300/25.4) for z in (x,y,x+w,y+h)]
  z=a[v:t,u:r]
  return z.size>0 and z.std()<4 and not any(x<X+W-.2 and x+w>X+.2 and y<Y+H-.2 and y+h>Y+.2 for X,Y,W,H in boxes)
 missed=set()
 for b in p.get_drawings():
  x,y,u,v=[q*s for q in b['rect']];w=u-x;h=v-y
  if w>8 and h<.3 and clean(x+1,y-4,w-2,3.4):missed.add((round(x),round(y),round(w)))
  if 2<=w<=6 and abs(w-h)<.25 and clean(x+.15,y+.15,w-.3,h-.3):missed.add((round(x),round(y),0))
 R[k]['lines']=sorted(missed)
(out/'extra.json').write_text(json.dumps(R))
print(' '.join(str(k)+':'+str(len(v['lines'])) for k,v in R.items() if v['lines']))
