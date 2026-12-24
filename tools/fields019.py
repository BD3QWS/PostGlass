import base64,json
from pathlib import Path
import re,xml.etree.ElementTree as ET
def glyphs(f):
 root=ET.fromstring(base64.b64decode(f['blank_layer']['content']))
 g=root[0]
 sx,sy,x0,y0=map(float,re.findall(r'[-.\d]+',g.get('transform')))
 for a in g:
  tr=a.get('transform','')
  if tr.startswith('matrix('):
   x,y=map(float,tr.split(')')[0].split(',')[-2:])
   yield a,(x+x0)*sx,(y+y0)*sy,sx,sy,root
ET.register_namespace('','http://www.w3.org/2000/svg')
def revise(i,f):
 fields=f['fields']
 layer=f['fill_layer']
 by={n['field']:n for n in layer}
 def add(k,label,box):
  fields[k]=label
  layer.append(dict(field=k,type='field',box=box,size=2.5,align='center'))
 if i in (157,158,161,162,164,174):
  for a,x,y,sx,sy,root in glyphs(f):
   target=104 if i in (162,164) and abs(x-125)<.1 and abs(y-13)<.1 else None
   if i==161 and 34<y<37 and x>119:
    t=a.get('transform').split(',')
    t[5]=re.sub(r'^[\d.-]+',lambda m:str(float(m[0])-2.7/sy),t[5])
    a.set('transform',','.join(t))
   if i in (157,158) and 20<y<21:
    target={46:40,49:50,53:54,56:64,57:64}.get(round(x))
   if i==174 and 37<y<62:
    row=round((y-37.5)/6)
    if abs(x-[36.1,36.9,36.1,36.1,36.1][row])<.25:target=40
    if abs(x-[70.8,71.6,70.8,70.8,70.1][row])<.25:target=82
   if target:
    t=a.get('transform').split(',')
    t[4]=str(float(t[4])+(target-x)/sx)
    a.set('transform',','.join(t))
  f['blank_layer']['content']=base64.b64encode(ET.tostring(root,encoding='utf8',xml_declaration=False)).decode()
 if i in (157,158):
  by['list_no']['box']=[43.2,17.2,6.5,3.5]
  by['page_no']['box']=[57.2,17.2,6.5,3.5]
 if i==174:
  for j in range(10):
   n=by['charge_'+str(j)]
   x=([28,34.3,28,28,33.5][j//2] if j%2==0 else 70)
   n['box']=[x,34.7+6*(j//2),round((39.6 if j%2==0 else 81.6)-x,2),3.5]
 if i==75:
  for j in (31,32,34):
   b=by[f'cell_{j:03}']['box'];b[1]+=.6;b[3]-=.6
  by['purpose_detail']['box']=[104,92.4,16,2.5]
  fields.update(choice75_9='作放弃处理',cell_036='收寄局及交寄日期',cell_037='包裹件数',cell_038='保价金额（SDR）',cell_040='包裹总毛重',cell_041='费用',cell_045='退回寄件人',cell_048='收件日期及签名')
  by['cell_045'].clear()
  by['cell_045'].update(type='check',field='cell_045',box=[159,121.82,2.86,2.86])
 if i==130:by['return_6_3']['box']=[132,189.7,14.8,3.5]
 if i==161:
  for n in list(layer):
   k=n['field'];x,y,w,h=n['box']
   if k=='delivery_office':continue
   if y<56 or fields[k].startswith('格数'):
    layer.remove(n);del fields[k];continue
   if '签章' in fields[k]:
    row=2*round((y-85.7)/34.4)+1+int(x>145)
   else:row=round((y-68.5)/17.2)+1
   fields[k]=fields[k].split('（')[0]+str(row)
   n['box']=[round(x+.85,3),round(56+(row-1)*17.2+6,2),round(w-1,3),5] if '签章' not in fields[k] else [x,round(56+((row-1)//2)*34.4+14,2),w,6]
  for j,title in enumerate(['登记','投递','审核']):add('staff_'+str(j),title,[120+j*18,35.2,12.8,3.2])
 if i==169:
  for j in range(2):
   for k,x in zip(['_0','_1','_2',''],[35.8,45,54.3,67.5]):
    by[f'proof_{j}'+k]['box'][0]=x
 if i in (308,309):
  for n in layer:
   k=n['field'];j=int(k[-3:])%80;b=n['box']
   if i==308:
    if j<35:b[1:4:2]=[round(58.4+8.4*(j//7),2),6.6]
    if j>=42:b[1:4:2]=[100.3,5.4]
    if j in (38,39):b[1:4:2]=[34.8,3.6]
   else:
    if j<70:b[1:4:2]=[round(63.8+8.1*(j//7),2),6.5]
    if j in (78,79):b[1:4:2]=[155,4.4]
  if i==308:
   add('dispatch_sign','寄发人员签章',[22.5,111,11,5])
   add('receive_sign','接收人员签章',[70,111,11,5])

 if i in (90,106,108,109,110,111,120,164,238,253,257):
  for n in layer:
   k=n['field'];b=n['box']
   if k in ('purpose_detail','category_note','tracking_number','country','processing_clerk','p253_007','p257_007'):
    b[3]-=.45
    if k=='purpose_detail':b[1]+=.35;b[3]-=.35
   if i==111 and k=='cell_048':b[1]=88.1;b[3]=2.45
   if i==164 and k=='sent_month':b[0]-=.4
 if i==273:
  for j in range(13,25):
   row,col=divmod(j-13,4)
   by[f'p273_{j:03}']['box']=[136.5+7*col,46+9*row,6,7]
  for j,b in {5:[18,51,41,2.8],6:[63,50,35,3.8],7:[28,65,31,6],186:[181,50,16,3.8],187:[174,59,23,3.8],188:[175,68,22,3.7],192:[62,66,2,2]}.items():
   by[f'p273_{j:03}']['box']=b
  add('destination_detail','接收互换局续栏',[18,55,41,7])
  add('gross_kg','总重量（千克）',[65,55,34,7])
  fields['p273_006']='邮件总重说明'
  for j,row in enumerate(['总包内','应退回','空容器']):
   for col,t in enumerate(['袋','盘','其他','总计']):fields[f'p273_{13+j*4:03}']=row+t
 if i==312:
  for j,x,w,label in [(14,48.5,10,'总包查号'),(15,62.9,10,'总包发局'),(16,80.9,10,'总包到局'),(17,95.3,10,'总包种类'),(18,131.5,38,'运输部门补充说明'),(21,116.9,10,'到达局'),(25,98.9,10,'附单格数')]:
   key=f'p312_{j:03}'
   fields[key]=label
   by[key]['box'][0::2]=[x,w]
  fields.update(p312_022='总单袋数',p312_023='总单格数',p312_024='附单袋数',p312_026='分单袋数',p312_027='分单格数')
  add('bag_count','分单前袋数',[113.3,132,10,5])
  add('archive_office','档案接收局',[94,178,10,5])
  for j in (44,46,47):by[f'p312_{j:03}']['box'][2]-=.55
 if i==315:
  fields.update(p315_001='保价金额',p315_002='代收货款补充说明',p315_022='未收到邮件补充说明')
  by['p315_002']['box']=[77,73.4,32,3]
  by['p315_022']['box']=[134,239,65,5]

 if i==278:
  for j,(x,w) in enumerate([(28,15.4),(51,15.5),(74,15.6),(112.5,18.9)],1):
   by[f'p278_{j:03}']['box']=[x,13.5,w,4.2]
 notes={63:[21.7,44.7,6.6,2.2],83:[15.5,10,8,3.5],84:[15.5,10,8,3.5],89:[50,71,45,7],97:[37,37,26,5],104:[25,51,10,2.5],105:[25,51,10,2.5]}
 if i in notes:
  by['local_note'].update(box=notes[i],size=min(2.5,notes[i][3]*.62))
 if i in (162,164):by['notice_no']['box']=[108,9,20,5]
 if i==164:by['sent_month']['box']=[64.4,23.4,2.45,2.7]
 if i in (301,302,303):
  for n in layer:
   label=fields[n['field']]
   if label=='编号':n['box'][0]=46.5
   if label=='页码':n['box'][0]=70.5
 for k,n in by.items():
  b=n['box']
  if (i in (18,20,22) and k=='recipient') or (i in (246,247) and k[-3:] in ('009','010')) or k in ('p284_010','p305_000','p316_009'):
   b[0]+=1.3;b[2]-=1.3
  if k in ('p269_014','p297_011','p313_021'):b[0]-=.55
  if k=='p296_008':b[1]+=1;b[3]-=1
  if k=='p299_019':b[0]-=1
  if k=='p299_020':b[0]=83.9;b[2]=3.1
  if k=='p304_000':b[2]-=1.7
if __name__=='__main__':
 from promote_hd import promote
 for i in [75,130,157,158,161,168,169,174,308,309,90,106,108,109,110,111,120,164,238,253,257,273,312,315,63,83,84,89,97,104,105,277,278,18,20,22,162,246,247,269,284,296,297,299,301,302,303,304,305,313,316]:
  path=Path(f'atlas/{i:03}.cpform')
  f=json.loads((Path('out/run19a')/path).read_bytes())
  revise(i,f)
  if i in (168,277,296):
   back=json.loads(Path(f'out/run19a/atlas/{i+1:03}.cpform').read_bytes())
   revise(i+1,back)
   f['back']['fill_layer']=back['fill_layer']
  path.write_text(json.dumps(f,ensure_ascii=False),'utf8')
 promote()
