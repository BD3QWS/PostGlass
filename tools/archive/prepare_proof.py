from pathlib import Path
import json,shutil,sys
from verify_vector_forms import sample
base=Path(sys.argv[1])
for name in ['templates','atlas','values','personal']:(base/name).mkdir(parents=True,exist_ok=True)
shutil.copy2('out/phase6-x64/PostalLabelStudio.exe',base)
lookup={}
for p in sorted(Path('atlas').glob('*.cpform'))+list(Path('templates').rglob('*.cpform')):
 f=json.loads(p.read_bytes());k=f['id']
 if f.get('standard',{}).get('print_policy','all')!='all':continue
 if sys.argv[2]=='old' and p.parent.name=='atlas' and int(p.stem)>224:continue
 if sys.argv[2]=='new' and (p.parent.name!='atlas' or int(p.stem)<=224):continue
 if sys.argv[2]=='retry' and k not in sys.argv[3:]:continue
 shutil.copy2(p,base/p.parts[0]/p.name)
 lookup[k]=str(p.resolve())
 vals=sample(f)
 for side in (f,f.get('back',{})):
  for n in side.get('fill_layer',[]):
   if n.get('encoding')=='s10':vals[n['field']]='RR00000901CN'
   if n.get('encoding')=='domestic13':vals[n['field']]='7000388454303'
   if n['field'].startswith('p') and n['field'][1:4].isdigit() and n['type']=='field' and n['box'][2]<7:vals[n['field']]='1'
 from fields020 import SAMPLES
 for side in (f,f.get('back',{})):
  for n in side.get('fill_layer',[]):
   if 'postal_rule' in n:vals[n['field']]=SAMPLES[n['postal_rule']]
 (base/'values'/f'{k}.json').write_text(json.dumps(vals,ensure_ascii=False),'utf8')
print(len(lookup))
(base/'manifest.json').write_text(json.dumps(lookup,ensure_ascii=False),'utf8')
