"""Locate optional, non-official short annotations on otherwise static plates from 300 dpi proofs."""
from pathlib import Path
import cv2,json,numpy as np

def locate(file,form):
    a=cv2.imdecode(np.fromfile(file,np.uint8),0)
    h,w=a.shape
    sx,sy=form['paper']['width']/w,form['paper']['height']/h
    for tone in (242,155,66):
        flat=(a>=tone)&(cv2.dilate(a,np.ones((5,5),np.uint8))-cv2.erode(a,np.ones((5,5),np.uint8))<8)
        for mm in (4.2,3.6,3,2.5,2,1.6):
            dy=int(mm/sy)
            v=cv2.erode(flat.astype(np.uint8),np.ones((dy+3,1),np.uint8))
            best=None
            for y in range(h-dy//2-6,dy//2+5,-3):
                spans=np.flatnonzero(np.diff(np.r_[False,v[y,6:-6],False])).reshape(-1,2)
                for left,right in spans:
                    length=min(int(33/sx),right-left-4)
                    if length* sx < mm*2.6:continue
                    item=(length,y,right+4-length)
                    if not best or item>best:best=item
            if best:
                length,y,x=best
                return [round(v,3) for v in (x*sx,(y-dy/2)*sy,length*sx,dy*sy)]
    raise ValueError(file)

if __name__=='__main__':
    boxes={}
    for p in sorted(Path('atlas').glob('*.cpform')):
        j=json.loads(p.read_bytes())
        if j['standard']['print_policy']!='all' or j['fill_layer']:continue
        boxes[p.stem]=locate(Path('out/hdqa')/p.stem/'blank.png',j)
    for p in Path('templates').rglob('*.cpform'):
        if p.stem in ('you-1431','you-1601','you-1614','you-1120-c4','you-1120-c5','pb-hui-06'):
            boxes[p.stem]=locate(Path('tools/qa_compare/native')/p.stem/'back-blank.png',json.loads(p.read_bytes()))
    Path('tools/annotation_boxes.json').write_text(json.dumps(boxes,indent=2))
def annotate(form,key,back=False):
    boxes=json.loads(Path(__file__).with_name('annotation_boxes.json').read_bytes())
    side=form['back'] if back else form
    if key not in boxes or side['fill_layer']:return
    note='back_note' if back or key in ('019','021','036','074','076','112','118','121','132','189','191','193') else 'local_note'
    box=boxes[key]
    form['fields'][note]='自定义短注（可选，非原有栏目）'
    side['fill_layer'].append(dict(type='field',field=note,box=box,size=round(box[3]*.60,2),align='center'))
