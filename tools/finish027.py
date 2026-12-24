"""Finalize the 2025 CN23 and preserve the unfolded 1224 as a reference only."""
from pathlib import Path
import base64, json, copy

def apply(forms):
    for i in (68,93):
        for node in forms[i]['fill_layer']:
            if node['type']=='barcode':node['white_background']=True
    f=forms[123]
    for key,label,box in [('previous_number','上一封发号码',[169,29.2,26,11]),
                          ('cn65_count','CN 65 路单份数',[39,235.4,9.6,6])]:
        f['fields'][key]=label
        f['fill_layer']=[n for n in f['fill_layer'] if n['field']!=key]
        f['fill_layer'].append(dict(type='field',field=key,box=box,size=2.6,align='center'))
    for i,j in ((75,122),(306,307)):
        f,r=forms[i],forms[j]
        r['catalog']['merged_into']=f['id']
        side=f['back']={k:copy.deepcopy(r[k]) for k in ('blank_layer','fill_layer')}
        f['provenance']['sources']=list(dict.fromkeys(f['provenance']['sources']+r['provenance']['sources']))
        if i==75:
            side['fill_layer'][0]['field']='back_note'
            f['standard']['back_source']='hd-122'
        else:
            f['standard']['reference_back']=True
            side['unfolded_mm']=r['paper']
            layer=side['blank_layer']
            # Uniform fit into the preview only. The original remains in 307.cpform.
            svg=base64.b64decode(r['blank_layer']['content']).decode()
            svg='<svg xmlns="http://www.w3.org/2000/svg" width="220mm" height="120mm" viewBox="0 0 220 120"><g transform="translate(2.85714286 0) scale(0.857142857)">'+svg.split('>',1)[1].rsplit('</svg>',1)[0]+'</g></svg>'
            layer['content']=base64.b64encode(svg.encode()).decode()
if __name__=='__main__':
    forms={int(p.stem):json.loads(p.read_bytes()) for p in Path('atlas').glob('*.cpform')}
    apply(forms)
    for i in (68,75,93,122,123,306,307):
        Path(f'atlas/{i:03}.cpform').write_text(json.dumps(forms[i],ensure_ascii=False),'utf8')
