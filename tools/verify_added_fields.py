from pathlib import Path
import json,shutil
from verify_vector_forms import sample
base=Path('out/qa012')
for name in ['templates','atlas','values','personal']:(base/name).mkdir(parents=True,exist_ok=True)
shutil.copy2('out/phase6-x64/PostalLabelStudio.exe',base)
lookup={}
total=0
for p in list(Path('templates').rglob('*.cpform'))+sorted(Path('atlas').glob('*.cpform')):
 f=json.loads(p.read_bytes());old=json.loads((Path('D:/PostalLabelStudio')/p).read_bytes())
 def layers(x):return [x['fill_layer'],x.get('back',{}).get('fill_layer',[])]
 if layers(f)==layers(old) and f['fields']==old['fields']:continue
 assert f['blank_layer']==old['blank_layer'] and f.get('back',{}).get('blank_layer')==old.get('back',{}).get('blank_layer')
 total+=sum(map(len,layers(f)))-sum(map(len,layers(old)))
 k=f['id']
 shutil.copy2(p,base/p.parts[0]/p.name)
 lookup[k]=str(p.resolve())
 (base/'values'/f'{k}.json').write_text(json.dumps(sample(f),ensure_ascii=False),'utf8')
print(len(lookup),total,list(lookup))
(base/'manifest.json').write_text(json.dumps(lookup,ensure_ascii=False),'utf8')
