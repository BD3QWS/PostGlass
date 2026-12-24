from catalog_proof import *
from import_208 import idx
original=pdf.open('docs/postal_hd_remaster_truescale_1to1.pdf')
numbers={idx(o):o+7 for o in range(1,317)}
book=pdf.open()
docs={}
toc=[]
proofs={}
for folder in sys.argv[1:]:
    source=Path(folder)
    assert 'done ' in (source/'result.txt').read_text('utf8')
    manifest.update(json.loads((source.parent/'manifest.json').read_bytes()))
    import catalog_proof
    catalog_proof.root=source
    for (i,k,b),r in groups().items():
        evidence=source/'verified'/f'{i:03}-{b}.json'
        proofs[k,b]=(source,r,evidence)
expected={(k,side) for k,v in manifest.items()
          for side in range(1+int('back' in json.loads(Path(v).read_bytes())))}
assert set(proofs)==expected,expected.symmetric_difference(proofs.keys())
for (k,b),(source,r,evidence) in sorted(proofs.items()):
    assert set(r)=={0,1,2} and all(isinstance(loc,tuple) or (k=="hd-017" and m==0) for m,loc in r.items())
    assert not json.loads(evidence.read_bytes())['issues'],evidence
    assert (source.parent/('atlas' if k.startswith('hd-') else 'templates')/Path(manifest[k]).name).read_bytes()==Path(manifest[k]).read_bytes(),k
    f=json.loads(Path(manifest[k]).read_bytes())
    p=book.new_page(width=1920,height=798)
    label=k+'   '+f['name']+('   ·   背面' if b else '')
    paper=f['paper']
    label+=f"    {paper['width']:g} × {paper['height']:g} mm"
    if k.startswith('hd-'):
        ref=numbers[int(k[3:])+b]
        p.show_pdf_page(pdf.Rect(28,115,480,751),original,ref-1)
        legend='实寸原稿   P'+str(ref)
    else:
        legend='旧编号兼容测试'
        p.insert_text((40,200),'原有模板独立打印，图册版请查看 hd 编号',fontname='china-s',fontsize=14)
    p.draw_rect(pdf.Rect(28,65,480,100),fill=(.9,.96,.955),color=None)
    p.insert_text((40,89),legend,fontname='china-s',fontsize=16,color=(0,.29,.26))
    p.insert_text((28,40),label,fontname='china-s',fontsize=min(19,1380/len(label)),color=(0,.29,.26))
    toc.append([1,label,len(book)])
    for m,t in enumerate(['空白本体','填空套打','完整合成']):

        x=498+470*m
        p.draw_rect(pdf.Rect(x,65,x+452,100),fill=(.90,.96,.955),color=None)
        p.insert_text((x+12,89),t,fontname='china-s',fontsize=16,color=(0,.29,.26))
        if isinstance(r[m],str):
            p.insert_text((x+8,228),r[m],fontname='china-s',fontsize=16)
            continue
        job,n,box=r[m]
        j=source/f'job{job}.pdf'
        if j not in docs:docs[j]=pdf.open(j)
        p.show_pdf_page(pdf.Rect(x,115,x+452,751),docs[j],n,clip=rect(box))
    p.insert_text((28,779),f'PostGlass 0.9.19     /     Microsoft Print to PDF     /     {len(book):02}',fontsize=11,color=(.25,.35,.37))
    p.insert_text((1180,779),'各栏等比缩放，仅用于对照。纸张尺寸见页首。',fontsize=12,fontname='china-s')
for q in sorted(Path('atlas').glob('*.cpform')):
    f=json.loads(q.read_bytes())
    if f['standard']['print_policy']=='all':continue
    ref=numbers[int(q.stem)]
    p=book.new_page(width=1100,height=798)
    label=f"{f['id']}   {f['name']}   ·   仅供参考   P{ref}"
    toc.append([1,label,len(book)])
    p.insert_text((28,40),label,fontname='china-s',fontsize=min(16,1030/len(label)))
    p.show_pdf_page(pdf.Rect(30,70,1070,750),original,ref-1)
book.set_toc(toc)
dest=Path('out/qa019/PostGlass-019-fields.pdf')
book.save(dest,deflate=True)
print(len(book),dest.stat().st_size)
pdf.open(dest)[0].get_pixmap(matrix=pdf.Matrix(.5,.5)).save('out/qa019/check.png')
