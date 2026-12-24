from pathlib import Path
import csv,re,sys,json
from collections import Counter
import pymupdf as pdf
import numpy as np
root=Path('out/catalogQA')
source=root/'PostGlass-PDF-18032'
rows=list(csv.reader((root/'PostGlass-222.csv').open(encoding='utf-8-sig')))[1:]
book=pdf.open(root/'PostGlass-222.pdf')
print(len(rows),len(book),len(book.get_toc()),Counter(x[5] for x in rows))
assert len(book)==261 and len(rows)==260 and len(set(x[1] for x in rows))==222
assert len(book.get_toc())==260
used=set()
for row in rows:
    pg=book[int(row[0])-1]
    assert row[2] in pg.get_text()
    for i,link in enumerate(row[-3:]):
        if link=='未打印':continue
        assert link not in used
        used.add(link)
        x=36+460*i
        pic=pg.get_pixmap(matrix=pdf.Matrix(.7,.7),clip=pdf.Rect(x+10,219,x+438,621),colorspace=pdf.csGRAY)
        if min(pic.samples)>235:print('low contrast',row[0],row[2],link)
assert len(used)==773
print('pages',len(used))
with (root/'exceptions.csv').open('w',encoding='utf-8-sig',newline='') as fp:
    w=csv.writer(fp);w.writerow(['页码','序号','ID','名称','面别','说明','本体','套打','合成'])
    w.writerows(x for x in rows if x[5] not in ('三模式有输出','仅可选短注'))
