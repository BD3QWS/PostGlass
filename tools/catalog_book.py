"""Bind printed pages into a three-column inspection book, without re-rendering artwork."""
from catalog_proof import *
import csv
from functools import lru_cache
partial='--draft' in sys.argv
out=pdf.open()
base=root.parent
dest=base/('draft.pdf' if partial else 'PostGlass-222.pdf')
rows=groups()
# Retain traceability to the first run. Substitute complete reruns, never edit proof pages.
retest=root.parent/'retest'/'PostGlass-PDF-28700'
if (root/'job18.pdf').exists():
    for line in (retest/'result.txt').read_text('utf8').splitlines():
        if not line.startswith('PAGE '):continue
        _,local,k,b,m,job,num,x,y,w,h=line.split()
        key=next(a for a in rows if a[1:]==(k,int(b)))
        if not partial:
            name=f'{int(local):03}-{b}.json'
            assert not json.loads((retest/'verified'/name).read_bytes())['issues']
            assert '复原' not in (retest/'ocr'/name).read_text('utf8')
        rows[key][int(m)]=(18,int(num)-1,tuple(map(float,(x,y,w,h))))
font=pdf.Font(fontfile='C:/Windows/Fonts/msyh.ttc')
fontbytes=font.buffer
ink=(.06,.18,.20);green=(.01,.4,.33);muted=(.31,.40,.44);orange=(.71,.23,.05)
white=(1,1,1)
def page():
    global pg
    pg=out.new_page(width=1440,height=760)
    pg.draw_rect(pg.rect,fill=(.945,.966,.963),color=None)
    pg.insert_font(fontname='msyh',fontbuffer=fontbytes)
def label(x,y,s,sz=15,color=ink,width=1300):
    while font.text_length(s,fontsize=sz)>width and sz>10:sz-=.5
    pg.insert_text((x,y),s,fontname='msyh',fontsize=sz,color=color)
def panel(x,y,w,h,c=white):
    pg.draw_rect(pdf.Rect(x,y,x+w,y+h),color=None,fill=c)
def number(i):return f'{i:03}'
def header():
    panel(0,0,1440,7,green)
    label(36,43,'邮境   /   POSTGLASS      +      全库打印校样',16,green)
    label(1070,43,'Microsoft Print to PDF      /      A3    100%',15,muted)
def foot():
    pg.draw_line((36,698),(1404,698),color=(.78,.85,.84))
    label(36,735,'校样按栏宽等比缩放，仅供验收。请使用软件或原始打印文件进行 1:1 输出。',15,muted)
    label(1310,735,f'{len(out):03}   /   {len(rows)+1}',14,green)
docs={}
toc=[]
summary=[]
data=[]
for key,r in sorted(rows.items()):
    pos,k,back=key
    f=json.loads(Path(manifest[k]).read_bytes())
    j=root/'verified'/f'{pos:03}-{back}.json'
    issues=[]
    if isinstance(r.get(2),tuple):
        if not j.exists():
            if partial:continue
            raise ValueError(key)
        q=json.loads(j.read_bytes());issues=q['issues']
        if not partial:assert (root/'ocr'/j.name).exists()
    nodes=(f['back'] if back else f)['fill_layer']
    note=all(n['field'] in ('local_note','back_note') for n in nodes)
    if k=='pb-hui-06':issues=['未确认实物尺寸，未出纸']
    if k in ('hd-176','hd-183'):issues=['空白为签条边框，名址随套打输出']
    if k=='hd-017':issues=['纯条码签，无独立空白本体']
    title=f['name']
    if isinstance(title,dict):title=title['zh-CN']
    desc=('背面 / 第二联' if back else '正面 / 第一联' if f.get('back') else '独立版面')
    status='；'.join(issues) if issues else '仅可选短注' if note else '三模式有输出'
    data.append((pos,k,back,title,desc,nodes,status,issues,f,r))
if not partial:
    assert len({x[0] for x in data})==222
    assert len(data)==sum(1+int('back' in json.loads(Path(p).read_bytes())) for p in manifest.values())
page();header()
label(36,127,'全库三模式打印验收',46)
label(36,175,'按书签定位单式。每个正面、背面或独立联次单独占一页。',20,muted)
for i,(value,caption) in enumerate([(len(set(x[0] for x in data)),'面单库条目'),(len(data),'含关联背面及联次'),(sum(isinstance(t,tuple) for x in data for t in x[-1].values()),'PDF 实际打印页'),(sum(bool(x[7]) for x in data),'例外或待核版面')]):
    x=36+i*345;panel(x,220,332,126);label(x+20,284,str(value),39,green);label(x+20,321,caption,17)
for i,(t,s) in enumerate([('如何比对','左栏检查固定底图，中栏查看实际落印数据，右栏检查两层叠加。短注是附加功能，不代表原件存在业务栏。'),('测试条件','使用模拟数据逐页调用 Windows GDI。300 DPI 检测空页、字段越界与线条交叠；OCR 辅助筛查示例数据，仍需人工核对。'),('缺少原件尺寸','PB 汇 06 正反面需要实测纸型。HD-017 只有动态条码，无空白底图。对应位置保留原因说明。'),('阅读提示','这是排版与打印测试，示例号码不可用于实际业务。PDF 位置精度不包含实体打印机的二次进纸误差。')]):
    y=422+i*66;label(36,y,t,19,green);label(240,y,s,17,ink,1140)
foot()
for pos,k,b,name,desc,nodes,status,issues,f,r in data:
    page();header()
    label(36,94,number(pos)+'    '+name,26,ink,1210)
    label(1260,93,desc,15,green,140)
    size=f['paper']
    stock='待实测' if k=='pb-hui-06' else f"{size['width']:g} × {size['height']:g} mm"
    label(36,133,f"{k}      /      {stock}      /      {len(nodes)} 个落印位置",16,muted)
    label(1040,133,status,16,orange if issues else green,355)
    toc.append([1,f'{pos:03}   {name[:45]} · {desc}',len(out)])
    loc=[]
    for m,h in enumerate(['空白本体','填空套打','完整合成']):
        x=36+460*m;panel(x,163,448,508)
        label(x+17,198,f'0{m+1}    {h}',18,green)
        v=r[m]
        if isinstance(v,str):
            label(x+31,414,status,17,orange,385);loc.append('未打印');continue
        job,n,box=v
        if job not in docs:docs[job]=pdf.open(root/f'job{job}.pdf')
        pg.show_pdf_page(pdf.Rect(x+13,220,x+435,620),docs[job],n,clip=rect(box),keep_proportion=True)
        source=f'job{job}.pdf   /   p.{n+1}'
        label(x+17,651,source,12,muted);loc.append(source)
    foot()
    summary.append([len(out),pos,k,name,desc,status,*loc])
out.set_toc(toc)
out.set_metadata(dict(title='邮境 · 全库三模式打印验收',author='PostGlass'))
out.save(dest,deflate=True,garbage=1)
with dest.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as fp:
    w=csv.writer(fp);w.writerow(['页码','编号','ID','单式','面别','检查','空白','套打','合成']);w.writerows(summary)
print(dest,len(out),dest.stat().st_size)
