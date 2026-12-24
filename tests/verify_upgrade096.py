"""Compare captured upgrade inventories and proof output without reading live user documents."""
from pathlib import Path
import hashlib,json,struct
import pymupdf as fitz

out=Path("out")
def load(phase):
    report=json.loads((out/f"upgrade096-{phase}.json").read_text(encoding="utf-8-sig"))
    rows={Path(r["Path"]):r["Hash"] for r in report["files"]}
    return rows,report["links"]
old,links=load("before")
new,current=load("after")
assert links==current and len(links)==3 and all(x["exists"] for x in links)
assert old.keys()==new.keys()
user=[p for p in old if 'AppData' in p.parts]
assert len(user)>=8
for p in user:
    assert old[p]==new[p]==hashlib.sha256(p.read_bytes()).hexdigest().upper(),p
jobs=[]
for p in user:
    if p.suffix!='.pgjob':continue
    data=p.read_bytes()
    n=struct.unpack_from('<I',data)[0]
    meta=json.loads(data[4:4+n])
    form=json.loads(data[4+n:])
    if form['id']!='upgrade-096-123':continue
    assert form==json.loads((out/'accept096'/'upgrade-096-123.cpform').read_bytes())
    assert meta['printer']=='Microsoft Print to PDF'
    assert meta['values'].get('tracking_number')==('PG09600000001' if meta['mode'] else None)
    jobs.append(meta['mode'])
assert sorted(jobs)==[0,1,2]
pdf={}
for name in ('job0','job1','job2','reprint'):
    with fitz.open(out/'accept096'/(name+'.pdf')) as doc:
        assert len(doc)==1
        pdf[name]=hashlib.sha256(doc[0].get_pixmap(dpi=150).samples).hexdigest()
assert len(set(pdf.values()))==3 and pdf['job2']==pdf['reprint']
checks={'matching_user_files':[p.name for p in user],'shortcuts':len(links),'history_modes':sorted(jobs),'pdf150dpi':pdf}
(out/'accept096'/'verification.json').write_text(json.dumps(checks,indent=2),encoding='utf8')
print('PASS',len(user),'unchanged files,',len(links),'links, 3 modes, reprint identical')
