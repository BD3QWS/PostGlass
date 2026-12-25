"""Compile self-contained CPFORMs to a lazy, lossless distribution catalog with metadata hygiene gate."""
from pathlib import Path
import json,re,base64,sys

FORBIDDEN_KEYWORDS = ("z-library", "1lib", "z-lib", "libgen", "annas-archive")
ABS_PATH_RE = re.compile(r"(?:[A-Za-z]:\\|/Users/|/home/)")
PAGE_PREFIX_RE = re.compile(r"^P\d+\s*·")
CMD_ARGS = {'M': 2, 'L': 2, 'T': 2, 'H': 1, 'V': 1, 'Q': 4, 'S': 4, 'C': 6, 'A': 7, 'Z': 0}
SVG_TOK_RE = re.compile(r"[A-Za-z]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?")
SVG_STRIP_RE = re.compile(r"[\s,]+")
SVG_D_RE = re.compile(r'\sd="([^"]*)"')

def audit_svg_path_data(fid, d):
    if not d.strip():
        return False
    toks = SVG_TOK_RE.findall(d)
    if "".join(toks) != SVG_STRIP_RE.sub("", d):
        raise ValueError(f"SVG path gate failed [{fid}]: unparsed characters in {d[:80]!r}")
    i = 0
    while i < len(toks):
        cmd = toks[i]
        if not cmd.isalpha() or cmd.upper() not in CMD_ARGS:
            raise ValueError(f"SVG path gate failed [{fid}]: invalid command {cmd!r} in {d[:80]!r}")
        need = CMD_ARGS[cmd.upper()]
        i += 1
        cnt = 0
        while i < len(toks) and not toks[i].isalpha():
            cnt += 1
            i += 1
        if (need == 0 and cnt != 0) or (need > 0 and (cnt == 0 or cnt % need != 0)):
            raise ValueError(f"SVG path gate failed [{fid}]: command {cmd!r} got {cnt} args (expected mult of {need})")
    return True

def audit_svg_paths(fid, svg):
    count = 0
    for m in SVG_D_RE.finditer(svg):
        if audit_svg_path_data(fid, m.group(1)):
            count += 1
    return count

def dump(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'))

def audit_metadata(d):
    """Build gate: fail fast on leaked download-site names, absolute local paths, or Pxx category prefixes."""
    fid = d.get('id', '?')
    cat = d.get('category', '')
    if PAGE_PREFIX_RE.match(cat):
        raise ValueError(f"Metadata gate failed [{fid}]: page-polluted category '{cat}'")
    mat = d.get('paper_material', '')
    if '未标' in mat:
        raise ValueError(f"Metadata gate failed [{fid}]: unmarked paper_material '{mat}'")
    blob = dump({
        'name': d.get('name', ''),
        'category': cat,
        'paper_material': mat,
        'provenance': d.get('provenance', {}),
    })
    low = blob.lower()
    for kw in FORBIDDEN_KEYWORDS:
        if kw in low:
            raise ValueError(f"Metadata gate failed [{fid}]: forbidden keyword '{kw}'")
    if ABS_PATH_RE.search(blob):
        raise ValueError(f"Metadata gate failed [{fid}]: absolute local path leaked in metadata")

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
    total_svg_paths=0
    def token(m):
        return '@'+str(pool.setdefault(m[0],len(pool)))+';'
    with (target/'catalog-art.dat').open('wb') as f:
        for d in legacy+list(atlas.values()):
            if d['id'] in aliases or d.get('catalog',{}).get('merged_into'):continue
            audit_metadata(d)
            for face in [d]+([d['back']] if 'back' in d else []):
                b=face['blank_layer']
                assert b['format']=='svg'
                svg=base64.b64decode(b['content'],validate=True).decode()
                assert not re.search(r'<!DOCTYPE|<!ENTITY|<\s*(?:\w+:)?image\b|\bhref\s*=|data:image|@\d+;',svg,re.I)
                total_svg_paths+=audit_svg_paths(d['id'],svg)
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
            # Lightweight capability flags for instant lazy-load filtering & badges
            fl=list(d.get('fill_layer',[]))+list(d.get('back',{}).get('fill_layer',[]))
            meta['has_counter']='counter' in d
            meta['has_barcode']=any(n.get('type') in ('barcode','qr','datamatrix') for n in fl)
            meta['is_fillable']=len(fl)>0 and meta.get('standard',{}).get('print_policy','all')!='reference'
            if 'back' in d:meta['back']={}
            entries.append([meta,f.tell(),len(data)])
            f.write(data)
    pooled_list=list(pool)
    for idx,entry in enumerate(pooled_list):
        audit_svg_paths(f"pool[{idx}]",entry)
    (target/'catalog-paths.dat').write_text(dump(pooled_list),'utf8')
    (target/'catalog-index.json').write_text(dump(entries),'utf8')
    print('indexed',len(entries),'paths',len(pooled_list))
    print('metadata gate: PASS (0 forbidden keywords, 0 abs paths, 0 Pxx categories, 0 unmarked materials)')
    print(f'svg path gate: PASS (0 malformed paths across {total_svg_paths} paths, {len(pooled_list)} pooled)')
if __name__=='__main__':build(Path(sys.argv[1]))