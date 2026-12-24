from pathlib import Path
import pymupdf as pdf,json
from import_208 import idx
d=pdf.open('docs/postal_hd_remaster_truescale_1to1.pdf')
F={idx(o):json.loads(Path(f'atlas/{idx(o):03}.cpform').read_bytes()) for o in range(1,317)}
P={idx(o):d[o+6] for o in range(1,317)}

out=Path('out/qa019')
import csv,hashlib
records={}
for q in sorted(Path('out').glob('run19*/PostGlass-PDF-*/result.txt')):
 lines=q.read_text('utf8').splitlines()
 assert lines[-1].startswith('done ') and all(line.startswith('SKIP 5 hd-017 0 0 ') for line in lines if line.startswith('SKIP '))
 for line in lines:
  if not line.startswith('PAGE '):continue
  _,pos,key,side,mode,job,no,x,y,w,h=line.split()
  if key=="hd-017":continue
  evidence=q.parent/'verified'/f'{int(pos):03}-{side}.json'
  records.setdefault((key,int(side)),{})[int(mode)]=(q.parent/f'job{job}.pdf',no,evidence,w,h)
assert len(records)==317
with (out/'print_receipts.csv').open('w',encoding='utf-8-sig',newline='') as fp:
 writer=csv.writer(fp)
 writer.writerow(['模板','面','宽mm','高mm','空白','套打','合成','位置数含短注','压线','越界像素','合成差异','模板SHA256'])
 for (key,side),modes in sorted(records.items()):
  assert set(modes)=={0,1,2}
  src,no,evidence,w,h=modes[2]
  q=Path('atlas')/(key[3:]+'.cpform')
  assert q.read_bytes()==(src.parent.parent/q).read_bytes()
  ev=json.loads(evidence.read_bytes())
  assert ev['id']==key and not ev['issues'] and ev['side']==side
  assert [float(w),float(h)]==list(F[int(q.stem)]['paper'].values())
  writer.writerow([key,'背' if side else '正',w,h,*[f'{modes[j][0]} P{modes[j][1]}' for j in range(3)],ev['fields'],len(ev['overlap']),ev['outside'],ev['diff'],hashlib.sha256(q.read_bytes()).hexdigest()])
print(len(records))
