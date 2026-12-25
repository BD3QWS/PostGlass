"""Restore choice widgets omitted by the earlier grid detector."""
choices={
70:'优先 非优先 包裹 其他 挂号 保价 汇款 已妥投 已付款 记入账户',
71:'查无此人 拒收 已迁移 无人领取 地址欠详 海关拒收 其他',
75:'礼物 文件 货样 退回商品 商品销售 其他 许可证 证书 发票 退回寄件人 优先 非优先',
91:'退回寄件人 优先 非优先',110:'优先函件 其他函件',119:'查无此人 拒收 禁止进口 已迁移 无人领取 其他',
120:'礼物 文件 商品销售 货样 退回商品 其他',
123:'国际商业回函 件数',124:'普通邮件代收货款 挂号邮件代收货款',125:'含代收货款包裹',
126:'陆路转运 海路转运',127:'火车 船舶 汽车 优先 非优先',128:'优先 航空',
130:'优先 非优先 航空 空运水陆 水陆路 优先航空 非优先邮件 包裹 特快',
131:'路单三七 路单三八 路单四一 路单四七',133:'合并',134:'大宗登单',
136:'优先 非优先 信函 其他函件 印刷品 小包 挂号 保价 包裹 跟踪 回执 代收货款 未投递 内件短少 损毁 延误 未完成 赔偿金额 其他原因 传真 电话 邮件 邮寄 其他方式 转账 汇票 现金 转账账户'}
choices[90]=choices[111]='国际优先 国际经济 '+choices[75]
def extend(f,i,ds,r):
    def add(key,title,box,check=False):
        f['fields'][key]=title
        node=dict(type='check' if check else 'field',field=key,box=[round(v,3) for v in box])
        if not check:node['size']=min(2.65,box[3]*.56)
        f['fill_layer'].append(node)
    if i in choices:
        k=f['paper']['width']/r.width
        sq=[b['rect'] for b in ds if r.contains(b['rect']) and 1.2<b['rect'].width*k<5 and abs(b['rect'].width-b['rect'].height)*k<.05 and len(b['items'])==1 and b['color']]
        assert len(sq)==len(choices[i].split()),i
        for j,(a,n) in enumerate(zip(sq,choices[i].split())):
            add(f'choice{i}_{j}',n,[(a.x0-r.x0)*k+.32,(a.y0-r.y0)*k+.32,a.width*k-.64,a.height*k-.64],True)
    if i==71:
        f['fields']['cell_001']='退回日期'
        add('other_reason','其他退回原因',[9,36.6,38,4])
    if i in (72,73):
        for j,n in enumerate(choices[120].split()):add('category_'+str(j),n,[.9+24*(j//3),30.6+4.8*(j%3),3,3],True)
        for a,n,x,w in [('weight','净重',25,10),('amount','价值币种',36.5,11),('tariff','税则号',49,11),('origin','原产国',61.5,11)]:
            for j in range(3):add(a+str(j),str(j+1)+' · '+n,[x,55+4*j,w,3.6])
        add('total_weight','总重',[25,75,10,7])
        add('total_value','总价值',[49,75,23,7])
    if i in (72,73,120):
        add('category_note','其他类别说明',[56,46 if i==120 else 39.2,10,3.2])
        add('signature_date','日期和寄件人签名',[35 if i!=120 else 40,98 if i==120 else 96,31,5])
    if i==119:
        add('operator','指定经营者',[44,17,22,6])
        add('statement_date','日期',[76,17,21,6])
        add('exchange_office','互换局',[44,26,51,6])

