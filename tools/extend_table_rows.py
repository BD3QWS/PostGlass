from pathlib import Path
import json,cv2,numpy as np,subprocess,sys
from verify_vector_forms import sample
from collections import defaultdict
cv2.setNumThreads(2)
for key in '1602 1605 1612 1401 1409 1128 1131 1103-c 1112 1126-b 1129 1431'.split():
 p=next(Path('templates').rglob('you-'+key+'.cpform'))
 f=json.loads(p.read_bytes()); d=Path('out/extra012')/key; d.mkdir(parents=True,exist_ok=True)
 (d/'v.json').write_text(json.dumps(sample(f)),'utf8')
 if not (d/'blank.png').exists() or '--verify' in sys.argv:
  subprocess.run(['out/phase6-x64/PostalFormChecks.exe','--three-modes',str(p),str(d/'v.json'),str(d)],check=True)
 im=cv2.imdecode(np.fromfile(d/'blank.png',np.uint8),0)
 nodes=f['fill_layer']
 scale=300/25.4
 if '--verify' in sys.argv:
  ov=cv2.imdecode(np.fromfile(d/'overlay.png',np.uint8),0)
  for n in nodes:
   if n['field'].startswith('gridx_'):
    x,y,w,h=n['box'];r=np.s_[round(y*scale):round((y+h)*scale),round(x*scale):round((x+w)*scale)]
    assert (ov[r]<170).any() and not ((im[r]<220)&(ov[r]<170)).any(),(key,n)
  continue
 contours,_=cv2.findContours((im<175).astype('uint8'),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
 rows=defaultdict(list)
 for c in contours:
  x,y,w,h=cv2.boundingRect(c)
  if w<4*scale or h<2.7*scale or h>18*scale or w>100*scale or cv2.contourArea(c)<.95*w*h:continue
  if (im[y+5:y+h-5,x+5:x+w-5]<200).any():continue
  rows[round((y+h/2)/scale)].append((x/scale,y/scale,w/scale,h/scale))
 count=0
 for rownum,(cy,row) in enumerate(sorted(rows.items()),1):
  if len(row)<3:continue
  for col,(x,y,w,h) in enumerate(sorted(row),1):
   if any(min(x+w,a+c)-max(a,x)>.2 and min(y+h,b+e)-max(b,y)>.2 for a,b,c,e in [n['box'] for n in nodes]):continue
   if len(f['fields'])>=256:break
   k=f'gridx_{rownum}_{col}'
   f['fields'][k]=f'补充表格 第{rownum}行 第{col}格'
   nodes.append(dict(type='field',field=k,box=[round(v,2) for v in (x+.5,y+.5,w-1,h-1)],size=min(2.7,(h-1)*.66)))
   count+=1
 print(key,count,len(nodes),flush=True)
 columns={
  '1602':(85.5,11.6,'接收号码 收到日期 查单号码 发单机构名 寄达机构名 发单日期 邮件种类 邮件号码 收寄日期 寄件人名址 收件人名址 其他 查处结果或转寄日期 查明后通知日期 备注'),
  '1605':(90.1,9.2,'接收号码 收到日期 验单号码 发验机构名 寄达机构名 发单日期 验知事项一 验知事项二 转往何处处理 转发日期 查明结果 复验号码 复验日期 备注'),
  '1612':(78.6,10.4,'相关申请书号码 查单号码 查单发出日期 查单寄达机构名 应查邮件种类 收寄日期 邮件号码 寄件人名址 收件人名址 查明后转发节目 查明日期及查验结果 备注'),
  '1409':(62.7,5.31,'邮件种类 号码 收寄局名 收件人姓名 备注'),
  '1103-c':(66.5,4.83,'挂号号码 寄达地名 收件人 重量 邮资 备注')}
 if key in columns:
  start,dy,names=columns[key]
  lines=defaultdict(list)
  for n in nodes:
   x,y,w,h=n['box']
   row=round((y+h/2-start)/dy)+1
   if row<1:
    f['fields'][n['field']]='寄件人地址' if key=='1103-c' else '表头备注'
   else:lines[row].append(n)
  for row,items in lines.items():
   labels=names.split()
   if key=="1605" and row==1:del labels[11:13]
   assert len(items)==len(labels),(key,row,len(items))
   for n,title in zip(sorted(items,key=lambda n:n['box'][0]),labels):
    f['fields'][n['field']]=f'第{row}行 · {title}'
 if key=='1129':
  f['fields'][nodes[0]['field']]='登记号码'
  for name,title,box in [
   ('company','总付邮费单位',[27,28,57,5]),('prepaid','本月预付',[24,35.5,16,3.3]),
   ('due','本月应付',[24,40.3,16,3.0]),('balance','本月结余或欠款',[31,45,14,4]),
   ('period_start','起始年份',[10,55,6,3.5]),('period_end','终止年份',[10,60,6,3.5]),
   ('list_start','清单起号',[14,69,5,3.5]),('list_end','清单止号',[30,69,5,3.5]),
   ('handler','经手人',[111,50,13,4])]:
   if name not in f['fields']:
    f['fields'][name]=title;nodes.append(dict(type='field',field=name,box=box,size=2));count+=1
 if (count or key in columns) and '--apply' in sys.argv:p.write_text(json.dumps(f,ensure_ascii=False,indent=2),'utf8')
