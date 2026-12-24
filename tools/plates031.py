from pathlib import Path
import io,json,re,cv2,numpy as np,pymupdf
from PIL import Image
out=Path('out/qa031');out.mkdir(exist_ok=True)
def emit(name,lines):
 Path('src/'+name+'.inc').write_text('\n'.join(lines)+'\n','utf8')
layers=[];dimensions=[]
for suffix,page,count in [('ce2800bb',14,3),('a78a3748',7,7)]:
 doc=pymupdf.open(next(Path.home().glob('.gemini/antigravity/brain/1b0db*/.user_uploaded/*'+suffix+'.pdf')))
 for im in doc[page-1].get_image_info(xrefs=True)[:count]:
  n=len(layers)
  box=pymupdf.Rect(im['bbox'])
  dimensions.append('{%.6ff,%.6ff},'%(box.width*25.4/72,box.height*25.4/72))
  rgb=Image.open(io.BytesIO(doc.extract_image(im['xref'])['image'])).convert('RGB')
  rgb.save(out/f'ref{n}.png')
  a=np.array(rgb)[:,:,1];h,w=a.shape
  b=cv2.resize(a,None,fx=4,fy=4,interpolation=cv2.INTER_CUBIC)
  cs,_=cv2.findContours((b<155).astype('uint8'),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
  parts=[[],[],[],[]]
  for c in cs:
   if cv2.contourArea(c)<4:continue
   pts=cv2.approxPolyDP(c,1.05,True).reshape(-1,2)
   x,y=(pts.min(0)+pts.max(0))/[8*w,8*h]
   k=0
   if n in (0,2):
    if y<.225:k=1
    elif y<.36:k=2
    elif y>.805 or n==0 and y>.775 and x<.36:k=3
    if n==2 and ((x-.5)**2+(y-.5)**2)>.211:k=0
   if n==1:
    if y<.126 and .15<x<.46:k=1
    elif x<.112 and .12<y<.63:k=2
    elif x>.875 and .12<y<.64:k=3
   if n in (3,9) and .105<((x-.5)**2+(y-.5)**2)<.223:
    k=1 if y<.5 else 2 if x<.63 else 3
   if n in (3,9) and y<.13:k=1
   if n in (3,9) and y>.88:k=2 if x<.65 else 3
   if len(pts)>2:parts[k].append('M'+' '.join('%d %d'%tuple(p) for p in pts)+'Z')
  col='#ce1728' if n==9 else '#111111'
  row=[]
  for group in parts:
   svg=f'<svg width="{w*4}" height="{h*4}" viewBox="0 0 {w*4} {h*4}"><path fill-rule="evenodd" fill="{col}" d="{"".join(group) or "M0 0"}"/></svg>'
   row.append(' '.join('R"pg('+svg[i:i+12000]+')pg"' for i in range(0,len(svg),12000))+',')
  layers.append('{'+''.join(row)+'},')
emit('official031',layers)
emit('official_size031',dimensions)
rows=[]
for f in sorted(Path('atlas').glob('*.cpform')):
 a=json.loads(f.read_text('utf8'));s=a['name'];name=s.split('·')[0].strip()
 if len(name)<5 and '·' in s:name+=' '+s.split('·')[1].strip()
 m=re.search(r'(邮特|邮发|邮|汇兑|汇统|PB\s*汇|其|CN|CP|电)\s*(\d{1,4})(T|bis| *[甲乙丙丁戊己庚辛壬癸])?',name)
 k,num,suf=m.groups('') if m else ('','0','')
 suf=suf.strip();k=k.replace('PB汇','PB 汇')
 code=' '.join(filter(None,[k,num,suf])) if m else ('S28' if 'S28' in s else '—')
 if m:name=name.replace(m[0],'')
 name=re.sub(r'UPU|\[\]|[（(][^）)]*(?:mm|纸|正面|背面|印色)[^）)]*[）)]|(?:正面|背面)$','',name).strip(' ·[]-')
 name=re.sub(r'\s+',' ',name) or s.split('·')[0]
 name=re.sub(r'[（(][^）)]*(?:mm|×|纸色).*?$','',name).strip()
 name=re.sub(r'^(?:\(普包\)|\(快包\)|平信条码|图\s*\d+\s*)\s*','',name)
 name=re.sub(r'^(?:/ *)?(?:CN|CP) *\d+\s*|[（(][^()（）]*(?:条码：|色：|纸|A4|现行|印刷)[^()（）]*[）)]|国际/台港澳单证|\d+×\d+\s*mm','',name).strip() or name
 if f.stem=='017':code='平信'
 if f.stem in ('098','099','100'):code='S28'
 if f.stem in ('196','197'):code='邮 2608';k='邮';num='2608';name='中国邮政国际退回签'
 if f.stem=='048':code='邮 2107';k='邮';num='2107';name=name.replace('(邮 2107)','').strip()
 if f.stem in ['198','199','200','201','202']:name+=' · 第'+'一二三四五'[int(f.stem)-198]+'联'
 purpose=re.search('作用[：:]([^·]+)',s)
 year=re.search(r'(19\d\d|20[012]\d)',s)
 n=int(num);g=a.get('catalog',{}).get('group')
 if f.stem in ('196','197'):b=4
 elif g=='historical' or '年代' in s:b=12;n=int(year[0]) if year else 1950 if '50年代' in s else 9999
 elif '双语' in s or '地方特色' in s:b=11
 elif k=='邮发':b=9
 elif k=='邮' and n==5003:b=10
 elif k in ('汇兑','PB 汇','汇统','其'):b=8;n+=['汇兑','PB 汇','汇统','其'].index(k)*10000
 elif code=='S28' or 'S28' in s:b=7
 elif k=='CN':b=5
 elif k=='CP':b=6
 elif g=='international' or 2100<=n<=2699:b=4;n=n or 9999
 elif k=='邮特' or n in (1101,1103,1106) or code=='平信' or '平信' in name:b=0
 elif 1112<=n<=1131 or n==1222:b=1
 elif 1400<=n<=1616:b=2
 elif g=='special':b=11
 else:b=3;n=n or 9999
 rank=' 甲乙丙丁戊己庚辛壬癸'.find(suf) if suf else 0
 rows.append('{%s,%d,%d,%s},'%(json.dumps(a['id']),b,n*20+max(0,rank),','.join('L'+json.dumps(x,ensure_ascii=False) for x in (code,name,purpose[1].strip() if purpose else ''))))
emit('catalog031',rows)
