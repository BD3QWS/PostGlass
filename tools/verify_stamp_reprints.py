"""Verify the actual installed application printouts, then bind the original PDF pages."""
from pathlib import Path
import hashlib,json
import pymupdf as pdf
import numpy as np
root=Path("out/test22")
book=pdf.open()
toc=[]
report={}
def add(file,titles):
    with pdf.open(root/(file+'.pdf')) as doc:
        assert len(doc)==len(titles)
        for p,name in zip(doc,titles):
            assert len(p.get_pixmap(dpi=60).samples)>0 and p.get_bboxlog()
            toc.append([1,name,len(book)+p.number+1])
        book.insert_pdf(doc)
for file,title in [('envelope-final','邮 1120 保价信封'),('receipt','邮 1117 国内邮政回执')]:
    add(file,[title+' · 工作台打印'])
    add(file+'-reprint',[title+' · 历史重印'])
    def pixels(index):
        pix=book[index].get_pixmap(dpi=300)
        return np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width,3)
    a,b=pixels(len(book)-2),pixels(len(book)-1)
    assert np.count_nonzero(a<200)>5000
    diff=int(np.count_nonzero(np.any(a!=b,axis=2)))
    assert diff==0
    report[title]={'dpi':300,'different_pixels':diff,'pixel_sha256':hashlib.sha256(a).hexdigest()}
add('stamps',['业务与文化戳 · 原字','业务与文化戳 · 换字','日戳及航空戳 · 原字','日戳及航空戳 · 换字','信封 · 空白','信封 · 套打','信封 · 合成'])
assert np.array_equal(np.minimum(pixels(8),pixels(9)),pixels(10))
book.set_toc(toc)
book.save(root/'PostGlass-0.9.22-QA.pdf',garbage=3,deflate=True)
with pdf.open(root/'PostGlass-0.9.22-QA.pdf') as check:
    assert len(check)==len(check.get_toc())==11
(root/'comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
print(report)
