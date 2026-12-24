"""Check the PDF outputs of PostalLabelStudio.exe --verify-large-paper."""
from pathlib import Path
import sys
import pymupdf as pdf
from PIL import Image,ImageChops
root=Path(sys.argv[1])
report=(root/'result.txt').read_text(encoding='utf8')
assert 'FAIL' not in report and 'ERROR' not in report and 'rejected=0' in report
out=pdf.open()
for i,(pw,ph,x,y,w,h) in enumerate([(297,210,0,0,230,170),(210,297,12.5,102,185,93),(420,297,127.3,92.8,190,100)],1):
    inks=[]
    for m in range(3):
        with pdf.open(root/f'hui-dui-{i:03}-{m}.pdf') as doc:
            assert len(doc)==1
            out.insert_pdf(doc)
            page=doc[0]
            assert abs(page.rect.width*25.4/72-pw)<.1 and abs(page.rect.height*25.4/72-ph)<.1
            p=page.get_pixmap(dpi=300,colorspace=pdf.csGRAY,alpha=True)
            im=Image.frombytes('LA',(p.width,p.height),p.samples)
            box=[v*25.4/300 for v in im.getbbox()]
            ink=ImageChops.subtract(im.getchannel('A'),im.getchannel('L'))
            assert ink.getbbox()
            inks.append(ink)
            if m!=1:
                assert max(abs(v-r) for v,r in zip(box,[x,y,x+w,y+h]))<.15,box
            else:
                assert box[0]>=x-.1 and box[1]>=y-.1 and box[2]<=x+w+.1 and box[3]<=y+h+.1
            print(i,m,[round(v,3) for v in box])
    diff=ImageChops.difference(inks[2],ImageChops.lighter(*inks[:2]))
    print('max gray delta',diff.getextrema()[1])
    assert diff.getextrema()[1]<=2
out.save(root/'PostGlass-099-A4-A3.pdf')
