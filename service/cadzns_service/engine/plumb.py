# -*- coding: utf-8 -*-
"""给排水算量引擎（M2）：按 GB50856 口径汇总天正给排水原生对象。

输入 items（由 C# ComBridge.ReadPlumb + LISP 属性探针拼装）：
- kind=pipe      : system(COM SysType), dnType("DN"/"dn"/"De", entget 301), dn(游标/COM DNDiameter),
                   length(mm, COM Length == 曲线长，含立管三维长度), modelType("模型图"/"系统图"),
                   wallThick, pipeWeight, material/join(可空), layer
- kind=fitting   : layer, system(由图层派生), fittingType(COM FittingType: 弯头/三通/四通/变径/堵头)
- kind=valve     : layer, system(entget 301), valveBlock(entget 2), valveWidth(140), valveRatio(141)
- kind=equipment : layer, category(entget 300), equipBlock(entget 2), what/spec/unit(块定义 ATTDEF 默认值)

口径：
- 管道：模型图管道按 系统×材质×连接方式×规格(DNType+DN) 汇总中心线长度(m)；系统图管道为展开示意，不计入（避免与模型图重复），在备注中报告。
- 管件：按 系统×类型 计数(个)（天正管件节点不带管径属性，暂不分规格）。
- 阀门：按 系统×图层 计数(个)，明细列图例块（天正对象未保存阀门名称）。
- 设备：分类(300/ATTDEF WHAT)×规格(ATTDEF SPEC)×单位×所属系统 计数。
"""
from decimal import Decimal, ROUND_HALF_UP

from . import mapping as mapping_mod

RULE_PIPE = "按设计图示管道中心线长度以延长米计算(m)，不扣除阀门、管件及附件所占长度；长度取天正管道 Length（含立管三维长度）"
RULE_FITTING = "按设计图示数量计算(个)；天正管件为节点对象，按系统×类型计数"
RULE_VALVE = "按设计图示数量计算(个)"
RULE_EQUIP = "按设计图示数量计算"

SYS_NAMES = ["给水中", "给水", "喷淋", "消防", "污水", "雨水", "废水", "通气", "热回水"]


def round3(x):
    return float(Decimal(str(x)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _text(v):
    return (v or "").strip() if isinstance(v, str) else ""


def guess_system(layer):
    lay = _text(layer)
    for s in SYS_NAMES:
        if s in lay:
            return s
    return "未分系统"


def _spec_text(dn_type, dn):
    if dn <= 0:
        return _text(dn_type) or "未注规格"
    return "%s%d" % (_text(dn_type) or "DN", int(round(dn)))


def compute(items):
    cfg = mapping_mod.load_config()
    pipes = {}
    sysdiag_count = 0
    sysdiag_len = 0.0
    skipped_pipes = 0
    zero_pipes = 0
    insul_pipes = 0
    fittings = {}
    fit_layers = {}
    valves = {}
    valve_blocks = {}
    equip = {}
    equip_blocks = {}
    unknown_eq_blocks = {}
    fitting_handles = {}
    valve_handles = {}
    equip_handles = {}

    for it in items:
        kind = _text(it.get("kind"))
        layer = _text(it.get("layer"))
        handle = _text(it.get("handle"))

        if kind == "pipe":
            model = _text(it.get("modelType"))
            length = _num(it.get("length"))
            if model == "系统图":
                sysdiag_count += 1
                if length > 0:
                    sysdiag_len += length
                continue
            if length <= 0:
                skipped_pipes += 1
                continue
            if _num(it.get("insulateThick")) > 0:
                insul_pipes += 1
            system = _text(it.get("system")) or guess_system(layer)
            dn_type = _text(it.get("dnType"))
            dn = _num(it.get("dn"))
            if dn <= 0:
                zero_pipes += 1
            material = _text(it.get("material"))
            join = _text(it.get("join"))
            if not material or not join:
                m, j = mapping_mod.pipe_material(cfg, system, dn_type, layer)
                material = material or m or "未注材质"
                join = join or j or "未注连接"
            spec = _spec_text(dn_type, dn)
            wall = _num(it.get("wallThick"))
            key = (system, material, join, spec)
            g = pipes.setdefault(key, {"len": 0.0, "n": 0, "walls": set(), "layers": set(), "handles": []})
            g["len"] += length
            g["n"] += 1
            if handle:
                g["handles"].append(handle)
            if wall > 0:
                g["walls"].add(round(wall, 2))
            if layer:
                g["layers"].add(layer)

        elif kind == "fitting":
            system = _text(it.get("system")) or guess_system(layer)
            ftype = _text(it.get("fittingType")) or "未识别管件"
            key = (system, ftype)
            fittings[key] = fittings.get(key, 0) + 1
            d = fit_layers.setdefault(key, {})
            d[layer] = d.get(layer, 0) + 1
            if handle:
                fitting_handles.setdefault(key, []).append(handle)

        elif kind == "valve":
            system = _text(it.get("system")) or guess_system(layer)
            blk = _text(it.get("valveBlock")) or "?"
            name = mapping_mod.valve_name(cfg, blk, layer, "阀门")
            key = (name, system, layer or "未分图层")
            valves[key] = valves.get(key, 0) + 1
            d = valve_blocks.setdefault(key, {})
            d[blk] = d.get(blk, 0) + 1
            if handle:
                valve_handles.setdefault(key, []).append(handle)

        elif kind == "equipment":
            category = _text(it.get("category"))
            what = _text(it.get("what"))
            spec = _text(it.get("spec"))
            unit = _text(it.get("unit")) or "个"
            blk = _text(it.get("equipBlock")) or "?"
            system = _text(it.get("system")) or guess_system(layer)
            if category and category != "普通设备":
                cat = category
            elif what:
                cat = what
            else:
                cat = "普通设备(%s)" % (layer or blk)
            cat, spec, unit = mapping_mod.equipment_name(cfg, blk, layer, cat, spec, unit)
            if cat.startswith("普通设备"):
                unknown_eq_blocks[blk] = unknown_eq_blocks.get(blk, 0) + 1
            key = (cat, spec, unit, system)
            equip[key] = equip.get(key, 0) + 1
            d = equip_blocks.setdefault(key, {})
            d[blk] = d.get(blk, 0) + 1
            if handle:
                equip_handles.setdefault(key, []).append(handle)

    rows = []

    for (system, material, join, spec), g in sorted(pipes.items()):
        walls = sorted(g["walls"])
        parts = ["%d段" % g["n"]]
        if walls:
            parts.append("壁厚" + "/".join("%g" % w for w in walls))
        parts.append("图层:" + ",".join(sorted(g["layers"]))[:80])
        rows.append({
            "name": "管道(%s/%s)" % (material, join),
            "spec": "%s %s" % (system, spec),
            "unit": "m",
            "qty": round3(g["len"] / 1000.0),
            "rule": RULE_PIPE,
            "sourceCount": g["n"],
            "detail": " ".join(parts),
            "handles": g["handles"],
        })

    for (system, ftype), cnt in sorted(fittings.items()):
        layers = fit_layers.get((system, ftype), {})
        detail = ",".join("%s×%d" % (k, v) for k, v in sorted(layers.items()))
        rows.append({
            "name": "管件-%s" % ftype,
            "spec": system,
            "unit": "个",
            "qty": cnt,
            "rule": RULE_FITTING,
            "sourceCount": cnt,
            "detail": detail,
            "handles": fitting_handles.get((system, ftype), []),
        })

    for (name, system, layer), cnt in sorted(valves.items()):
        blocks = valve_blocks.get((name, system, layer), {})
        detail = "图例块 " + ",".join("%s×%d" % (k, v) for k, v in sorted(blocks.items()))
        rows.append({
            "name": name,
            "spec": "%s (%s)" % (system, layer),
            "unit": "个",
            "qty": cnt,
            "rule": RULE_VALVE,
            "sourceCount": cnt,
            "detail": detail,
            "handles": valve_handles.get((name, system, layer), []),
        })

    for (cat, spec, unit, system), cnt in sorted(equip.items()):
        blocks = equip_blocks.get((cat, spec, unit, system), {})
        detail = "块 " + ",".join("%s×%d" % (k, v) for k, v in sorted(blocks.items()))
        rows.append({
            "name": cat,
            "spec": ("%s (%s)" % (spec, system)) if spec else ("未注规格 (%s)" % system),
            "unit": unit,
            "qty": cnt,
            "rule": RULE_EQUIP,
            "sourceCount": cnt,
            "detail": detail,
            "handles": equip_handles.get((cat, spec, unit, system), []),
        })

    notes = []
    if sysdiag_count:
        notes.append("系统图管道 %d 根 / %.3f m 为展开示意，未计入（模型图已含立管三维长度）" % (
            sysdiag_count, sysdiag_len / 1000.0))
    if skipped_pipes:
        notes.append("有 %d 根管道长度为 0，未计入" % skipped_pipes)
    if zero_pipes:
        notes.append("有 %d 根管道管径无效(<=0)" % zero_pipes)
    if insul_pipes:
        notes.append("有 %d 根管道带保温层，保温工程量未按管道展开计算" % insul_pipes)
    if any(k[1] == "未注材质" for k in pipes):
        notes.append("天正原生管道未保存材质/连接方式(Material=ByLayer)，未命中映射表时按“未注材质/未注连接”分档，可在 config/mapping.json 的 pipe_material 配置")
    if valves:
        notes.append("阀门类型名称未保存在对象中（仅图例块），按 系统×图层 计数，明细列出图例块；可在 config/mapping.json 的 valve_names 配置映射")
    if unknown_eq_blocks:
        notes.append("未取到设备名称/规格的块: " + ",".join("%s×%d" % (k, v) for k, v in sorted(unknown_eq_blocks.items())) + "（可在 config/mapping.json 的 equipment_names 配置）")

    return {"rows": rows, "notes": notes}
