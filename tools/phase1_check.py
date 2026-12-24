"""Run after check_hd and --catalog-benchmark. No source images are modified."""
from pathlib import Path
import json,re,base64,collections
import pymupdf as pdf

def check():
    pack=Path('out/compiled26')
    index=json.loads((pack/'catalog-index.json').read_bytes())
    paths=json.loads((pack/'catalog-paths.dat').read_bytes())
    data=(pack/'catalog-art.dat').read_bytes()
    docs={d['id']:d for directory in ('atlas','templates') for p in Path(directory).rglob('*.cpform') for d in [json.loads(p.read_bytes())]}
    atlas=[d for d in docs.values() if d['id'].startswith('hd-')]
    assert all(d['catalog']['group'] and d['paper_material'] for d in docs.values())
    assert not any(re.fullmatch('p[0-9]+_[0-9]+',k) for d in atlas for k in d['fields'])
    verified=0
    for meta,start,size in index:
        src=docs[meta['id']]
        d=json.loads(data[start:start+size])
        for side in [d]+([d['back']] if 'back' in d else []):
            b=side['blank_layer']
            raw=re.sub(r'@([0-9]+);',lambda m:paths[int(m[1])],b['content'])
            b['content']=base64.b64encode(raw.encode()).decode()
            verified+=1
        assert d==src,meta['id']
    results=json.loads(Path('out/workflow26.json').read_bytes())['clean']
    assert results['search'] and not results['eager'] and not results['rejected'] and results['catalog_ms']<300
    assert results['total']==len(index)
    results.update(atlas=len(atlas),verified_faces=verified,back=sum('back'in d for d in atlas),separate=sum(bool(d['standard'].get('separate_leaves')) for d in atlas),groups=dict(collections.Counter(m['catalog']['group'] for m,*_ in index)))
    print(results)
    Path('out/phase1.json').write_text(json.dumps(results,indent=2))
    q=pdf.open()
    for num in [123,75,111,253,188,124,125,127,128,129,130]:
        d=docs[f'hd-{num:03}']
        for side in ['','back-'] if 'back' in d else ['']:
            w,h=[x*72/25.4 for x in d['paper'].values()]
            page=q.new_page(width=w,height=h)
            page.insert_image(page.rect,filename=str(Path(f'out/hdqa/{num:03}/{side}full.png')))
    q.save('out/phase1-proofs.pdf',deflate=True)
if __name__=='__main__':check()