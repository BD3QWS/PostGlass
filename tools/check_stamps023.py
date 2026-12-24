from pathlib import Path
import pymupdf as pdf, numpy as np, shutil, csv
from PIL import Image
root=Path("out/test23")
source=max(root.glob("PostGlass-PDF-*/stamps.pdf"),key=lambda x:x.stat().st_mtime)
doc=pdf.open(source)
assert len(doc)==6
individual=pdf.open(source.with_name('individual.pdf'))
assert len(individual)==27
shutil.copyfile(source.with_name('individual.pdf'),root/'individual.pdf')
names="普通收寄 普通投递 国际邮件互换局 临时邮局 水波纹 邮资机日期戳 义务兵免费信件 欠资应收 空运水陆路 保价 船上交寄 进口欠资 楼兰故城 大雁塔 高台民屋 国家考古遗址公园 台湾光复纪念日 呼和浩特·蒙文 北京学院路 山东泗水泉林 北京互换局 北京水鼠峪 北京封发 合肥转运 航空戳 蓝底航空签 收件人总付邮费".split()
rows={}
for l in source.with_name("result.txt").read_text("utf8").splitlines():
 if not l.startswith("stamp "):continue
 _,i,m,x,y,w,h=l.split()
 i,m=int(i),int(m)
 x,y,w,h=map(float,(x,y,w,h))
 rect=pdf.Rect(x+105,y,x+w+105,y+h)*pdf.Matrix(72/25.4,72/25.4)
 rows[i,m]=(2*(i//9)+m,rect,w,h)
assert len(rows)==54
book=pdf.open()
toc=[]
report=[]
for i,name in enumerate(names):
 p=book.new_page(width=960,height=525)
 toc.append([1,name,i+1])
 def label(x,y,t,s=14):
  p.insert_text((x,y),t,fontsize=s,fontname='china-s',color=(1,1,1) if y==38 else (.03,.23,.22))
 p.draw_rect(pdf.Rect(0,0,960,54),fill=(.025,.22,.22),color=None)
 p.draw_line((480,80),(480,454),color=(.81,.86,.85),width=.8)
 p.insert_text((780,34),'POSTGLASS    /    0.9.23',fontsize=12,color=(.93,.98,.96))
 label(25,38,f'{i+1:02}    {name}',21)
 pair=[]
 for m in range(2):
  j,r,w,h=rows[i,m]
  left=24+464*m
  label(left,83,'换字后' if m else '默认样式')
  center=158+104*m
  rect=pdf.Rect(center-w/2,148.5-h/2,center+w/2,148.5+h/2)*pdf.Matrix(72/25.4,72/25.4)
  clip=rect+(-4,-4,4,4)
  p.show_pdf_page(pdf.Rect(left,98,left+444,450),individual,i,clip=clip)
  pix=individual[i].get_pixmap(dpi=600,clip=clip)
  ref=doc[j].get_pixmap(dpi=600,clip=r+(-4,-4,4,4),colorspace=pdf.csGRAY)
  ink=(np.frombuffer(ref.samples,'uint8')<210).sum()
  assert ink>500
  pair.append(np.frombuffer(pix.samples,dtype='uint8').reshape(pix.height,pix.width,3))
  assert (pair[-1]<210).sum()>500
  mask=pair[-1].min(axis=2)<210
  coverage=mask.sum()/ink
  assert .90<coverage<1.1,(name,coverage)
  assert not mask[:10].any() and not mask[-10:].any() and not mask[:,:10].any() and not mask[:,-10:].any()
  if i==17:pix.save(root/f'mong{m}.png')
 height=min(x.shape[0] for x in pair)
 width=min(x.shape[1] for x in pair)
 pair=[x[:height,:width] for x in pair]
 diff=(pair[0]!=pair[1]).any(axis=2).sum()
 assert diff>100
 label(27,493,f'排版范围  {w:g} × {h:g} mm      Microsoft Print to PDF     实寸稿第 {i+1} 页      放大对照，非实寸打印稿',12)
 report.append([i+1,name,w,h,j,j+1,diff])
 a=Image.fromarray(np.hstack(pair));a.thumbnail((560,210));a.save(root/f'{i}.png')
for i in range(0,27,6):
 im=Image.new("RGB",(1120,630),"#f4f4f4")
 for k in range(min(6,27-i)):im.paste(Image.open(root/f'{i+k}.png'),(560*(k%2),210*(k//2)))
 im.save(root/f'view{i}.png')
book.set_toc(toc)
book.save(root/'PostGlass-0.9.23-stamps.pdf',garbage=4,deflate=True)
with (root/'checks.csv').open('w',encoding='utf-8-sig',newline='') as f:
 writer=csv.writer(f);writer.writerow(['序号','印章','宽mm','高mm','默认页','换字页','600dpi差异像素']);writer.writerows(report)
shutil.copyfile(source,root/'actual.pdf')
with pdf.open(root/'PostGlass-0.9.23-stamps.pdf') as d:
 assert len(d)==len(d.get_toc())==27
 d[17].get_pixmap(matrix=pdf.Matrix(.8,.8)).save(root/'sample.png')
print(len(report),source)

