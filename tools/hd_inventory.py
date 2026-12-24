from pathlib import Path
import json
from promote_hd import mapping
from PIL import Image, ImageDraw
output=Path('tools/qa_compare')
rows=['# 高清图鉴逐张核对 · 0.9.8','','图鉴正背面分卡计数，字段数包含关联背面。表格坐标字段由网格检测生成，未实机校准。','','| 编号 | 图鉴原名 | 模式 | 字段数 | 条码/二维码框 | 主库替换 |','|---|---|---|---:|---:|---|']
cards=sorted(Path('atlas').glob('*.cpform'))
assert len(cards)==193
sheet=Image.new('RGB',(1500,((len(cards)+5)//6)*176),'#e6eeee')
draw=ImageDraw.Draw(sheet)
for k,x in enumerate(cards):
    f=json.loads(x.read_bytes())
    i=int(x.stem)
    mode={'reference':'参考','overlay-only':'仅套打','all':'可套打' if f['fields'] else '固定版'}[f['standard']['print_policy']]
    if set(f["fields"]) & {"local_note","back_note"} and len(f["fields"])==1:mode="固定版＋可选短注"
    if i==17:mode="纯条码，须输入号码"
    nodes=f['fill_layer']+f.get('back',{}).get('fill_layer',[])
    codes=sum(n['type'] in ('barcode','qr') for n in nodes)
    rows.append(f"| {x.stem} | {f['name'].replace('|','／')} | {mode} | {len(f['fields'])} | {codes} | {mapping.get(i,'')} |")
    with Image.open(Path('out/hdqa')/x.stem/'full.png') as im:
        im.thumbnail((240,148))
        a,b=k%6*250,k//6*176
        draw.text((a+5,b+2),'HD-'+x.stem+('  REF' if mode=='参考' else ''),fill='#164338')
        sheet.paste(im,(a+(250-im.width)//2,b+19))
sheet.save(output/'hd098.png')
(output/'hd098.md').write_text('\n'.join(rows)+'\n',encoding='utf8')
print(len(mapping))
