import sys,json,time,hashlib
from pathlib import Path
from collections import defaultdict
import pymupdf as pdf
from PIL import Image
import numpy as np
root=Path(sys.argv[1])
manifest=json.loads((root.parent/'manifest.json').read_bytes())
def groups():
    rows=defaultdict(dict)
    for line in (root/'result.txt').read_text('utf8').splitlines():
        if line.startswith('PAGE '):
            _,pos,k,b,m,job,num,x,y,w,h=line.split()
            rows[(int(pos),k,int(b))][int(m)]=(int(job),int(num)-1,tuple(map(float,(x,y,w,h))))
        elif line.startswith('SKIP '):
            _,pos,k,b,m,reason=line.split(' ',5)
            rows[int(pos),k,int(b)][int(m)]=reason
    return rows
def rect(box):
    x,y,w,h=box
    return pdf.Rect(x,y,x+w,y+h)*pdf.Matrix(72/25.4,72/25.4)
def render(doc,loc,dpi):
    _,num,box=loc
    p=doc[num].get_pixmap(dpi=dpi,clip=rect(box))
    return np.frombuffer(p.samples,dtype=np.uint8).reshape(p.height,p.width,3)
def work(task,fn):
    folder=root/task;folder.mkdir(exist_ok=True)
    while True:
        done='done ' in (root/'result.txt').read_text('utf8')
        rows=groups()
        todo=defaultdict(list)
        for key,r in rows.items():
            dest=folder/f'{key[0]:03}-{key[2]}.json'
            if len(r)<3 or dest.exists() or isinstance(r[2],str):continue
            todo[r[2][0]].append((key,r,dest))
        for job,items in todo.items():
            src=root/f'job{job}.pdf'
            if not src.exists() or src.stat().st_size<20:continue
            with src.open('rb') as fp:
                fp.seek(-20,2)
                if b'%%EOF' not in fp.read():continue
            with pdf.open(src) as doc:
                if len(doc)!=sum(isinstance(x,tuple) and x[0]==job for r in rows.values() for x in r.values()):
                    if not done:continue
                    raise ValueError(f"Wrong page count for job {job}")
                for key,r,dest in items:
                    res=fn(key,r,doc)
                    dest.write_text(json.dumps(res,ensure_ascii=False),'utf8')
            print(task,job,len(items),flush=True)
        if done:break
        time.sleep(4)
if __name__=='__main__' and sys.argv[2]=='ocr':
    from rapidocr_onnxruntime import RapidOCR
    engine=RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1)
    cache={}
    def recognize(key,r,doc):
        if isinstance(r[0],str):return []
        a=render(doc,r[0],180)
        h=hashlib.sha256(a).digest()
        if h not in cache:cache[h]=engine(a[:,:,::-1].copy(),use_cls=False)[0] or []
        return cache[h]
    work('ocr',recognize)
if __name__=='__main__' and sys.argv[2]=='measure':
    import cv2
    cv2.setNumThreads(2)
    def measure(key,r,doc):
        pos,k,back=key
        f=json.loads((root.parent/("atlas" if k.startswith("hd-") else "templates")/Path(manifest[k]).name).read_bytes())
        nodes=(f['back'] if back else f)['fill_layer']
        o=render(doc,r[1],300)
        b=render(doc,r[0],300) if isinstance(r[0],tuple) else np.full_like(o,255)
        c=render(doc,r[2],300)
        issues=[]
        overlay=doc[r[1][1]].get_pixmap(dpi=300,clip=rect(r[1][2]),alpha=True)
        rgba=np.frombuffer(overlay.samples,dtype=np.uint8).reshape(overlay.height,overlay.width,4)
        # MuPDF returns premultiplied RGB. Blend onto the original stock.
        composed=rgba[:,:,:3]+(b.astype('uint16')*(255-rgba[:,:,3:])+127)//255
        delta=cv2.absdiff(c,composed.clip(0,255).astype('uint8'))
        diff=int(np.count_nonzero(delta>5))
        if diff>10:issues.append('合成差异')
        ink=cv2.cvtColor(o,cv2.COLOR_RGB2GRAY)<176
        mask=b.min(axis=2)<200
        if not ink.any() or not (c.min(axis=2)<200).any() or (not mask.any() and isinstance(r[0],tuple)):issues.append('空白页')
        expected=np.zeros(ink.shape,bool)
        overlap=[]
        for n in nodes:
            x,y,w,h=n['box']
            a,t=max(0,round(x*300/25.4)-2),max(0,round(y*300/25.4)-2)
            area=np.s_[t:round((y+h)*300/25.4)+2,a:round((x+w)*300/25.4)+2]
            expected[area]=True
            pixels=ink[area]
            if not pixels.any():issues.append('空字段 '+n['field'])
            flat=np.max(np.ptp(b[area],axis=(0,1)))<16
            # Coloured labels contain large uniform tints. Compare actual ink
            # against the surrounding stock, looking for dark printed strokes.
            hit=int((pixels&mask[area]).sum())
            if hit and not flat:
                gray=cv2.cvtColor(b[area],cv2.COLOR_RGB2GRAY)
                local=cv2.morphologyEx(gray,cv2.MORPH_CLOSE,np.ones((23,23),np.uint8))
                stroke=(cv2.subtract(local,gray)>45)|(gray<65)
                hit=int((pixels&stroke).sum())
            if hit>2 and not flat:overlap.append([n['field'],hit])
            if pixels.any() and np.max(cv2.absdiff(c[area],b[area]))<15:issues.append('覆盖无效 '+n['field'])
        outside=int((ink&~expected).sum())
        if outside>5:issues.append('字段越界')
        if overlap:issues.append('疑似压线')
        return dict(id=k,side=back,issues=issues,overlap=overlap,outside=outside,diff=diff,fields=len(nodes))
    work('verified',measure)
