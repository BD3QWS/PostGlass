"""Forms on pp.94-97. Coordinates measured on the 1.5x PDF plate proofs."""
def bind(f,i):
    if i not in (188,190,192):
        return
    width,height={188:(749,554),190:(694,350),192:(664,350)}[i]
    sx=f['paper']['width']/width
    sy=f['paper']['height']/height
    def add(key,label,x,y,w,h=12,kind="field",cells=0):
        f["fields"][key]=label
        n=dict(field=key,type=kind,box=[round(a*b,4) for a,b in zip((x,y-h/2,w,h),(sx,sy,sx,sy))])
        if kind=="field":
            n['size']=round(min(2.8,h*sy*.73),2)
        if cells:
            n.update(digit_pitch=round(w*sx/cells,5),cell_count=cells)
        f['fill_layer'].append(n)
    def rows(spec):
        for line in spec.splitlines():
            if line.strip():
                key,label,*coords=line.split()
                add(key,label,*map(float,coords))
    if i==188:
        rows("""
money_order 汇票号码 104 67 100
amount 汇款金额 256 67 77
fee 汇费 365 67 45
handling 手续费 452 67 90
account 汇入账号 105 86 113
merchant 商户号 268 86 73
merchant_name 商户名称 395 86 146
recipient 收款人姓名 114 104 73
recipient_address 收款人地址及电话 280 104 259
remitter 汇款人姓名 114 123 73
remitter_address 汇款人地址及电话 280 123 259
extras 附加业务 104 141 83
card 汇款人账号 270 141 269
message 附言 85 160 452
signature 客户签名 386 176 148
serial 业务流水号 116 207 150
date 汇款日期 321 207 213
operator 操作员工号 116 223 150
authorizer 授权人工号 335 223 200
recipient 收款人姓名 111 247 81
recipient_address 收款人地址及电话 200 294 335
recipient_address_more 收款人地址续行 157 315 240
address_mobile 按址汇款手机号 396 335 138
mobile 汇款人手机号 337 355 200
account 汇入账号 168 375 120
merchant 商户号 420 375 117
remitter_address 汇款人地址及电话 146 405 246
remitter 汇款人姓名 109 429 60
gender 性别 198 429 55
nation 国籍 286 429 53
card 汇款人账号 409 429 127
occupation 职业 84 450 85
document_name 汇款人证件类型 222 450 32
document_id 汇款人证件号码 305 450 103
valid_until 证件有效期 469 450 68
agent 代理人姓名 109 470 60
agent_doc 代理人证件类型 222 470 32
agent_id 代理人证件号码 305 470 103
phone 电话 439 470 97
message 附言 96 491 439
money_order 汇票号码 628 72 97
amount 汇款金额 628 106 97
fee 汇费 608 127 43
handling 手续费 689 127 37
account 汇入账号 627 146 98
merchant 商户号 622 167 100
merchant_name 商户名称 628 187 95
recipient 收款人姓名 637 208 85
receipt_address 收据收款人地址 578 247 144
remitter 汇款人姓名 638 271 83
receipt_sender 收据汇款人地址 578 310 143
card 汇款人账号 636 334 88
extras 附加业务 628 354 95
message 附言 607 375 116
operator 操作员工号 638 415 86
office 汇款机构 628 436 96
clerk 经办员 348 527 71
reviewer 检查员 468 527 73
""")
        add('amount_digits','金额格（8位数字，单位分）',389,258,160,14,cells=8)
        for key,label,y in [('recipient_postcode','收款人邮编',317),('remitter_postcode','汇款人邮编',407)]:
            add(key,label,461.5,y,80,9,cells=6)
        for key,label,x,y in [('cash','现金',263,243),('debit','账户扣款',263,257),('by_address','按址汇款',59,297),('by_code','密码汇款',59,357),('by_account','入账汇款',59,377),('by_merchant','商务汇款',303,377),('ack','投单回执',204,337),('sms','短信回音',263,337),('code_sms','密码汇款短信回音',204,357),('has_message','附言勾选',59,492)]:
            add(key,label,x-2.7,y,5.4,5.4,'check')
    elif i==190:
        rows("""
money_order 汇票号码 103 52 215
amount 取款金额 385 52 285
signature 客户签名 541 90 128
serial 业务流水号 116 121 200
date 取款日期 387 121 282
operator 操作员工号 116 142 200
authorizer 授权人工号 397 142 275
money_order 汇票号码 132 176 229
amount 取款金额 516 176 142
recipient 收款人姓名 132 208 116
document_name 证件名称 362 208 83
issuer 发证机关 556 208 114
verification_code 取款验证码 565 240 106
agent 代理人姓名 132 272 116
agent_doc 代理人证件名称 362 272 83
agent_issuer 代理人发证机关 556 272 114
phone 电话 531 304 140
clerk 经办员 66 336 181
reviewer 检查员 300 336 186
""")
        for key,label,y in [('document_id','收款人证件号码',242),('agent_id','代理人证件号码',306)]:
            add(key,label,129.5,y,273,13,cells=18)
    else:
        rows("""
year 年 198 41 30
month 月 250 41 20
day 日 292 41 20
transaction_number 汇票号或收据号 112 64 134
special_id 特殊业务编号 318 64 129
request 申请事项 112 81 135
fee 手续费 299 81 146
result 申请结果 112 100 332
serial 业务流水号 119 127 126
date 申请日期 305 127 138
operator 操作员工号 119 143 126
authorizer 授权人工号 308 143 48
signature 客户签名 407 143 41
transaction_number 汇票号或收据号 156 219 293
front_02 收款人姓名 98 239 51
front_03 证件名称 202 239 51
front_04 代理人姓名 98 260 51
front_05 代理人证件名称 202 260 51
amended_address 更改后地址 98 281 350
amended_name 更改后姓名 98 302 154
contact_phone 联系电话 307 302 143
clerk 经办员 80 328 159
reviewer 检查员 303 328 145
transaction_number 汇票号或收据号 540 64 89
request 申请事项 540 84 89
date 申请日期 540 103 89
result 申请结果 540 122 89
fee 手续费 540 162 89
remitter 汇款人 540 181 89
operator 操作员工号 540 200 89
special_id 特殊业务编号 563 220 65
""")
        for k,label in enumerate('汇款人退汇 收款人退汇 查询 通知单挂失 密码挂失 解挂失 更改收款人姓名 更改收款人地址 更改收款人手机号'.split()):
            add(f'option_{k+1}',label,[106,221,336][k%3],163+17.5*(k//3),5,5,'check')
        for key,label,y in [('document_id','收款人证件号码',239),('agent_id','代理人证件号码',260)]:
            add(key,label,304.5,y,149,14,cells=18)
