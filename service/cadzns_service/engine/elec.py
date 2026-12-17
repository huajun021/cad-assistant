# -*- coding: utf-8 -*-
"""电气算量引擎（P0 安装电气·图层/块识别 L1+L2）。

输入 items（由 C# Scan.ScanElec 从模型空间提取）：
- kind=wire    : handle, layer, length(mm, 曲线长度)                 配线
- kind=device  : handle, layer, block, name(块属性设备名), attrs     设备
- kind=ground  : handle, layer, length(mm)                           防雷接地（接闪带/接地母线/等电位）
- kind=support : handle, layer, block, name                          避雷带支架等简单支承块
- kind=cabinet : handle, layer, block, name, attrs                   配电箱/柜（按编号去重）
- kind=conduit : handle, layer, length(mm), spec(邻近文字标注管径)    电气配管

口径：
- 配线：按图层（WIRE-<系统> 等）分系统汇总曲线长度(m)。
- 设备：按设备名称分组计数(个)；名称取块属性，无则用图块名。
- 防雷接地：按图层关键字确定名称（接闪带/接地母线/等电位），汇总长度(m)。
- 配电箱/柜：按属性编号去重后计数(台)；平面/剖面重复插入合并。
- 配管：按管径标注（SC/JDG/KBG/PC/PVC 等 + 数字）分组汇总长度(m)。
- 支架：按个计数。
"""
from decimal import Decimal, ROUND_HALF_UP

RULE_WIRE = "按设计图示单线长度以延长米计算(m)，按导线图层分系统汇总"
RULE_DEVICE = "按设计图示数量计算(个)，按设备名称分组（取图块属性/ATTDEF）"
RULE_GROUND = "按设计图示长度以延长米计算(m)，按防雷接地图层汇总"
RULE_SUPPORT = "按设计图示数量计算(个)，统计支承类简单图块"
RULE_CABINET = "按设计图示数量计算(台)，按设备编号去重（合并平剖面重复插入）"
RULE_CONDUIT = "按设计图示单线长度以延长米计算(m)，按邻近文字标注管径分组"


def round3(x):
    return float(Decimal(str(x)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _text(v):
    return (v or "").strip() if isinstance(v, str) else ""


def wire_system(layer):
    lay = _text(layer)
    up = lay.upper()
    if up.startswith("WIRE-"):
        return lay[5:].strip() or "未分系统"
    if up.startswith("WIRE"):
        return lay[4:].strip("- _") or "未分系统"
    return lay or "未分系统"


def ground_name(layer):
    s = _text(layer).upper()
    if "等电位" in s or "EQUIPOTENTIAL" in s or s.startswith("LEB") or s.startswith("MEB"):
        return "等电位联结"
    if "接地母线" in s or "接地干线" in s or "接地" in s or "EARTH" in s:
        return "接地母线"
    return "接闪带(避雷带)"


def cabinet_code(attrs, block):
    if isinstance(attrs, dict):
        for k in ("NAME", "编号", "NO", "CODE", "ID", "位号"):
            v = _text(attrs.get(k))
            if v:
                return v
        vals = sorted(_text(v) for v in attrs.values() if _text(v))
        if vals:
            return vals[0]
    return _text(block) or "未编号"


def compute(items):
    wires = {}
    devices = {}
    grounds = {}
    supports = {}
    cabinets = {}
    conduits = {}
    wire_order = []
    dev_order = []
    ground_order = []
    support_order = []
    cabinet_order = []
    conduit_order = []
    n_wire = 0
    n_dev = 0
    n_ground = 0
    n_support = 0
    n_cabinet_raw = 0
    n_conduit = 0
    n_conduit_nospec = 0
    for it in items or []:
        if not isinstance(it, dict):
            continue
        kind = _text(it.get("kind"))
        handle = _text(it.get("handle"))
        layer = _text(it.get("layer"))
        if kind == "wire":
            length = _num(it.get("length"))
            if length <= 0:
                continue
            n_wire += 1
            sysname = wire_system(layer)
            g = wires.get(sysname)
            if g is None:
                g = {"system": sysname, "layers": [], "length": 0.0, "count": 0, "handles": []}
                wires[sysname] = g
                wire_order.append(sysname)
            if layer and layer not in g["layers"]:
                g["layers"].append(layer)
            g["length"] += length
            g["count"] += 1
            if handle:
                g["handles"].append(handle)
        elif kind == "device":
            n_dev += 1
            name = _text(it.get("name")) or _text(it.get("block")) or "未识别设备"
            g = devices.get(name)
            if g is None:
                g = {"name": name, "blocks": [], "layers": [], "count": 0, "handles": []}
                devices[name] = g
                dev_order.append(name)
            blk = _text(it.get("block"))
            if blk and blk not in g["blocks"]:
                g["blocks"].append(blk)
            if layer and layer not in g["layers"]:
                g["layers"].append(layer)
            g["count"] += 1
            if handle:
                g["handles"].append(handle)
        elif kind == "ground":
            length = _num(it.get("length"))
            if length <= 0:
                continue
            n_ground += 1
            name = ground_name(layer)
            g = grounds.get(name)
            if g is None:
                g = {"layers": [], "length": 0.0, "count": 0, "handles": []}
                grounds[name] = g
                ground_order.append(name)
            if layer and layer not in g["layers"]:
                g["layers"].append(layer)
            g["length"] += length
            g["count"] += 1
            if handle:
                g["handles"].append(handle)
        elif kind == "support":
            n_support += 1
            g = supports.get("_")
            if g is None:
                g = {"layers": [], "blocks": [], "handles": []}
                supports["_"] = g
                support_order.append("_")
            if layer and layer not in g["layers"]:
                g["layers"].append(layer)
            blk = _text(it.get("block"))
            if blk and blk not in g["blocks"]:
                g["blocks"].append(blk)
            if handle:
                g["handles"].append(handle)
        elif kind == "cabinet":
            n_cabinet_raw += 1
            blk = _text(it.get("block"))
            code = cabinet_code(it.get("attrs"), blk)
            g = cabinets.get(code)
            if g is None:
                g = {"code": code, "blocks": [], "layers": [], "raw": 0, "handles": []}
                cabinets[code] = g
                cabinet_order.append(code)
            if blk and blk not in g["blocks"]:
                g["blocks"].append(blk)
            if layer and layer not in g["layers"]:
                g["layers"].append(layer)
            g["raw"] += 1
            if handle and handle not in g["handles"]:
                g["handles"].append(handle)
        elif kind == "conduit":
            length = _num(it.get("length"))
            if length <= 0:
                continue
            n_conduit += 1
            spec = _text(it.get("spec")).upper().replace(" ", "")
            if not spec:
                spec = "未注管径"
                n_conduit_nospec += 1
            g = conduits.get(spec)
            if g is None:
                g = {"spec": spec, "layers": [], "length": 0.0, "count": 0, "handles": []}
                conduits[spec] = g
                conduit_order.append(spec)
            if layer and layer not in g["layers"]:
                g["layers"].append(layer)
            g["length"] += length
            g["count"] += 1
            if handle:
                g["handles"].append(handle)

    rows = []
    notes = []
    for sysname in wire_order:
        g = wires[sysname]
        rows.append({
            "name": "配线",
            "spec": sysname,
            "unit": "m",
            "qty": round3(g["length"] / 1000.0),
            "sourceCount": g["count"],
            "calcRule": RULE_WIRE,
            "detail": "图层 " + ", ".join(g["layers"]),
            "handles": g["handles"],
        })
    for name in dev_order:
        g = devices[name]
        detail = "图块 " + ", ".join(g["blocks"]) if g["blocks"] else ""
        if g["layers"]:
            detail = (detail + "；" if detail else "") + "图层 " + ", ".join(g["layers"])
        rows.append({
            "name": name,
            "spec": "",
            "unit": "个",
            "qty": g["count"],
            "sourceCount": g["count"],
            "calcRule": RULE_DEVICE,
            "detail": detail,
            "handles": g["handles"],
        })
    for name in ground_order:
        g = grounds[name]
        rows.append({
            "name": name,
            "spec": "",
            "unit": "m",
            "qty": round3(g["length"] / 1000.0),
            "sourceCount": g["count"],
            "calcRule": RULE_GROUND,
            "detail": "图层 " + ", ".join(g["layers"]),
            "handles": g["handles"],
        })
    for _key in support_order:
        g = supports[_key]
        # 同图存在防雷接地图元时，简单支承块按避雷带支架命名；否则记为通用电气支架
        has_ground = bool(ground_order)
        rows.append({
            "name": "避雷带支架" if has_ground else "电气支架",
            "spec": "",
            "unit": "个",
            "qty": len(g["handles"]),
            "sourceCount": len(g["handles"]),
            "calcRule": RULE_SUPPORT,
            "detail": "图块 " + ", ".join(g["blocks"]) + "；图层 " + ", ".join(g["layers"]),
            "handles": g["handles"],
        })
    if cabinet_order:
        rows.append({
            "name": "配电箱/柜",
            "spec": "按编号去重",
            "unit": "台",
            "qty": len(cabinet_order),
            "sourceCount": n_cabinet_raw,
            "calcRule": RULE_CABINET,
            "detail": "编号 " + ", ".join(cabinet_order) + "；重复插入 %d 处已合并" % (n_cabinet_raw - len(cabinet_order)),
            "handles": [cabinet_code_h for code in cabinet_order for cabinet_code_h in cabinets[code]["handles"][:1]],
        })
    for spec in conduit_order:
        g = conduits[spec]
        rows.append({
            "name": "电气配管",
            "spec": spec,
            "unit": "m",
            "qty": round3(g["length"] / 1000.0),
            "sourceCount": g["count"],
            "calcRule": RULE_CONDUIT,
            "detail": ("邻近文字标注管径 " + spec if spec != "未注管径" else "未在 5m 内找到管径标注") + "；图层 " + ", ".join(g["layers"]),
            "handles": g["handles"],
        })

    counts = []
    if n_wire or n_dev:
        counts.append("配线 %d 段" % n_wire)
        counts.append("设备 %d 个" % n_dev)
    if n_ground:
        counts.append("防雷接地 %d 段" % n_ground)
    if n_support:
        counts.append("支架 %d 个" % n_support)
    if n_cabinet_raw:
        counts.append("配电箱柜图块 %d 处(去重 %d 台)" % (n_cabinet_raw, len(cabinet_order)))
    if n_conduit:
        counts.append("配管 %d 段(未注管径 %d 段)" % (n_conduit, n_conduit_nospec))
    if not rows:
        notes.append("未识别到电气配线/设备/防雷接地/配管图元，仅统计模型空间")
    else:
        notes.append("仅统计模型空间；" + "，".join(counts))
        if n_support and ground_order:
            notes.append("简单支承块在存在防雷接地图元时按避雷带支架统计")
    return {"rows": rows, "notes": notes}
