"""Collect only outlines actually used in the proof source, keyed by face and Unicode."""
from pathlib import Path
import xml.etree.ElementTree as ET
import pymupdf as pdf
import re
doc=pdf.open('docs/postal_hd_remaster_truescale_1to1.pdf')
found={}
for p in doc:
 chars={}
 for span in p.get_texttrace():
  if not span['font'].startswith('FZFSJW'):continue
  for c,gid,(x,y),_ in span['chars']:
   if (0x4e00<=c<=0x9fff or chr(c).isdigit()) and c not in found:
    chars[c,round(x,1),round(y,1)]=gid
 if not chars:continue
 svg=ET.fromstring(p.get_svg_image())
 defs={x.get('id'):x for x in svg.iter() if x.get('id')}
 for node in svg.iter():
  t=node.get('data-text','')
  if len(t)!=1 or ord(t) in found:continue
  ref=node.get('{http://www.w3.org/1999/xlink}href','')[1:]
  if ref not in defs:continue
  x,y=map(float,node.get('transform')[7:-1].replace(',',' ').split()[-2:])
  gid=chars.get((ord(t),round(x,1),round(y,1)))
  if gid is None or not ref.endswith('_'+str(gid)):continue
  paths=[v.get('d') for v in defs[ref].iter() if v.get('d')]
  if paths:found[ord(t)]=' '.join(paths)
assert all(ord(c) in found for c in '北京0123456789')
Path('src/stamp_letters.inc').write_text(''.join('{'+str(k)+',R"glyph('+v+')glyph"},\n' for k,v in sorted(found.items())),'utf8')
print(len(found))
