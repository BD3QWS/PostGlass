from import_hd_atlas import *
import base64,sys,csv
def cells(d):
 for p in d:
  ds=p.get_drawings()
  for j,b in enumerate(ds):
   c=b['rect']
   if not b['fill'] or abs(b['fill'][0]-.9333)>.0001 or c.width<250 or c.height<100:continue
   r=ds[j+2]['rect']
   yield p.number+1,p.get_text(clip=fitz.Rect(c.x0,c.y0-43,c.x1,c.y0)).splitlines(),p.get_text(clip=r),list(r)

def idx(o):
 ins=[40,42,*range(58,65),175,*range(204,225)];old=o-sum(x<o for x in ins)
 return o if o>224 else 194+ins.index(o) if o in ins else (old if old<175 else old+13 if old<=180 else old-6)

def extract(p,w,h):
 tree=ET.fromstring(p.get_svg_image())
 defs={e.get('id'):e for e in tree.iter() if e.get('id','').startswith('font_')}
 glyphs=[g for g in tree.iter(NS+'use') if 'data-text' in g.attrib and g.get('fill-opacity')!='0']
 return plate(fitz.Rect(0,0,w*72/25.4,h*72/25.4),p.get_drawings()[2:],glyphs,defs,w,h,0)
def frame(f,w,h,x,y,sx=1,sy=1):
 for side in [f]+([f['back']] if 'back' in f else []):
  layer=side['blank_layer']
  svg=base64.b64decode(layer['content']).decode()
  svg=re.sub('<svg[^>]*>',f'<svg xmlns="{NS[1:-1]}" width="{w:g}mm" height="{h:g}mm" viewBox="0 0 {w:g} {h:g}"><g transform="translate({x} {y}) scale({sx} {sy})">',svg).replace('</svg>','</g></svg>')
  layer['content']=b64encode(svg.encode()).decode()
  for n in side['fill_layer']:
   a,b,c,d=n['box'];n['box']=[round(v,4) for v in (x+a*sx,y+b*sy,c*sx,d*sy)]
def pattern(f,p):
 # This plate uses a PDF tiling pattern backed by an image XObject.
 # Trace only its border, using the PDF clip and inner knockout in mm.
 import cv2,numpy as np
 pix=p.get_pixmap(matrix=fitz.Matrix(254/72,254/72),colorspace=fitz.csGRAY)
 mask=(np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width)<200).astype(np.uint8)
 mask[58:682,58:842]=0
 paths=[]
 for contour in cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
  pts=cv2.approxPolyDP(contour,1.5,True).reshape(-1,2)
  if len(pts)>2:paths.append('M'+' L'.join(f'{x/10} {y/10}' for x,y in pts)+'Z')
 assert len(paths)>20
 layer=f['blank_layer']
 layer['content']=b64encode(base64.b64decode(layer['content']).decode().replace('</svg>','<path fill="#888888" d="'+' '.join(paths)+'"/></svg>').encode()).decode()

def main():
 if len(fitz.open(SOURCE))!=208:raise ValueError("Use import_209.py")
 old=Path('archive/atlas016')
 src=Path('docs/postal_hd_remaster_truescale_1to1.pdf')
 original=fitz.open(old/'atlas.pdf')
 u=fitz.open(src);d=fitz.open(SOURCE)
 digest=sha256(SOURCE.read_bytes()).hexdigest()
 a=list(cells(original));b=list(cells(d))
 assert len(b)==316==len(u)-7 and len(a)==294
 forms={};report=[]
 for o,(p,head,t,r) in enumerate(b,1):
  i=idx(o);page=u[o+6]
  meta=head[-1].split('|')
  w,h=map(float,re.findall(r'([\d.]+)×([\d.]+) mm',head[-1])[-1])
  assert abs(page.rect.width*25.4/72-w)<.35 and abs(page.rect.height*25.4/72-h)<.35,i
  if i<=294:
   assert a[o-1][2].strip()==t.strip()
   f=json.loads((old/f'{i:03}.cpform').read_bytes())
   f['category']=re.sub('^P[0-9]+',f'P{p}',f['category'])
   if i in (13,15,16,113,114,176):
    frame(f,w,h,*{13:(2,2),15:(4,4),16:(4,4),113:(10,8),114:(10,8),176:(16,11)}[i])
   elif i in (30,99,102,112,121):
    f['blank_layer']['content']=extract(page,w,h)
    if i==121:f['fill_layer'][0]['box']=[70,98,30,4]
   elif i in (35,36):w,h=220,110 # DL cut line, omit dimension arrows
   elif i==120:w=74 # exclude annotated margin
   else:assert [w,h]==list(f['paper'].values()),i
  else:
   if 'base' in sys.argv:continue
   from fields208 import bind
   name=meta[0].strip()+' '+meta[-5].split('·')[0].strip()+' '+meta[-4].strip()
   f=dict(id=f'hd-{i:03}',units='mm',version=2,name=name,category=f'P{p} · '+('UPU 国际查验单式' if i>=315 else '国内业务'),fields={},fill_layer=[],blank_layer=dict(format='svg',content=extract(page,w,h)),printer_type_hint='激光或喷墨打印机',feed_edge='short',standard=dict(print_colors='按原图鉴',physical_verified=i!=307,print_policy='reference' if i==307 else 'all'))
   bind(i,f,w,h)
   if i in (315,316):
    boxes=[r for g in page.get_drawings() if 7<(r:=g['rect']).width<16 and abs(r.width-r.height)<.2]
    assert len(boxes)==(16 if i==315 else 21)
    for n,r in zip(f['fill_layer'][-len(boxes):],boxes):
     n.update(type='check',box=[round(v*25.4/72,3) for v in (r.x0+1,r.y0+1,r.width-2,r.height-2)])
     n.pop('size');n.pop('align')
   if i==296:
    names='信报箱群 信报箱间 收发室 无信报箱委办代投 智能信报箱 其他形式 单位自行维修 委托邮政维修'.split()
    for n,name in zip(f['fill_layer'][17:25],names):
     f['fields'][n['field']]=name
     n.update(type='check');n.pop('size');n.pop('align')
  def extra(key,label,box,**props):
   f['fields'][key]=label
   f['fill_layer'].append(dict(type='field',field=key,box=box,align='center',size=min(box[3]*.6,3.2),**props))
  if i==150:
   extra('set_no','挂号套号',[141,35,32,12])
   f['fill_layer'][1]['box']=[45,115,66,12]
   extra('train_no','车次',[113,115,33,12])
  if i==152:extra('set_no','挂号套号',[53,14,13,8])
  if i==154:extra('office','上栏局名',[59,30,9,10])
  if i==177:extra('recipient_postcode','收件人邮政编码',[16.3,15.6,46,6.2],digit_pitch=8.2)
  if i==131:
   for row in range(1,13):
    for col,(x,r) in enumerate(zip([14,29,52,78,98,110,121,142,156,170,182],[29,52,78,98,110,121,142,156,170,182,196])):
     name='总包编号 原寄局名 寄达局名 运输路线 发运日期 发运时间 发运编号 函件袋数 包裹袋数 其他袋数 毛重'.split()[col]
     extra(f'dispatch_{row}_{col}',f'续行{row} {name}',[x+1,108+row*7.6,r-x-2,5])
  if i==59:pattern(f,page)
  if i==53:
   for n in f['fill_layer']:n['size']=2.0
  f['paper_material']=meta[-2].strip()
  f['standard']['pdf_pages']=[p]
  f['provenance']=dict(status='user-original',source_sha256=digest,sources=[f'{SOURCE.name}#page={p}',f'{src.name}#page={o+7}'],note='图册与实寸版同序核对。')
  f['paper']=f['recommended_paper_size_mm']=dict(width=w,height=h)
  from fields018 import revise
  revise(i,f,page)
  forms[i]=f
  report.append([i,p,o+7,f['name'],meta[-3],w,h,'横' if w>h else '竖' if w<h else '方',len(f['fill_layer']),f['standard']['print_policy']])
 for i,f in forms.items():
  if i==296:
   back=forms[297];f['back']={k:back[k] for k in ('blank_layer','fill_layer')};f['fields'].update(back['fields'])
  if 'back' in f:
   back=forms[i+1]
   if i==35:
    f['fields'].pop('back_note')
    f['fields'].update(back['fields'])
    f['back']={k:back[k] for k in ('blank_layer','fill_layer')}
   f['provenance']['sources']+=back['provenance']['sources']
   f['standard']['pdf_pages']=sorted(set(f['standard']['pdf_pages']+back['standard']['pdf_pages']))
  (ATLAS/f'{i:03}.cpform').write_text(json.dumps(f,ensure_ascii=False),'utf8')
 with open('out/qa017/dimensions.csv','w',encoding='utf-8-sig',newline='') as fp:
  csv.writer(fp).writerows([['编号','图册页','实寸页','名称','标注','打印宽','打印高','方向','字段','打印策略']]+report)
if __name__=='__main__':main()
