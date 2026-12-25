from pathlib import Path
import json, numpy as np
from PIL import Image
out=Path('out/qa019')
rows=[]
for p in sorted((out/'render').glob('*/blank.png')):
 i=int(p.parent.name)
 f=json.loads(Path(f'atlas/{i:03}.cpform').read_bytes())
 a=np.array(Image.open(p).convert('L'))
 for n in f['fill_layer']:
  x,y,w,h=n['box']
  if n['type']!='field':continue
  l,t,r,b=[round(z*300/25.4) for z in [x,y,x+w,y+h]]
  z=a[t:b,l:r]
  mask=abs(z.astype(float)-np.median(z))>50
  if mask.sum()<=3: continue
  ys,xs=np.where(mask)
  rows.append([i,n['field'],f['fields'][n['field']],n['box'],round(mask.mean()*100,1),[int(a) for a in [xs.min(),ys.min(),z.shape[1]-1-xs.max(),z.shape[0]-1-ys.max()]]])
(out/'edges.json').write_text(json.dumps(rows,ensure_ascii=False),'utf8')
print(len(rows),len(set(x[0] for x in rows)))
print(sorted(rows,key=lambda x:-x[4])[:5])