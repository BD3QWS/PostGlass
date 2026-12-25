import os,json,shutil
from pathlib import Path
from verify_vector_forms import sample
base=Path('out/catalogQA')
for sub in ['personal','values']:(base/sub).mkdir(parents=True,exist_ok=True)
for p in (Path(os.environ['LOCALAPPDATA'])/'PostalLabelStudio/Data/Templates').glob('*.cpform'):shutil.copy2(p,base/'personal')
manifest={}
for folder in [Path('templates'),Path('atlas'),base/'personal']:
 for p in folder.rglob('*.cpform'):
  f=json.loads(p.read_bytes())
  k=f['id']
  if not f['fill_layer']:continue
  assert k not in manifest
  manifest[k]=str(p.resolve())
  (base/'values'/f'{k}.json').write_text(json.dumps(sample(f),ensure_ascii=False),'utf8')
print(len(manifest))
(base/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False),'utf8')
