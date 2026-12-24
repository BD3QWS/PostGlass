from pathlib import Path
import base64,re,json,collections
import pymupdf as pdf,numpy as np,zxingcpp,jsonschema
from PIL import Image, ImageDraw, ImageFont
p=Path('out/qa033')
def page(name):
 doc=pdf.open(p/(name+'.pdf'));assert len(doc)==1 and not doc[0].get_images()
 px=doc[0].get_pixmap(dpi=300)
 return Image.frombytes('RGB',(px.width,px.height),px.samples)
def grid(name,items,w,h,cols):
 out=Image.new('RGB',((w+32)*cols,(h+90)*((len(items)+cols-1)//cols)),'#e8efef')
 draw=ImageDraw.Draw(out)
 for i,(label,img) in enumerate(items):
  im=page(img) if isinstance(img,str) else img.copy()
  x=i%cols*(w+32)+16;y=i//cols*(h+90)
  draw.text((x,y+14),label,font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',29),fill='#10382f')
  im.thumbnail((w,h),Image.Resampling.LANCZOS)
  out.paste(im,(x+(w-im.width)//2,y+64+(h-im.height)//2))
 out.save(p/(name+'.png'))
proof={}
for theme in ('light','dark'):
 for key in ['first','switch1','switch2','switch3','switch5','switch13','switch4','placeholder']:
  n=theme+'-'+key;im=Image.open(p/(n+'.png')).convert('RGB')
  a=np.asarray(im.crop((963,200,1608,867))).astype(float)
  count=int((np.abs(a-a[0,0]).max(2)>65).sum())
  assert count>3200,(n,count)
  proof[n]=count
grid('stamp-default-preview',[('首次打开 · 无输入',Image.open(p/'light-first.png')),('楼兰故城 → 临时邮局',Image.open(p/'light-switch4.png')),('清空区划及机构 · 示意预览',Image.open(p/'light-placeholder.png')),('深色 · 临时邮局',Image.open(p/'dark-switch4.png'))],1550,965,2)
grid('you2102-compare',[('新版绿墨 · 正面','248-blank'),('新版绿墨 · 背面','248-back'),('机打 · 校验位修正为 0','248-full'),('老版黑墨 · 正面','317-blank'),('老版黑墨 · 背面','317-back'),('微偏 · 星号','248-star')],1010,1616,3)
blue=page('290-blank');draw=ImageDraw.Draw(blue,'RGBA')
for n in json.loads(Path('atlas/290.cpform').read_bytes())['fill_layer']:
 x,y,w,h=n['box'];draw.rectangle([round(z*300/25.4) for z in (x,y,x+w,y+h)],fill=(0,130,230,30),outline=(0,120,190,220),width=3)
grid('hd290-clean',[('清除后 · 空白原件','290-blank'),('字段范围 · 门牌整行 118 mm',blue),('独立图层 · 信函与盲人邮件','290-full'),('业务副戳 · 六款三色示例','290-all')],1450,1020,2)
grid('counter-print-proof',[('邮 1101 甲 · 预印底单','018-full'),('邮 1101 · 热敏卷纸','318-full'),('邮 1106 甲 · 二联','026-full'),('邮 2102 · 仅机打油墨','248-overlay'),('汇兑 · 测试数据','188-full'),('邮 1106 · 热敏收据','320-full')],1180,1120,3)
codes={}
for k in ['018','020','022','248','317','318','319','320']:
 for mode in ('overlay','full'):
  key=k+'-'+mode;v=[s.text for s in zxingcpp.read_barcodes(np.asarray(page(key)))]
  print(key,v)
  assert v and (k not in ('318','320') or len(v)>=2),key
  if k in ('248','317'):assert 'RD893919020CN' in v
  codes[key]=v
index=json.loads(Path('out/compiled26/catalog-index.json').read_bytes())
schema=jsonschema.Draft202012Validator(json.loads(Path('templates/cpform.schema.json').read_bytes()))
summary={};terms='已验视 航空 挂号 样本 盲人邮件 Mail for the Blind'.split(' ')
for folder in ('atlas','templates'):
 for f in Path(folder).rglob('*.cpform'):
  d=json.loads(f.read_bytes())
  if d['id'] in ('hd-290','hd-319') or 'counter' in d:schema.validate(d)
  for face,side in [('front',d),('back',d.get('back',{}))]:
   if not side:continue
   s=base64.b64decode(side['blank_layer']['content']).decode('utf8')
   if d['id']=='hd-290':assert '#475569' not in s
   summary[d['id']+'/'+face]={'literal':[t for t in terms if t in s],'paths':s.count('<path'),'gray_blue_paths':s.count('#475569')}
(p/'stock-scan.json').write_text(json.dumps(summary,ensure_ascii=False,indent=1),'utf8')
(p/'counter-report.json').write_text(json.dumps(dict(previews=proof,codes=codes,stock=len(index),faces=len(summary),limits='Literal and pigment scan only. Outlined glyphs require visual review. Counter layouts are not device calibrated.'),indent=2),'utf8')
