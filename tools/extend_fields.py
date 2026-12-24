"""Reviewed input areas in mm. Never edit the original artwork."""
from pathlib import Path
import json

indices=(26,39,160,162,163,164,165,166,167,168,169,170,171,172,173,174)

def extend(f,i):
    nodes=f['fill_layer']
    def put(k,title,x,y,w,h=4,kind='field',link=False):
        f['fields'][k]=title
        n=dict(type=kind,field=k,box=[x,y,w,h])
        if kind=='field':n.update(size=min(3,h*.64))
        if kind=='barcode':n.update(symbology='code128',encoding='raw',humanReadable=True,minModule=.14)
        for old in nodes:
            if old['field']==k and (not link or old['box']==n['box']):
                old.update(n)
                return
        nodes.append(n)
    if i==26:
        # The tear-off receipt is blank below its heading. Reuse the form values.
        put('receipt_code','收据邮件条码',131,23,62,18,'barcode')
        for row,key in enumerate(('recipient','recipient_phone','recipient_address','sender','sender_phone','sender_address','contents')):
            put(key,f['fields'][key],131,44+row*9,62,7,link=True)
        for row,(k,t) in enumerate([('receipt_weight','收据重量'),('receipt_fee','收据资费'),('receipt_date','收寄日期')]):
            put(k,t,131,108+row*7,62,6)
    if i==39:
        put('operator','经办人',90,34,16,5)
        put('supervisor','主管人员',85,41,21,5)
        put('due','欠资补贴金额',34.7,44.4,6.5,3.1)
        for j,y in enumerate([15.5,19.3,26.2,33.6,41.2,45,48.7,52.5]):
            put(f'reason_{j+1}',f'原因选项 {j+1}',9.32,y,1.35,1.6,'check')
    if i==160:
        put('application','登记项目',37,28,76,5)
        put('monthly','每月约计件数',50,61,65,5)
        put('issue','登记证号',92,16,20,5)
        put('issue','登记证号',92,104,20,5,link=True)
        put('application','登记项目',29,116,19,4,link=True)
        put('company','单位名称',30,123,85,5,link=True)
        put('branch','收寄网点',27,130,12,4)
        for k,t,x in [('handler','经办人',15),('manager','主管人员',51)]:put(k,t,x,79,25,6)
        for row,(y,x) in enumerate([(81,80),(116,64)]):
            for j,t in enumerate('年月日'):
                put(f'date_{row}_{j}',('登记' if not row else '发证')+t,([64,74.8,81.2] if row else [80,94,104])[j],y,([7,3,3] if row else [9,4.5,4.5])[j],3.7)
    if i in (162,164,166):
        put('notice_no','通知单号',101,17 if i==166 else 9,17,5)
        put('recipient','收件人',30,26 if i==166 else 18,70,4.3)
        if i==166:
            put('postage_due','应补金额',77,34,12,5)
            for j,k in enumerate(('pickup_address','pickup_time','contact_phone')):
                put(k,f['fields'][k],27,56+5.4*j,76,4.6)
        else:
            put('from_office','寄发地',15,22.9,8 if i==164 else 13,3)
            put('mail_type','邮件种类',32 if i==164 else 38,22.9,13 if i==164 else 18,3)
            put('pickup_address','领取地址',26,34,16,5)
            put('pickup_time','领取时间',55,34,16,5)
            put('contact_phone','联系电话',86,34,45,5)
            if i==164:
                for k,t,x,y in [('sent_month','通知月',57.2,23.4),('sent_day','通知日',70,23.4),('limit_month','限领月',53.5,27.4),('limit_day','限领日',59,27.4)]:
                    put(k,t,x,y,2.1,2.7)
    if i in (163,165):
        put('document_type','证件名称',29,40,18,5)
        put('issuer','发证机关',62,40,36,5)
        put('document_number','证件号码',29,48,69,5)
        put('signed_by','签收人或代收人',15,62,32,7)
        put('handler','经手人',106,59,22,6)
    if i==167:
        put('serial','收据号',56,9,15,5)
        for k,t,x,w in [('yuan','元',18,4.5),('jiao','角',26,4),('fen','分',34,4)]:
            put(k,'欠资'+t,x,24, w,4)
        put('handler','经手人',63,40,24,5)
    # Reference crops rendered at width 398 px, mapped to the exact stock dimensions.
    def box(k,t,x,y,w,h=14,kind='field'):
        put(k,t,*[round(v*130/398,2) for v in (x,y,w,h)],kind)
    def date(k,t,x,y):
        for j,title in enumerate('年月日'):
            box(k+str(j),t+title,x+[0,45,73][j],y,[30,12,12][j],12)
    if i==168:
        for k,t,x,y,w in [('from_office','发单机构',70,77,142),('query_no','查单号码',265,77,101),
                ('to_office','查单寄达机构',90,99,122),('in_no','接收号码',264,99,101),
                ('kind','邮件种类',114,134,81),('office','收寄机构名',114,178,81),
                ('insured','汇款或保价金额',115,222,250),('date_sent','邮件发出日期',115,371,248),
                ('origin','发出机构',295,395,69),('dest','到达机构',167,431,33),
                ('list_no','清单号',242,431,15),('page_no','清单页码',271,431,14),
                ('cell_no','清单格号',298,431,13),('query_handler','发单经办人',29,550,91),
                ('query_supervisor','发单主管人员',130,550,103),('query_date','查单发出日期',240,550,122)]:
            box(k,t,x,y,w)
        for j,x in enumerate([269,299,326]):box('posted_'+str(j),'收寄'+'年月日'[j],x,180,16,12)
    if i==169:
        for j,y in enumerate([128,385]):
            for m,x in enumerate([113,143,171]):
                box(f'proof_{j}_{m}',('收寄局' if not j else '投递局')+'签收'+'年月日'[m],x,y,16,12)
            box(f'proof_{j}','签收凭证 '+str(j+1),211,y,21,12)
            box(f'cause_{j}','未投交原因 '+str(j+1),99,y+76,85,13)
        box('received_date','收到查单日期',44,555,120)
        box('returned_date','退回查单日期',226,555,129)
    if i in (170,171):
        box('inspection_no','验单号码' if i==170 else '复验号码',327,71 if i==170 else 82,33,13)
        if i==170:
            box('arrival_no','接收号码',327,92,33,13)
            box('sender_office','发出机构',49,128,52,17)
            box('destination_office','收验机构',145,128,50,17)
        else:
            box('reply_office','答复机构',57,126,24,12)
            box('original_no','原验单号',185,126,16,12)
        box('handler','经手人员',83,447,118)
        box('supervisor','主管人员',83,471,118)
        date('signed_','签发',98,494)
    if i==172:
        box('application_no','申请编号',339,55,24,12)
        for j,t in enumerate(['查询','撤回','更改名址']):box('request_'+str(j),t,29,102+18*j,10,10,'check')
        box('new_address','更改后收件人名址',180,133,190,23)
        box('mail_type','邮件种类',74,197,118,19)
        box('office','收寄局名',73,225,119,18)
        box('posted','收寄日期',251,225,118,18)
        box('insured','保价金额',73,252,295,19)
        box('contents','物品名称及数量',33,352,334,15)
        box('details','补充说明',32,375,336,41)
        box('document_type','证件名称',74,451,216)
        box('document_no','证件号码',74,469,216)
        box('issuer','发证机关',74,487,216)
        box('applicant','申请人签章',299,468,69,29)
    if i==173:
        box('notice_no','查单或通知书号码',174,81,192,16)
        box('notice_date','填发日期',167,111,199,16)
        box('handler','受理局经办人',150,185,103,31)
        box('signed_by','申请人签章',290,404,74,30)
        date('date_','签收',251,474)
    if i==174:
        put('serial','收据号',73,20,22)
        for j,title in enumerate(('邮件改寄费','邮件退回费','函件或包裹验关费','小包处理费','存局候领费','逾期保管费','撤回邮件费','更改名址费','收寄时少收费','收寄时多收费')):
            put(f'charge_{j}',title,[30,65,36.6,72.4,32,66,31,66,34.8,72.35][j],34.8+6*(j//2),[7,8,2,2.6,5,7,6,7,2.6,1.4][j],3.5)
        put('amount','合计大写（元）',29,65,15)
        put('jiao','角',48,65,5)
        put('fen','分',57,65,5)
        put('mail_type','邮件种类',35,80,20,6)
        put('tracking_number','邮件号码',57,89,45,5)
        for j,t in enumerate(('年','月','日')):put('date_'+str(j),'收寄'+t,[58,73,81][j],98,[11,4,4][j])
        for j,t in enumerate(('经办人','主管人员','寄件人')):put('sign_'+str(j),t,[23,46,70][j],137,19,6)

if __name__=='__main__':
    def path(i):return Path(f'atlas/{i:03}.cpform')
    forms={i:json.loads(path(i).read_bytes()) for i in indices}
    for i,f in forms.items():
        before=len(f['fill_layer'])
        extend(f,i)
        print(i,len(f['fill_layer'])-before)
    for i in [162,164,168,172]:
        forms[i]['back']['fill_layer']=forms[i+1]['fill_layer']
        forms[i]['fields'].update(forms[i+1]['fields'])
    for i,f in forms.items():path(i).write_text(json.dumps(f,ensure_ascii=False),'utf8')
