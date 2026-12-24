"""Run after the native export and workflow diagnostics."""
from pathlib import Path
import json
import pymupdf as pdf
import zxingcpp
from PIL import Image

root=Path('out/qa028')
pink=(250,218,221)
white=(255,255,255)
report={}
for name in ('068','093'):
    form=json.loads(Path(f'atlas/{name}.cpform').read_bytes())
    assert form['standard']['preview_paper_rgb']==0xFADADD
    assert any(n['type']=='barcode' and n['white_background'] for n in form['fill_layer'])
for mode in ['pink','ink','overlay']:
    with pdf.open(root/f'cp74-{mode}.pdf') as doc:
        page=doc[0]
        assert not page.get_images()
        pix=page.get_pixmap(dpi=600)
        im=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
        def sample(x,y):
            return im.getpixel((round(x*600/25.4),round(y*600/25.4)))
        assert sample(30,10)==(pink if mode=='pink' else white),(mode,sample(30,10))
        assert sample(1.5,17)==white
        codes=[b.text for b in zxingcpp.read_barcodes(im)]
        assert codes==['VV000009013CN'],codes
        report[mode]=dict(paper=sample(30,10),quiet=sample(1.5,17),codes=codes)
        if mode=='pink':pix.save(str(root/'cp74.png'))
report['startup']=json.loads(Path('out/workflow26.json').read_bytes())
for test in ['clean','legacy_directory']:
    data=report['startup'][test]
    assert data['catalog_ms']<10 and data['eager']==data['rejected']==0
print(report)
(root/'regression.json').write_text(json.dumps(report,indent=2))
