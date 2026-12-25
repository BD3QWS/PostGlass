from pathlib import Path
import pymupdf as pdf
from PIL import Image,ImageDraw,ImageFont
import json,zipfile,numpy as np
p=Path('out/qa031')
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
mouse=[]
for key,label in zip('baseline erase keep undo pan zoom rotate'.split(),'原图 擦除 沿原路径保留 撤销 平移 缩放140% 旋转20°'.split()):
 for theme,t in [('light','浅色'),('dark','深色')]:
  im=Image.open(p/'interaction'/f'{theme}-{key}.png')
  w,h=im.size
  mouse.append((t+' · '+label,im.crop((round(.52*w),round(.17*h),round(.86*w),round(.72*h)))))
grid(mouse,4,(460,440),'mouse-proof.png')
book=pdf.open();toc=[];files=[]
for f,t in [('official','官方原图与矢量输出'),('photo-proof','照片制戳与缩放'),('mouse-proof','画笔与画布交互'),('arc-proof','日戳防撞'),('design-proof','自绘导入')]+[(v+'-'+k,b+' · '+a) for k,a in zip('library search workbench fill studio stamp history layout print export'.split(),'面单库 搜索 工作台 填单 制戳 日戳 历史 拼版 打印 导出'.split()) for v,b in [('light','浅色'),('dark','深色')]]:
 toc.append([1,t,len(book)+1]);file=p/(f+'.png');files.append(file)
 with Image.open(file) as im:
  page=book.new_page(width=im.width*.5,height=im.height*.5)
  page.insert_image(page.rect,filename=str(file))
page=book.new_page();page.insert_textbox(pdf.Rect(32,40,550,760),(p/'photo-credit.txt').read_text('utf8'),fontsize=12)
for i,t in enumerate(names):
 file=p/f'official{i}.pdf';files.append(file);toc.append([1,t,len(book)+1])
 with pdf.open(file) as d:book.insert_pdf(d)
book.set_toc(toc);o=p/'PostGlass-0.9.31-QA.pdf';book.save(o,garbage=3,deflate=True);book.close()
with zipfile.ZipFile(p/'PostGlass-0.9.31-QA.zip','w',8) as z:
 for f in files+[o,p/'photo-credit.txt',p/'full.log',p/'regress.log',p/'before.pdf',p/'after.pdf',p/'checks.csv',p/'PostGlass-0.9.31-stamps.pdf',*p.glob('*.json'),*p.glob('arc-*.svg')]:
  z.write(f,f.name)
