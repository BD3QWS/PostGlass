"""Promote compatible atlas artwork after rebuilding either template collection."""
from pathlib import Path
import base64
import json

receipts = dict(destination="front_01", recipient="front_02", weight="front_03", fee="front_04")
pickup = dict(pickup_address="recipient_address", document_number="back_01")
aliases = {
    18: receipts, 20: receipts,
    28: dict(recipient_address="recipient_more", sender_address="sender_more", qr_data="service_qr"),
    29: dict(route="sorting_code", qr_data="service_qr"),
    41: dict(route="sorting_code", qr_data="service_qr"),
    33: dict(address="sender_address"), 37: dict(agent="sealing_staff"),
    38: dict(registration="registration_number"), 160: dict(company="front_01", phone="front_02"),
    162: pickup, 164: pickup,
    166: dict(pickup_address="front_01", pickup_time="front_02", contact_phone="front_03"),
    53: dict(fee="handling_fee"),
    55: dict(address_3="organisation", address_4="recipient", address_5="country")
}
ids = {35:"1120-dl",26:"1106-a",18:"1101-a",20:"1101-b",22:"1101-c",28:"1106-b-parcel",29:"1106-b-express",
       41:"te-2001",33:"1117",37:"1222",32:"1113",38:"1126",160:"1126-a",162:"1402",
       164:"1403",166:"1404",39:"1407",40:"1410"}
mapping = {i:"you-"+name for i,name in ids.items()}
mapping.update({i:"int-2022-"+name for i,name in {
    43:"you-2111",42:"you-2122",46:"sal",49:"insured",51:"ships",48:"cn04",
    53:"postage-due",55:"ibrs-dl"}.items()})
mapping.update({188:"hui-dui-001",190:"hui-dui-002",192:"hui-dui-003"})
mapping.update({13:"stamp-postage-due",14:"seal-insured-parcel",15:"stamp-soldier"})

def promote():
    from annotation_boxes import annotate
    for p in Path("templates").rglob("*.cpform"):
        f=json.loads(p.read_bytes())
        if "back" in f and not f["back"]["fill_layer"]:
            annotate(f,p.stem,True)
            if f["back"]["fill_layer"]:
                p.write_text(json.dumps(f,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    for i, name in mapping.items():
        target = next(Path("templates").rglob(name+".cpform"))
        old = json.loads(target.read_bytes())
        hd = json.loads(Path(f"atlas/{i:03}.cpform").read_bytes())
        if i==35:old['fields'].pop('back_note',None)
        rename = aliases.get(i,{})
        fields = {rename.get(k,k):v for k,v in hd["fields"].items()}
        if len(fields)!=len(hd["fields"]) or old["fields"].keys()-fields.keys() or ("back" in old and "back" not in hd):
            raise ValueError((name,old["fields"].keys()-fields.keys()))
        hd["fields"] = fields
        for k in ("name","id","category","catalog"):
            hd[k] = old[k]
        for side, file in [(hd,"blank_layer.svg"),(hd.get("back"),"back_layer.svg")]:
            if not side:
                continue
            for node in side["fill_layer"]:
                node["field"] = rename.get(node["field"],node["field"])
            target.with_name(file).write_bytes(base64.b64decode(side["blank_layer"]["content"]))
        target.write_text(json.dumps(hd,ensure_ascii=False,indent=2)+"\n", encoding="utf8")

if __name__ == "__main__":
    promote()
