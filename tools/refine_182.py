"""Refine reviewed bounds against native 300 dpi artwork. Reject excessive shrink."""
from pathlib import Path
import numpy as np
from PIL import Image
import json,cv2
S=300/25.4
def fit(ink,x,y,w,h):
    a,b,c,d=[round(v*S) for v in (x,y,x+w,y+h)]
    tile=ink[b:d,a:c]
    if not tile.any() or tile.mean()>.75:return [x,y,w,h]
    H,W=tile.shape
    best=0;box=None
    for t in [0]+[j for j in range(1,H-5) if np.any(tile[j-1]&~tile[j])]:
        col=np.zeros(W,dtype=bool)
        for u in range(t,H):
            col|=tile[u]
            if u+1-t<6 or col.all():continue
            if u+1<H and not (tile[u+1]&~col).any():continue
            spans=np.flatnonzero(np.diff(np.r_[False,~col,False])).reshape(-1,2)
            l,r=max(spans,key=lambda v:v[1]-v[0])
            if r-l<8:continue
            score=(r-l)*(u+1-t)
            if score>best:
                best=score;box=[round(float(q)/S,3) for q in (a+l,b+t,r-l,u+1-t)]
    return box
def main():
    out={}
    for p in sorted(Path('atlas').glob('*.cpform')):
        i=int(p.stem)
        if i<225 or i==276:continue
        im=np.asarray(Image.open('out/hdqa/'+p.stem+'/blank.png').convert('RGB'))
        ink=cv2.dilate((im.min(axis=2)<178).astype('uint8'),np.ones((3,3),np.uint8)).astype(bool)
        f=json.loads(p.read_bytes())
        for n in f['fill_layer']:
            if n['type']!='field' or 'digit_pitch' in n:continue
            orig=n['box'];box=fit(ink,*orig)
            if box==orig:continue
            if not box or min(box[2]/orig[2],box[3]/orig[3])<.47:
                print(i,n['field'],f['fields'][n['field']],box,flush=True)
            if box:out[n['field']]=[orig,box]
    Path('tools/atlas_182_clear.json').write_text(json.dumps(out,indent=1))
if __name__=='__main__':main()

