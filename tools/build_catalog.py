"""Compile self-contained CPFORMs to a lazy, lossless distribution catalog."""
from pathlib import Path
import json,re,base64,sys,zlib

def dump(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'))
def build(target):
    target.mkdir(exist_ok=True,parents=True)
    ui=Path('src/ui.cpp').read_text('utf8').split('constexpr AtlasAlias atlasAliases[] = {')[1].split('};')[0]
    aliases=dict(re.findall(r'\{"([^"]+)",\s*"([^"]+)"\}',ui))
    atlas={p.stem:json.loads(p.read_bytes()) for p in sorted(Path('atlas').glob('*.cpform'))}
    legacy=[json.loads(p.read_bytes()) for p in sorted(Path('templates').rglob('*.cpform'))]
    assert len(set(aliases)-{d['id'] for d in legacy})==0
    for key in aliases.values():
        assert atlas[key[3:]]['standard']['print_policy']=='all',key
    entries=[]
    pool={}
    def token(m):
        return '@'+str(pool.setdefault(m[0],len(pool)))+';'
    with (target/'catalog-art.dat').open('wb') as f:
        for d in legacy+list(atlas.values()):
            if d['id'] in aliases or d.get('catalog',{}).get('merged_into'):continue
            for face in [d]+([d['back']] if 'back' in d else []):
                b=face['blank_layer']
                assert b['format']=='svg'
                svg=base64.b64decode(b['content'],validate=True).decode()
                assert not re.search(r'<!DOCTYPE|<!ENTITY|<\s*(?:\w+:)?image\b|\bhref\s*=|data:image|@\d+;',svg,re.I)
                b['content']=re.sub(r' d="[^"]{60,}"',token,svg)
            data=dump(d).encode()
            meta={k:v for k,v in d.items() if k not in ['fields','fill_layer','blank_layer','back','counter']}
            # Full provenance, printing instructions and stock details load on activation.
            for key in ('recommended_paper_size_mm','paper_material','printer_type_hint','feed_edge','provenance','units','version'):
                meta.pop(key,None)
            if 'standard' in meta:
                meta['standard']={k:v for k,v in meta['standard'].items() if k in ('physical_verified','print_policy','separate_leaves','reference_back')}
            meta['field_count']=len(d['fields'])
            meta['fields']={k:v for k,v in d['fields'].items() if k in ['local_note','back_note']}
            if 'back' in d:meta['back']={}
            entries.append([meta,f.tell(),len(data)])
            f.write(data)
    (target/'catalog-paths.dat').write_text(dump(list(pool)),'utf8')
    (target/'catalog-index.json').write_text(dump(entries),'utf8')
    print('indexed',len(entries),'paths',len(pool))
if __name__=='__main__':build(Path(sys.argv[1]))