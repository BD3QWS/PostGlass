"""Run on Windows after building the HistoryProbe target. Uses only a disposable profile."""
from pathlib import Path
import csv,hashlib,subprocess,struct,tempfile,zlib,shutil

root=Path('out/accept097').resolve()
probe=Path('out/phase6-x64/HistoryProbe.exe').resolve()
src=root/'original'
def inventory(p):
    return {x.relative_to(p): hashlib.sha256(x.read_bytes()).hexdigest() for x in p.rglob('*') if x.is_file()}
with tempfile.TemporaryDirectory(dir=root) as tmp:
    temp=Path(tmp)
    profile=temp/'新电脑'
    package=temp/'迁移.pgbackup'
    subprocess.run([probe,'--backup-test',src,package],check=True)
    assert inventory(src/'Data')==inventory(root/'original-fresh/Data')
    rows=list(csv.reader(open(str(package)+'.csv',encoding='utf-8-sig',newline='')))
    assert len(rows)==3 and all(len(r)==9 for r in rows)
    assert set(r[3] for r in rows[1:])=={'完整合成','填空套打'}
    subprocess.run([probe,'--restore-check',profile,package],check=True)
    dst=profile/'Data'
    assert inventory(src/'Data')==inventory(dst)
    data=package.read_bytes()
    assert zlib.crc32(data[:-4])==struct.unpack('<I',data[-4:])[0]
    pos=8
    names=[]
    for _ in range(6):
        n=struct.unpack_from('<I',data,pos)[0]
        pos+=4
        names.append(data[pos:pos+n].decode())
        pos+=n
        pos+=4+struct.unpack_from('<I',data,pos)[0]
    (dst/names[0]).write_bytes(b'local-only-test')
    (dst/'unrelated.txt').write_text('untouched')
    before=inventory(dst)
    def reject(raw):
        bad=temp/'bad.pgbackup'
        bad.write_bytes(raw)
        assert subprocess.run([probe,'--restore-check',profile,bad],capture_output=True).returncode==1
        assert inventory(dst)==before
    reject(data[:-4])
    reject(data[:-1]+bytes([data[-1]^1]))
    fake=data[:-4].replace(b'Templates\\',b'..\\xxxxx\\x',1)
    assert fake!=data
    reject(fake+struct.pack('<I',zlib.crc32(fake)))
    with (dst/names[-1]).open('rb'):
        reject(data)
    assert not list(dst.glob('.restore-*'))
    print('PASS CSV, 6 files byte-identical, Unicode profile, truncated, CRC, traversal, locked target rollback')
