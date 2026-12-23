#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rules.py -- 嘉立创 PCB Layout 规范计算器

估算不替代热验证、叠层求解及安规评审。
用法：
  python rules.py width --current 3 --copper 1oz
  python rules.py clearance --voltage 300 --side primary --input-range 150-300
  python rules.py via --thickness 1.6
  python rules.py layers --pins 320 --area-mm2 2500
  python rules.py spacing --trace 0.2
  python rules.py impedance --type microstrip --w 0.2 --h 0.2 --er 4.3
每个子命令都支持 --json。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

MIL_PER_MM = 39.37007874015748
HERE = Path(__file__).resolve().parent
CONSTRAINT_CANDIDATES = [
    HERE.parent / "assets" / "constraints.json",
    HERE / "constraints.json",
]


def load_constraints() -> dict:
    for p in CONSTRAINT_CANDIDATES:
        if p.exists():
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
    raise SystemExit("找不到 assets/constraints.json —— 请确认 skill 目录完整")


def mm(x: float) -> str:
    return f"{x:.2f}mm"


def mil(x: float) -> str:
    return f"{x:.1f}mil"


# ---------------------------------------------------------------- width

def ipc2221_width_mil(current_a: float, delta_t: float, copper_oz: float, external: bool = True) -> float:
    """IPC-2221 载流反解线宽（mil）。用于超出规范表范围时的外推。"""
    k = 0.048 if external else 0.024
    area_mil2 = (current_a / (k * (delta_t ** 0.44))) ** (1 / 0.725)
    thickness_mil = copper_oz * 1.378
    return area_mil2 / thickness_mil


def cmd_width(args) -> int:
    oz = float(args.copper.lower().removesuffix("oz"))
    if not math.isfinite(oz) or oz not in (0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 6):
        raise ValueError("铜厚须以 oz 表示，特殊铜厚按成品铜厚另算")
    w = ipc2221_width_mil(args.current, args.delta_t, oz, args.layer == "outer")
    out = dict(verdict="ESTIMATE", width_mm=math.ceil(w * 0.0254 * 1000)/1000,
               width_mil=round(w, 3), copper_oz=oz, layer=args.layer,
               current_a=args.current, delta_t_c=args.delta_t,
               note=["IPC-2221 经验式初估，以 IPC-2152、实际铜厚和实测温升复核。"])
    if args.pour:
        out["note"].append("铜区只估等截面直线，另查颈缩、开窗与分流。")
    if args.length_mm:
        wmm = args.width_mm or out["width_mm"]
        r = 0.01724*(1+0.00393*(args.temp_c-20))*args.length_mm/(wmm*35*oz)
        out.update(actual_or_estimated_width_mm=wmm, copper_temp_c=args.temp_c,
                   resistance_ohm=r, drop_v=r*args.current, loss_w=r*args.current**2)
    print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else _fmt_simple(out))
    return 0


def cmd_clearance(args):
    # Compare measured values only against an explicitly supplied engineering requirement.
    keys = ["standard","insulation","pollution","material","altitude_m","category",
            "impulse_v","frequency_hz","required_gap","required_creep","gap","creep"]
    missing = [k for k in keys if getattr(args,k) in (None,"")]
    failed = [k for k in ("gap","creep") if getattr(args,k) is not None and
              getattr(args,"required_"+k) is not None and getattr(args,k)<getattr(args,"required_"+k)]
    out = dict(verdict="FAIL" if failed else "UNKNOWN" if missing else "MEETS_INPUT_ONLY",
               missing=missing, violations=failed, voltage=args.voltage,
               basis={k:getattr(args,k) for k in keys},
               note=["仅比较用户提供的已核定限值与实测 mm。旧电压表停用，无安规选表或认证结论。"])
    print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else _fmt_simple(out))
    return 1 if failed else 2 if missing else 0


def _fmt_simple(o: dict) -> str:
    skip = {"input", "note", "source"}
    lines = [f"{k}: {v}" for k, v in o.items() if k not in skip]
    if o.get("note"):
        lines.append("说明：")
        lines += [f"  - {n}" for n in o["note"]]
    if o.get("source"):
        lines.append(f"出处：{o['source']}")
    return "\n".join(lines)


# ---------------------------------------------------------------- via

def cmd_via(args) -> int:
    v = load_constraints()["vias"]
    min_drill = args.drill
    basis = "只向上匹配候选尺寸，按订单复核成品孔径、孔壁铜和孔厚比"
    pool = v["preferred_series"] + v["em_standard_series"]
    pick = min((p for p in pool if p["drill_mil"] >= args.drill),
               key=lambda p:p["drill_mil"], default=None)
    if not pick:
        raise ValueError("超过候选系列，不能自动缩小孔径")
    ratio = args.thickness * MIL_PER_MM / pick["drill_mil"]
    out = {
        "input": {"thickness_mm": args.thickness, "requested_drill_mil": args.drill},
        "min_drill_mil": min_drill,
        "basis": basis,
        "drill_mil": pick["drill_mil"],
        "pad_mil": pick["pad_mil"],
        "thermal_pad_mil": pick.get("thermal_mil"),
        "annular_ring_mil": round((pick["pad_mil"] - pick["drill_mil"]) / 2, 1),
        "hole_to_board_ratio": round(ratio, 2),
        "ratio_ok": ratio <= 6,
        "note": [],
        "source": "TY-45~TY-53 / EM-5.6.5 / EM-5.6.2",
    }
    if ratio > 6:
        out["note"].append(f"孔厚比 {ratio:.2f} 超过 EM 建议 1:6，需工艺确认")
    if pick["drill_mil"] != args.drill:
        out["note"].append(f"请求 {args.drill}mil 不在优选系列或小于最小孔径，已上调到 {pick['drill_mil']}mil")
    out["verdict"] = "CANDIDATE" if ratio <= 6 else "REVIEW"
    print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else _fmt_simple(out))
    return 0


# ---------------------------------------------------------------- layers

def cmd_layers(args) -> int:
    ps = load_constraints()["plane_and_stackup"]
    area_in2 = args.area_mm2 / 645.16
    density = area_in2 / (args.pins / 14) if args.pins > 0 else 0.0

    table = sorted(ps["pin_density_to_layers"], key=lambda r: -r["density_min"])
    pick = table[-1]
    for r in table:
        if density >= r["density_min"]:
            pick = r
            break

    total = pick["total_layers"]
    reasons = [f"Pin 密度 = {area_in2:.2f} in² / ({args.pins}/14) = {density:.2f}"]
    trig = ps["multi_layer_trigger"]
    if args.clock_mhz and args.clock_mhz >= trig["clock_mhz"]:
        total = max(total, 4)  # suggestion only
        reasons.append(f"时钟 {args.clock_mhz}MHz ≥ {trig['clock_mhz']}MHz → 建议评估 4 层（TY-63）")
    if args.rise_ns and args.rise_ns <= trig["rise_time_ns"]:
        total = max(total, 4)  # suggestion only
        reasons.append(f"上升时间 {args.rise_ns}ns ≤ {trig['rise_time_ns']}ns → 建议评估 4 层（TY-63）")

    out = {
        "pin_density_in2_per_pin": round(density, 3),
        "table_row": pick,
        "recommended_total_layers": total,
        "recommended_signal_layers": pick["signal_layers"],
        "reasons": reasons,
        "source": "TY-11~TY-17 / TY-63",
    }
    if total > 8:
        out["reasons"].append(
            f"注意：{total} 层来自 1999 年以通孔插件为主的经验表，现代 HDI/BGA 板常显著低于此值；"
            "该数字只作上限参考，实际层数须结合封装 pitch、成本与打样能力权衡")
    print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else _fmt_simple(out))
    return 0


# ---------------------------------------------------------------- spacing

def cmd_spacing(args) -> int:
    tiers = load_constraints()["trace_width_tiers_bell"]["tiers"]
    tiers = sorted(tiers, key=lambda t: t["trace_mm"])
    pick = None
    for t in tiers:
        if t["trace_mm"] >= args.trace:
            pick = t
            break
    if pick is None:
        pick = tiers[-1]
    out = {
        "requested_trace_mm": args.trace,
        "matched_tier_mm": pick["trace_mm"],
        "line_to_line_mm": pick["line_line_mm"],
        "line_to_pad_mm": pick["line_pad_mm"],
        "line_to_via_mm": pick["line_via_mm"],
        "pad_to_pad_mm": pick["pad_pad_mm"],
        "pad_to_via_mm": pick["pad_via_mm"],
        "via_to_via_mm": pick["via_via_mm"],
        "via_pad_inner_mm": pick["via_pad_inner_mm"],
        "via_pad_outer_mm": pick["via_pad_outer_mm"],
        "via_hole_max_mm": pick["via_finished_hole_max_mm"],
        "note": ["0.12mm 档工艺难度高，非必要不用（BELL-17）"],
        "source": "BELL-16/17/18",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else _fmt_simple(out))
    return 0


# ---------------------------------------------------------------- impedance

def cmd_impedance(args) -> int:
    w = args.w * MIL_PER_MM
    h = args.h * MIL_PER_MM
    t = args.t * MIL_PER_MM
    if args.type.startswith("diff-") and not args.s:
        raise ValueError("差分边距 --s 必填且为正")
    s = (args.s or 0) * MIL_PER_MM
    er = args.er

    if args.type == "microstrip":
        z0 = 87 / math.sqrt(er + 1.41) * math.log(5.98 * h / (0.8 * w + t))
    elif args.type == "stripline":
        z0 = 60 / math.sqrt(er) * math.log(4 * h / (0.67 * math.pi * (0.8 * w + t)))
    elif args.type == "diff-microstrip":
        z0 = 87 / math.sqrt(er + 1.41) * math.log(5.98 * h / (0.8 * w + t))
        zdiff = 2 * z0 * (1 - 0.48 * math.exp(-0.96 * s / h))
        z0 = zdiff
    elif args.type == "diff-stripline":
        z0 = 60 / math.sqrt(er) * math.log(4 * h / (0.67 * math.pi * (0.8 * w + t)))
        z0 = 2 * z0 * (1 - 0.347 * math.exp(-2.9 * s / h))
    else:
        raise SystemExit("type 只支持 microstrip / stripline / diff-microstrip / diff-stripline")

    out = {
        "type": args.type,
        "s_mm": args.s, "verdict":"ESTIMATE",
        "z_ohm": round(z0, 1),
        "w_mm": args.w, "h_mm": args.h, "t_mm": args.t, "er": er,
        "note": [
            "经验公式（IPC-2141 简化式），无固定精度保证，只用于初选叠层与线宽",
            "正式值必须用板厂阻抗计算器或场求解器复算，并在下单时标注阻抗控制层（TY-6.3.1.1）",
        ],
        "source": "stackup-and-impedance.md",
    }
    if z0 <= 0 or not math.isfinite(z0):
        raise ValueError("阻抗模型超出范围")
    if args.target:
        out["target_ohm"] = args.target
        out["delta_pct"] = round((z0 - args.target) / args.target * 100, 1)
    print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else _fmt_simple(out))
    return 0


# ---------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="嘉立创 PCB Layout 规范计算器")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("width", help="载流线宽")
    p.add_argument("--current", type=float, required=True, help="电流 A")
    p.add_argument("--copper", default="1oz", help="名义 oz")
    p.add_argument("--pour", action="store_true", help="等截面估算，须核查颈缩")
    p.add_argument("--delta-t", type=float, default=10.0, help="允许温升 ℃，默认 10")
    p.add_argument("--json", action="store_true")
    p.add_argument("--layer", choices=["outer","inner"],default="outer")
    p.add_argument("--length-mm",type=float)
    p.add_argument("--width-mm",type=float)
    p.add_argument("--temp-c",type=float,default=20)
    p.set_defaults(func=cmd_width)

    p = sub.add_parser("clearance", help="电气间距")
    p.add_argument("--voltage", type=float, required=True)
    p.add_argument("--side", choices=["primary", "secondary"], default="secondary")
    p.add_argument("--input-range", choices=["150-300", "300-600"], default="150-300")
    p.add_argument("--json", action="store_true")
    for key in ("standard","insulation","pollution","material","category"):
        p.add_argument("--"+key)
    for key in ("altitude-m","impulse-v","frequency-hz","required-gap","required-creep","gap","creep"):
        p.add_argument("--"+key,type=float)
    p.set_defaults(func=cmd_clearance)

    p = sub.add_parser("via", help="过孔尺寸")
    p.add_argument("--thickness", type=float, required=True, help="板厚 mm")
    p.add_argument("--drill", type=float, default=12.0, help="期望孔径 mil")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_via)

    p = sub.add_parser("layers", help="层数选择")
    p.add_argument("--pins", type=int, required=True, help="总管脚数")
    p.add_argument("--area-mm2", type=float, required=True)
    p.add_argument("--clock-mhz", type=float, default=None)
    p.add_argument("--rise-ns", type=float, default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_layers)

    p = sub.add_parser("spacing", help="线宽档位对应的间距")
    p.add_argument("--trace", type=float, required=True, help="走线宽度 mm")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_spacing)

    p = sub.add_parser("impedance", help="阻抗估算")
    p.add_argument("--type", required=True)
    p.add_argument("--w", type=float, required=True, help="线宽 mm")
    p.add_argument("--h", type=float, required=True, help="介质厚度 mm")
    p.add_argument("--t", type=float, default=0.035, help="铜厚 mm")
    p.add_argument("--s", type=float, default=None, help="差分间距 mm")
    p.add_argument("--er", type=float, default=4.3)
    p.add_argument("--target", type=float, default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_impedance)

    args = ap.parse_args(argv)
    try:
        for k,x in vars(args).items():
            if type(x) in (float,int) and (not math.isfinite(x) or
                    (x < 0 if k in ("frequency_hz","altitude_m","gap","creep") else
                     x <= -200 if k=="temp_c" else x <= 0)):
                raise ValueError(f"参数 {k} 超出有效范围")
        return args.func(args)
    except (ValueError, ArithmeticError) as exc:
        print(json.dumps({"verdict":"INVALID","error":str(exc)},ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
