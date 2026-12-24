"""Measure workspace creation and first layout in fresh processes, not OS boot time."""
from pathlib import Path
import tempfile, json, statistics, shutil, subprocess
out=Path('out').resolve()
report={}
with tempfile.TemporaryDirectory(dir=out) as tmp:
    root=Path(tmp)
    exe=shutil.copy2(out/'phase6-x64/PostalLabelStudio.exe',root)
    shutil.copytree(out/'compiled26',root/'atlas/compiled')
    for case in ('clean','legacy'):
        if case=='legacy':
            shutil.copytree(out/'phase6-x64/templates',root/'templates')
        times=[]
        for _ in range(10):
            proc=subprocess.run([exe,'--catalog-benchmark'],cwd=root,timeout=15)
            data=json.loads((root/'startup.json').read_bytes())
            assert data['total']==274 and data['visible']==247 and data['search']
            assert not data['rejected'] and not data['eager']
            times.append(data['catalog_ms'])
        report[case]=dict(times_ms=times,median_ms=statistics.median(times),max_ms=max(times))
print(report)
(out/'qa028/startup.json').write_text(json.dumps(report,indent=2))
assert all(run['max_ms']<10 for run in report.values())
