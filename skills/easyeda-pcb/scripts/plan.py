#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan.py -- 布局坐标计划生成器

把"板框 + 功能块 + 器件尺寸"变成"每颗器件摆在哪"，输出可直接驱动 EDA 的坐标表。
设计原则：确定性、可复现、可审阅。不追求最优，追求"有据可依、能落笔、能复查"。

用法：
  python plan.py assets/plan.example.json -o my_plan.json
  python plan.py my_plan_in.json --report           # 只打印块占用与密度

坐标约定：输出单位 mil，y 向上（与嘉立创EDA PCB 数据模型一致），原点在板框左下角。
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

MIL_PER_MM = 39.37007874015748


def mm2mil(v: float) -> float:
    return v * MIL_PER_MM


def snap(v: float, grid: float) -> float:
    return round(v / grid) * grid


class Rect:
    __slots__ = ("x0", "y0", "x1", "y1", "name")

    def __init__(self, x0, y0, x1, y1, name=""):
        self.x0, self.y0, self.x1, self.y1, self.name = x0, y0, x1, y1, name

    @property
    def w(self):
        return self.x1 - self.x0

    @property
    def h(self):
        return self.y1 - self.y0

    @property
    def area(self):
        return self.w * self.h

    def inflate(self, m: float) -> "Rect":
        return Rect(self.x0 - m, self.y0 - m, self.x1 + m, self.y1 + m, self.name)

    def intersects(self, o: "Rect") -> bool:
        return not (self.x1 <= o.x0 or o.x1 <= self.x0 or self.y1 <= o.y0 or o.y1 <= self.y0)

    def contains(self, o: "Rect") -> bool:
        return self.x0 <= o.x0 and self.x1 >= o.x1 and self.y0 <= o.y0 and self.y1 >= o.y1

    def to_list(self):
        return [round(self.x0, 1), round(self.y0, 1), round(self.x1, 1), round(self.y1, 1)]


def part_dims(p: dict) -> tuple[float, float]:
    w = mm2mil(float(p["w_mm"]))
    h = mm2mil(float(p["h_mm"]))
    rot = float(p.get("rotation", 0)) % 180
    if rot not in (0, 90) or not all(math.isfinite(x) and x > 0 for x in (w,h)):
        raise ValueError(f"{p['designator']} 只接受正尺寸和正交旋转")
    if rot == 90:
        w, h = h, w
    return w, h


def shelf_pack(parts: list[dict], x0: float, y0: float, width: float, gap: float, grid: float):
    """把一组器件按"高→低、大→小"排成货架，返回 (placements, used_height)。"""
    ordered = sorted(parts, key=lambda p: (-part_dims(p)[1], -part_dims(p)[0], p["designator"]))
    placements = []
    up = lambda x: math.ceil(x / grid - 1e-10) * grid
    cx, cy, row_h = x0, y0, 0.0
    for p in ordered:
        w, h = part_dims(p)
        x = up(cx + w/2)
        if x + w/2 > x0 + width + 1e-6 and cx > x0:
            cy += row_h + gap
            row_h = 0.0
            x = up(x0 + w/2)
        y = up(cy + h/2)
        placements.append({
            "designator": p["designator"],
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "rotation": int(p.get("rotation", 0)) % 360,
            "layer": int(p.get("layer", 1)),
            "block": p.get("_block", ""),
            "fixed": bool(p.get("fixed", False)),
        })
        cx = x + w/2 + gap
        row_h = max(row_h, y + h/2 - cy)
    used_h = (cy + row_h - y0) if placements else 0.0
    return placements, used_h


def candidate_positions(usable, step, block, targets):
    r = block["rect"]
    nx = int((usable.w-r.w)/step)
    ny = int((usable.h-r.h)/step)
    def cost(xy):
        x,y = xy[0]+r.w/2, xy[1]+r.h/2
        edge = {"left":x, "right":-x, "bottom":y, "top":-y}.get(
            block["edge"], math.hypot(x-usable.x0-usable.w/2, y-usable.y0-usable.h/2))
        return edge + sum(w*math.hypot(x-a,y-b) for a,b,w in targets)
    return sorted(((usable.x0+i*step,usable.y0+j*step)
                   for i in range(nx+1) for j in range(ny+1)),key=cost)


def build_plan(spec: dict) -> dict:
    opts = spec.get("options", {})
    grid = float(opts.get("grid_mil", 25))
    edge_band = float(opts.get("edge_band_mil", 80))
    gutter = float(opts.get("gutter_mil", 60))
    part_gap = float(opts.get("part_gap_mil", 40))
    fill = float(opts.get("area_fill_factor", 1.8))
    scan_step = float(opts.get("scan_step_mil", 100))

    board = spec["board"]
    bw, bh = mm2mil(float(board["width_mm"])), mm2mil(float(board["height_mm"]))
    if not all(math.isfinite(x) and x > 0 for x in (grid,scan_step,bw,bh,fill)) or not all(
            math.isfinite(x) and x >= 0 for x in (edge_band,gutter,part_gap)):
        raise ValueError("板框、网格或间距无效")
    scan_step = max(grid, snap(scan_step,grid))
    edge = math.ceil((edge_band + part_gap/2)/grid)*grid-part_gap/2
    usable = Rect(edge, edge, bw-edge_band, bh-edge_band, "usable")
    if usable.w <= 0 or usable.h <= 0:
        raise ValueError("扣除边缘后无空间")
    parts = list(spec.get("anchors",[])) + [p for b in spec.get("blocks",[]) for p in b["parts"]]
    ids = {p["designator"] for p in parts}
    if len(ids)!=len(parts) or not ids or not all(ids):
        raise ValueError("位号重复或缺失")
    names = [a["designator"] for a in spec.get("anchors",[])] + [b["name"] for b in spec.get("blocks",[])]
    if len(names)!=len(set(names)):
        raise ValueError("锚点与功能块名称必须唯一")
    links = spec.get("links",[])
    for a,b,w in links:
        if a==b or a not in names or b not in names or not math.isfinite(w) or w<=0:
            raise ValueError("检查 links 名称和权重")
    centers = {}
    outline = Rect(0,0,bw,bh)
    placements: list[dict] = []
    obstacles: list[Rect] = []
    block_report = []
    for k in spec.get("keepouts",[]):
        x,y,u,v = [mm2mil(q) for q in k["rect_mm"]]
        zone = Rect(x,y,u,v,k["reason"])
        if not zone.name or not outline.contains(zone) or not (u>x and v>y):
            raise ValueError("禁布区范围或用途无效")
        obstacles.append(zone)
    reserved = obstacles.copy()
    for a in spec.get("anchors", []):
        w,h = part_dims(a)
        cx,cy = mm2mil(float(a["x_mm"])),mm2mil(float(a["y_mm"]))
        box = Rect(cx-w/2, cy-h/2, cx+w/2, cy+h/2, a["designator"])
        if not outline.contains(box):
            raise ValueError(f"{box.name} 固定件越界")
        for other in obstacles:
            if box.intersects(other):
                raise ValueError(f"{box.name} 与 {other.name} 冲突")
        centers[box.name] = (cx,cy)
        placements.append({
            "designator": a["designator"], "x": cx, "y": cy,
            "w": w, "h": h, "rotation": int(a.get("rotation", 0)) % 360,
            "layer": int(a.get("layer", 1)), "block": a.get("block", "anchor"),
            "fixed": True,
        })
        obstacles.append(box)

    obstacles = [obj.inflate(gutter/2) for obj in obstacles]
    # 2) 估算每个功能块的尺寸（用同一套货架算法在目标宽度下试排）
    aspect = usable.w / usable.h if usable.h else 1.4
    blocks = []
    for b in spec.get("blocks", []):
        parts = [dict(p, _block=b["name"]) for p in b["parts"]]
        area = sum(part_dims(p)[0] * part_dims(p)[1] for p in parts) * fill
        widest = max([part_dims(p)[0] for p in parts] + [0])
        if not parts or any(p.get("fixed") for p in parts):
            raise ValueError("空块或固定件误入普通块，请用 anchors")
        inner_w = max(snap(math.sqrt(area * aspect), grid), widest + grid)
        inner_w = min(inner_w, usable.w - part_gap)
        sub, used_h = shelf_pack(parts, 0, 0, inner_w, part_gap, grid)
        inner_w = max(p["x"]+p["w"]/2 for p in sub)
        blocks.append({
            "name": b["name"], "parts": sub,
            "rect": Rect(0, 0, inner_w + part_gap, max(used_h + part_gap, part_gap * 2), b["name"]),
            "edge": b.get("edge", "center"),
            "priority": int(b.get("priority", 5)),
            "gutter": float(b.get("gutter_mil", gutter)),
        })

    # 3) 先按优先级（小=先），再按面积（大=先）落块
    blocks.sort(key=lambda b: (b["priority"], -b["rect"].area))

    for blk in blocks:
        r = blk["rect"]
        placed = False
        if not math.isfinite(blk["gutter"]) or blk["gutter"]<0:
            raise ValueError("块间距无效")
        targets = [(*centers[v],w) for a,b,w in links for u,v in ((a,b),(b,a))
                   if u==blk["name"] and v in centers]
        for x,y in candidate_positions(usable, scan_step, blk, targets):
            cand = Rect(x, y, x + r.w, y + r.h, blk["name"])
            if not usable.contains(cand):
                continue
            margin = cand.inflate(blk["gutter"]/2)
            if any(margin.intersects(o) for o in obstacles):
                continue
            blk["rect"] = cand
            obstacles.append(margin)
            centers[blk["name"]] = (x+r.w/2,y+r.h/2)
            placed = True
            break
        if not placed:
            raise ValueError(f"{blk['name']} 在当前扫描步长、块顺序和间距下无可用位置")
        sub = blk["parts"]
        used_h = max(p["y"]+p["h"]/2 for p in sub)
        for p in sub:
            p["x"] += x + part_gap/2
            p["y"] += y + part_gap/2
        placements.extend(sub)
        block_report.append({
            "block": blk["name"], "priority": blk["priority"], "edge": blk["edge"],
            "rect_mil": blk["rect"].to_list(), "parts": len(sub),
            "used_h_mil": round(used_h, 1),
            "overflow": bool(blk.get("overflow", False)),
        })

    final = sorted(placements, key=lambda p: (p["block"], p["designator"]))
    # Rectangular two-sided preview. Report empty cells separately from reserved zones.
    preview = []
    for j in reversed(range(5)):
        row = ""
        for i in range(8):
            cell = Rect(i*bw/8,j*bh/5,(i+1)*bw/8,(j+1)*bh/5)
            count = sum(cell.intersects(Rect(p["x"]-p["w"]/2,p["y"]-p["h"]/2,
                                             p["x"]+p["w"]/2,p["y"]+p["h"]/2)) for p in final)
            row += str(min(count,9)) if count else ("#" if any(cell.intersects(k) for k in reserved) else ".")
        preview.append(row)
    total_area = sum(p["w"] * p["h"] for p in final)
    cost = sum(w * math.dist(centers[a],centers[b]) for a,b,w in links)
    by_layer = {layer:round(100*sum(p["w"]*p["h"] for p in final if p["layer"]==layer)/(bw*bh),2)
                for layer in sorted({p["layer"] for p in final})}
    return {
        "meta": {
            "unit": "mil",
            "y_axis": "up",
            "origin": "板框左下角",
            "board_mil": [round(bw, 1), round(bh, 1)],
            "usable_mil": usable.to_list(),
            "grid_mil": grid,
            "edge_band_mil": edge_band,
            "gutter_mil": gutter,
            "generator": "easyeda-pcb/scripts/plan.py",
            "note": "矩形草案，固定位置与现场回读优先。落笔后如手工微调，请回写此文件，避免下次重排把改动冲掉。",
        },
        "blocks": block_report,
        "components": final,
        "summary": {
            "count": len(final),
            "footprint_area_mil2": round(total_area, 0),
            "board_area_mil2": round(bw * bh, 0),
            "area_utilization_pct": round(total_area / (bw * bh) * 100, 1),
            "overflow_blocks": [b["block"] for b in block_report if b["overflow"]],
            "out_of_board": [], "anchors_clamped": [],
            "layer_area_pct": by_layer, "density_preview": preview,
            "weighted_distance_mm": round(cost/MIL_PER_MM,3) if links else None,
        },
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="布局坐标计划生成器")
    ap.add_argument("spec", help="输入规格 JSON")
    ap.add_argument("-o", "--out", default="plan.json", help="输出计划 JSON")
    ap.add_argument("--report", action="store_true", help="只打印块占用报告")
    args = ap.parse_args(argv)

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8-sig"))
    if args.report and spec.get("variants"):
        valid = 0
        for variant in spec["variants"]:
            try:
                item = build_plan(dict(spec,board=variant["board"]))["summary"]
                print(variant["name"],variant["board"],item["layer_area_pct"],"加权距离 mm",item["weighted_distance_mm"])
                valid += 1
            except ValueError as err:
                print(variant["name"], "不可用",err)
        return 0 if valid else 2
    try:
        plan = build_plan(spec)
    except ValueError as err:
        print("未生成新计划",err)
        return 2

    if args.report:
        for b in plan["blocks"]:
            flag = "  ⚠ 溢出" if b["overflow"] else ""
            print(f"{b['block']:<12} edge={b['edge']:<6} parts={b['parts']:<3} "
                  f"rect={b['rect_mil']}{flag}")
        s = plan["summary"]
        print(f"\n器件数 {s['count']}，占板面积 {s['area_utilization_pct']}%，"
              f"溢出块 {s['overflow_blocks'] or '无'}")
        print(*s["density_preview"],sep="\n")
        return 0

    Path(args.out).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"计划已写入 {args.out}（{plan['summary']['count']} 颗器件，"
          f"占板 {plan['summary']['area_utilization_pct']}%）")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
