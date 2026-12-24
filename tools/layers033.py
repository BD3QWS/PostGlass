"""Check exported artwork and ink separately against the native composite."""
import pymupdf as pdf,numpy as np,json
from pathlib import Path
p=Path('out/qa033')
report={}
for file in sorted(p.glob('???-overlay.pdf')):
 k=file.name[:3]
 paper=json.loads(Path(f'atlas/{k}.cpform').read_bytes())['paper']
 planes=[]
 for style in ('blank','overlay','full'):
  with pdf.open(p/f'{k}-{style}.pdf') as doc:
   page=doc[0]
   assert len(doc)==1 and not page.get_images() and page.get_drawings()
   assert abs(page.rect.width*25.4/72-paper['width'])<.01 and abs(page.rect.height*25.4/72-paper['height'])<.01
   px=page.get_pixmap(dpi=180)
   planes.append(np.frombuffer(px.samples,dtype=np.uint8).reshape(px.height,px.width,3).min(2)<150)
 a,b,c=planes
 y,x=np.where(a&b)
 # Only stamp guide and intentional checkmarks may touch the original artwork.
 if len(x):
  assert k in ('018','248','317'),k
  if k=='018':assert x.max()*25.4/180<25 and y.min()*25.4/180>17
  else:assert x.max()*25.4/180<15 and x.min()*25.4/180>10
 missing=(c&~(a|b)).sum()
 report[k]=dict(blank=int(a.sum()),overlay=int(b.sum()),full=int(c.sum()),new_pixels=int((b&~a).sum()),intersection=int((a&b).sum()),unexplained=int(missing))
 assert (b&~a).sum()>60 and missing<.005*c.sum(),k
assert len(report)==11
(p/'layers.json').write_text(json.dumps(report,indent=2))
print({k:v['intersection'] for k,v in report.items()})