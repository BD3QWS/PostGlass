from pathlib import Path
import pymupdf as pdf, json,base64,zipfile,jsonschema
out=Path('out/qa020')
src=pdf.open(next(Path('docs').glob('*1to1.pdf')))
book=pdf.open()
schema=json.loads(Path('templates/cpform.schema.json').read_bytes())
validator=jsonschema.validators.validator_for(schema)(schema)
toc=[]
for p in sorted(Path('atlas').glob('*.cpform'))+sorted(Path('templates').rglob('*.cpform')):
    f=json.loads(p.read_bytes())
    validator.validate(f)
    if p.parent!=Path('atlas'):continue
    assert all(n["field"] in f["fields"] for side in [f,f.get("back",{})] for n in side.get("fill_layer",[]))
    n=int(f['provenance']['sources'][1].split('=')[-1])
    raw=base64.b64decode(f['blank_layer']['content'])
    assert b'<image' not in raw
    with pdf.open(stream=raw,filetype='svg') as svg:
        layer=pdf.open(stream=svg.convert_to_pdf(),filetype='pdf')
    a,b=src[n-1].rect,layer[0].rect
    w,h=max(a.width,b.width,230),max(a.height,b.height)
    page=book.new_page(width=2*w+36,height=h+44)
    page.insert_text((12,18),f"{f['id']}    /    1:1 PDF p.{n}",fontsize=10)
    page.insert_text((24+w,18),f"{b.width*25.4/72:g} x {b.height*25.4/72:g} mm    /    {len(f['fill_layer'])} fields",fontsize=10)
    page.show_pdf_page(a+(12,32,12,32),src,n-1)
    page.show_pdf_page(b+(24+w,32,24+w,32),layer,0)
    for field in f['fill_layer']:
        x,y,r,s=field['box']
        rect=pdf.Rect(x,y,x+r,y+s)*pdf.Matrix(72/25.4,72/25.4)
        page.draw_rect(rect+(24+w,32,24+w,32),width=.4,color=(0,.4,.85),fill=(0,.6,1),fill_opacity=.12)
    toc.append([1,f['id']+' '+f['name'][:36],len(book)])
book.set_toc(toc)
book.save(out/'review.pdf',deflate=True,garbage=2)
print(len(book))
with zipfile.ZipFile(out/'PostGlass-data-209.zip','w',zipfile.ZIP_DEFLATED) as z:
    for root in ['atlas','templates']:
        for p in sorted(Path(root).rglob('*')):
            if p.is_file() and p.suffix in ('.cpform','.svg','.json','.png','.pdf'):z.write(p)
with zipfile.ZipFile(out/'PostGlass-data-209.zip') as z:assert z.testzip() is None
