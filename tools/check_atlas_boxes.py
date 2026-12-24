from pathlib import Path
import json,numpy as np
from PIL import Image
# Run after check_hd.py. A complete field must be clear even when a
# short sample occupies only its left edge. Segmented numbers have internal
# rules and are checked by their printed digits in catalog_proof.py instead.
failed=[]
for p in sorted(Path('atlas').glob('*.cpform')):
 f=json.loads(p.read_bytes())
 if not f['fill_layer']:continue
 im=np.asarray(Image.open('out/hdqa/'+p.stem+'/blank.png').convert('RGB'))
 ink=(im[:,:,0]<160)|(im[:,:,1]<100)
 errors=[]
 for j,n in enumerate(f['fill_layer']):
    x,y,w,h=n['box']
    for other in f['fill_layer'][:j]:
        a,b,c,d=other['box']
        if min(x+w,a+c)-max(x,a)>.05 and min(y+h,b+d)-max(y,b)>.05:errors.append(n['field']+'+'+other['field'])
    k=300/25.4
    r=ink[round(y*k)+1:round((y+h)*k)-1,round(x*k)+1:round((x+w)*k)-1]
    if r.any() and not r.all() and 'digit_pitch' not in n:
        Y,X=np.where(r)
        errors.append(n['field']+'='+str([round(float(q),2) for q in (x+X.min()/k,y+Y.min()/k,x+X.max()/k,y+Y.max()/k)]))
 if errors:
    failed.append(p.stem)
    print(p.stem,len(errors),*errors)
if failed:raise SystemExit(failed)
print('Atlas field rectangles checked')

