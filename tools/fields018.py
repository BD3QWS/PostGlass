"""Targeted bindings measured in millimetres on the 1:1 edition."""
def revise(i,f,p):
 layer=f['fill_layer']
 fields=f['fields']
 def add(k,label,x,y,w,h=4,size=2.5):
  fields[k]=label
  layer.append(dict(type='field',field=k,box=[x,y,w,h],size=size,align='center'))
 def change(k,label,x,y,w,h=4,size=2.5):
  node=next(t for t in layer if t['field']==k)
  fields[k]=label
  node.update(box=[x,y,w,h],size=size,align='center')
 if i in (18,20,22):
  add('accepting_clerk','收寄人员姓名',24,41 if i==18 else 57,33,5)
 if i in (75,90):
  x=104 if i==75 else 99
  add('purpose_detail','其他寄件目的说明',x,92,16,3.3,2)
 if i==107:
  change('flight','航班号',96,109,15,6)
  add('departure_date','启运日期',41,121,36,5)
  add('departure_time','启运时间',92,121,19,5)
 if i in (123,124,125,126,134,135):
  y={123:278,124:261,125:259,126:120,134:265,135:265}[i]
  add('dispatch_signature','寄发互换局签名',16,y,60,6)
  add('arrival_signature','经转互换局签名' if i==126 else '寄达互换局签名',96 if i==126 else 106,y,60,6)
  if i in (125,134,135):
   add('page_current','本页页码',168,268,7,4)
   add('page_total','总页数',185,268,8,4)
 if 127<=i<=131:
  add('dispatch_signature','装载承运人签名' if i==131 else '寄发互换局签名',16,273,48,6)
  add('carrier_signature','卸载承运人签名' if i==131 else '承运方日期及签名',73,273,62,6)
  add('delivery_signature','接收单位日期及签名',145,273,50,6)
 if i==130:
  # The grey EMPTY RECEPTACLES watermark crosses 17 otherwise valid cells.
  # Rows are separated by 8.92 mm. Ignore the numbered heading strip.
  cols=[(14.5,17.5),(33.667,40.5),(75.667,47.5),(124.833,22.5),(149,17.333),(168,27.5)]
  for row in range(14):
   y=135.833+8.91*row
   for col,(x,w) in enumerate(cols):
    label=f'第{row+1}行 '+['总包号码','原寄局','寄达局','空袋数量','毛重','备注'][col]
    n=next((n for n in layer if abs(n['box'][0]-x)<1 and abs(n['box'][1]-y)<1),None)
    if n:fields[n['field']]=label
    else:add(f'return_{row}_{col}',label,x,round(y,3),w)
  clear={'return_4_4':(157.4,172.85,6.1),'return_5_3':(131.9,181.85,4.3),
         'return_6_2':(76,189.3,23),'return_7_2':(107.7,199.8,15),
         'return_9_1':(65,217.5,9)}
  for n in layer:
   if n['field'] in clear:
    a,b,c=clear[n['field']]
    n.update(box=[a,b,c,2.9],size=1.8)
 if i==136:
  names={'cell_001':'查单日期','cell_002':'查单编号','cell_003':'查询人姓名及地址','cell_004':'邮寄回复地址','cell_005':'赔偿收款人姓名及地址','cell_006':'转账账号','cell_007':'寄件人姓名及地址','cell_008':'收件人姓名及地址','cell_009':'内件说明','cell_010':'受理人员签名','inquiry_office':'受理局','origin_office':'收寄局','posting_date':'收寄日期','item_number':'邮件号码','weight':'重量','delivery_date':'投递日期','insured':'保价金额','reimbursement':'代收金额及币种','reason':'其他查询原因','reply_fax':'回复传真','reply_tel':'回复电话','reply_email':'回复邮箱','reply_other':'其他回复方式','claims_tel':'索赔部门电话','claims_fax':'索赔部门传真','claims_email':'索赔部门邮箱','days':'营业日','hours':'营业时间','kind':'邮件种类','country':'寄达国'}
  fields.update(names)
  layer[:]=[n for n in layer if n['field'] not in ('cell_001','cell_002','cell_006')]
  keys='cell_002 inquiry_office cell_001 origin_office posting_date item_number weight delivery_date insured reimbursement reason reply_fax reply_tel reply_email reply_other cell_006 claims_tel claims_fax claims_email days hours cell_002 inquiry_office cell_001 origin_office posting_date kind item_number country'.split()
  runs=[word for word in p.get_text('words') if word[4].startswith('___')]
  assert len(keys)==len(runs)
  for k,(x,y,r,b,*_) in zip(keys,runs):
   add(k,names[k],round(x*25.4/72+.35,3),round(y*25.4/72-1.15,3),round((r-x)*25.4/72-.7,3),3.2,2.1)
  change('cell_010',names['cell_010'],17,255,90,8)
 if i in (157,158):
  add('list_no','清单编号',44,11,6,4,2)
  add('page_no','页码',53,11,7,4,2)
  add('quantity_total','总件数',8,192,11,3.5,2)
  add('fee_total','邮资合计',21,192,12,3.5,2)
  add('acceptor','收寄人员签章',53,194,42,7)
 if i==159:
  change('cell_002','清单编号',114,13,10,4)
  add('confirmed','内件核对人',105,71,17,5)
  add('sender_sign','寄件人签章',32,79,33,6)
  add('acceptor','收寄人员签章',89,79,30,6)
 if i==174:
  add('origin_office','收寄局名',8,92.4,25,2.25,1.65)
  add('destination_office','寄达局名',35,92.4,20,2.25,1.65)
 if i==204:add('other_kind','其他封发类别',126,214,25,5)
 if i==238:add('processing_clerk','填单经办员',128,59.7,17,2.8,2)
 if i in (253,257):
  change(f'p{i}_007','到达日期',159.5,79,31,3.5,2.2)
  add('arrival_extra','到达信息补充',159.5,84,31,6)
 if i==255:
  add('sender_more','寄件人详细地址续行',46,114.5,144,5)
  add('recipient_more','收件人详细地址续行',46,128.5,144,5)
  add('alteration_more','新地址或更正内容续行',46,171.7,144,3.4,2.1)
 # Do not treat spaces between words in a fixed column heading as inputs.
 heading={75:(61,68),90:(61,68),111:(53,59),123:(78,80),124:(83,85),
          125:(77,101),127:(94,120),128:(82,110),129:(82,110),130:(120,131),
          134:(78,81),135:(78,81)}
 if i in heading:
  lo,hi=heading[i]
  for n in layer[:]:
   if n['field'].startswith('cell_') and lo<n['box'][1]<hi:
    layer.remove(n)
    fields.pop(n['field'])
 if i in (75,90,111):
  if i==111:
   fields.update(cell_003='寄件人海关参考号',cell_004='寄件人单位',cell_006='寄件人城市',cell_016='收件人城市',cell_012='进口商参考号',cell_015='进口商联系方式')
   change('cell_048','总毛重',85,87.3,13,3,1.8)
   fields['cell_049']='总价值'
   add('purpose_detail','其他寄件目的说明',100,93.5,18,3,1.9)
   change('cell_005','寄件人街道',32,15.3,27.8,3,2)
   coords=[(69,15,6.7,36,19.6,11),(70,38,26,36,42.6,11)]
  else:
   coords=[(77,19.8,29,29,25.1,14),(77,46.3,29,29,51.6,14)]
   if i==75:
    fields.update(cell_003='寄件人海关参考号',cell_005='寄件人城市',cell_011='收件人城市')
    change('cell_031','总毛重',89.5,88.5,20,2.8,1.8)
    change('cell_032','总价值',112,88.5,16,2.8,1.8)
    change('cell_034','证书及发票数量',179,95,9,4)
    add('tracking_number','邮件号码',113,14,65,17)
    layer[-1]=dict(type='barcode',field='tracking_number',box=layer[-1]['box'],encoding='raw',symbology='code128',humanReadable=True,minModule=.14)
   else:
    fields.update(cell_004='寄件人海关参考号',cell_006='保价金额大写',cell_007='寄件人城市',cell_009='代收货款大写',cell_011='转账账号和中心',cell_015='收件人城市')
    add('insured_figures','保价金额小写',187,26,13,3.5)
    add('cod_figures','代收货款小写',187,33,13,3.5)
    change('cell_037','总毛重',89.5,88.5,17,2.7,1.8)
    add('total_value','总价值',109,88.5,17,2.7,1.8)
  for (key,name),(tx,ty,tw,zx,zy,zw) in zip([('sender','寄件人'),('recipient','收件人')],coords):
   add(key+'_tel',name+'电话',tx,ty,tw,3,2)
   add(key+'_postcode',name+'邮编',zx,zy,zw,3,2)

 if i==36:
  # Remove only the three lines of placeholder glyphs within the manufacturer panel.
  import base64,re
  from xml.etree import ElementTree as ET
  ET.register_namespace('', 'http://www.w3.org/2000/svg')
  svg=ET.fromstring(base64.b64decode(f['blank_layer']['content']))
  group=svg[0]
  removed=0
  for node in list(group):
   transform=node.get('transform','')
   if not transform.startswith('matrix('):continue
   x,y=map(float,transform.split(')')[0].split(',')[-2:])
   if 325.49<x<400.58 and 232.46<y<271.79:
    group.remove(node);removed+=1
  assert removed==23,removed
  f['blank_layer']['content']=base64.b64encode(ET.tostring(svg,encoding='utf-8')).decode()
  layer.clear()
  add('print_unit','印制单位',134,70,42,4)
  add('print_count','印制数量',134,74.5,19,4)
  add('made_on','出厂日期',154,74.5,22,4)
  fields.pop('back_note')
  add('print_supervisor','监制信息',134,79,42,4)
  add('standard_id','执行标准号',134,83.5,42,4)
