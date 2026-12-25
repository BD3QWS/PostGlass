from pathlib import Path
import re,json
from PIL import Image,ImageDraw
p=Path('out/qa033')
files=sorted((p/'ocr').glob('*.txt'))
ids={m['id']:m.get('standard',{}).get('print_policy','all') for m,_,_ in json.loads(Path('out/compiled26/catalog-index.json').read_bytes())}
rows={}
candidates=[]
for f in files:
 key=f.name.split('.')[0];status=ids[key[:-1]]
 text=''.join(f.read_text('utf8').split())
 hits=re.findall(r'已验视|航空|挂号|样本|示例|样张|盲人邮件|MailfortheBlind|[0-9]{10,}|[A-Z]{2}\d{9}[A-Z]{2}',text,re.I)
 rows[key]=dict(print_policy=status,characters=len(text),hits=hits)
 if status=='all' and (hits or not text):candidates.append(f)
assert len(rows)==325
(p/'ocr-report.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),'utf8')
for j in range(0,len(candidates),20):
 sheet=Image.new('RGB',(1400,1072),'#dfe7e7');draw=ImageDraw.Draw(sheet)
 for i,f in enumerate(candidates[j:j+20]):
  a=Image.open(f.with_suffix(''));a.thumbnail((268,232))
  x=i%5*280;y=i//5*268
  sheet.paste(a,(x,y));draw.text((x,y+233),f.name[:-8],fill='#143c3b')
 sheet.save(p/f'ocr-check-{j//20}.png')
print(len(rows),len(candidates))
