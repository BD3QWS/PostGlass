"""Reviewed atlas-specific masks and field positions in the physical sheet coordinate system."""
import base64

import cv2
import numpy as np
import pymupdf as fitz

# Cards that depict standards, legends, engineering drawings or example impressions.
REFERENCE = {*range(1,13),24,25,30,31,54,98,99,100,101,102,103,
             175,179,180,184,185,186,187}
SIZES = {104:(60,70),105:(60,70),120:(74,105),121:(74,105),13:(36,27),15:(36,31.177),16:(36,31.177),113:(245,170),114:(170,130),176:(94,48),178:(120,65),55:(220,110),149:(170,100),167:(95,55),181:(165,110)}
TAGS = {65,66,67,68,92,93,106}
BAGS = {86,87,88,94,95,96}
DISPATCH = {123,124,125}
PARCEL = {90,91,111}
CUSTOMS = {72,73}
RECEIPTS = {18,20,22}
THERMAL = {28,29,41}
GRID = {70,75,85,90,91,111,115,116,119,*range(123,132),133,134,135,136,156,157,158,159,161}
BAR = {17,*TAGS,*BAGS,*CUSTOMS,*PARCEL,*DISPATCH,*RECEIPTS,*THERMAL}


def omit_glyph(i,x,y,char):
    if i==221 and x<19 and y>50:return True
    if i==208 and 70<x<85 and 11<y<18 and char and char.isdigit(): return True
    if i==120 and y<13.7: return True
    if i==36 and 185<x<208 and y>98: return True
    if i in REFERENCE:
        return False
    if i in (15,16):
        return y>36
    if i in RECEIPTS:
        return x>67
    if i in TAGS:
        return x>14 and (i not in (67,106) or y>7)
    if i in CUSTOMS:
        return y<10
    if i in PARCEL:
        return (x>134 and y<10) if i!=111 else (123<x<189 and y<9)
    if i in (28,29):
        return 11<y<93
    if i==41:
        return y>9 or y<2.7
    if i==38:
        return 7<x<37 and 7<y<16
    if i==64:
        return y>44
    if i==69:
        return x>10
    if i in (176,178,183):
        return True
    if i==177:
        return y>42
    if i==182:
        return x<150 and y<45 or x>90 and y>45
    return i in (17,181) or (i==13 and y>19) or (i==14 and char in "北京")


def omit_path(i,box,complexity):
    if i==221 and box[0]+box[2]<19 and complexity==6:return True
    if i==36 and 185<box[0]<208 and box[1]>98: return True
    x,y,w,h=box
    if i==120 and 0<y<13.7: return True
    if i in (15,16):
        return y>36
    if i in (176,178,183):
        return w<60 or h<38
    if i==27 and 23<x<26 and 12<y<15 and w>18:
        return True
    if i==41 and (y<2 or y>97) and (w<5 or 68<w<70):
        return True
    if i==130 and w>100 and h>45 and complexity>20:
        return True
    if complexity<18:
        return False
    if i in RECEIPTS:
        return 71<x<74 and w>10 and h>30
    if i==23:
        return x>80 and y>42
    if i in (28,29):
        return (y>10 and w>45 and h>9) or (x>55 and y>75 and 8<w<15)
    if i in BAR:
        return w>25 and 5<h<19 and w/h>2.5
    return False


def add_fields(form,i):
    width,height=form['paper'].values()
    def add(key,box,label=None,kind='field',**props):
        form['fields'][key]=label or key
        node=dict(type=kind,field=key,box=box,**props)
        if kind=='field':
            node.setdefault('size',min(3.1,box[3]*.68))
        form['fill_layer'].append(node)

    def code(box,encoding='raw',angle=0,human=True):
        add('tracking_number',box,'邮件或封发号码','barcode',symbology='code128',encoding=encoding,
            humanReadable=human,minModule=.14,**({'rotation':angle} if angle else {}))

    def lines(key,label,x,y,w,step,count):
        for row in range(count):
            add(f'{key}_{row+1}',[x,round(y+row*step,3),w,step*.9],f'{label} {row+1}')

    if i==13:
        add('office',[12,20.5,12,4],'局名',align='center')

    if i==14:
        for row,y in enumerate((6,29)):
            for col in range(6):
                add('office',[3+16*col,y,13,5],'局名',align='center')
    if i==120:
        code([7,0.6,60,12.6],"s10")
        add("operator",[1,29,21,5],"指定经营者")
        for k,(x,w,title) in enumerate([(1,25,"数量及物品名称"),(28,7,"净重"),(37,9,"价值币种"),(48,11,"税则号"),(61,11,"原产国")]):
            for line,y in enumerate([61,68]):
                add(f"item_{line}_{k}",[x,y,w,5],f"{title} {line+1}",size=1.8)
        add("total_weight",[26,76,9,6],"总重量",size=1.8)
        add("total_value",[49,76,9,6],"总价值",size=1.8)
    if i==17:
        code([.5,.8,39,18.5],'domestic13')
    if i in RECEIPTS:
        code([72,1,17,height-2],'raw',270,False)
        for x in (67.3,89.4):
            add('tracking_number',[x,2,4,height-4],'邮件号码',rotation=270,align='center')
        for key,label,y in zip(('destination','recipient','weight','fee'),('寄达地','收件人姓名','重量','资费'),
                               (15,21,27,33) if i==18 else (21,28,35,42)):
            add(key,[48,y,17,4],label)
    if i==35:
        add('recipient_postcode',[8.46,14.02,51.51,8.63],'收件人邮编',digit_pitch=8.99)
        add('recipient',[34,42,118,9],'收件人')
        add('recipient_address',[34,54,142,21],'收件地址')
        add('insured_number',[166,11,21,7],'保价号码')
        add('weight',[167,23,7,7],'重量（克）')
        add('sender_postcode',[175,94,29,7],'寄件人邮编')
    if i==26:
        for key,label,x,y in [
            ('service_express_parcel','快递包裹',31.15,22.3),
            ('service_parcel','普通包裹',51.65,22.3),
            ('service_ems','标准特快',72.15,22.3),
            ('return_to_sender','退回寄件人',91,23.9),
            ('abandon_item','抛弃处理',108.25,23.9),
            ('insured_yes','保价',106.9,82.35),
            ('insured_no','不保价',114.95,82.35)]:
            add(key,[round(x-.94,2),round(y-.94,2),1.88,1.88],label,'check')
        add('insured_value',[103,87,15,5],'保价金额')
        add('sender_signature',[98,41,23,9],'寄件人签字')
        add('contents',[90,60,31,16],'内件名称及数量')
    if i==23:
        add('qr_data',[82,43,16,16],'二维码内容','qr')
    if i in THERMAL:
        code([4,10,68,18] if i==41 else [4,12,68,17])
        if i==41:
            boxes=[(3,30,69,7),(3,39,69,5),(3,45,69,6),(3,53,69,6),(3,61,69,10),(3,78,46,12)]
            qr=[53,77,17,17]
        elif i==29:
            boxes=[(4,30,65,7),(4,47,66,5),(4,53,66,8),(4,64,66,4),(4,69,66,5),(23,82,31,6)]
            qr=[58,77,14,14]
        else:
            boxes=[(4,31,66,6),(4,40,66,6),(4,47,66,8),(4,60,66,5),(4,66,66,7),(4,81,46,8)]
            qr=[56,79,14,14]
        for key,label,box in zip(('route','recipient','recipient_address','sender','sender_address','contents'),
                                 ('路向','收件人及电话','收件地址','寄件人及电话','寄件地址','内件及重量'),boxes):
            add(key,list(box),label)
        add('qr_data',qr,'二维码内容','qr')
        if i==41:
            add('routing_info',[3,73.2,65,2.4],'路向信息')
            add('weight_fee',[3,90,42,4],'重量与资费')
            add('remarks',[4,95.3,61,2.3],'备注')
        if i==29:
            add('routing_code',[5,40,60,4],'分拣码')
            add('weight',[23,77,28,4],'重量')
    if i==27:
        add('service_qr',[22,11,25,25],'微邮局二维码','qr')
    if i==33:
        add('sender_postcode',[19.2,12.6,35.9,4.6],'寄件邮编',digit_pitch=6.4)
    if i==34:
        add('posting_office',[25,14,16,6],'收寄局')
        add('destination_office',[49,14,14,6],'投递局')
        add('signature',[113,55,24,7],'签收人')
        add('tracking_number',[70,14,40,6],'邮件号码')
    if i==37:
        add('agent',[16,27,26,7],'代封人')
        add('supervisor',[48,27,26,7],'主管人')
    if i==38:
        add('registration',[7,8,30,6],'登记号',align='center')
    if i in (39,40):
        add('additional_reason',[17,52 if i==39 else 32,51,4],'补充原因')
        add('operator',[85,40,18,5] if i==39 else [89,42,18,5],'经办人')
    if i==53:
        add('postage_due',[36,4,9,4],'欠资')
        add('fee',[42,16,7,4],'处理费')
    if i==55:
        add('postcode',[107,57.5,47,4],'邮政编码')
        add('licence',[30,25,38,7],'许可证号码',format='ibrs-licence')
        lines('address','回函名址',107,63,93,8,5)
    if i==59:
        add('un_number',[24,43,width-28,7],'UN 编号')
    if i==64:
        lines('address','回函名址',75,55,76,4,5)
    if i in TAGS:
        code([1,13,72,11],'s10',human=False)
        add('tracking_number',[15,7 if i in (67,106) else 3,55,5],'S10 邮件号',align='center',format='s10')
    if i==69:
        add('office',[11,2.5,24,3],'局名')
        add('number',[11,7,24,3],'编号')
    if i in CUSTOMS:
        code([17,.5,40,9.5],'s10')
        add('operator',[23,20,28,5],'邮政运营商')
        lines('contents','内件明细',2,55,20,4,3)
    if i in (77,78,79,80,81,82,108,109,110):
        for key,label,y in [('origin','发局',22),('operator','发件人',30),('destination','到局',43),('country','目的地',54 if i>=108 else 57)]:
            add(key,[59 if key=='country' else 49,y,38,5],label)
    if i in BAGS:
        code([53,41,74,15],human=False)
        add('origin',[56,10,42,5],'发局')
        add('destination',[55,26,65,8],'到局')
        add('transport',[55,67,48,8],'运输信息')
    if i in PARCEL:
        code([123,2,65,18] if i==111 else [135,2,67,21])
    if i in DISPATCH:
        code([11,14,83,9],human=False)
    if i==85:
        add('account',[48,27,46,5],'收款账号')
        add('bank',[48,36,46,5],'开户行')
    if i==107:
        add('airport',[47,92,81,6],'卸载机场')
        add('airline',[39,109,36,6],'航空公司')
        add('flight',[103,109,39,6],'航班')
    if i in (157,158):
        add('sender_address',[27,21,49,5],'寄件人地址')
    if i==159:
        add('tracking_number',[87,17,25,5],'邮件号码')
    if i==161:
        add('delivery_office',[14,33,75,6],'投递局')
    if i in (149,150):
        add('destination',[25,height*.49,width*.45,6],'接收局')
        add('origin',[width*.25,height*.78,width*.32,6],'发出局')
    if i==154:
        add('number',[42,7,17,7],'号码')
        add('origin',[43,54,22,8],'发局')
    if i==160:
        for key,y in [('company',36),('address',42),('phone',49),('bank',55)]:
            add(key,[50,y,65,5],dict(company='单位名称',address='单位地址',phone='联系电话',bank='开户银行')[key])
    if i in (162,164,166):
        add('recipient',[39,18 if i!=166 else 27,53,5],'收件人')
        add('pickup_address',[26,34 if i!=166 else 56,15,5],'领取地址')
        add('pickup_time',[63,34 if i!=166 else 62,16,4],'领取时间')
        add('contact_phone',[103 if i!=166 else 38,34 if i!=166 else 68,22,4],'联系电话')
    if i in (163,165):
        add('document_type',[34,40,20,5],'证件名称')
        add('document_number',[34,48,57,5],'证件号码')
    if i==167:
        add('fee',[48,19,21,5],'欠资金额')
    if i==168:
        add('tracking_number',[90,44,26,6],'邮件号码')
        add('sender',[41,86,74,9],'寄件人名址')
        add('recipient',[41,103,74,9],'收件人名址')
    if i==169:
        add('handler',[58,189,22,6],'经办人')
        add('supervisor',[100,189,18,6],'主管人')
    if i==173:
        lines('remarks','处理意见',19,119,86,6,2)
    if i in (170,171):
        lines('remarks','验单内容',15,65,100,7,8)
        add('attachment',[29,130,86,6],'附件')
    if i==172:
        add('tracking_number',[87,65,31,6],'邮件号码')
        add('recipient',[31,92,85,6],'收件人名址')
        add('sender',[31,101,85,6],'寄件人名址')
    if i==174:
        add('amount',[37,65,53,5],'合计大写')
        add('tracking_number',[66,89,31,6],'邮件号码')
    if i in (176,178,183):
        # A.3 inner 76 x 48 block starts at (18,10) on 105 x 72 stock.
        if i==183:
            lines('address','收件名址',28,16,56,6,6)
        else:
            lines('address','收件名址',10,6,width-20,6,6)
    if i in (177,181,182):
        if i==177:
            lines('recipient','收件名址',42,49,64,8,5)
            lines('sender','寄件人',152,74,55,7,2)
        else:
            lines('sender','寄件名址',12,14,65,6,4)
            lines('recipient','收件名址',width*.48,51,width*.44,7,6)

def detect_cells(form):
    """Find writable rows within enclosed rules. Reject printed cells and occupied areas."""
    scale=6
    w,h=form['paper'].values()
    with fitz.open(stream=base64.b64decode(form['blank_layer']['content']),filetype='svg') as doc:
        pix=doc[0].get_pixmap(matrix=fitz.Matrix(scale*25.4/72,scale*25.4/72),colorspace=fitz.csGRAY)
    gray=np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width)
    ink=np.uint8(gray<168)
    rules=np.zeros_like(ink)
    for kernel in ((28,1),(1,18)):
        rules |= cv2.morphologyEx(ink,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_RECT,kernel))
    rules=cv2.dilate(rules,np.ones((3,3),np.uint8))
    count,_,stats,_=cv2.connectedComponentsWithStats(1-rules)
    for field in form['fill_layer']:
        x,y,b,d=[round(v*scale) for v in field['box']]
        ink[y:y+d,x:x+b]=1
    for x,y,b,d,area in sorted(stats[1:].tolist(),key=lambda r:(r[1],r[0])):
        if x<1 or y<1 or b<34 or d<17 or area<.96*b*d or b*d>w*h*scale*scale*.32:
            continue
        region=ink[y+2:y+d-2,x+2:x+b-2]
        # Select the widest clear span in the lower portion of each cell.
        height=min(24,d-5)
        clear=~region[-height:].any(axis=0)
        edges=np.flatnonzero(np.diff(np.r_[False,clear,False]))
        if not len(edges):
            continue
        left,right=max(edges.reshape(-1,2),key=lambda pair:pair[1]-pair[0])
        if right-left<30 or len(form['fields'])>=250:
            continue
        box=[round(v/scale,3) for v in (x+left+3,y+d-2-height,right-left-2,height)]
        key=f'cell_{len(form["fields"])+1:03}'
        form['fields'][key]=f'表格 {round(box[0],1)} × {round(box[1],1)} mm'
        form['fill_layer'].append(dict(type='field',field=key,box=box,size=min(2.6,round(box[3]*.73,2))))


def finish(form,i):
    if i>=194:
        from atlas_131 import bind
        return bind(form,i)
    if i in REFERENCE:
        return
    add_fields(form,i)
    from extend_fields import extend,indices
    if i in indices:extend(form,i)
    if i in (39,40):
        boxes=([[95,294,389,309],[495,210,574,238],[467,245,574,275],[198,258,233,276]]+
               [[73,y-6,80,y+6] for y in (122,141,177,213,248,267,286,301)]) if i==39 else [[49,210,448,245],[458,222,573,250]]
        for node,(x,y,r,b) in zip(form['fill_layer'],boxes):
            node['box']=[round(v*110/600,3) for v in (x,y,r-x,b-y)]
            if node['type']=='field':node['size']=min(3,node['box'][3]*.65)
        if i==39:
            form['fields']['forward_address']='改寄或退回地址'
            form['fill_layer'].append(dict(type='field',field='forward_address',box=[30,11.2,75,5.5],size=3))
        else:
            for j,y in enumerate([103,146,189]):
                k=f'reason_{j+1}'
                form['fields'][k]=['名址错误','原址查无此人','要求延迟投递'][j]
                form['fill_layer'].append(dict(type='check',field=k,box=[74,y*110/600,3,3]))
    if i in GRID or i in (71,107,117):
        detect_cells(form)
        from grid_names import name_cells
        name_cells(form,i)
    from atlas_131 import realign
    realign(form,i)

