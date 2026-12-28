"""Pin-to-pin geometry on explicit tree nets. No implicit protocol limits or SI signoff."""
from collections import defaultdict
from functools import lru_cache
import math

from connectivity import make

K = .0254  # planar mil -> mm


def tree(lines, vias, z, distance):
    """Split at endpoints and drilled nodes, retain only actual traversed barrel lengths."""
    graph = defaultdict(dict)
    def edge(a, b, length, obj):
        if not 0 < length < math.inf or b in graph[a]:
            raise ValueError("零长或重叠边")
        graph[a][b] = graph[b][a] = (length, obj)

    points = defaultdict(set)
    for t in lines:
        points[t["layer"]].update([(t["x1"], t["y1"]), (t["x2"], t["y2"])])
    for v in vias:
        xy = (v["x"], v["y"])
        levels = sorted(set(v["layers"]), key=z.__getitem__)
        make(v, "via", "", list(z))
        for a,b in zip(levels,levels[1:]):
            edge((a,*xy), (b,*xy), z[b]-z[a], v)
        for layer in levels:
            points[layer].add(xy)
    for t in lines:
        layer = t["layer"]
        a,b = (t["x1"],t["y1"]), (t["x2"],t["y2"])
        if t.get("inferred_layer") or t.get("cap","round")!="round":
            raise ValueError("需真实图层和圆形线端")
        if a == b or layer not in z or not 0 < t["width"] < math.inf:
            raise ValueError("走线层、长度或线宽无效")
        nodes = sorted((p for p in points[layer] if distance(*p, (*a,*b)) < 1e-6),
                       key=lambda p: math.dist(a,p))
        for x,y in zip(nodes,nodes[1:]):
            edge((layer,*x), (layer,*y), math.dist(x,y)*K, t)
    if not lines:
        raise ValueError("缺走线")
    root = next(iter(graph))
    seen, queue = {root}, [root]
    for a in queue:
        for b in graph[a]:
            if b not in seen:
                seen.add(b)
                queue.append(b)
    if len(seen)!=len(graph) or sum(map(len,graph.values()))!=2*(len(graph)-1):
        raise ValueError("断网或存在多路径，需检查图元和拓扑")
    return graph


def measure(legs, contact, network, refs, grounds):
    totals = defaultdict(float)
    previous, used, hops, traces, offsets = None, set(), {}, [], []
    if not legs:
        raise ValueError("路径为空")
    for start,end in legs:
        net,a,oa = contact(start)
        other,b,ob = contact(end)
        if net!=other or a==b or net in used:
            raise ValueError(f"{start} 到 {end} 网络不一致、重复或端点重合")
        if previous:
            if previous[0].split(".")[0]!=start.split(".")[0] or previous[1][0]!=a[0]:
                raise ValueError("串联跨接须为同一器件同面两端")
            totals["bridge"] += math.dist(previous[1][1:],a[1:])*K
        previous = (end,b)
        offsets.extend([oa,ob])
        used.add(net)
        g = network(net)
        parents, queue = {a: None}, [a]
        for node in queue:
            if node==b:
                break
            for neighbor in g[node]:
                if neighbor not in parents:
                    parents[neighbor]=node
                    queue.append(neighbor)
        remainder = sum(length for x in g for y,(length,_) in g[x].items()
                        if x<y and x[0]==y[0])
        while b!=a:
            u = parents[b]
            length,t = g[u][b]
            if u[0]==b[0]:
                totals[str(b[0])] += length
                traces.append((b[0],(*u[1:],*b[1:]),t["width"],net))
                remainder -= length
            else:
                totals["via"] += length
                hops.setdefault(b[1:],set()).update([b[0],u[0]])
            b = u
        totals["off_path"] += max(0,remainder)
    distances = []
    for xy,levels in hops.items():
        # Reference changes at the two ends of the used barrel, not at unused layers.
        ends = [min(levels,key=refs["z"].get),max(levels,key=refs["z"].get)]
        planes = {refs["map"].get(str(i)) for i in ends}
        distances.append(min((math.dist(xy,(v["x"],v["y"]))*K for v in grounds
                              if planes <= set(v.get("layers",[]))),default=None))
    off = totals.pop("off_path")
    return dict(total_mm=sum(totals.values()),segments_mm=dict(totals),off_path_mm=off,
                via_count=len(hops),return_mm=distances,offsets_mm=offsets),traces


def review(snap, cfg, rep, point_dist, seg_dist):
    board = snap["board"]
    layers = board["layer_ids"]
    z = {i:cfg["z_mm"][str(i)] for i in layers}
    if (board.get("units")!="mil" or len(z)!=board["copper_layers"] or len(z)!=len(layers)
            or not all(math.isfinite(v) for v in z.values())
            or any(z[i]>=z[j] for i,j in zip(layers,layers[1:])) or not cfg["groups"]):
        raise ValueError("缺有效的层序、铜层中心深度、单位或高速组")
    lines,vias,pads = defaultdict(list),defaultdict(list),defaultdict(list)
    for k,index in (("traces",lines),("vias",vias)):
        for obj in snap[k]:
            index[obj["net"]].append(obj)
    for c in snap["components"]:
        for p in c.get("pads",[]):
            pads[f'{c["designator"]}.{p.get("number")}'].append(p)
    @lru_cache(None)
    def network(net):
        return tree(lines[net],vias[net],z,point_dist)
    @lru_cache(None)
    def contact(key):
        label,_,suffix = key.partition("@")
        choices = pads[label]
        if suffix:
            xy = tuple(map(float,suffix.split(",")))
            choices = [p for p in choices if (p["x"],p["y"])==xy]
        if len(choices)!=1:
            raise ValueError(f"{key} 缺失或有多个焊盘，指定 @x,y")
        p = choices[0]
        if p.get("hole") or p.get("layers",[p["layer"]])!=[p["layer"]]:
            raise ValueError(f"{key} 需单层贴片焊盘")
        pad = make(p,"pad",label,layers)
        xy = (p["x"],p["y"])
        candidates = sorted((math.dist(xy,n[1:]),n) for n in network(p["net"])
                            if n[0]==p["layer"] and (pad.contains(n[1:]) or
                            any(point_dist(*n[1:],e)<=pad.radius+1e-6 for e in pad.segs)))
        if not candidates or (len(candidates)>1 and candidates[0][0]==candidates[1][0]):
            raise ValueError(f"{key} 未找到唯一最近的焊盘内节点")
        d,n = candidates[0]
        return p["net"],n,d*K

    cov = snap.get("coverage",{})
    if not all(cov.get(k) is True for k in ("traces","vias","pads","arcs")) or snap.get("arcs") or snap.get("unmodeled"):
        rep.unknown("HS-COVER","PCB","需完整直线、过孔和焊盘，弧与未建模对象另核")
    ground = cfg.get("ground","GND")
    refs = cfg.get("reference",{})
    planes = defaultdict(list)
    if cov.get("pours") is True and cfg.get("filled") is True:
        for p in snap.get("pours",[]):
            if p["net"]==ground:
                planes[p["layer"]].append(make(p,"pour","",layers))
    results,covered = {},set()
    for v in vias[ground]:
        make(v,"via","",layers)
    for name,group in cfg["groups"].items():
        try:
            rows,route,legs_by_path = {},[],[]
            for key,legs in group["paths"].items():
                rows[key],pieces = measure(legs,contact,network,dict(z=z,map=refs),vias[ground])
                route.extend(pieces)
                legs_by_path.append(pieces)
            values = [r["total_mm"] for r in rows.values()]
            skew = max(values)-min(values)
            results[name] = dict(paths=rows,spread_mm=skew)
            rep.info("HS-LENGTH",name,f"路径数 {len(rows)}，几何极差 {skew:.6f} mm")
            def limit(field,actual):
                bound = group.get(field)
                if type(bound) not in (float,int) or not math.isfinite(bound) or bound<0:
                    rep.unknown("HS-LIMIT",name,f"缺有效项目限制 {field}")
                elif actual>bound+1e-8:
                    rep.fail("HS-LIMIT",name,f"{field} 实际 {actual:.6f} > {bound}")
            limit("max_mm",max(values))
            if len(rows)>1:
                limit("spread_mm",skew)
            if any(r["off_path_mm"]>1e-6 for r in rows.values()):
                limit("off_path_mm",max(r["off_path_mm"] for r in rows.values()))
            if group.get("pair"):
                if len(rows)!=2:
                    raise ValueError("差分组必须恰有两条路径")
                left,right = legs_by_path
                if {t[3] for t in left} & {t[3] for t in right}:
                    raise ValueError("差分两路共用同一网络")
                pos,neg = group["paths"].values()
                if len(pos)!=len(neg):
                    rep.warn("HS-PAIR",name,"差分两侧串联分段数不一致")
                for a,b in zip(pos,neg):
                    covered.add(frozenset((contact(a[0])[0],contact(b[0])[0])))
                gaps = {}
                for layer,x,w,_ in left:
                    for j,y,v,_ in right:
                        if j==layer:
                            gap = seg_dist(x,y)-(w+v)/2
                            gaps[layer]=min(gap,gaps.get(layer,gap))
                results[name]["min_gap_mil"]=gaps
                if not gaps:
                    rep.unknown("HS-GAP",name,"两路没有同层线段")
                elif min(gaps.values())<=0:
                    rep.fail("HS-GAP",name,"差分两路铜线接触或相交")
                elif not (0 < group.get("min_gap_mil",0) < math.inf):
                    rep.unknown("HS-GAP",name,"缺项目允许的最小线距")
                elif min(gaps.values())+1e-6 < group["min_gap_mil"]:
                    rep.fail("HS-GAP",name,f"最小边距 {min(gaps.values()):.4f} mil 低于下限")
                if len({r["via_count"] for r in rows.values()})>1:
                    rep.warn("HS-VIA",name,"差分换层过孔数不一致")
            distances = [d for r in rows.values() for d in r["return_mm"]]
            if None in distances:
                rep.unknown("HS-RETURN",name,"找不到覆盖两端参考层的地孔或缺映射")
            if any(d is not None for d in distances):
                limit("return_mm",max(d for d in distances if d is not None))
            missing,gaps = set(),[]
            for layer,seg,width,net in route:
                ref = refs.get(str(layer))
                if ref==layer or not planes[ref]:
                    missing.add(layer)
                elif not any(p.contains(seg[:2]) and p.contains(seg[2:]) and
                             all(seg_dist(seg,e)>=width/2 for e in p.segs) for p in planes[ref]):
                    gaps.append((net,layer,seg,ref))
            if missing:
                rep.unknown("HS-PLANE",name,f"缺实际参考铜或层映射，信号层 {sorted(missing)}")
            if gaps:
                results[name]["projection_review_mil"]=gaps
                rep.warn("HS-PLANE",name,f"{len(gaps)} 段未被单块参考铜完整覆盖，首处 {gaps[0]}，核对反焊盘与跨缝")
            if not group.get("source"):
                rep.unknown("HS-SOURCE",name,"缺项目规则来源")
        except (ValueError,KeyError,TypeError,IndexError,AttributeError) as exc:
            rep.unknown("HS-PATH",name,str(exc))
    for pair in snap.get("diff_pairs",[]):
        if frozenset(pair) not in covered:
            rep.unknown("HS-PAIR",str(pair),"声明的差分对未覆盖")
    return results
