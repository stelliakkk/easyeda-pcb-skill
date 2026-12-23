"""Offline package inventory; never infers connectivity from filenames."""
import argparse
import json
import re
from pathlib import Path
from evidence import digest


def inventory(path):
    data=json.loads(path.read_text(encoding="utf-8-sig"))
    roles=data["files"]
    missing=[]
    issues=[]
    items={}
    layers=data["copper_layers"]
    if type(layers)!=int or not 1<=layers<=64 or not data.get("revision"):
        raise ValueError("缺版本或无效层数")
    required=["outline","drill","mask_top","netlist"]+["copper_"+str(i+1) for i in range(layers)]
    if layers>1: required.append("mask_bottom")
    if data.get("assembly"): required+=["bom","cpl","paste_top"]
    for role in required:
        if role not in roles: missing.append(role)
    seen=set()
    for role,rel in roles.items():
        f=(path.parent/rel).resolve()
        if not f.is_file() or not f.stat().st_size:
            missing.append(role)
            continue
        if f in seen: issues.append(role+" 重用同一文件，核实映射")
        seen.add(f)
        items[role]={"path":rel,"bytes":f.stat().st_size,"sha256":digest(f)}
        raw=f.read_bytes().upper()
        if role.startswith(("copper_","outline","mask_","silk_","paste_")):
            if not (b"%FS" in raw and re.search(rb"%MO(MM|IN)\*",raw) and b"M02*" in raw):
                issues.append(role+" 缺常规 RS-274X 格式、单位或结束标记")
        if role.startswith("drill") and not (re.search(rb"METRIC|INCH|M7[12]",raw) and
                re.search(rb"T[0-9]+",raw) and b"M30" in raw):
            issues.append(role+" 核查 Excellon 单位、刀具表及结束标记")
    return dict(revision=data["revision"],items=items,missing=missing,issues=issues,
                verdict="INCOMPLETE" if missing else "REVIEW" if issues else "INVENTORY_OK",
                scope="仅清单与文件特征。另用独立 CAM 核对层序、图形、钻孔、极性及网表。")


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("manifest",type=Path)
    try:
        report=inventory(ap.parse_args().manifest)
        print(json.dumps(report,ensure_ascii=False,indent=2))
        raise SystemExit(2 if report["missing"] else 3 if report["issues"] else 0)
    except (KeyError,OSError,ValueError,TypeError) as err:
        print(str(err))
        raise SystemExit(2)
