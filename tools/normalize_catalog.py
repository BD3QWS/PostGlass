"""Run after import_020. Build dependency pypinyin==0.55.0."""
from pathlib import Path
import re,json,copy
from pypinyin import lazy_pinyin

def fixed(i,x,y):
    # Bands measured on the specific source plates, in mm, before renaming.
    if i in (123,124,125,134,135) and x<20 and 36<y<40:return True
    if i==123:
        return (85<y<110 and (x<48 or (x<65 and y>102) or 84<x<123) or 118<y<129 or
                129<y<169 and (x<42 or 103<x<136) or 180<y<187 or
                187<y<210 and x<40 or 220<y<225 or 228<y<240 and x<73 or 254<y<259)
    if i==124:
        return (90<y<115 and (x<50 or 85<x<123 or y<94 and x<85) or
                130<y<136 or 137<y<170 and x<40 or 188<y<194 or 194<y<215 and x<40 or 234<y<240 and x>100)
    if i==125:return 215<y<218 or 219<y<239 and 125<x<146
    if i in (127,128,129,130):
        return 257<y<262 and x<77 if i!=130 else 257<y<262 and x<124
    if i==131:return 81<y<86 or 220<y<225 and x<140 or 103<y<108
    if i==134:return 61<y<64 and (x<50 or x>100)
    return False

def rename(d,i):
    fields=d['fields']
    nodes=d['fill_layer']
    for n in list(nodes):
        if n['type']!='field':continue
        x,y,w,h=n['box']
        if i==111 and n['field'] in ('cell_007','cell_010','cell_017','cell_059','cell_060') or i==75 and n['field']=='cell_046':
            nodes.remove(n)
            continue
        if i in (75,111) and fields[n['field']]=='寄件人签名': fields[n['field']]='寄件日期及签名'
        if i==111:
            fields.update(cell_052='收寄局及交寄日期',cell_053='包裹件数',cell_054='证书及发票数量',cell_055='保价金额（SDR）')
        if fixed(i,x,y):
            nodes.remove(n)
            continue
        if not n.get('digit_pitch') and not n.get('rotation') and h>=8 and w>=15 and re.search('地址|名址|详情|说明|备注|批注|内件|事由|原因|意见|内容',fields[n['field']]):
            n.update(multiline=True,valign='top')
    if i in (123,124,125,134,135):
        for n in nodes:
            if n['type']!='field':continue
            x,y,w,h=n['box']
            if 28<y<59:
                if y<33:title='原寄指定经营者'
                elif y<45:title='寄达指定经营者'
                else:title=['原寄互换局及代码','寄达互换局及代码','邮件类别','子类','年份','发运编号','日期'][sum(x>v for v in (50,90,120,135,145,167))]
                fields[n['field']]=title
    if i in (123,124):
        for n in nodes:
            x,y,*_=n['box']
            if n['type']!='field':continue
            title=''
            if 85<y<115:
                if x<84:
                    title=('优先/非优先','M袋','空容器')[int(y>94)+int(y>102)] if i==123 else '总重量'
                    title+='·'+('红签' if x<65 else '白签/蓝签')
                else:
                    title=['邮件内装容器','退回容器','空容器退回'][int(y>94)+int(y>103)]+'·'+['袋','托盘','其他','合计'][sum(x>t for t in (140,158,176))]
            if 130<y<169:
                row=['P或S','G','E','混合邮件','总重量'][sum(y>t for t in (136,144,152,160))] if i==123 else ['P或S','G','E','混合邮件'][sum(y>t for t in (145,153,161))]
                if i==123 and x>130:row=['不超过5公斤的M袋','超过5公斤的M袋','空容器邮袋','免终端费邮件','合计'][sum(y>t for t in (136,144,152,160))]
                title=row+'·'+(['数量','重量','件数','重量'][sum(x>t for t in (70,130,160))] if i==123 else ['容器数','重量','件数'][sum(x>t for t in (80,135))])
            if 186<y<217:
                ry=y-(8 if i==124 else 0)
                title=['挂号邮件','保价邮件','跟踪邮件'][int(ry>194)+int(ry>201)]+'·'+['装件容器数','装件包数','特别清单数','应计附加费件数','免附加费件数','总件数'][sum(x>t for t in (65,91,117,142,168))]
            if i==123 and y>260 and y<266:title=['容器总数','总重量','原寄局代码与寄达局代码组合'][sum(x>t for t in (40,65))]
            if title:fields[n['field']]=title
    used={n['field'] for s in [d,d.get('back',{})] for n in s.get('fill_layer',[])}
    mapping={}
    for key,title in fields.items():
        if key not in used:continue
        if re.fullmatch(r'p\d+_\d+',key):
            stem='_'.join(lazy_pinyin(title,errors='ignore'))[:46] or 'entry'
            mapping[key]=stem+'_'+key[1:]
        else:mapping[key]=key
    d['fields']={mapping[k]:v for k,v in fields.items() if k in mapping}
    for s in [d,d.get('back',{})]:
        for n in s.get('fill_layer',[]):n['field']=mapping[n['field']]

def main():
    files=sorted(Path('atlas').glob('*.cpform'))
    forms={int(p.stem):json.loads(p.read_bytes()) for p in files}
    for i,d in forms.items():
        title=d['name']
        group=('historical' if re.search(r'历史|旧版|旧式|民国|19[456789]\d年|中国人民邮政',title) else
               'special' if re.search('汇兑|汇款|储蓄|金融|邮发|报刊|日戳|戳印',title) else
               'international' if re.search(r'国际|UPU|台港澳|港澳台|台湾|CN *\d|CP *\d|邮 *2\d{3}',title) else 'domestic')
        codes=list(dict.fromkeys(re.findall(r'(?:邮特|邮发|邮|汇兑|CN|CP|PB 汇) *[0-9]{2,4}T?',title)))
        d['catalog']=dict(group=group,number_prefixes=codes)
        if i==35:d['catalog'].update(variant_set='you-1120',variant='DL',variant_order=0)
        rename(d,i)
    # These are separate physical leaves. Never send them to the duplex driver.
    leaves=[(90,91),(157,158),(198,199),(200,201),(207,208),(226,225),(233,232),(246,247),(281,282)]
    for a,b in [(72,74)]+leaves:
        f,r=forms[a],forms[b]
        assert f['paper']==r['paper']
        f['back']={k:copy.deepcopy(r[k]) for k in ('blank_layer','fill_layer')}
        match={v:k for k,v in f['fields'].items() if list(f['fields'].values()).count(v)==1}
        for n in f['back']['fill_layer']:
            k=n['field']
            if r['fields'][k] in match and list(r['fields'].values()).count(r['fields'][k])==1:
                n['field']=match[r['fields'][k]]
                continue
            if k in f['fields'] and f['fields'][k]!=r['fields'][k]:n['field']='stub_'+k
            f['fields'][n['field']]=r['fields'][k]
        if a!=72:
            f['standard']['separate_leaves']=True
            f['name']=f['name'].split(' ｜ ')[0]+' ｜ '+r['name'].split(' · ')[-1]
            f['provenance']['sources']=list(dict.fromkeys(f['provenance']['sources']+r['provenance']['sources']))
            f['paper_material']=f['paper_material'].split('；另联：')[0]+'；另联：'+r['paper_material']
            keep={n['field'] for s in [f,f['back']] for n in s['fill_layer']}
            f['fields']={k:v for k,v in f['fields'].items() if k in keep}
    for i,d in forms.items():
        if 'back' in d and i not in (72,226,233):
            forms[i+1]['catalog']['merged_into']=d['id']
    for i,j in [(225,226),(232,233)]:
        forms[i]['catalog']['merged_into']=forms[j]['id']
    forms[111]['back']['fill_layer'][0]['box']=[170,138,30,3.2]
    from postal_rules26 import apply
    apply(forms)
    from finish027 import apply as finish027
    finish027(forms)
    from paper_colors import apply as paper_colors
    paper_colors(forms)
    for p in files:p.write_text(json.dumps(forms[int(p.stem)],ensure_ascii=False),'utf8')
if __name__=='__main__':main()
