# -*- coding: utf-8 -*-
"""桥架算量引擎（M0）：按 GB50856 口径把天正桥架/桥架管件的中心线长度汇总为清单行。

- 桥架型式按国标归一（槽式/托盘式/梯式），天正 Style/Type 映射见 config/mapping.json；
- 盖板(CoverOn=是)、隔板(SHELFL/SHELFBTW>0)按实际单列，单位 m，只统计设置了盖板/隔板的桥架；
- 支吊架本期不做。
"""
from decimal import Decimal, ROUND_HALF_UP

from . import mapping as mapping_mod

RULE_TRAY = "GB50856 电缆桥架按设计图示尺寸以长度计算(m)，不扣除弯通、三通、四通所占长度"
RULE_COVER = "GB50856 桥架盖板按设计图示尺寸以长度计算(m)，仅统计设置盖板(CoverOn=是)的桥架段"
RULE_SHELF = "GB50856 桥架隔板按设计图示尺寸以长度计算(m)，仅统计设置隔板(SHELFL/SHELFBTW>0)的桥架段"


def round3(x):
    return float(Decimal(str(x)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _add_group(groups, key, kind, length_mm, handle=""):
    g = groups.setdefault(key, {"len_m": 0.0, "cnt": 0, "trays": 0, "fits": 0, "handles": []})
    g["len_m"] += length_mm / 1000.0
    g["cnt"] += 1
    if kind == "trayfitting":
        g["fits"] += 1
    else:
        g["trays"] += 1
    if handle:
        g["handles"].append(handle)
    return g


def compute(items):
    """items: [{handle, kind, layer, style, type, width, height, width2, height2, length(mm), coverOn, shelfL, shelfBtw}]"""
    cfg = mapping_mod.load_config()
    groups = {}
    covers = {}
    shelves = {}
    notes = []
    cover_cnt = 0
    shelf_cnt = 0
    no_len = 0

    for it in items:
        kind = (it.get("kind") or "").strip()
        raw_style = (it.get("style") or "").strip() or "未分类桥架"
        style = mapping_mod.tray_style_name(cfg, raw_style, it.get("type")) or "未分类桥架"
        w = _num(it.get("width"))
        h = _num(it.get("height"))
        w2 = _num(it.get("width2"))
        h2 = _num(it.get("height2"))
        length_mm = _num(it.get("length"))
        if length_mm <= 0:
            no_len += 1
        if kind == "trayfitting" and (w2 > 0 or h2 > 0):
            notes.append(
                "变径桥架管件(handle=%s, W2=%s, H2=%s)按主尺寸归组，未单独展开" % (it.get("handle"), w2, h2)
            )

        key = (style, int(round(w)), int(round(h)))
        handle = (it.get("handle") or "").strip()
        _add_group(groups, key, kind, length_mm, handle)

        if (it.get("coverOn") or "").strip() == "是":
            cover_cnt += 1
            _add_group(covers, key, kind, length_mm, handle)

        shelf_l = _num(it.get("shelfL"))
        shelf_btw = _num(it.get("shelfBtw"))
        if shelf_l > 0 or shelf_btw > 0:
            shelf_cnt += 1
            _add_group(shelves, key, kind, length_mm, handle)

    rows = []
    for (style, w, h), g in sorted(groups.items()):
        rows.append({
            "name": "电缆桥架",
            "spec": "%s %d×%d" % (style, w, h),
            "unit": "m",
            "qty": round3(g["len_m"]),
            "rule": RULE_TRAY,
            "sourceCount": g["cnt"],
            "detail": "直段%d+管件%d" % (g["trays"], g["fits"]),
            "handles": g["handles"],
        })
    for (style, w, h), g in sorted(covers.items()):
        rows.append({
            "name": "电缆桥架盖板",
            "spec": "%s %d×%d" % (style, w, h),
            "unit": "m",
            "qty": round3(g["len_m"]),
            "rule": RULE_COVER,
            "sourceCount": g["cnt"],
            "detail": "直段%d+管件%d" % (g["trays"], g["fits"]),
            "handles": g["handles"],
        })
    for (style, w, h), g in sorted(shelves.items()):
        rows.append({
            "name": "电缆桥架隔板",
            "spec": "%s %d×%d" % (style, w, h),
            "unit": "m",
            "qty": round3(g["len_m"]),
            "rule": RULE_SHELF,
            "sourceCount": g["cnt"],
            "detail": "直段%d+管件%d" % (g["trays"], g["fits"]),
            "handles": g["handles"],
        })

    if no_len:
        notes.append("有 %d 个对象未取到曲线长度，未计入长度" % no_len)
    if cover_cnt:
        notes.append("共 %d 个对象设置盖板(CoverOn=是)，已按长度单列电缆桥架盖板" % cover_cnt)
    if shelf_cnt:
        notes.append("共 %d 个对象设置隔板(SHELFL/SHELFBTW>0)，已按长度单列电缆桥架隔板" % shelf_cnt)

    return {"rows": rows, "notes": notes}
