"""Move paper paint to metadata, keeping the exact original SVG contour."""
import base64,json,re
from pathlib import Path

# Solid blue aviation sign and green/brown rim art are printed ink.
PAPER={61,69,70,71,78,79,81,82,89,107,109,110,115,116}
LEAVES={198:199,200:201,246:247,281:282,115:116}

def apply(forms):
    for i,color in {198:None,199:0xfce4ec,200:0xfef3b0,201:0xdcedfb,202:0xd1f2d8,93:0xfadadd}.items():
        forms[i]['standard']['preview_paper_rgb']=color
    def face(i,side,meta):
        for n in side['fill_layer']:
            if n['type']=='barcode': n['white_background']=True
        layer=side['blank_layer']
        svg=base64.b64decode(layer['content']).decode()
        m=re.search(r'<(?:path|rect)\b[^>]*>',svg)
        tag=m[0]
        fill=re.search(r'fill="([^"]+)"',tag)[1]
        if i in PAPER and fill!='none':
            meta['preview_paper_rgb']=int(fill[1:],16)
        if meta.get('preview_paper_rgb') is None:return
        assert fill in ('none','#ffffff') or int(fill[1:],16)==meta['preview_paper_rgb'],i
        tag=tag.replace('fill="'+fill+'"','fill="none"')
        if 'id="pg-paper"' not in tag:
            tag=tag.replace('fill=', 'id="pg-paper" fill=',1)
        svg=svg[:m.start()]+tag+svg[m.end():]
        if i==61: # The inset frame repeats the same green as the stock.
            svg=svg.replace('fill="#c8e6c9"', 'fill="none"')
        layer['content']=base64.b64encode(svg.encode()).decode()
    for i,d in forms.items():
        if i in PAPER or d['standard'].get('preview_paper_rgb') is not None:
            face(i,d,d['standard'])
    for i,d in forms.items():
        if 'back' not in d:continue
        b=d['back']
        if i in LEAVES or 'preview_paper_rgb' in d['standard']:
            b['preview_paper_rgb']=forms[LEAVES.get(i,i)]['standard'].get('preview_paper_rgb')
            face(i,b,b)

if __name__=='__main__':
    files=list(Path('atlas').glob('*.cpform'))
    forms={int(p.stem):json.loads(p.read_bytes()) for p in files}
    apply(forms)
    for p in files:
        d=forms[int(p.stem)]
        if json.loads(p.read_bytes())!=d:p.write_text(json.dumps(d,ensure_ascii=False),'utf8')
