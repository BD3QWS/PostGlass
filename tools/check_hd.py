from pathlib import Path
import json,subprocess,hashlib,sys
import numpy as np
from PIL import Image
from jsonschema import Draft202012Validator
from verify_vector_forms import sample,verify_svg
native=Path('out/phase6-x64/PostalFormChecks.exe')
v=Draft202012Validator(json.loads(Path('templates/cpform.schema.json').read_text(encoding='utf8')))
issues=[]
for x in sorted(Path('atlas').glob('*.cpform')):
 if '--ids' in sys.argv and x.stem not in sys.argv[sys.argv.index('--ids')+1:]:continue
 j=json.loads(x.read_text(encoding='utf8'))
 folder=Path('out/hdqa')/x.stem
 folder.mkdir(parents=True,exist_ok=True)
 key=hashlib.sha256(x.read_bytes()+str(native.stat().st_mtime).encode()).hexdigest()
 stamp=folder/'stamp'
 if '--fresh' not in sys.argv and stamp.exists() and stamp.read_text()==key:continue
 try:
  v.validate(j)
  for field_id,title in j['fields'].items():
   if ' mm' in title or not any('一'<=ch<='鿿' for ch in title):
    raise ValueError((field_id,title))
  vals=sample(j)
  if x.stem=="123":vals.update(previous_number="0123",cn65_count="18")
  for side in [j]+([j['back']] if 'back' in j else []):
   verify_svg(side,j,x,int(side is not j))
   for node in side['fill_layer']:
    if node.get('encoding')=='s10':vals[node['field']]='RR00000901CN'
    if node.get('encoding')=='domestic13':vals[node['field']]='7000388454303'
    if node['type']=='datamatrix':vals[node['field']]='POSTGLASS-S28-001'
    rule=node.get('postal_rule')
    if rule:
     vals[node['field']]={'s10':'RR00000901CN','cn04-s10':'RR00000901CN','insured':'VV00000901CN','s8':'CNBJSAUSNYCAAA160001','s9':'CNBJSAUSNYCAAA160001001100010','letter':'XA1234567811','print':'SA1234567811','plain':'7000388454303','parcel':'9512345678901','appointment':'8812345678901','ems':'1112345678901','pb10':'1234567890'}[rule]
  values=folder/'values.json'
  values.write_text(json.dumps(vals),encoding='utf8')
  subprocess.run([native,'--three-modes',x,values,folder],check=True)
  for prefix,side in [('',j)]+([('back-',j['back'])] if 'back' in j else []):
   b,o,c=[np.asarray(Image.open(folder/(prefix+mode+'.png')).convert('L'))<145 for mode in ('blank','overlay','full')]
   # Exact stock RGB is substrate, not ink (CN07 orange has luminance 138).
   paper=side.get('preview_paper_rgb',j['standard'].get('preview_paper_rgb'))
   if paper is not None:
    stock=tuple(bytes.fromhex('%06x'%paper))
    if Image.new('RGB',(1,1),stock).convert('L').getpixel((0,0))<145:
     pixels=np.asarray(Image.open(folder/(prefix+'blank.png')).convert('RGB'))
     b &= np.any(pixels!=stock,axis=2)
   assert (b.any() or x.stem=='017') and c.any()
   if j['standard']['print_policy']=='all' and not (prefix and j['standard'].get('reference_back')):
    assert side['fill_layer'] and o.any(), 'missing visible overlay'
   for node in side['fill_layer']:
    a,t,w,h=node['box']
    r=np.s_[round(t*300/25.4):round((t+h)*300/25.4),round(a*300/25.4):round((a+w)*300/25.4)]
    if node['field'] in ('local_note','back_note'):
     base=np.asarray(Image.open(folder/(prefix+'blank.png')).convert('L'))[r]
     merged=np.asarray(Image.open(folder/(prefix+'full.png')).convert('L'))[r]
     assert np.ptp(base)<=8 and np.max(np.abs(base.astype(int)-merged))>30, 'annotation is not visible on a flat area'
     continue
    if not o[r].any() or (o[r]&b[r]).sum()>3:raise ValueError((prefix,node['field'],int((o[r]&b[r]).sum())))
  stamp.write_text(key)
 except Exception as e:
  print(x.stem,str(e)[:100],flush=True)
  issues.append(x.stem)
print('failed',issues)
sys.exit(bool(issues))
