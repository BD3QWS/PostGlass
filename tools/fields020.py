# Physical coordinates refer to the 5dba99243156 edition, in millimetres.
RULES={17:'plain',18:'letter',20:'print',22:'appointment',28:'parcel',29:'parcel',41:'ems',48:'cn04-s10',
       **dict.fromkeys((65,66,67,68,72,73,75,90,91,92,93,106,111,120,136,268,269),'s10'),
       **dict.fromkeys((86,87,88,94,95,96,272),'s9'),123:'s8',124:'s8',125:'s8',
       237:'pb10',242:'parcel',244:'parcel'}
HELP={'plain':'7开头完整13位','letter':'XA/8位流水/省码 或59开头15位','print':'SA/8位流水/省码',
      'appointment':'88开头完整13位','parcel':'KA、PA、KH/流水/省码 或95–99开头13位',
      'ems':'10–12开头完整13位或EA/流水/省码','s10':'前缀/流水/国码','cn04-s10':'RR/流水/CN',
      's8':'发局/到局/类别/子类/年末位/总包号','s9':'发局/到局/类别/子类/年末位/总包号/袋号/尾袋/挂号/千克',
      'pb10':'4位批次/6位流水'}
SAMPLES={'plain':'7000388454303','letter':'XA/74638078/33','print':'SA/07811558/33','appointment':'8801000000001',
 'parcel':'KH/04561924/42','ems':'1081606261422','s10':'CP/32242806/CN','cn04-s10':'RR/901/CN',
 's8':'CHZRHA/AUSYDL/A/CP/6/117','s9':'CNNKGA/GBCVTA/B/CN/6/117/1/1/1/3.5','pb10':'1000/880150'}
def revise(i,f,page):
 layer=f['fill_layer']
 by={n['field']:n for n in layer}
 if i in (157,158):
  for key,box in {'list_no':[38.4,17.3,8,3.4],'page_no':[58.6,17.3,8,3.4],'sender_address':[45,22.4,32,4]}.items():by[key]['box']=box
  f['fields']['sender_name']='寄件人姓名'
  layer.append(dict(field='sender_name',type='field',box=[19,22.4,16.6,4],size=2.4))
 if i in (162,164,166,167,174):
  key='serial' if i in (167,174) else 'notice_no'
  by[key]['box']={162:[120,9.9,8.5,3.6],164:[120,9.9,8.5,3.6],166:[115.5,17.8,9,3.6],167:[75,10,5.1,3.5],174:[91.3,20.4,8.4,3.7]}[i]
 if i==174:
  for j,(x,end) in enumerate([(27.6,36),(62.3,70.7),(34.1,36.8),(68.8,71.5),(27.6,36),(62.3,70.7),(27.6,36),(62.3,70.7),(33.3,36),(69.4,70)]):
   n=by['charge_'+str(j)]
   if j==9:n.update(box=[66.6,61.8,7,2.2],size=1.7)
   else:n.update(box=[x,34.9+6*(j//2),round(end-x,2),3.2],size=1.7 if end-x<3 else 2.1)
 if i==237:
  f['fields']['voucher_code']='凭证条码'
  layer.append(dict(type='barcode',field='voucher_code',box=[126,1,42,12],symbology='code128',humanReadable=True,minModule=.19))
 if i in RULES:
  key='item_number' if i==136 else next(n['field'] for n in layer if n['type']=='barcode')
  rule=RULES[i]
  for n in layer:
   if n['field']==key:n['postal_rule']=rule
  f['fields'][key]+='（'+HELP[rule]+'）'
 if i in (24,25):f['name']='邮件编码规则 · '+('模11与国际前缀' if i==24 else '国内号段、省码及总包')
