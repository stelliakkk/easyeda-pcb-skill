"""Bounded copper model in mil. Unsupported inputs must remain visible."""
import math
from electrical import physical_numbers
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import json

EPS = 1e-7


def ring(raw):
    pts = [(float(p["x"]),float(p["y"])) if isinstance(p,dict) else
           (float(p[0]),float(p[1])) for p in raw]
    if len(pts)<3 or not all(math.isfinite(a) for p in pts for a in p):
        raise ValueError("多边形坐标错误")
    if pts[0]==pts[-1]:
        pts.pop()
    if len(set(pts))!=len(pts) or len(pts)<3 or abs(sum(x*v-y*u for (x,y),(u,v) in zip(pts,pts[1:]+pts[:1])))<EPS:
        raise ValueError("退化区域")
    return pts


def inside(pt, points):
    x,y=pt
    hit=False
    for (a,b),(c,d) in zip(points,points[1:]+points[:1]):
        if (b>y)!=(d>y) and x < a+(c-a)*(y-b)/(d-b):
            hit=not hit
    return hit


@dataclass
class Copper:
    label:str
    kind:str
    net:str
    layers:set
    # A swept segment or a polygon with zero or more voids.
    paths:list
    radius:float=0
    drill:float=0
    hole_center:tuple|None=None
    annulus_diameter:float=0

    def __post_init__(self):
        pts=self.paths[0]
        self.segs=[]
        for path in self.paths:
            self.segs.extend(a+b for a,b in zip(path,path[1:]+path[:1]))
        self.box=tuple(fun(p[i] for p in pts)+sign*self.radius
                       for fun,sign in ((min,-1),(max,1)) for i in (0,1))
        if not self.net or not self.layers or not all(math.isfinite(a) for a in self.box):
            raise ValueError("缺网络/层或坐标异常")
        if len(pts)<3 and not self.radius>0:
            raise ValueError("缺铜宽或直径")
        if self.hole_center is None:
            self.hole_center=pts[0]
            self.annulus_diameter=2*self.radius
        if self.drill and not 0<self.drill<self.annulus_diameter:
            raise ValueError("无效孔径或非圆孔环")

    def contains(self,p):
        return len(self.paths[0])>=3 and inside(p,self.paths[0]) and not any(
            inside(p,h) for h in self.paths[1:])

    def distance(self,other,seg_dist):
        if self.contains(other.paths[0][0]) or other.contains(self.paths[0][0]):
            gap=0
        else:
            gap=min(seg_dist(a,b) for a in self.segs for b in other.segs)-self.radius-other.radius
        for a,b in ((self,other),(other,self)):
            if a.drill:
                gap=max(gap,a.drill/2-max(math.dist(a.hole_center,p) for p in b.paths[0])-b.radius)
        return gap


def make(obj,kind,label,stack):
    layers=set(map(int,obj.get("layers") or [obj.get("layer")]))
    if not layers<=set(stack):
        raise ValueError("不在铜层表")
    if len(layers)>1:
        idx=sorted(stack.index(i) for i in layers)
        if not obj.get("plated",kind=="via") or idx!=list(range(idx[0],idx[-1]+1)):
            raise ValueError("跨层需镀通且提供完整连续层表")
    if kind=="via" and len(layers)<2:
        raise ValueError("过孔缺跨层范围")
    if len(layers)>1 and kind=="trace":
        raise ValueError("导线需为单层")
    if kind=="trace" and layers!={obj.get("layer")}:
        raise ValueError("导线层冲突")
    if kind in ("pad","pour") and obj.get("layer") is not None and len(layers)==1 and obj["layer"] not in layers:
        raise ValueError("对象层冲突")
    args=(label,kind,obj["net"],layers)
    if kind=="trace":
        if obj.get("cap","round")!="round":
            raise ValueError("不支持的线端形状")
        return Copper(*args,[[(obj["x1"],obj["y1"]),(obj["x2"],obj["y2"])]],obj["width"]/2)
    if kind=="pour" or obj.get("shape")=="polygon":
        if obj.get("hole") or len(layers)>1:
            raise ValueError("多边形仅适用单层实铜和 void")
        return Copper(*args,[ring(obj["points"])]+[ring(h) for h in obj.get("voids",[])])
    x,y=float(obj["x"]),float(obj["y"])
    shape="circle" if kind=="via" else str(obj.get("shape","")).lower()
    hole=float(obj.get("hole") or 0)
    if (len(layers)>1 or kind=="via") and not hole:
        raise ValueError("缺成品孔径")
    if hole and kind=="pad":
        if (shape not in ("circle","round","rect","rectangle") or layers!=set(stack)
                or len(layers)<2 or obj.get("plated") is not True
                or any(str(obj[k]).lower() not in ("round","circle")
                       for k in ("hole_type","holeType","hole_shape") if k in obj)
                or any(obj.get(k) for k in ("slot","slot_length","hole_offset","holeOffsetX","holeOffsetY",
                    "hole_offset_x","hole_offset_y","padOffsetX","padOffsetY","corner_radius","cornerRadius"))):
            raise ValueError("只支持居中圆孔、完整跨层的金属化焊盘")
    if shape in ("circle","round"):
        if obj.get("w") and obj.get("h") and obj["w"]!=obj["h"]:
            raise ValueError("圆焊盘宽高矛盾")
        return Copper(*args,[[(x,y)]],float(obj.get("diameter") or obj["w"])/2,hole)
    if shape not in ("rect","rectangle","oval","obround"):
        raise ValueError("焊盘形状不支持或缺失")
    w,h=obj["w"]/2,obj["h"]/2
    if min(w,h)<=0:
        raise ValueError("焊盘尺寸无效")
    a=math.radians(obj.get("rotation",0))
    c,s=math.cos(a),math.sin(a)
    def pt(i,j):
        return (x+c*i-s*j,y+s*i+c*j)
    if shape in ("oval","obround"):
        r=min(w,h)
        return Copper(*args,[[pt(r-w,r-h),pt(w-r,h-r)]],r)
    return Copper(*args,[[pt(-w,-h),pt(w,-h),pt(w,h),pt(-w,h)]],drill=hole,hole_center=(x,y),annulus_diameter=2*min(w,h))


def review(s,nl,rep,seg_dist):
    board=s["board"]
    stack=board.get("layer_ids",[])
    coverage=s.get("coverage",{})
    absent=[n for n in ("pads","traces","vias","pours","outline","arcs","holes") if coverage.get(n) is not True]
    if absent or s.get("arcs") or s.get("unmodeled"):
        rep.unknown("CU-COVER","快照",f"未覆盖 {absent} 或存在未转换的弧、复杂图元")
    if not stack or len(set(stack))!=board.get("copper_layers") or len(stack)!=len(set(stack)):
        rep.unknown("CU-STACK","叠层","缺介质顺序对应的真实铜层 ID")
        stack=list({t.get("layer",1) for t in s.get("traces",[])})
    if not (board.get("thickness_mm") or 0)>0 or not board.get("outline"):
        rep.unknown("CU-BOARD","板框","缺板厚或真实板框")
    if not all((board.get(k) or 0)>0 for k in ("clearance_mil","min_width_mil")):
        rep.unknown("CU-RULES","规则","缺项目最小线宽或间距")
    if board.get("units")!="mil":
        rep.unknown("CU-UNIT","快照","未确认平面单位 mil")
    if any(field not in s for field in ("vias","pours","holes")):
        rep.unknown("CU-EXPORT","导出","缺过孔、机械孔或实际填充多边形列表")
    profile=json.loads((Path(__file__).parent.parent/"assets/jlc-profile.json").read_text(encoding="utf8"))
    fab=board.get("fab")=="JLC-CN"
    oz=str(board.get("copper_oz","")).removesuffix(".0")
    layers="2" if len(stack)==2 else "multi"
    floor=profile["trace_space_mm"][layers].get(oz,0)/0.0254 if fab else 0
    if fab and len(stack) < 2:
        rep.unknown("DFM-COPPER","工艺","单面板不使用多层板工艺参数")
        floor=0
    if fab and not floor and len(stack)>=2:
        rep.unknown("DFM-COPPER","工艺","该铜厚组合需查订单")
    spacing=max(floor,board.get("clearance_mil",0))
    width=max(floor,board.get("min_width_mil",0))
    objects=[]
    invalid=False
    pads=defaultdict(set)
    def push(o,k,label):
        nonlocal invalid
        try:
            item=make(o,k,label,stack)
        except (ValueError,TypeError,KeyError,IndexError) as exc:
            invalid=True
            rep.unknown("CU-SHAPE",label,str(exc))
            return
        objects.append(item)
        if k=="trace" and item.radius*2+EPS<width:
            rep.fail("DFM-WIDTH",label,f"线宽 {item.radius*2:.3f} < {width:.3f} mil")
        if fab and item.drill:
            d,h=item.annulus_diameter*0.0254,item.drill*0.0254
            v=profile["via_mm"]
            if k=="via" and (h+EPS<v["hole"] or d+EPS<v["pad"] or d-h+EPS<v["diameter_delta"]):
                rep.fail("DFM-VIA",label,"低于所选常规过孔能力")
            if k=="pad" and oz=="1" and (d-h)/2+EPS<profile["pth_ring_1oz_mm"][layers]:
                rep.fail("DFM-PTH",label,"有铜插件孔焊环过窄")
    for c in s["components"]:
        for p in c.get("pads",[]):
            number=p.get("number")
            label=f"{c['designator']}.{number}"
            if number is None or str(number)=="":
                rep.unknown("CU-PAD",label,"焊盘缺编号")
            if label in pads:
                rep.unknown("CU-PAD-MULTI",label,"同编号多焊盘需独立核验")
            pads[label].add(p.get("net"))
            push(p,"pad",label)
    for key,k in (("traces","trace"),("vias","via"),("pours","pour")):
        ids=[str(o.get("id")) for o in s.get(key,[]) if o.get("id") not in (None,"")]
        if len(ids)!=len(set(ids)) or len(ids)!=len(s.get(key,[])):
            rep.unknown("CU-ID",key,"存在重复或缺失图元 ID")
        for i,o in enumerate(s.get(key,[])):
            push(o,k,f"{k}:{o.get('id',i)}@{o.get('net')}")
    if nl:
        expected={}
        for p in nl["parts"]:
            if not p.get("pins"):
                rep.unknown("CU-MAPPING",p["ref"],"缺原理图引脚分配")
            for pin,net in p.get("pins",{}).items():
                numbers=physical_numbers(p,pin)
                if not numbers:
                    rep.unknown("CU-MAPPING",f"{p['ref']}.{pin}","缺有效物理脚号")
                for v in numbers:
                    label=f"{p['ref']}.{v}"
                    if label in expected and expected[label]!=net:
                        rep.fail("CU-MAPPING",label,"同一物理脚被分配到不同网络")
                    else:
                        expected[label]=net
        for key,n in expected.items():
            if key not in pads:
                rep.add("FAIL" if coverage.get("pads") is True else "UNKNOWN","CU-MISSING",key,"缺焊盘或脚号未绑定")
            elif pads[key]!={n}:
                rep.fail("CU-NET",key,f"原理图 {n}，PCB {pads[key]}")
        for key in pads.keys()-expected.keys():
            rep.unknown("CU-EXTRA",key,"核对多焊盘、机械脚或未连接脚")
    if len(objects)==0:
        rep.unknown("CU-EMPTY","铜连接","无可用几何对象")
    if not pads:
        rep.unknown("CU-PADS","快照","无可比对焊盘")
    objects.sort(key=lambda a:a.box[0])
    roots=list(range(len(objects)))
    def find(i):
        while roots[i]!=i:
            roots[i]=roots[roots[i]]
            i=roots[i]
        return i
    max_gap=max([spacing,0.45/0.0254]+list(board.get("net_clearance_mil",{}).values()))
    for i,a in enumerate(objects):
        for j in range(i+1,len(objects)):
            b=objects[j]
            if b.box[0]-a.box[2]>max_gap+EPS:
                break
            if not a.layers & b.layers or max(b.box[1]-a.box[3],a.box[1]-b.box[3])>max_gap+EPS:
                continue
            where=a.label+" / "+b.label
            if fab and a.drill and b.drill:
                kind="via_via" if a.kind==b.kind=="via" else "pth_pth" if a.kind==b.kind=="pad" else None
                if kind and (math.dist(a.hole_center,b.hole_center)-(a.drill+b.drill)/2)*0.0254+EPS<profile["hole_gap_mm"][kind]:
                    rep.fail("DFM-HOLE",where,"同类孔边净距不足")
            gap=a.distance(b,seg_dist)
            if a.net==b.net:
                if gap<=EPS:
                    roots[find(j)]=find(i)
                continue
            need=max([spacing]+[board.get("net_clearance_mil",{}).get(n,0) for n in (a.net,b.net)])
            if gap<=EPS:
                if a.kind!=b.kind or a.kind!="trace":  # trace/trace already reported in check_traces
                    rep.fail("FAB-SHORT",where,f"异网铜接触，层 {sorted(a.layers&b.layers)}")
            elif gap+EPS<need:
                rep.fail("CU-GAP",where,f"净距 {gap:.4g} < {need:.4g} mil")
    islands=defaultdict(lambda:defaultdict(list))
    for i,a in enumerate(objects):
        islands[a.net][find(i)].append(a)
    for n,groups in islands.items():
        parts=[g for g in groups.values() if any(a.kind=="pad" for a in g)]
        if len(parts)>1:
            rep.add("UNKNOWN" if invalid or absent or s.get("arcs") or s.get("unmodeled") else "FAIL",
                    "CU-OPEN",n,f"{len(parts)} 个独立焊盘组 "+str([g[0].label for g in parts][:8]))
        if len(groups)>len(parts):
            rep.warn("CU-ISLAND",n,f"{len(groups)-len(parts)} 个无焊盘铜岛，检查连接或例外")
    edge=board.get("edge_mil",0)
    if fab:
        edge=max(edge,profile["edge_mm"].get(board.get("edge_finish"),0)/0.0254)
    if not edge>0:
        rep.unknown("DFM-EDGE","板边","需提供板边工艺或 edge_mil")
    for h in s.get("holes",[]):
        radius=h.get("copper_keepout_mil") or 0
        bore=(h.get("hole") or h.get("diameter") or 0)/2 if h.get("plated") is False else 0
        if radius<=0 or radius<bore:
            rep.unknown("DFM-NPTH",str(h.get("id","?")),"机械孔禁铜半径缺失或过小")
        if max(radius,bore)<=0 or not stack:
            continue
        hole=Copper("hole","hole","mechanical",set(stack),[[(h["x"],h["y"])]],max(radius,bore))
        for a in objects:
            if hole.distance(a,seg_dist)<-EPS:
                rep.fail("DFM-NPTH",a.label,"侵入非镀孔或已声明的机械孔禁铜范围")
    if board.get("outline"):
        for idx,raw in enumerate([board["outline"]]+board.get("cutouts",[])):
            boundary=ring(raw)
            edges=[a+b for a,b in zip(boundary,boundary[1:]+boundary[:1])]
            for a in objects:
                gap=min(seg_dist(x,y) for x in edges for y in a.segs)-a.radius
                if gap+EPS<edge or inside(a.paths[0][0],boundary)!=(idx==0) or a.contains(boundary[0]):
                    rep.fail("DFM-EDGE",a.label,f"超出板材或靠近边界 {idx}，净距 {gap:.3f} mil")
    rep.info("CU-SUMMARY","铜连接",f"{len(objects)} 个几何对象，{len(islands)} 个网络，{len(pads)} 个焊盘编号")
