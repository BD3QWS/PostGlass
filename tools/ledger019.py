"""Bind each tested input to its final GDI proof pages and the 1:1 reference."""
from pathlib import Path
import csv,json,hashlib
import pymupdf as pdf

out=Path('out/qa019')
proofs=list(csv.reader((out/'print_receipts.csv').read_text('utf-8-sig').splitlines()))[1:]
assert len(proofs)==317
with (out/'fields.csv').open('w',newline='',encoding='utf-8-sig') as stream:
 writer=csv.writer(stream)
 writer.writerow(['模板','名称','面','原稿页','字段名','字段ID','类型','左mm','上mm','宽mm','高mm','空白实打','套打实打','合成实打'])
 count=0
 for key,side,w,h,blank,overlay,full,total,hits,outside,diff,digest in proofs:
  raw=Path(f'atlas/{key[3:]}.cpform').read_bytes()
  assert hashlib.sha256(raw).hexdigest()==digest
  f=json.loads(raw)
  ref=f['provenance']['sources'][3 if side=='背' else 1].split('=')[-1]
  nodes=(f['back'] if side=='背' else f)['fill_layer']
  assert int(total)==len(nodes) and (hits,outside,diff)==('0','0','0')
  for n in nodes:
   writer.writerow([key,f['name'],side,ref,f['fields'][n['field']],n['field'],n['type'],*[round(x,4) for x in n['box']],blank,overlay,full])
   count+=1
 print(count)
for name in ['review.pdf','PostGlass-019-fields.pdf']:
 with pdf.open(out/name) as doc:
  assert len(doc.get_toc())==len(doc)==(316 if name=='review.pdf' else 349)
  assert not doc.is_repaired
  print(name,len(doc))
