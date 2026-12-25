from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json
from PIL import Image
import numpy as np

def inspect(p):
    d=json.loads(p.read_bytes())
    out=[]
    for prefix,side in [('',d),('back-',d.get('back',{}))]:
        nodes=side.get('fill_layer',[])
        if not nodes:continue
        with Image.open(Path('out/hdqa')/p.stem/(prefix+'blank.png')) as im:
            ink=np.asarray(im.convert('L'))<145
        for n in nodes:
            if n['type']!='field' or 'digit_pitch' in n:continue
            x,y,w,h=n['box']
            k=300/25.4
            patch=ink[round((y+.25)*k):round((y+h-.25)*k),round((x+.25)*k):round((x+w-.25)*k)]
            if patch.size and patch.sum()>5:
                out.append([p.stem,prefix,n['field'],d['fields'][n['field']],n['box'],round(float(patch.mean()),4)])
    return out

if __name__=='__main__':
    with ThreadPoolExecutor(5) as pool:
        results=sum(pool.map(inspect,sorted(Path('atlas').glob('*.cpform'))),[])
    Path('out/ink.json').write_text(json.dumps(results,ensure_ascii=False),'utf8')
    print(len(results))
