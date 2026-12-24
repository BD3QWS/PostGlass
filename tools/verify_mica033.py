"""Run PostGlass --mica-check from out/qa033 on the actual Windows desktop before this check."""
from pathlib import Path
import json,collections,zipfile
from PIL import Image,ImageDraw,ImageFont
import numpy as np,pymupdf
p=Path('out/qa033')
tabs=[line.split('\t') for line in (p/'mica.tsv').read_text().splitlines()]
assert len(tabs)==len(set(t[0] for t in tabs))==48
screens={};dialogs=0;controls=collections.Counter();weak=[]
for key,dpi,mica,style,extended,x,y,w,h,bleed in tabs:
 assert int(mica)==2 and int(bleed)==0,key
 if int(style,16):
  assert int(style,16)&0xc0000000==0x80000000 and int(extended,16)&0x80020==0,key
  dialogs+=1
 screens[key]=Image.open(p/(key+'.png')).convert('RGB')
assert dialogs==40
for line in (p/'controls.tsv').read_text().splitlines():
 key,kind,id,enabled,*rect=line.split('\t')
 l,t,r,b=map(int,rect)
 if kind=='ComboBox':r-=30
 if kind=='ListBox':b=t+29
 patch=screens[key].crop((l+4,t+3,r-4,b-3)).convert('L')
 vals=np.asarray(patch).astype('int16')
 contrast=np.abs(vals-np.median(vals))
 if (contrast>23).sum()<6:weak.append((key,kind,id,enabled,int(contrast.max())))
 controls[kind]+=1
print(controls,weak)
assert not weak and set(controls)=={'Button','Edit','ListBox','ComboBox','Static'}
assert controls['ListBox']>=4
patches=Image.new('RGB',(1300,480),'#dddddd')
for j,theme in enumerate(['light','dark']):
 for tag,y,bounds in [('fill',0,(630,260,1280,390)),('fill',132,(640,556,1290,652)),('fill',230,(629,753,1279,862)),('history',342,(390,326,1040,456))]:
  patches.paste(screens[theme+'-'+tag].crop(bounds),(650*j,y))
patches.save(p/'controls-1x.png')
report=dict(mica=2,dpi=int(dpi),screen_captures=len(tabs),owned_popups=dialogs,underlay_response_pixels=sum(int(t[-1]) for t in tabs),captions=dict(controls),weak=weak)
(p/'report.json').write_text(json.dumps(report,indent=2))
labels=dict(library='面单库',search='实时搜索',workbench='工作台',fill='填写单据',stamp='日戳',studio='自定义印章',export='导出菜单',print='打印预览',layout='纸张与拼版',calibration='打印校准',history='历史记录',scan='扫描标定',binding='绑定字段',extra='补填',measure='实测尺寸',confirm='确认卡片')
pdf=pymupdf
font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',24)
def grid(data,cols,sz,file):
 w,h=sz
 m=Image.new('RGB',(w*cols,(h+54)*((len(data)+cols-1)//cols)),'#eff2f5')
 draw=ImageDraw.Draw(m)
 for i,(label,img) in enumerate(data):
  x=i%cols*w;y=i//cols*(h+54)
  draw.text((x+15,y+9),label,font=font,fill='#16372e')
  draw.rectangle((x+5,y+48,x+w-5,y+h+48),fill='white')
  img=img.convert('RGB');img=img.resize((round(img.width*min((w-24)/img.width,(h-20)/img.height)),round(img.height*min((w-24)/img.width,(h-20)/img.height))),Image.Resampling.LANCZOS)
  m.paste(img,(x+(w-img.width)//2,y+48+(h-img.height)//2))
 m.save(p/file)
pairs=[];checks=[];dims=[]
for suffix,i,num in [('ce2800bb',14,3),('a78a3748',7,7)]:
 with pdf.open(next(Path.home().glob('.gemini/antigravity/brain/1b0db*/.user_uploaded/*'+suffix+'.pdf'))) as src:
  for item in src[i-1].get_image_info()[:num]:
   r=pdf.Rect(item['bbox']);dims.append([r.width*25.4/72,r.height*25.4/72])
names='楼兰故城 大雁塔 高台民屋 国家考古遗址公园 杂交水稻培育成功五十周年 龙腾贺岁 中国现代文学家 中山大学建校一百周年 中国2024亚洲国际集邮展览 台湾光复纪念日'.split()
for i,t in enumerate(names):
 ref=Image.open(p/f'ref{i}.png').convert('RGB')
 with pdf.open(p/f'official{i}.pdf') as d:
  page=d[0];assert not page.get_images() and page.get_drawings()
  px=page.get_pixmap(dpi=600);im=Image.frombytes('RGB',(px.width,px.height),px.samples)
  a=np.array(ref)[:,:,1]<155;b=np.array(im.resize(ref.size,Image.Resampling.LANCZOS))[:,:,1]<155
  iou=float((a&b).sum()/(a|b).sum())
  error=max(abs(page.rect.width*25.4/72-dims[i][0]),abs(page.rect.height*25.4/72-dims[i][1]))
  assert error<.01 and iou>.8
  checks.append(dict(name=t,reference_mm=dims[i],max_error_mm=error,images=0,source_pixels=ref.size,output_mm=[round(v*25.4/72,3) for v in (page.rect.width,page.rect.height)],normalized_iou=iou))
  pairs.extend([('原稿 · '+t,ref),('软件输出 · 600 DPI',im)])
print([round(a['normalized_iou'],3) for a in checks])
(p/'official.json').write_text(json.dumps(checks,indent=2,ensure_ascii=False),'utf8')
grid(pairs,4,(552,525),'official.png')
photos=[('原始全景 · joiseyshowaa',Image.open(p/'building.jpg'))]+[(t,Image.open(p/f'photo{i}.png')) for i,t in enumerate(['主体勾线','高反差黑白','雕版网点','铜版雕线','内圆 · 60%','内圆 · 100%','内圆 · 160%'])]
grid(photos,4,(570,540),'photo-proof.png')
(p/'photo-credit.txt').write_text('Neuschwanstein Castle panorama by joiseyshowaa. Source https://commons.wikimedia.org/wiki/File:Neuschwanstein_Castle_panorama.jpg \nPhoto and derived samples (cropping, monochrome, engraving and stamp layout) CC BY-SA 2.0 https://creativecommons.org/licenses/by-sa/2.0/','utf8')
assert (p/'before.pdf').read_bytes()==(p/'after.pdf').read_bytes()
book=pymupdf.open();toc=[]
grid=Image.new('RGB',(1600,6*528),'#ecf0f3');draw=ImageDraw.Draw(grid)
font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',22)
for i,tag in enumerate(['fill','studio','history','layout','export','calibration']+[k for k in labels if k not in ('fill','studio','history','layout','export','calibration')]):
 for j,theme in enumerate(['light','dark']):
  key=theme+'-'+tag;im=screens[key]
  title=labels[tag]+' · '+('深色' if j else '浅色')
  page=book.new_page(width=im.width/2,height=im.height/2)
  page.insert_image(page.rect,filename=str(p/(key+'.png')))
  toc.append([1,title,len(book)])
  if i<6:
   grid.paste(im.resize((780,480),Image.Resampling.LANCZOS),(10+800*j,528*i+42))
   draw.text((16+j*800,6+528*i),title,font=font,fill='#13463a')
grid.save(p/'overview.png')
for stem,t in [('stamp-default-preview','日戳预览'),('you2102-compare','邮 2102'),('hd290-clean','怀化老版与业务副戳'),('counter-print-proof','柜台机打'),('controls-1x','桌面像素原大局部'),('official','官方原稿与软件输出'),('photo-proof','照片制戳'),('arc-proof','日戳压力测试'),('design-proof','自绘印章')]:
 file=p/(stem+'.png')
 with Image.open(file) as im:page=book.new_page(width=im.width/2,height=im.height/2)
 page.insert_image(page.rect,filename=str(file))
 toc.append([1,t,len(book)])
page=book.new_page();page.insert_textbox(pymupdf.Rect(24,40,550,780),(p/'photo-credit.txt').read_text('utf8'),fontsize=12)
book.set_toc(toc);book.save(p/'PostGlass-0.9.33-Mica.pdf',deflate=True,garbage=4)
with zipfile.ZipFile(p/'PostGlass-0.9.33-QA.zip','w',8) as z:
 for f in [p/(k+'.png') for k in screens]+[p/'overview.png',p/'controls-1x.png',p/'photo-credit.txt',p/'official.png',p/'photo-proof.png',p/'design-proof.png',p/'arc-proof.png',p/'PostGlass-0.9.33-Mica.pdf',*p.glob('*.tsv'),*p.glob('*.json'),*p.glob('*.pdf'),p/'regress.log',p/'interaction.log',p/'check.png',p/'release-notes.txt',p/'decodes.log',*p.glob('ocr-check-*.png'),p/'stamp-default-preview.png',p/'you2102-compare.png',p/'hd290-clean.png',p/'counter-print-proof.png']:
  if f.exists() and f.name not in z.namelist():z.write(f,f.name)
 for f in (p/'interaction').glob('*.png'):
  if f.name.startswith(('light-','dark-')):z.write(f,'interaction/'+f.name)
