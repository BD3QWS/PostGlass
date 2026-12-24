from pathlib import Path
import json,csv,pymupdf as pdf
new=Path("atlas/atlas.pdf")
import re,base64,hashlib,xml.etree.ElementTree as ET
digest=hashlib.sha256(new.read_bytes()).hexdigest()
def check(f):
 assert f['provenance']['source_sha256'].lower()==digest
 wh=[f['paper'][k] for k in ('width','height')]
 for side in [f]+([f['back']] if 'back' in f else []):
  svg=ET.fromstring(base64.b64decode(side['blank_layer']['content']))
  assert [float(svg.get(k).removesuffix('mm')) for k in ('width','height')]==wh,f['id']
  assert list(map(float,svg.get('viewBox').split()))==[0,0,*wh],f['id']

from import_208 import cells,idx
d=pdf.open(new)
u=pdf.open('docs/postal_hd_remaster_truescale_1to1.pdf')
out=Path('out/qa019')
out.mkdir(parents=True,exist_ok=True)
assert len(d)==209 and len(u)==323
refs=list(cells(d))
assert len(refs)==316
seen=set()
with (out/'checked.csv').open('w',encoding='utf-8-sig',newline='') as stream:
 writer=csv.writer(stream)
 writer.writerow(['编号','名称','图册页','实寸页','原图标注','宽mm','高mm','方向','正面字段数','背面字段数','状态'])
 for o,(p,head,text,r) in enumerate(refs,1):
  i=idx(o)
  f=json.loads(Path(f'atlas/{i:03}.cpform').read_bytes())
  check(f)
  assert i not in seen and f['id']==f'hd-{i:03}'
  seen.add(i)
  w,h=map(float,re.findall(r'([\d.]+)×([\d.]+) mm',head[-1])[-1])
  page=u[o+6]
  assert max(abs(w-page.rect.width*25.4/72),abs(h-page.rect.height*25.4/72))<.35
  expected={35:(220,110),36:(220,110),120:(74,105)}.get(i,(w,h))
  assert f['paper']==f['recommended_paper_size_mm']==dict(zip(('width','height'),expected))
  assert p==f['standard']['pdf_pages'][0]
  for side in [f,f.get('back',{})]:
   for n in side.get('fill_layer',[]):
    x,y,a,b=n['box']
    assert n['field'] in f['fields'] and min(x,y)>=0 and x+a<=expected[0]+.01 and y+b<=expected[1]+.01,(i,n)
  status='参考图' if f['standard']['print_policy']=='reference' else '可选短注' if set(f['fields'])<={'local_note','back_note'} else '纯动态条码' if i==17 else '可填写'
  writer.writerow([f['id'],f['name'],p,o+7,head[-1].split('|')[-3],*expected,'横' if w>h else '竖' if w<h else '方',len(f['fill_layer']),len(f.get('back',{}).get('fill_layer',[])),status])
print(len(seen))
aliases=dict(re.findall(r'\{"([^"]+)","(hd-\d+)"\}',Path('src/ui.cpp').read_text('utf8')))
plates={f['id']:f for q in Path('atlas').glob('*.cpform') for f in [json.loads(q.read_bytes())]}
assert len(aliases)==23
with (out/'legacy.csv').open('w',encoding='utf-8-sig',newline='') as stream:
 writer=csv.writer(stream)
 writer.writerow(['原编号','名称','旧宽','旧高','图册编号','PDF页','宽','高','处理'])
 for q in sorted(Path('templates').rglob('*.cpform')):
  f=json.loads(q.read_bytes());k=f['id'];old=f['paper']
  if k in aliases:
   target=plates[aliases[k]]
   assert target['standard']['print_policy']=='all'
   status='入口切换至图册版'
  elif f['provenance'].get('status')=='user-original':
   check(f)
   target=next(a for a in plates.values() if a['blank_layer']==f['blank_layer'] and a['paper']==old)
   status='图册同版'
  else:
   assert k in {'you-1409','you-1431','you-1605','you-1607','you-1612','you-1120-c4','you-1120-c5'},k
   envelope=k.startswith('you-1120')
   if envelope:
    assert '×'.join(str(int(x)) for x in old.values()) in d[28].get_text()
   writer.writerow([k,f['name'],*old.values(),'',29 if envelope else '',*(old.values() if envelope else ['','']),'仅尺寸有标注' if envelope else '未见对应编号，保留旧版'])
   continue
  writer.writerow([k,f['name'],*old.values(),target['id'],target['standard']['pdf_pages'][0],*target['paper'].values(),status])
