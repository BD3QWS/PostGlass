"""Build counter editions from 0.9.32 stock. Never replace historical job snapshots."""
from pathlib import Path
import json,re,base64,copy,collections
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
root=Path('atlas')
def file(i):return root/f'{i:03}.cpform'
def load(i):return json.loads(file(i).read_bytes())
def svg(a):return base64.b64decode(a['blank_layer']['content']).decode()
def put(a,s):a['blank_layer']=dict(format='svg',content=base64.b64encode(s.encode()).decode())
def save(a):file(int(a['id'][3:])).write_text(json.dumps(a,ensure_ascii=False,separators=(',',':')),'utf8')
f=TTFont('C:/Windows/Fonts/simsun.ttc',fontNumber=0);gs=f.getGlyphSet();cm=f.getBestCmap()
def outline(s,x,y,h,c='#1f1f1f'):
 k=h/f['head'].unitsPerEm
 names=[cm[ord(i)] for i in s]; x-=sum(gs[i].width*k for i in names)/2
 p=SVGPathPen(gs,ntos=lambda v:'%.4f'%v)
 for i in names:
  gs[i].draw(TransformPen(p,(k,0,0,-k,x,y)));x+=gs[i].width*k
 return f'<path fill="{c}" d="{p.getCommands()}"/>'
def front(a,old):
 def keep(m):
  path=m[0];t=re.search('matrix\\((.*?)\\)',path)
  if t:
   y=float(t[1].split(',')[-1])
   if 194<y<196 or old and 200<y<201:return ''
  if old and 'M264.9109' in path:return ''
  return path
 s=re.sub('<path.*?/>',keep,svg(a))
 header=outline('国际、港、澳、台函件收据',50,35.8,4.4,'#2aa86b')
 if old:header+=outline("Récépissé de dépôt d'un envoi",50,41.5,3.65)
 s=s.replace('</svg>',header+'</svg>')
 return s.replace('#2aa86b','#1f1f1f') if old else s
def reverse():
 a=load(249);s=svg(a)
 # Translate each original text line by its actual glyph origins, preserving all original outlines.
 paths=re.findall('<path.*?/>',s);rows=collections.defaultdict(list)
 for path in paths:
  t=re.search('matrix\\((.*?)\\)',path)
  if t:
   x,y=map(float,t[1].split(',')[-2:]);rows[round(y,1)].append((x,path))
 b=s[:s.index('<path')]+paths[0]
 for y,line in rows.items():
  x=min(v[0] for v in line)
  dx=246+(12 if x<266 else 18)/.973236-x
  # Scale about the line baseline, not the page origin.
  left=x+dx
  b+=f'<g transform="translate({left} {y}) scale(1.34) translate({-x} {-y})">'
  b+=''.join(v[1] for v in line)+'</g>'
 b+='</g>'
 for n,y in zip(a['fill_layer'],(133,141,149)):
  n['box']=[12,y-6.8,76,6.4]
  b+=f'<path d="M12 {y}H88" stroke="#2aa86b" stroke-width=".24" stroke-dasharray=".45 .55" fill="none"/>'
 put(a,b+'</svg>');return dict(blank_layer=a['blank_layer'],fill_layer=a['fill_layer'])
def label(a,i,name):
 a['id']=f'hd-{i:03}';a['name']=name
def field(key,box,size=3,**args):return dict(type='field',field=key,box=box,size=size,font='SimSun',**args)
def counter(a):
 i=int(a['id'][3:]);ns=copy.deepcopy(a['fill_layer']);fields=a['fields'].copy()
 def add(key,title,box,**kw):
  fields[key]=title;ns.append(field(key,box,**kw))
 if i in (248,317):
  ns[0]=field('tracking_number',[18,59,36,5],3.5,postal_rule='cn04-s10')
  add('destination','寄达国家或地区',[55,59,32,5])
  code=load(68)['fill_layer'];code=copy.deepcopy(next(n for n in code if n['type']=='barcode'))
  code.update(box=[30,152,59,7],postal_rule='cn04-s10')
  ns.append(code)
  for k,t,b in [('transport','运输方式',[62,95,25,4]),('payment','付款方式',[31,128,15,4]),('insured_fee','保价费（元）',[46,128,23,4]),('weight','重量（不带克）',[69,128,20,4])]:add(k,t,b)
  for n in ns:
   if n['type']=='check':n['box']=[n['box'][0]-1,n['box'][1]-1,5,5]
  ns[3]['box']=[34.4,132.3,45,4.8]
  ns[4]['box']=[63.5,143,29,8]
  fields['tracking_number']='函件号码 S10';fields.pop('han_jian_hao_ma_248_001',None)
 elif i in (18,20,22,318,320):
  for k,t in [('district','电子日戳区划'),('branch','收寄局简称'),('serial_no','日戳序号'),('counter_date','收寄时间 YYYY.MM.DD.HH')]:
   fields[k]=t
   ns.append(field(k,[4,18+3*['district','branch','serial_no','counter_date'].index(k),22,3],stamp_param=True))
  add('heading','日戳上方抬头',[3,16 if i in (20,22) else 11.4,25,3.4],size=2.5)
 elif i==26:
  for n in ns:
   if n['field'] in ('recipient_phone','recipient_postcode') and n['box'][0]<100:n['stamp_param']=True
  for n in ns:
   if n['field']=='recipient' and n['box'][0]<100:n['box']=[29,34,58,5]
   if n['type']=='check':
    x,y,w,h=n['box'];n['box']=[x-1,y-1,w+2,h+2]
  add('volume','计泡重量（克）',[15,131,29,5])
  add('receipt_weight','计重重量（克）',[44,131,35,5])
  add('receipt_fee','总资费（元）',[79,131,26,5])
  add('payment','付款方式',[105,131,18,5])
  add('counter_service','收据业务摘要',[131,17.4,62,5])
 elif i==188:
  add('date','汇款日期 YYYYMMDD',[192,24.6,31,5])
  for n in ns:
   if n['field'] in ('receipt_address','receipt_sender'):n.update(multiline=True,valign='top',size=2.25);n['box'][3]=6.6
 elif i==242:
  add('volume','计泡重量（克）',[15,101,35,5])
  add('receipt_weight','计重重量（克）',[51,101,35,5])
  add('receipt_fee','总资费（元）',[88,101,33,5])
  add('payment','付款方式',[122,101,23,5])
 for n in ns:
  if n['type']=='field':n['font']='SimSun'
 a['counter']=dict(fields=fields,fill_layer=ns)
 return a
a=load(248)
if 'counter' not in a:
 a['back']=reverse()
 for old in (True,False):
  v=copy.deepcopy(a);label(v,317 if old else 248,'邮 2102 国际、港、澳、台函件收据（'+('老版黑墨' if old else '新版绿墨')+'）')
  put(v,front(a,old))
  if old:put(v['back'],svg(a['back']).replace('#2aa86b','#1f1f1f'))
  v['standard']['print_colors']='白纸黑墨' if old else '白纸绿墨'
  v['provenance']['note']='基于 hd-248/249 修订，旧式无标版依据用户描述复排' if old else '原图鉴标题订正，背面版心调整'
  save(counter(v))
a=load(290);s=svg(a)
bad=re.findall(r'<path[^>]*#475569[^>]*?/>',s)
if bad:
 assert len(bad)==23
 for p in bad:s=s.replace(p,'')
 put(a,s);a['fill_layer'][1]['box']=[8,50,118,5.6];save(a)
for i in (18,20,22,26,188,242):save(counter(load(i)))

for i in (248,317):
 a=load(i);a['back']=reverse()
 if i==317:put(a['back'],svg(a['back']).replace('#2aa86b','#1f1f1f'))
 save(counter(a))
# Studio roll profiles, not purported scans. Standard drawing units are mm.
for i,title,w,h in [(318,'邮 1101 国内挂号信函收据',80,110),(319,'数字挂号贴条',74,30),(320,'邮件交寄单（收据）',80,110)]:
 a=load(18);a.pop('back',None);a.pop('counter',None)
 label(a,i,title+'（热敏）')
 a.update(paper=dict(width=w,height=h),recommended_paper_size_mm=dict(width=w,height=h),paper_material='白色热敏卷纸',printer_type_hint='热敏打印机')
 a['catalog']['number_prefixes']=['邮 1106' if i==320 else '邮 1101']
 a['standard']=dict(physical_verified=True,print_policy='all',print_colors='热敏黑字',studio_roll=True)
 a['provenance']=dict(status='user-original',sources=['PostGlass / tools/counter033.py'],note='邮境自定卷纸版式，非官方实测单式')
 s=f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}">'
 if i!=319:
  s+=outline(title,40,8,4.6)
  for y in (11,74):s+=f'<path d="M3 {y}H77" stroke="#111111" stroke-width=".25" stroke-dasharray="1 1"/>'
  for y,t in [(82,'注意事项'),(89,'请保留本收据，凭邮件号码查询。'),(96,'扫描右侧二维码查询寄递进度。')]:s+=outline(t,27,y,3.1)
  for j,t in enumerate(['寄达地','收件人','重量','资费','收寄人员']):s+=outline(t,12,39+7*j,3.2)
  for j,n in enumerate(a['fill_layer'][3:]):n.update(box=[22,35+7*j,31,5],size=3.4)
  for n,x,b in zip(a['fill_layer'][:3],[60,55,73],[12,4,4]):
   n.update(box=[x,14,b,56],postal_rule='parcel' if i==320 else 'letter')
  a['fields']['query']='邮件查询网址'
  a['fill_layer'].append(dict(type='qr',field='query',box=[55,80,21,21]))
  if i==320:a['fields']['tracking_number']='包裹号码'
  counter(a)
  a['counter']['fill_layer'][-1]['box']=[33,22,20,5]
 else:
  s+='<path d="M1 1H73M1 29H73" fill="none" stroke="#111111" stroke-width=".18" stroke-dasharray=".6 .8"/>'
  a['fields']={'tracking_number':'挂号号码（13位数字）'}
  a['fill_layer']=[dict(type='barcode',field='tracking_number',box=[2,2,70,20],symbology='code128',encoding='raw',humanReadable=False,minModule=.16),
    field('tracking_number',[2,23,70,6],4,align='center')]
 put(a,s+'</svg>');save(a)
