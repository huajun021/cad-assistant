# -*- coding: utf-8 -*-
"""给排水算量引擎（M2-t3）：t3 导出图（纯 CAD 图元）按图层 + 文字识别。

t3/t20 导出的给排水图已炸开为普通 CAD 图元（无 TCH_PIPE 原生对象），约定：
- 管线：图层 WP_<系统代码> 上未闭合、有显示宽度(constantWidth>0)的 LWPOLYLINE；
- 管径：图层 WP_<系统代码>_DN 上的 TEXT，内容 DN\d+/De\d+，就近关联同系统管线(<=600mm)；
  未直接标注的管线按端点重合(<=2mm)连通继承（相邻已标注管线的管径唯一时继承）。
- 设备/阀门/附件：INSERT 按图层约定分类：
  WP_EQUIP_<类别> / *_喷头 / W-EQUIP_* / *_SB / *_PJ / *_EVALVE / WP_设备；
  匿名的 $VALVE$/$EVALVE$ 图例块按前缀分类，有块定义 ATTDEF/TEXT 提示(中文名/规格/单位)时优先用于命名。
"""
import math
import re
from collections import defaultdict

from . import mapping as mapping_mod
from .plumb import round3, _num, _spec_text, _text

RULE_PIPE = ("按设计图示管道中心线长度以延长米计算(m)，不扣除阀门、管件及附件所占长度；"
             "t3导出图按 WP_<系统> 管线图元长度汇总，管径取 _DN 标注文字就近关联(≤600mm)，未标注段按端点连通继承")
RULE_COUNT = "按设计图示数量计算"

LABEL_MAX_DIST = 600.0
ENDPOINT_TOL = 2.0

# 系统代码 -> 显示名。DW/ZPP/OY/P 含义未确认，按代号输出，可在 config/mapping.json 的 system_names 配置。
SYS_NAME = {
    "XH": "消火栓",
    "ZP": "自动喷淋",
    "HY": "虹吸雨水",
    "SP": "喷射型自动灭火",
    "J": "给水",
    "W": "污水",
    "Y": "雨水",
    "N": "凝结水",
    "T": "通气",
    "DW": "DW",
    "ZPP": "ZPP",
    "OY": "OY",
    "P": "P",
    "X": "溢流泄水",
}
CHN_SYS = {
    "喷淋": "ZP", "给水": "J", "污水": "W", "雨水": "Y", "消火栓": "XH",
    "消防": "XH", "通气": "T", "凝结水": "N", "废水": "F",
}
UNIT_WORDS = {"个", "套", "台", "组", "只", "具", "件", "米", "m", "处", "座", "樘", "块", "根", "条"}
_DN_RE = re.compile(r"^(DN|De)\s*(\d+(?:\.\d+)?)", re.I)


def _has_cjk(s):
    return any("\u4e00" <= ch <= "\u9fff" for ch in s)


def _pipe_sys(layer, sys_names=None):
    names = sys_names or SYS_NAME
    lay = _text(layer)
    if lay == "WP_X_溢流泄水":
        return "X"
    m = re.match(r"^WP_([A-Za-z]+)$", lay)
    if m:
        code = m.group(1).upper()
        if code in names:
            return code
        return ""
    for pre in ("W-PIPE-", "PIPE-"):
        if lay.upper().startswith(pre):
            suffix = lay[len(pre):]
            if suffix in CHN_SYS:
                return CHN_SYS[suffix]
            if suffix.upper() in names:
                return suffix.upper()
    return ""


def _dn_sys(layer):
    m = re.match(r"^WP_([A-Za-z]+)_DN$", _text(layer), re.I)
    return m.group(1).upper() if m else ""


def _parse_dn(text):
    m = _DN_RE.match(_text(text))
    if not m:
        return None
    dt = "De" if m.group(1).lower() == "de" else "DN"
    return dt, int(round(float(m.group(2))))


def _sys_from_layer(layer, sys_names=None):
    names = sys_names or SYS_NAME
    lay = _text(layer)
    if lay.upper().startswith("WP_EQUIP_"):
        return ""
    m = re.match(r"^WP[-_]([A-Za-z]+)", lay, re.I)
    if m:
        return m.group(1).upper()
    if lay.upper().startswith("W-EQUIP_"):
        return CHN_SYS.get(lay[len("W-EQUIP_"):], "")
    for pre in ("W-PIPE-", "PIPE-"):
        if lay.upper().startswith(pre):
            suffix = lay[len(pre):]
            return CHN_SYS.get(suffix) or (suffix.upper() if suffix.upper() in names else "")
    return ""


def _parse_hints(raw):
    """块定义 ATTDEF/TEXT 默认值提示 -> (名称, 规格, 单位)；只接受含中文的名称。"""
    parts = [p.strip() for p in _text(raw).split("|")]
    what = spec = unit = ""
    for v in parts:
        if not v:
            continue
        if not unit and v in UNIT_WORDS:
            unit = v
        elif not spec and _DN_RE.match(v):
            spec = v
        elif not what:
            what = v
    if not _has_cjk(what):
        what = ""
    return what, spec, unit


def _classify_insert(layer, block, hints, sys_names=None):
    """返回 (kind, name, spec, unit, system) 或 None（非给排水设备/阀门/附件图层）。"""
    names = sys_names or SYS_NAME
    lay = _text(layer)
    blk = _text(block)
    bl = blk.lower()
    code = _sys_from_layer(lay, names)
    system = names.get(code, code or "未分系统")
    if lay.endswith("_喷头"):
        return "equip", "喷头", "", "个", system
    if lay.upper().startswith("WP_EQUIP_"):
        return "equip", lay[len("WP_EQUIP_"):], "", "个", system
    if lay.upper().startswith("W-EQUIP_"):
        return "equip", lay[len("W-EQUIP_"):] + "设备", "", "个", system
    if "_EVALVE" in lay.upper() or bl.startswith("$evalve$"):
        return "valve", "电动阀", "", "个", system
    if lay.endswith("_PJ") or "-PJ" in lay.upper() or "_PJ_" in lay.upper():
        if bl.startswith("$valve$"):
            return "valve", "阀门", "", "个", system
        what, spec, unit = _parse_hints(hints)
        if what:
            return "valve", what, spec, unit or "个", system
        return "valve", "附件", "", "个", system
    if lay.endswith("_SB") or "-SB" in lay.upper() or lay == "WP_设备":
        what, spec, unit = _parse_hints(hints)
        if what:
            return "equip", what, spec, unit or "个", system
        if _has_cjk(blk) and not blk.startswith("$"):
            return "equip", blk, "", "个", system
        return "equip", "设备(%s)" % system, "", "个", system
    return None


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _dist_poly(pts, x, y):
    bd = float("inf")
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        d = _seg_dist(x, y, ax, ay, bx, by)
        if d < bd:
            bd = d
    return bd


def compute(items):
    cfg = mapping_mod.load_config()
    sys_names = mapping_mod.system_names(cfg, SYS_NAME)
    pipes = []
    texts = []
    inserts = []
    for it in items:
        kind = _text(it.get("kind"))
        layer = _text(it.get("layer"))
        if kind == "wpipe":
            if it.get("closed"):
                continue
            cw = _num(it.get("constantWidth"))
            if cw <= 0:
                continue
            code = _pipe_sys(layer, sys_names)
            if not code:
                continue
            pts = []
            for p in (it.get("pts") or []):
                try:
                    pts.append((float(p[0]), float(p[1])))
                except (TypeError, ValueError, IndexError):
                    continue
            if len(pts) < 2:
                continue
            length = _num(it.get("length"))
            if length <= 0:
                length = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
                             for i in range(len(pts) - 1))
            if length <= 0:
                continue
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            pipes.append({
                "h": _text(it.get("handle")), "layer": layer, "code": code,
                "L": length, "pts": pts, "bb": (min(xs), min(ys), max(xs), max(ys)),
            })
        elif kind == "wtext":
            code = _dn_sys(layer)
            if not code:
                continue
            parsed = _parse_dn(it.get("text"))
            if parsed is None:
                continue
            texts.append({
                "h": _text(it.get("handle")), "sys": code,
                "x": _num(it.get("x")), "y": _num(it.get("y")),
                "dnType": parsed[0], "dn": parsed[1],
            })
        elif kind == "winsert":
            blk = _text(it.get("block")) or "?"
            res = _classify_insert(layer, blk, it.get("hints"), sys_names)
            if res is not None:
                kind2, name, spec, unit, system = res
                if kind2 == "valve":
                    name = mapping_mod.valve_name(cfg, blk, layer, name)
                else:
                    name, spec, unit = mapping_mod.equipment_name(cfg, blk, layer, name, spec, unit)
                inserts.append({
                    "kind": kind2, "name": name, "spec": spec, "unit": unit,
                    "system": system, "layer": layer, "block": blk,
                    "h": _text(it.get("handle")),
                })

    # ---- 标注关联 + 端点连通继承 ----
    labels = {}  # handle -> (dist, dnType, dn, inherited)
    by_sys_pipes = defaultdict(list)
    by_sys_texts = defaultdict(list)
    for p in pipes:
        by_sys_pipes[p["code"]].append(p)
    for t in texts:
        by_sys_texts[t["sys"]].append(t)

    direct_n = 0
    direct_len = 0.0
    inh_n = 0
    inh_len = 0.0
    matched_texts = set()

    for code, ps in by_sys_pipes.items():
        ts = by_sys_texts.get(code, [])
        for t in ts:
            tx, ty = t["x"], t["y"]
            best = None
            bd = float("inf")
            for pp in ps:
                x0, y0, x1, y1 = pp["bb"]
                if tx < x0 - LABEL_MAX_DIST or tx > x1 + LABEL_MAX_DIST or ty < y0 - LABEL_MAX_DIST or ty > y1 + LABEL_MAX_DIST:
                    continue
                d = _dist_poly(pp["pts"], tx, ty)
                if d < bd:
                    bd = d
                    best = pp
            if best is not None and bd <= LABEL_MAX_DIST:
                matched_texts.add(t["h"])
                cur = labels.get(best["h"])
                if cur is None or bd < cur[0]:
                    labels[best["h"]] = (bd, t["dnType"], t["dn"], False)

        if not ps:
            continue
        # 端点网格 -> 邻接
        cell = 100.0
        grid = defaultdict(list)
        for pp in ps:
            for x, y in (pp["pts"][0], pp["pts"][-1]):
                grid[(int(x // cell), int(y // cell))].append((pp["h"], x, y))
        adj = defaultdict(set)
        for pp in ps:
            for x, y in (pp["pts"][0], pp["pts"][-1]):
                gx, gy = int(x // cell), int(y // cell)
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for h2, x2, y2 in grid.get((gx + dx, gy + dy), ()):
                            if h2 != pp["h"] and abs(x - x2) <= ENDPOINT_TOL and abs(y - y2) <= ENDPOINT_TOL:
                                adj[pp["h"]].add(h2)
                                adj[h2].add(pp["h"])
        # 迭代继承：已标注邻居的管径唯一时继承
        changed = True
        while changed:
            changed = False
            for pp in ps:
                h = pp["h"]
                if h in labels:
                    continue
                vals = set()
                for n in adj[h]:
                    lb = labels.get(n)
                    if lb is not None:
                        vals.add((lb[1], lb[2]))
                if len(vals) == 1:
                    dt, dn = next(iter(vals))
                    labels[h] = (0.0, dt, dn, True)
                    changed = True

    # ---- 汇总管道 ----
    groups = {}
    unlabeled = {}
    for pp in pipes:
        code = pp["code"]
        system = sys_names.get(code, code)
        lb = labels.get(pp["h"])
        if lb is None:
            u = unlabeled.setdefault(code, {"n": 0, "len": 0.0})
            u["n"] += 1
            u["len"] += pp["L"]
            continue
        dist, dn_type, dn, inherited = lb
        if inherited:
            inh_n += 1
            inh_len += pp["L"]
        else:
            direct_n += 1
            direct_len += pp["L"]
        material, join = mapping_mod.pipe_material(cfg, system, dn_type, pp["layer"])
        material = material or "未注材质"
        join = join or "未注连接"
        spec = _spec_text(dn_type, dn)
        key = (system, material, join, spec)
        g = groups.setdefault(key, {"len": 0.0, "n": 0, "direct": 0, "inh": 0, "layers": set(), "handles": []})
        g["len"] += pp["L"]
        g["n"] += 1
        g["layers"].add(pp["layer"])
        if pp["h"]:
            g["handles"].append(pp["h"])
        if inherited:
            g["inh"] += 1
        else:
            g["direct"] += 1

    rows = []
    for (system, material, join, spec), g in sorted(groups.items()):
        detail = "标注%d段/继承%d段 图层:%s" % (g["direct"], g["inh"], ",".join(sorted(g["layers"]))[:80])
        rows.append({
            "name": "管道(%s/%s)" % (material, join),
            "spec": "%s %s" % (system, spec),
            "unit": "m",
            "qty": round3(g["len"] / 1000.0),
            "rule": RULE_PIPE,
            "sourceCount": g["n"],
            "detail": detail,
            "handles": g["handles"],
        })

    # ---- 汇总阀门/设备 ----
    valve_groups = {}
    equip_groups = {}
    for it in inserts:
        if it["kind"] == "valve":
            key = (it["name"], it["system"], it["layer"])
            g = valve_groups.setdefault(key, {"n": 0, "blocks": {}, "handles": []})
            g["n"] += 1
            g["blocks"][it["block"]] = g["blocks"].get(it["block"], 0) + 1
            if it["h"]:
                g["handles"].append(it["h"])
        else:
            key = (it["name"], it["spec"], it["unit"], it["system"])
            g = equip_groups.setdefault(key, {"n": 0, "blocks": {}, "layers": {}, "handles": []})
            g["n"] += 1
            g["blocks"][it["block"]] = g["blocks"].get(it["block"], 0) + 1
            g["layers"][it["layer"]] = g["layers"].get(it["layer"], 0) + 1
            if it["h"]:
                g["handles"].append(it["h"])

    for (name, system, layer), g in sorted(valve_groups.items()):
        detail = "图层:%s 图例块:%s" % (layer, ",".join("%s×%d" % (k, v) for k, v in sorted(g["blocks"].items())))
        rows.append({
            "name": name,
            "spec": "%s (%s)" % (system, layer),
            "unit": "个",
            "qty": g["n"],
            "rule": RULE_COUNT,
            "sourceCount": g["n"],
            "detail": detail,
            "handles": g["handles"],
        })

    for (name, spec, unit, system), g in sorted(equip_groups.items()):
        detail = "图层:%s 块:%s" % (
            ",".join("%s×%d" % (k, v) for k, v in sorted(g["layers"].items())),
            ",".join("%s×%d" % (k, v) for k, v in sorted(g["blocks"].items()))[:120])
        rows.append({
            "name": name,
            "spec": ("%s (%s)" % (spec, system)) if spec else ("未注规格 (%s)" % system),
            "unit": unit,
            "qty": g["n"],
            "rule": RULE_COUNT,
            "sourceCount": g["n"],
            "detail": detail,
            "handles": g["handles"],
        })

    # ---- 备注 ----
    notes = []
    total_len = sum(p["L"] for p in pipes)
    notes.append("t3导出图识别：管线 %d 段 / %.3f m；直接标注 %d 段 / %.3f m，连通继承 %d 段 / %.3f m" % (
        len(pipes), total_len / 1000.0, direct_n, direct_len / 1000.0, inh_n, inh_len / 1000.0))
    if unlabeled:
        parts = []
        un_n = 0
        un_len = 0.0
        for code in sorted(unlabeled):
            u = unlabeled[code]
            un_n += u["n"]
            un_len += u["len"]
            parts.append("%s×%d/%.3f m" % (sys_names.get(code, code), u["n"], u["len"] / 1000.0))
        notes.append("未关联管径的管线 %d 段 / %.3f m 未计入(%s)，可补充标注或调整关联阈值" % (
            un_n, un_len / 1000.0, ",".join(parts)))
    noted_codes = sorted(set(p["code"] for p in pipes if sys_names.get(p["code"], p["code"]) == p["code"]))
    if noted_codes:
        notes.append("系统代号 %s 含义未确认，按代号输出（可在 config/mapping.json 的 system_names 配置）" % "/".join(noted_codes))
    if pipes:
        notes.append("立管图例(_LG 图层上的圆/弧符号)未计入管道长度")
    if any(g[1] == "未注材质" for g in groups):
        notes.append("t3导出图无材质/连接方式信息，未命中 config/mapping.json 的 pipe_material 时按“未注材质/未注连接”分档")
    if valve_groups:
        notes.append("t3导出图阀门/附件按图例块前缀与图层分类（$VALVE$=阀门，$EVALVE$=电动阀，其余=附件），可在 config/mapping.json 的 valve_names/equipment_names 细化")

    return {"rows": rows, "notes": notes}
