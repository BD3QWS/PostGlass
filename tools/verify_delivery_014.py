from pathlib import Path
import json,hashlib,csv
proofs={}
for d in sorted(Path('out').glob('proof14?/PostGlass-PDF-*')):
    log=(d/'result.txt').read_text('utf8')
    assert 'done ' in log
    manifest=json.loads((d.parent/'manifest.json').read_bytes())
    print(d.name,log.splitlines()[-1])
    for p in (d/'verified').glob('*.json'):
        data=json.loads(p.read_bytes())
        k=data['id'];side=data['side']
        path=Path(manifest[k])
        proofs[k,side]=(data,d.parent/path.parts[-2]/path.name if k.startswith('hd-') else d.parent/'templates'/path.name)
source=hashlib.sha256(Path('atlas/atlas.pdf').read_bytes()).hexdigest()
with Path('out/qa014/atlas-check.csv').open('w',newline='',encoding='utf-8-sig') as fo:
    write=csv.writer(fo).writerow
    write(['编号','单式名称','版本','面别','填写位置','宽毫米','高毫米','空白本体','填空套打','完整合成','验收图册页码','模板SHA256'])
    for p in sorted(Path('atlas').glob('*.cpform'))+sorted(Path('templates').rglob('*.cpform')):
        f=json.loads(p.read_bytes());k=f['id']
        if k.startswith('hd-'):assert f['provenance']['source_sha256']==source
        ref=f['standard'].get('print_policy')=='reference'
        for side in range(1+int('back' in f and not ref)):
            modes=['参考资料']*3;page=''
            if not ref:
                data,src=proofs[k,side]
                assert not data['issues'] and p.read_bytes()==src.read_bytes(),k
                modes=['通过']*3;page=sorted(proofs).index((k,side))+1
                if k=='hd-017':modes[0]='纯条码无空白底版'
            write([k,f['name'],'高清' if k.startswith('hd-') else '基础','背面' if side else '正面或独立版面',len((f['back'] if side else f)['fill_layer']),f['paper']['width'],f['paper']['height'],*modes,page,hashlib.sha256(p.read_bytes()).hexdigest()])
print('verified',len(proofs),'sides',sum(x['fields'] for x,_ in proofs.values()),'positions')

