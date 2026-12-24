from pathlib import Path
import pymupdf as pdf,json
from import_208 import idx
d=pdf.open('docs/postal_hd_remaster_truescale_1to1.pdf')
F={idx(o):json.loads(Path(f'atlas/{idx(o):03}.cpform').read_bytes()) for o in range(1,317)}
P={idx(o):d[o+6] for o in range(1,317)}

out=Path('out/qa018')
import csv,math
report=json.loads((out/'candidates.json').read_bytes())
doc=pdf.open();toc=[];stats=[]
with (out/'bindings.csv').open('w',encoding='utf-8-sig',newline='') as stream:
 writer=csv.writer(stream)
 writer.writerow(['版面','实寸页','序号','输入框名称','字段ID','类型','左mm','上mm','宽mm','高mm'])
 for key in report:
  i=int(key);f=F[i];p=P[i];w,h=f['paper'].values()
  nodes=[n for n in f['fill_layer'] if n['field'] not in ('back_note','local_note')]
  old=json.loads((Path('out/run18a/atlas')/f'{i:03}.cpform').read_bytes())
  status='固定图样或说明，无业务字段' if not nodes else '本版已修订' if old!=f else '沿用原有字段'
  stats.append([i,p.number+1,status,len(nodes),len(set(n['field'] for n in nodes)),len(old['fill_layer'])])
  s= max(6,min(14,1260/max(w,h)))
  width=max(690,w*s);height=max(560,h*s)
  count=int((height-26)/14)
  page=doc.new_page(width=width+max(1,math.ceil(len(nodes)/count))*225+65,height=height+112)
  title=f"{f['id']}   {f['name']}   |   P{p.number+1}   {w:g} × {h:g} mm"
  toc.append([1,title,len(doc)])
  page.insert_text((20,28),title,fontname='china-s',fontsize=min(15,(page.rect.width-48)/len(title)),color=(0,.25,.22))
  page.insert_text((20,53),f'{status}    蓝框为输入位置，右侧对应中文字段。相同字段可在多处同步打印。',fontname='china-s',fontsize=11)
  clip=pdf.Rect(0,0,w,h)*pdf.Matrix(72/25.4,72/25.4)
  if i in (35,36):clip=pdf.Rect(12,14,220,116)*pdf.Matrix(72/25.4,72/25.4)
  page.show_pdf_page(pdf.Rect(20,75,20+w*s,75+h*s),d,p.number,clip=clip,keep_proportion=False)
  shape=page.new_shape()
  for j,n in enumerate(nodes,1):
   x,y,a,b=n['box'];field=n['field'];label=f['fields'][field]
   writer.writerow([i,p.number+1,j,label,field,n['type'],x,y,a,b])
   box=pdf.Rect(20+x*s,75+y*s,20+(x+a)*s,75+(y+b)*s)
   shape.draw_rect(box);shape.finish(color=(0,.34,.74),fill=(0,.62,1),fill_opacity=.15,width=.6)
   font=min(10,box.width/(1+len(str(j)))*1.5,box.height*.66)
   shape.insert_text((box.x0+.5,box.y0+font),str(j),fontsize=font,color=(0,.22,.68))
   shape.insert_text((width+40+225*((j-1)//count),90+14*((j-1)%count)),str(j)+'   '+label,fontname='china-s',fontsize=min(9,205/(len(label)+5)),color=(0,.2,.35))
  shape.commit()
doc.set_toc(toc)
doc.save(out/'FieldMap018.pdf',deflate=True)
with (out/'review.csv').open('w',encoding='utf-8-sig',newline='') as fp:
 csv.writer(fp).writerows([['编号','实寸页','处理','业务位置数','独立字段数','原版位置数含短注']]+stats)
print(len(doc),sum(x[3] for x in stats))
