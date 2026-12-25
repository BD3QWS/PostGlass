"""Derive the three layouts from the user's atlas, retaining only original P.P. paths."""
import base64
from xml.etree import ElementTree as E

def apply(forms):
    for i,d in forms.items():
        for face in [d,d.get('back',{})]:
            for n in face.get('fill_layer',[]):
                if i==69 and n['field']=='number':n.update(postal_rule='insured',format='s10')
                if i in (68,69,93) and n.get('postal_rule')=='s10':n['postal_rule']='insured'
                if i in (65,66) and n.get('postal_rule')=='s10':n['postal_rule']='cn04-s10'
                if n.get('postal_rule') in ('s8','s9') and n['type']=='barcode':
                    n.update(humanReadable=True,white_background=True)
    E.register_namespace('','http://www.w3.org/2000/svg')
    for i in (68,72,87,93,94,95,96):
        d=forms[i]
        b=d['blank_layer']
        root=E.fromstring(base64.b64decode(b['content']))
        paper=root[0][0]
        if paper.get('fill')!='none':
            d['standard']['preview_paper_rgb']=int(paper.get('fill')[1:],16)
            paper.set('fill','none')
            b['content']=base64.b64encode(E.tostring(root)).decode()
    for i,frame,first,x,y in [(98,7,145,44,30.5),(99,1,16,46,7),(100,5,35,86,22.5)]:
        d=forms[i]
        b=d['blank_layer']
        tree=E.fromstring(base64.b64decode(b['content']))
        g=tree[0]
        if len(g)==5:continue
        assert len(g)=={98:376,99:635,100:343}[i]
        g[:]=[g[frame],*g[first:first+4]]
        b['content']=base64.b64encode(E.tostring(tree)).decode()
        d['fields']={'permit':'许可编号','office':'机构抬头','recipient':'收件人名址','service':'业务类别'}
        d['fill_layer']=[
            dict(type='field',field='permit',size=2.7,box=[x+17,y+.8,28,4]),
            dict(type='field',field='office',size=2.7,box=[x+17,y+5,28,4]),
            dict(type='field',field='recipient',size=4,box=[73 if i==99 else 44,y+15,74,24],multiline=True,valign='top'),
            dict(type='field',field='service',size=3,box=[135 if i==100 else x+49,y+2,30,6])]
        if i!=98:
            d['fields']['s28']='电子邮资数据（由邮资系统提供）'
            d['fill_layer'].append(dict(type='datamatrix',field='s28',rectangular=i==100,white_background=True,box=[45,20,26,26] if i==99 else [42,19,38,15]))
        d['name']='UPU 电子邮资排版 · '+{98:'无二维符号',99:'S28 方形',100:'S28 矩形'}[i]+'（图鉴示例尺寸）'
        d['standard'].update(print_policy='all',physical_verified=True)
        d['provenance']['note']+=' 沿用图鉴示例画布，非指定信封尺寸。仅保留原版邮资框和 P.P. 字形。'
