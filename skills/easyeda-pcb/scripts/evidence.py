"""Check identity and integrity of review evidence. Results remain reviewer assertions."""
from pathlib import Path
import json
import hashlib

REQUIRED=("native_erc","native_drc","unrouted","copper","schematic_pcb",
          "electrical","mechanical","silk_mask","dfm","cam_netlist","assembly")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify(args,s,nl,rep):
    if not args.evidence:
        rep.unknown("GATE-EVIDENCE","整板","未提供原生检查、人工复核和制造证据清单")
        return
    base=Path(args.evidence).resolve()
    data=json.loads(base.read_text(encoding="utf-8-sig"))
    if not data.get("revision") or data["revision"]!=s.get("revision") or data["revision"]!=(nl or {}).get("revision"):
        rep.unknown("GATE-REV","版本","网表、快照、证据清单的版本缺失或不相符")
    for key in ("snapshot","netlist","journal"):
        val=getattr(args,key)
        if val and data.get(key+"_sha256")!=digest(val):
            rep.unknown("GATE-HASH",key,"检查输入与登记的版本不一致")
    if data.get("routing_changed") is not False and not args.journal:
        rep.unknown("GATE-JOURNAL","布线","改线须提供账本，未改线需明确声明")
    extra = ("high_speed",) if s.get("high_speed") or s.get("requires_high_speed") or s.get("diff_pairs") else ()
    for key in REQUIRED + extra:
        row=data.get("checks",{}).get(key,{})
        status=row.get("status")
        errors = row.get("errors",0)
        if status=="FAIL" or (type(errors) is int and errors>0):
            rep.fail("GATE-CHECK",key,"外部核验发现错误")
            continue
        if status=="NA" and key=="assembly" and row.get("reason"):
            rep.info("GATE-NA",key,row["reason"])
            continue
        if status not in ("PASS","REVIEW") or not row.get("file") or not row.get("reviewer"):
            rep.unknown("GATE-CHECK",key,"未登记复核结论、责任人或证据文件")
            continue
        if (type(errors) is not int or errors<0 or
            (key in ("native_erc","native_drc","unrouted") and "errors" not in row)):
            rep.unknown("GATE-COUNT",key,"缺明确的实际错误或未布线条数")
        count = row.get("unresolved_warnings")
        if type(count) is not int or count < 0:
            rep.unknown("GATE-COUNT",key,"缺未处理警告的有效数量")
        if status=="REVIEW" or (type(count) is int and count>0):
            rep.warn("GATE-REVIEW",key,"仍需人工确认")
        target=base.parent/row["file"]
        if not target.is_file() or not target.stat().st_size or row.get("sha256")!=digest(target):
            rep.unknown("GATE-FILE",key,"文件缺失、空文件或 SHA-256 不符")
        else:
            rep.info("GATE-REF",key,str(target))
