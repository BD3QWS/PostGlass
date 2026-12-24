from import_208 import *
import shutil
from promote_hd import promote

def main():
    source=Path('docs/source_revisions/5dba99243156')
    a=next(source.glob('*atlas.pdf'))
    t=next(source.glob('*1to1.pdf'))
    digest=sha256(a.read_bytes()).hexdigest()
    assert digest.startswith('3a0f24203959') and sha256(t.read_bytes()).hexdigest().startswith('5dba99243156')
    d,u=fitz.open(a),fitz.open(t)
    forms={}
    for p in d:
        ds=p.get_drawings()
        tree=ET.fromstring(p.get_svg_image())
        defs={e.get('id'):e for e in tree.iter() if e.get('id','').startswith('font_')}
        uses=[g for g in tree.iter(NS+'use') if 'data-text' in g.attrib]
        for j,b in enumerate(ds):
            c=b['rect']
            if not b['fill'] or abs(b['fill'][0]-.9333)>.0001 or c.width<250 or c.height<100:continue
            o=len(forms)+1
            i=idx(o)
            f=json.loads(Path(f'archive/atlas019/{i:03}.cpform').read_bytes())
            assert f['provenance']['sources'][1].endswith(f'page={o+7}')
            page=u[o+6]
            w,h=f['paper'].values()
            glyphs=uses
            inner={15,16,35,36,113,114,176,178}
            rect=ds[j+2+int(i in inner)]['rect']
            if i==36:
                def placeholder(g):
                    x,y=map(float,g.get('transform')[7:-1].replace(',',' ').split()[-2:])
                    return 133<(x-rect.x0)*w/rect.width<178 and 69<(y-rect.y0)*h/rect.height<93
                glyphs=[g for g in uses if not placeholder(g)]
                assert len(uses)-len(glyphs)==23,len(uses)-len(glyphs)
            layer=f['blank_layer']
            if i>=295 or i in (30,99,102,112,121):
                layer['content']=extract(page,w,h)
            else:
                sw,sh={13:(36,27),15:(36,31.177),16:(36,31.177),113:(245,170),114:(170,130),176:(94,48)}.get(i,(w,h))
                layer['content']=plate(rect,ds[j+2:],glyphs,defs,sw,sh,i)
                if sw!=w:
                    frame(dict(blank_layer=layer,fill_layer=[]),w,h,*{13:(2,2),15:(4,4),16:(4,4),113:(10,8),114:(10,8),176:(16,11)}[i])
            if i==59:pattern(f,page)
            n=p.number+1
            f['category']=re.sub('^P[0-9]+',f'P{n}',f['category'])
            f['standard']['pdf_pages']=[n]
            f['provenance'].update(source_sha256=digest,sources=[f'atlas.pdf#page={n}',f'{t.name}#page={o+7}'])
            from fields020 import revise
            revise(i,f,page)
            from align020 import align
            align(i,f)
            forms[i]=f
    assert len(forms)==316
    for i,f in forms.items():
        if 'back' in f:
            b=forms[i+1]
            if i in (33,168,211,253,257,277):
                f['back']['fill_layer']=b['fill_layer']
                f['fields'].update(b['fields'])
            layer=f['back']['blank_layer']=b['blank_layer'].copy()
            if b['paper']!=f['paper']:
                w,h=f['paper'].values()
                bw,bh=b['paper'].values()
                s=min(w/bw,h/bh)
                frame(dict(blank_layer=layer,fill_layer=[]),w,h,(w-s*bw)/2,(h-s*bh)/2,s,s)
            f['provenance']['sources']+=b['provenance']['sources']
            f['standard']['pdf_pages']=sorted(set(f['standard']['pdf_pages']+b['standard']['pdf_pages']))
        (ATLAS/f'{i:03}.cpform').write_text(json.dumps(f,ensure_ascii=False),'utf8')
    from normalize_catalog import main as normalize
    normalize()
    shutil.copyfile(a,SOURCE)
    shutil.copyfile(t,Path('docs')/t.name)
    from stamp_assets import build
    build()

if __name__=='__main__':main()
