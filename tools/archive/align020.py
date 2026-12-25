# Corrections measured against the current PDF. Do not move fixed glyphs.
def align(i,f):
 L=f['fill_layer'];F=f['fields'];B={n['field']:n for n in L}
 def box(k,x,y,w,h):
  if isinstance(k,int):k=f'p{i:03}_{k:03}'
  B[k]['box']=[round(t,3) for t in (x,y,w,h)]
  if 'size' in B[k]:B[k]['size']=min(B[k]['size'],round(h*.72,2))
 def add(k,label,x,y,w,h):
  F[k]=label
  L.append(dict(field=k,type='field',box=[round(t,3) for t in (x,y,w,h)],size=min(2.5,round(h*.65,2)),align='center'))
 if i==34:
  box('destination_office',48.5,16,14.5,8)
  box('tracking_number',75.3,16,14.4,8)
  box('signature',116,55,21,7)
 if i in (134,135):
  box('page_current',182.6,268,3.1,4)
  box('page_total',187.8,268,7.4,4)
  add('special_number','专单编号',169,30,26,8)
  F['cell_003']='日期'
 if i in (157,158):
  box('quantity_total',13.7,195.4,7.3,3.8)
  box('fee_total',33.4,195.4,8,3.8)
  box('acceptor',71.4,193,24,7)
 if i==159:
  box('tracking_number',83,15,24,5)
  box('cell_002',111,15,8,5)
  for r in range(3):
   for col,(x,w,name) in enumerate([(19,36,'内件名称'),(57,14,'数量'),(73,17,'保价金额'),(92,13,'重量'),(107,14,'邮费')]):
    k=f'cell_{3+r*5+col:03}'
    box(k,x,29+7.5*r,w,5.4);F[k]=f'第{r+1}行·{name}'
  box('cell_018',80,51,40,4)
  box('confirmed',95,57,23,5)
  box('sender_sign',31,85,27,6)
  box('acceptor',82,85,24,6)
 if i==160:
  for n in L:
   if n['field']=='issue':n['box']=[108.8,17 if n['box'][1]<50 else 104,9.4,4]
  add('upper_issue','登记证上方编号',43,96.3,9.8,4)
 if i==161:
  for j in range(3):box(f'staff_{j}',120+j*18,36.5,12.8,2.05)
 if i==168:
  boxes=[(88,35,32,6),(37,62,83,10),(37,74,83,10),(24,20,44,5),(85,20,35,5),(30,26,38,5),(85,26,35,5),(37,35,27,6),(37,44,27,6),(37,53,82,6),(54,87,8.6,4),(95,87,24,4),(38,94,15,5),(79,94,4.7,5),(87.5,94,4.7,5),(96,94,4.5,5),(20,108,20,6),(55,108,15,6),(99,108,10,6),(87.6,45,6.1,4),(97.4,45,4.9,4),(106,45,4.5,4)]
  keys='tracking_number sender recipient from_office query_no to_office in_no kind office insured date_sent origin dest list_no page_no cell_no query_handler query_supervisor query_date posted_0 posted_1 posted_2'.split()
  for key,coords in zip(keys,boxes):box(key,*coords)
  F['date_sent']='发出年';add('sent_m','发出月',66.3,87,4.8,4);add('sent_d','发出日',74.7,87,4.8,4)
  add('order_office','清单机构',56.6,94,10,5)
  stops=[9,19,33,46.5,56.5,66.5,72.5,78.5,93,107.5,121]
  for row in range(6):
   for col,t in enumerate('寄发局 接收局或车次 发出日期 清单种类 清单号码 页 格 查单收到日期 查单发出日期 经办人签名'.split()):
    add(f'transit_{row}_{col}',f'经转{row+1}·{t}',stops[col]+.5,143+row*9,stops[col+1]-stops[col]-1,7)
 if i==169:
  box('handler',29,190,24,5);box('supervisor',84,190,24,5)
  box('received_date',27,171,10,5);box('returned_date',88,171,10,5)
  box('cause_1',34,154,25,5)
  for r,(x,y,title) in enumerate([(41.9,57.5,'退回日期'),(83,88.5,'答复日期'),(54.1,141.5,'退回收寄局')]):
   for j,t in enumerate('年月日'):
    add(f'return_{r}_{j}',title+t,x+[0,9.3,18.6][j] if r!=1 else x+12.2*j,y,5,4)
  add('reason','退回原因',35.5,141.5,11,4)
  for j in range(2):add(f'sign_{j}','签收签名'+str(j+1),94,42+84*j,19,4)
 if i==211:add('issue_date','查单发出日期',102,92,10,4)
 if i==212:
  for k in (5,10):B[f'p212_{k:03}']['box'][0]=99.8
  for k in (12,21):B[f'p212_{k:03}']['box'][2]-=.8
 if i==242:
  box(15,105,84.2,32,3.2)
  add('inspection_sign','检查人员名章',115,88.5,22,4)
  for j in range(4):box(18+j,156.8,62.5+j*5.16,9.5,4)
  box(22,156.8,88.3,9.5,4)
  add('receipt_fee','回执费',156.8,83.14,9.5,4)
  box(23,20.8,32.9,32,3.6)
  F['p242_023']='收件邮编';F['p242_016']='收寄人名章'
 if i in (250,252):
  xs=[18,28,52,70,88,102,118,134,148,163]
  for j in range(45):
   r,c=divmod(j,9);x=xs[c]+.5;w=xs[c+1]-x-.5;y=46.6+6.1*r
   if r<4:box(6+j,x,y,w,4.8)
   else:add('row5_'+str(c),'第5行·'+F[f'p{i:03}_{6+c:03}'].split('·')[-1],x,y,w,4.8)
 if i in (253,257):
  box(9,175,93,15,7);box(12,125,109.7,65,5)
  box(21,68,238,122,7);box(22,69,249,121,6.7)
  box(23,56,260,29,5);box(24,56,269,29,4.4);box(25,115,276,75,6)
  for j,(x,y) in enumerate([(36,118.2),(63.5,118.2),(89.5,118.2),(112.5,118.2),(145.5,118.2),(36,129.1),(143,139.1),(36,212.4),(84,212.4)],43):box(j,x+.7,y+.7,3,3)
  for j,(x,y) in enumerate([(87,261.2),(133,261.2),(87,270.4),(133,270.4),(36,279.2)],55):box(j,x+.7,y+.7,3,3)
 if i in (254,258):
  for j,b in {10:(121,97.6,71,3),13:(97,124,95,6.6),14:(97,132.5,95,6.5),15:(97,141.5,95,6.6),17:(57,170,21,5),20:(78,178.6,114,5.5),23:(108,204,84,4.8)}.items():box(j,*b)
 if i==255:
  for j,b in {1:(120,24,52,6),8:(164,79.5,24,4),10:(82,97.6,107,6),13:(94,136,95,6),14:(92,145,97,2.5),16:(84,184,105,4)}.items():box(j,*b)
  for j,x in enumerate([41,103,148],37):box(j,x+.7,225.1,2.6,2.6)
 if i==269:
  box(8,105,117,55,3.2);box(45,65,117.5,35,6.4)
 if i==278:
  box(2,55,13.6,18.5,4);box(3,82,13.6,24,4)
 if i==290:box(13,90.5,34.7,1.8,1.8)

 if i==257:
  box(56,136.65,261.9,3,3);box(58,136.65,271.1,3,3)
