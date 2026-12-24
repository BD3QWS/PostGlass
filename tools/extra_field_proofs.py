from catalog_proof import *
book=pdf.open()
docs={}
toc=[]
for (i,k,b),r in sorted(groups().items()):
    f=json.loads(Path(manifest[k]).read_bytes())
    p=book.new_page(width=1450,height=798)
    label=k+'   '+f['name']+('   ·   背面' if b else '')
    p.insert_text((28,40),label,fontname='china-s',fontsize=19,color=(0,.29,.26))
    toc.append([1,label,len(book)])
    for m,t in enumerate(['空白本体','填空套打','完整合成']):
        j,n,box=r[m]
        if j not in docs:docs[j]=pdf.open(root/f'job{j}.pdf')
        x=28+470*m
        p.draw_rect(pdf.Rect(x,65,x+452,100),fill=(.90,.96,.955),color=None)
        p.insert_text((x+12,89),t,fontname='china-s',fontsize=16,color=(0,.29,.26))
        p.show_pdf_page(pdf.Rect(x,115,x+452,751),docs[j],n,clip=rect(box))
    p.insert_text((28,779),f'PostGlass 0.9.12     /     Microsoft Print to PDF     /     {len(book):02}',fontsize=11,color=(.25,.35,.37))
book.set_toc(toc)
dest=root.parent/'PostGlass-012-fields.pdf'
book.save(dest,deflate=True)
print(len(book),dest.stat().st_size)
pdf.open(dest)[0].get_pixmap(matrix=pdf.Matrix(.5,.5)).save('out/qa012/check.png')
