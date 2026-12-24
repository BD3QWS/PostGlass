"""Run on Windows with Microsoft Print to PDF. Does not change installed data."""
from pathlib import Path
from PIL import Image
import pymupdf as pdf
import json, shutil, subprocess, tempfile, zxingcpp

out=Path("out").resolve()
with tempfile.TemporaryDirectory(dir=out) as folder:
    root=Path(folder)
    exe=shutil.copy2(out/"phase6-x64/PostalLabelStudio.exe",root)
    shutil.copytree(out/"compiled26",root/"atlas/compiled")
    def bench():
        subprocess.run([exe,"--catalog-benchmark"],cwd=root,check=True,timeout=30)
        return json.loads((root/"startup.json").read_bytes())
    clean=bench()
    shutil.copytree(out/"phase6-x64/templates",root/"templates")
    upgrade=bench()
    assert (clean['total'],clean['visible'])==(upgrade['total'],upgrade['visible'])
    subprocess.run([exe,"--workflow-check"],cwd=root,check=True,timeout=90)
    job,=root.glob('workflow-*')
    files=[p for p in (job/'Data').rglob('*') if p.suffix in ('.pgjob','.json')]
    assert len(files)==2
    hist,=[p for p in files if p.suffix=='.pgjob']
    assert hist.stat().st_size<2000000
    print("100-row history bytes",hist.stat().st_size)
    qa=out/'qa027';qa.mkdir(exist_ok=True)
    shutil.copy2(job/'offline.pdf',qa/'offline.pdf')
    shutil.copy2(job/'hundred.pdf',qa/'hundred.pdf')
    (qa/'history.json').write_text(json.dumps(dict(rows=100,records=1,bytes=hist.stat().st_size)))
    for p in files:
        assert p.read_bytes()==(job/'new'/p.relative_to(job)).read_bytes()
    codes=[]
    with pdf.open(job/'csv.pdf') as doc:
        assert len(doc)==2
        for page in doc:
            pix=page.get_pixmap(dpi=300,colorspace=pdf.csGRAY)
            found,=zxingcpp.read_barcodes(Image.frombytes('L',(pix.width,pix.height),pix.samples))
            codes.append(found.text)
    assert codes==['RR000009013CN','RR000009027CN']
    shutil.copy2(job/'csv.pdf',out/'csv26.pdf')
    report=dict(clean=clean,legacy_directory=upgrade,restored_files=len(files),csv=codes)
    print(report)
    (out/'workflow26.json').write_text(json.dumps(report,indent=2))
