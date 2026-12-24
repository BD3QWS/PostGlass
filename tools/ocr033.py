from pathlib import Path
import base64,json,pymupdf as pdf
p=Path('out/qa033/ocr');p.mkdir(exist_ok=True)
for meta,_,_ in json.loads(Path('out/compiled26/catalog-index.json').read_bytes()):
 k=meta['id'];f=Path('atlas/'+k[3:]+'.cpform') if k.startswith('hd-') else next(x for x in Path('templates').rglob('*.cpform') if json.loads(x.read_bytes())['id']==k)
 d=json.loads(f.read_bytes())
 for side,node in [('a',d),('b',d.get('back'))]:
  if not node:continue
  out=p/(k+side+'.png')
  if out.exists():continue
  doc=pdf.open(stream=base64.b64decode(node['blank_layer']['content']),filetype='svg')
  page=doc[0];z=1440/max(page.rect.width,page.rect.height)
  page.get_pixmap(matrix=pdf.Matrix(z,z)).save(out)