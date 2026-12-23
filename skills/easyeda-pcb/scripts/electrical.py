"""Electrical checks for normalized schem.py netlists. No writes or network calls."""
from collections import defaultdict
import math


def physical_numbers(part, pin):
    """An explicit map must account for each logical pin, including stacked pins."""
    mapping = part.get("pin_no", {pin: pin})
    if not isinstance(mapping, dict) or pin not in mapping:
        return []
    value = mapping[pin]
    items = value if isinstance(value, list) else [value]
    if any(type(i) not in (str, int) or not str(i).strip() for i in items):
        return []
    return list(dict.fromkeys(str(i).strip() for i in items))


def review(nl, add, parse_r, variants):
    parts, nets = nl["parts"], nl["nets"]
    ports = defaultdict(list)
    declared = defaultdict(set)
    resistors = [p for p in parts if p["kind"] == "R"]

    def issue(rule, target, reason, level="FAIL"):
        add("SCH-"+rule, target, reason, "按实际器件、网表与原厂要求核实", level)

    def resist(a,b):
        return [parse_r(p.get("value")) for p in resistors if set(p["pins"].values()) == {a,b}]

    if not parts or not nets:
        issue("EMPTY","netlist","缺器件或网络","UNKNOWN")
    if nl.get("open_questions"):
        issue("SPEC","netlist","仍有未决设计条件","UNKNOWN")
    rails = {r["name"]:r for r in nl.get("rails",[])}
    binding = nl.get("bind_status", {})
    for field in ("mismatch", "pin_conflicts", "not_in_readback"):
        if binding.get(field):
            issue("BIND", field, f"绑定未通过 {binding[field]}",
                  "UNKNOWN" if field == "not_in_readback" else "FAIL")
    missing_types = []
    for p in parts:
        ref, pins = p["ref"], p["pins"]
        if len(set(pins.values()))==1 and p["kind"]=="R" and len(pins)>1:
            issue("BYPASS",ref,"电阻两端意外同网","WARN")
        if not pins or p.get("pin_no_partial") or p.get("value") in (None, "", "TBD"):
            issue("INCOMPLETE", ref,"引脚或参数未定","UNKNOWN")
        seen = {}
        for pid, n in pins.items():
            key = ref+"."+pid
            declared[n].add(key)
            numbers = physical_numbers(p, pid)
            if not numbers:
                issue("PIN-MAP", key, "物理脚编号为空、无效或映射不全", "UNKNOWN")
            for number in numbers:
                if number in seen and seen[number] != n:
                    issue("PIN-MAP", key, f"物理脚 {number} 同时分配到 {seen[number]} 和 {n}")
                seen[number] = n
            typ = p.get("pin_types",{}).get(pid)
            if typ in ("nc","dnc") and n:
                issue("DNC",key,"禁接引脚已接线")
            if typ not in ("input","output","power_in","power_out","open_drain","passive","bidirectional","tristate","nc","dnc") and p["kind"] in ("IC","MCU"):
                missing_types.append(key)
            ports[n].append((key,typ,p.get("pin_limits",{}).get(pid,{})))
        if p.get("block") in ("power_ldo","power_buck") and p["kind"]=="IC":
            issue("POWER-REVIEW",ref,"需独立确认动态范围、热、补偿和外围元件","WARN")
        if p["kind"] == "J" and (p.get("block")=="usb_typec_ufp" or
                                  any(k.upper().startswith("CC") for k in pins)):
            mode = p.get("cc_mode","passive_sink" if p.get("block")=="usb_typec_ufp" else "unknown")
            cc = [pins.get("CC1"),pins.get("CC2")]
            if not all(cc) or cc[0]==cc[1]:
                issue("USB-CC",ref,"CC1/CC2 缺失或未独立")
            elif mode=="passive_sink":
                for n in cc:
                    rd = resist(n,p.get("return_net","GND"))
                    if len(rd)!=1 or not rd[0] or abs(rd[0]-5100)>255:
                        issue("USB-CC",ref+"."+n,"无源受电母座需独立 Rd，项目初筛 5.1k ±5%")
            else:
                issue("USB-ROLE",ref,"按控制器及端口角色核查 CC、掉电状态和供电协商","UNKNOWN")
        if p["kind"] in ("K","BZ"):
            hi,lo = (pins.get(k) for k in (("A1","A2") if "A1" in pins else ("1","2")))
            if p.get("clamp","diode")!="diode" or not hi or not lo:
                issue("CLAMP",ref,"需核对负载类型及关断路径","UNKNOWN")
            else:
                ds=[q["pins"] for q in parts if q["kind"]=="D" and set(q["pins"].values())=={hi,lo}]
                if any(d.get("A")==hi and d.get("K")==lo for d in ds):
                    issue("RELAY-FLYBACK",ref,"低边驱动续流二极管方向反接")
                elif not any(d.get("K")==hi and d.get("A")==lo for d in ds):
                    issue("RELAY-FLYBACK",ref,"未找到正确方向的续流二极管",
                          "FAIL" if p.get("block")=="relay_drive" else "UNKNOWN")
        if p["kind"]!="IC":
            continue
        block = p.get("block")
        cfg=p.get("params",{})
        if block in ("rs485","can") or {"A","B","RO"}<=pins.keys() or {"CANH","CANL"}<=pins.keys():
            can = "CANH" in pins
            a,b = (pins.get(k) for k in (("CANH","CANL") if can else ("A","B")))
            if not a or not b or a==b:
                issue("BUS",ref,"总线缺脚或两线短接")
                continue
            terms=[r for r in resist(a,b) if r and abs(r-120)<13]
            if can:
                for mid in nets.keys()-{a,b}:
                    if all(any(r and abs(r-60)<7 for r in resist(n,mid)) for n in (a,b)):
                        terms.append(120)
                        if not any(q["kind"]=="C" and set(q["pins"].values())=={mid,pins.get("GND")} for q in parts):
                            issue("CAN-SPLIT",ref,"分裂中点缺旁路电容","WARN")
            if cfg.get("term") is None:
                issue("BUS-ROLE",ref,"未指定端点或中间节点","UNKNOWN")
            elif len(terms)!=int(cfg["term"]):
                issue("CAN-TERM" if can else "RS485-TERM",ref,"本地终端与节点角色不匹配","WARN")
            if not can:
                up,dn=resist(a,pins.get("VCC")),resist(b,pins.get("GND"))
                v=nets.get(pins.get("VCC"),{}).get("voltage")
                if len(up)==len(dn)==1 and up[0] and dn[0] and v:
                    eq=cfg.get("rt_equivalent",60)
                    idle=v*eq/(up[0]+dn[0]+eq)
                    if idle<cfg.get("idle_min",0.2):
                        issue("RS485-BIAS",ref,f"空闲约 {idle:.3f}V，核查实际门限、负载和噪声裕量","WARN")
                elif not cfg.get("failsafe_verified"):
                    issue("RS485-BIAS",ref,"核实整线偏置位置或内置失效保护","UNKNOWN")
        if block not in ("power_buck","power_ldo"):
            continue
        vin_net=pins.get("VIN",pins.get("3"))
        rail=rails.get(vin_net,{})
        v=nets.get(vin_net,{}).get("voltage")
        lo,hi=rail.get("min_v",v),rail.get("max_v",v)
        out=cfg.get("rail",pins.get("2"))
        target=nets.get(out,{}).get("voltage")
        if target and cfg.get("vout",target)!=target:
            issue("VOUT",ref,"目标电压与电源表不一致")
        if not all(x is not None and math.isfinite(x) and x>0 for x in (lo,hi,target)):
            issue("RAIL",ref,"供电或目标电压未确定","UNKNOWN")
            continue
        if v is None or not lo<=v<=hi or lo<=target:
            issue("HEADROOM",ref,"输入范围错误或降压余量不足")
        limits=variants.get(p.get("variant"),{}).get("limits") or p.get("limits",{})
        if not limits:
            issue("RATING",ref,"缺具体型号输入范围、限流与反馈参数","UNKNOWN")
        if lo<limits.get("vin_min",0) or hi>limits.get("vin_max",math.inf) or hi>limits.get("vin_abs",math.inf):
            issue("VIN",ref,f"{lo}–{hi}V 超过器件输入范围")
        if max(cfg.get("iout",0),rails.get(out,{}).get("i_a") or 0)>limits.get("iout_max",math.inf):
            issue("IOUT",ref,"负载超过额定电流")
        if block=="power_ldo":
            if "dropout" not in limits:
                issue("DROPOUT",ref,"缺最坏压差、结温和稳定性核验","UNKNOWN")
            elif lo-target<limits["dropout"]:
                issue("DROPOUT",ref,"最坏输入不能维持稳压")
        else:
            top,bot=resist(out,pins.get("FB")),resist(pins.get("FB"),pins.get("GND"))
            if len(top)!=1 or len(bot)!=1 or not top[0] or not bot[0] or not limits.get("vref"):
                issue("FB",ref,"反馈网络不完整或无基准电压","UNKNOWN")
            else:
                actual=limits["vref"]*(1+top[0]/bot[0])
                if abs(actual-target)>target*cfg.get("tolerance",0.01):
                    issue("FB",ref,f"反馈输出 {actual:.4g}V 与目标 {target}V 不符")
            if not any(q["kind"]=="L" and set(q["pins"].values())=={pins.get("SW"),out} for q in parts):
                issue("BUCK-L",ref,"未找到 SW 到目标电源的输出电感")
    if missing_types:
        issue("PIN-TYPE",",".join(missing_types[:6]),"缺引脚电气类型，驱动冲突检查不完整","UNKNOWN")
    for n in nets.keys() | declared.keys():
        members=nets.get(n,{}).get("pins",[])
        if not n or not members or set(members)!=declared[n] or len(members)!=len(set(members)):
            issue("MEMBERS",n or "?", "器件引脚集合与网络成员表不一致")
        ps=ports[n]
        drivers=[k for k,t,_ in ps if t in ("output","power_out")]
        types={t for _,t,_ in ps}
        if len(drivers)>1 or (drivers and "open_drain" in types):
            issue("DRIVERS",n,"存在多个主动驱动或推挽与开漏冲突")
        if "power_in" in types and "power_out" not in types and not rails.get(n,{}).get("from"):
            issue("NODRIVER",n,"电源无已知来源","UNKNOWN")
        if "open_drain" in types and not any(n in r["pins"].values() and
            any(nets.get(x,{}).get("class")=="power" for x in r["pins"].values()) for r in resistors):
            issue("OPEN-DRAIN",n,"核对上拉路径及电压","WARN")
        for k,t,lim in ps:
            for _,dt,d in ps:
                if dt not in ("output","power_out") or t!="input":
                    continue
                if (d.get("voh_min",math.inf)<lim.get("vih_min",-math.inf) or
                    d.get("vol_max",-math.inf)>lim.get("vil_max",math.inf) or
                    d.get("vmax",-math.inf)>lim.get("abs_max",math.inf)):
                    issue("LEVEL",k,"驱动电平或耐压不兼容")
