# -*- coding: utf-8 -*-
"""风管算量引擎（M1）：按 GB50856 口径把天正风管直段/弯头/三通/四通/变径汇总为展开面积。

已校准（2026-12-16 暖通样本 实例-办公楼空调通风初步设计.dwg，537 风管/844 管件）：
- 直段(Runtime=1)：面积 = 2×(宽+高)×中心线长（Hvac_R2=宽, Hvac_R3=高，长度取曲线长）
- 弯头(Runtime=2)：90°弯头（外框正方形），弯曲半径 = Hvac_R21 × 宽，中心线弧长 = π/2 × 弯曲半径，
  面积 = 2×(宽+高)×弧长（Hvac_R3=高, Hvac_R5=宽; R21 样本中恒为 1.0）
- 三通(Runtime=5)：三臂由 Hvac_Pt0/Pt2(主管两端)、Hvac_Pt3(支管端) 给出，主管中心线交点取支管端在
  主管线上的投影；R5/R7=主管两臂宽，R3/R8=主管两臂高(缺省同 R3)，R9/R10=支管宽/高(R17 备用宽)。
  面积 = Σ 各臂中心线长 × 2×(该臂宽+高)，各臂面积归入对应截面分组
- 四通(Runtime=7)：四臂 Hvac_Pt0/Pt2(主管)、Pt4/Pt5(支管)，中心取主管线与支管线交点；
  R5/R7=主管宽，R3/R8=主管高；R11/R12=Pt4 臂宽/高，R13/R14=Pt5 臂宽/高；公式同上
- 变径管(Runtime=4)：R5/R6=Pt0 端宽/高，R7/R8=Pt2 端宽/高，R28=中心线长（缺省取两点距离）；
  按大端周长×中心线长（变径长度计入大管径延长米内）
- 法兰(Runtime=9)：并入定额，不计面积
- 设备/风口/风阀(TCH_DBHEQUIPMENT)：按类别/规格计数（S4=类别, S5=规格, S3=系统）
"""
import math
from decimal import Decimal, ROUND_HALF_UP

from . import mapping as mapping_mod

RULE_DUCT = "GB50856 风管按设计图示内径尺寸以展开面积计算(m²)，不扣除检查孔、测定孔、送风口、吸风口所占面积，长度按中心线计"
RULE_EQUIP = "按设计图示数量计算"
RULE_ELBOW = "90°弯头展开面积=2×(宽+高)×中心线弧长，弧长=π/2×R21×宽"
RULE_TEE = "三通展开面积=各臂中心线长度×该臂周长(2×(宽+高))，主管与支管以中心线交点划分"
RULE_CROSS = "四通展开面积=各臂中心线长度×该臂周长(2×(宽+高))，主管与支管以中心线交点划分"
RULE_REDUCER = "变径管展开面积=大端周长×中心线长度(变径长度计入大管径延长米)"
RULE_INSUL = "风管保温按设计图示尺寸以面积计算(m²)，按风管展开面积(净面积)计，保温厚度取用户录入(未录入不输出保温量)"

FIT_KINDS = (
    ("elbow", "弯头", RULE_ELBOW),
    ("tee", "三通", RULE_TEE),
    ("cross", "四通", RULE_CROSS),
    ("reducer", "变径", RULE_REDUCER),
)


def round3(x):
    return float(Decimal(str(x)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _new_group():
    return {
        "area": 0.0,
        "ducts": 0,
        "duct_len_mm": 0.0,
        "fit_ids": {k: set() for k, _, _ in FIT_KINDS},
        "handles": set(),
    }


def _group(groups, system, w, h, material):
    if w <= 0 or h <= 0:
        return None
    key = (system, int(round(w)), int(round(h)), material)
    g = groups.get(key)
    if g is None:
        g = _new_group()
        groups[key] = g
    return g


def _add_arm(groups, system, material, w, h, length_mm, kind, ident):
    if w <= 0 or h <= 0 or length_mm <= 0:
        return False
    g = _group(groups, system, w, h, material)
    if g is None:
        return False
    g["area"] += 2.0 * (w + h) * length_mm / 1e6
    g["fit_ids"][kind].add(ident)
    g["handles"].add(ident)
    return True


def _xy(it, name):
    if it.get(name + "x") is None or it.get(name + "y") is None:
        return None
    x = _num(it.get(name + "x"))
    y = _num(it.get(name + "y"))
    if x == 0.0 and y == 0.0:
        return None
    return (x, y)


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _project_on_line(p, a, b):
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    l2 = dx * dx + dy * dy
    if l2 <= 0:
        return None
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2
    return (t, (a[0] + t * dx, a[1] + t * dy))


def _line_intersect(a, b, c, d):
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = d[0] - c[0], d[1] - c[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-9:
        return None
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / den
    return (a[0] + t * rx, a[1] + t * ry)


def compute(items):
    cfg = mapping_mod.load_config()
    groups = {}
    equip = {}
    notes = []
    fit_counts = {}
    fit_skipped = {}
    skipped_ducts = 0
    no_cat = 0

    for idx, it in enumerate(items):
        kind = (it.get("kind") or "").strip()
        system = (it.get("system") or "").strip() or "未分系统"
        material = (it.get("material") or "").strip() or "未注材质"
        ident = it.get("handle") or ("__%d" % idx)

        if kind == "duct":
            w = _num(it.get("width"))
            h = _num(it.get("height"))
            length_mm = _num(it.get("length"))
            if w <= 0 or h <= 0 or length_mm <= 0:
                skipped_ducts += 1
                continue
            g = _group(groups, system, w, h, material)
            g["area"] += 2.0 * (w + h) * length_mm / 1e6
            g["ducts"] += 1
            g["duct_len_mm"] += length_mm
            g["handles"].add(ident)

        elif kind == "fitting":
            rt = int(_num(it.get("runtime")))
            if rt == 2:
                w = _num(it.get("r5"))
                h = _num(it.get("r3"))
                k = _num(it.get("r21"), 1.0) or 1.0
                if w <= 0 or h <= 0:
                    fit_counts[rt] = fit_counts.get(rt, 0) + 1
                    continue
                arc = math.pi / 2.0 * k * w
                g = _group(groups, system, w, h, material)
                g["area"] += 2.0 * (w + h) * arc / 1e6
                g["fit_ids"]["elbow"].add(ident)
                g["handles"].add(ident)

            elif rt == 5:
                p0, p2, p3 = _xy(it, "p0"), _xy(it, "p2"), _xy(it, "p3")
                h0 = _num(it.get("r3"))
                h2 = _num(it.get("r8")) or h0
                w0 = _num(it.get("r5"))
                w2 = _num(it.get("r7"))
                bw = _num(it.get("r9")) or _num(it.get("r17"))
                bh = _num(it.get("r10"))
                ok = p0 is not None and p2 is not None and p3 is not None
                center = _project_on_line(p3, p0, p2) if ok else None
                if (not ok or center is None or not (-1e-6 <= center[0] <= 1.0 + 1e-6)
                        or w0 <= 0 or w2 <= 0 or h0 <= 0 or h2 <= 0 or bw <= 0 or bh <= 0):
                    fit_counts[rt] = fit_counts.get(rt, 0) + 1
                    fit_skipped[rt] = fit_skipped.get(rt, 0) + 1
                    continue
                c = center[1]
                la0, la2, lb = _dist(p0, c), _dist(p2, c), _dist(p3, c)
                if la0 <= 0 or la2 <= 0 or lb <= 0:
                    fit_counts[rt] = fit_counts.get(rt, 0) + 1
                    fit_skipped[rt] = fit_skipped.get(rt, 0) + 1
                    continue
                _add_arm(groups, system, material, w0, h0, la0, "tee", ident)
                _add_arm(groups, system, material, w2, h2, la2, "tee", ident)
                _add_arm(groups, system, material, bw, bh, lb, "tee", ident)
                fit_counts[rt] = fit_counts.get(rt, 0) + 1

            elif rt == 7:
                p0, p2, p4, p5 = _xy(it, "p0"), _xy(it, "p2"), _xy(it, "p4"), _xy(it, "p5")
                h0 = _num(it.get("r3"))
                h2 = _num(it.get("r8")) or h0
                w0 = _num(it.get("r5"))
                w2 = _num(it.get("r7"))
                bw4 = _num(it.get("r11")) or _num(it.get("r18"))
                bh4 = _num(it.get("r12"))
                bw5 = _num(it.get("r13")) or _num(it.get("r19"))
                bh5 = _num(it.get("r14"))
                ok = p0 is not None and p2 is not None and p4 is not None and p5 is not None
                c = _line_intersect(p0, p2, p4, p5) if ok else None
                if (not ok or c is None
                        or w0 <= 0 or w2 <= 0 or h0 <= 0 or h2 <= 0
                        or bw4 <= 0 or bh4 <= 0 or bw5 <= 0 or bh5 <= 0):
                    fit_counts[rt] = fit_counts.get(rt, 0) + 1
                    fit_skipped[rt] = fit_skipped.get(rt, 0) + 1
                    continue
                la0, la2, la4, la5 = _dist(p0, c), _dist(p2, c), _dist(p4, c), _dist(p5, c)
                if min(la0, la2, la4, la5) <= 0:
                    fit_counts[rt] = fit_counts.get(rt, 0) + 1
                    fit_skipped[rt] = fit_skipped.get(rt, 0) + 1
                    continue
                _add_arm(groups, system, material, w0, h0, la0, "cross", ident)
                _add_arm(groups, system, material, w2, h2, la2, "cross", ident)
                _add_arm(groups, system, material, bw4, bh4, la4, "cross", ident)
                _add_arm(groups, system, material, bw5, bh5, la5, "cross", ident)
                fit_counts[rt] = fit_counts.get(rt, 0) + 1

            elif rt == 4:
                w0 = _num(it.get("r5"))
                h0 = _num(it.get("r6"))
                w1 = _num(it.get("r7"))
                h1 = _num(it.get("r8"))
                length_mm = _num(it.get("r28"))
                if length_mm <= 0:
                    p0, p2 = _xy(it, "p0"), _xy(it, "p2")
                    if p0 is not None and p2 is not None:
                        length_mm = _dist(p0, p2)
                if w0 <= 0 or h0 <= 0 or w1 <= 0 or h1 <= 0 or length_mm <= 0:
                    fit_counts[rt] = fit_counts.get(rt, 0) + 1
                    fit_skipped[rt] = fit_skipped.get(rt, 0) + 1
                    continue
                p0_per = 2.0 * (w0 + h0)
                p1_per = 2.0 * (w1 + h1)
                if (p0_per, w0 * h0) >= (p1_per, w1 * h1):
                    big_w, big_h, big_per = w0, h0, p0_per
                else:
                    big_w, big_h, big_per = w1, h1, p1_per
                g = _group(groups, system, big_w, big_h, material)
                g["area"] += big_per * length_mm / 1e6
                g["fit_ids"]["reducer"].add(ident)
                g["handles"].add(ident)
                fit_counts[rt] = fit_counts.get(rt, 0) + 1

            elif rt == 9:
                fit_counts[rt] = fit_counts.get(rt, 0) + 1
            else:
                fit_counts[rt] = fit_counts.get(rt, 0) + 1

        elif kind == "equipment":
            cat = (it.get("category") or "").strip()
            spec = (it.get("spec") or "").strip()
            if not cat:
                no_cat += 1
                cat = "未分类设备"
            ekey = (cat, spec, system)
            eg = equip.setdefault(ekey, {"cnt": 0, "handles": []})
            eg["cnt"] += 1
            eg["handles"].append(ident)

    rows = []
    insul_missing = []
    insul_rows = 0
    for (system, w, h, material), g in sorted(groups.items()):
        parts = []
        rules = [RULE_DUCT]
        if g["ducts"]:
            parts.append("直段%d(%.3fm)" % (g["ducts"], g["duct_len_mm"] / 1000.0))
        fit_total = 0
        for key, label, rule in FIT_KINDS:
            n = len(g["fit_ids"][key])
            if n:
                parts.append("%s%d" % (label, n))
                rules.append(rule)
                fit_total += n
        source_count = g["ducts"] + fit_total
        rows.append({
            "name": "风管(%s)" % material,
            "spec": "%s %d×%d" % (system, w, h),
            "unit": "m²",
            "qty": round3(g["area"]),
            "rule": "；".join(rules),
            "sourceCount": source_count,
            "detail": "+".join(parts),
            "handles": sorted(g["handles"]),
        })
        dims = "%d×%d" % (w, h)
        thick = mapping_mod.duct_insulation(cfg, system, dims, material)
        if thick > 0:
            insul_rows += 1
            rows.append({
                "name": "风管保温",
                "spec": "%s %s δ=%gmm" % (system, dims, thick),
                "unit": "m²",
                "qty": round3(g["area"]),
                "rule": RULE_INSUL,
                "sourceCount": source_count,
                "detail": "保温厚度%gmm 按风管展开面积计" % thick,
                "handles": sorted(g["handles"]),
            })
        else:
            insul_missing.append("%s %s" % (system, dims))

    for (cat, spec, system), eg in sorted(equip.items()):
        cnt = eg["cnt"]
        rows.append({
            "name": cat,
            "spec": ("%s (%s)" % (spec, system)) if spec else ("未注规格 (%s)" % system),
            "unit": "个",
            "qty": cnt,
            "rule": RULE_EQUIP,
            "sourceCount": cnt,
            "detail": "",
            "handles": eg["handles"],
        })

    if skipped_ducts:
        notes.append("有 %d 只风管长度或截面为 0（退化/隐藏对象），未计入面积" % skipped_ducts)
    flange = fit_counts.get(9, 0)
    pending = []
    names = {4: "变径管(Runtime=4)", 5: "三通(Runtime=5)", 7: "四通(Runtime=7)"}
    for rt in (4, 5, 7):
        if fit_skipped.get(rt):
            pending.append("%s %d 只" % (names[rt], fit_skipped[rt]))
    unknowns = {rt: c for rt, c in fit_counts.items() if rt not in (2, 4, 5, 7, 9)}
    if pending:
        msg = "未计入展开面积: " + "、".join(pending) + "（缺少几何端点或尺寸槽位为空）"
        if flange:
            msg += "；法兰(Runtime=9) %d 只按并入定额不计" % flange
        notes.append(msg)
    elif flange:
        notes.append("法兰(Runtime=9) %d 只按并入定额不计面积" % flange)
    if unknowns:
        notes.append("存在未知 Runtime 管件: " + ", ".join("%d×%d" % (k, v) for k, v in sorted(unknowns.items())))
    if no_cat:
        notes.append("有 %d 只设备未取到类别/规格(S4/S5)" % no_cat)
    if insul_rows == 0 and insul_missing:
        notes.append("风管保温厚度未录入，未输出保温量（按系统/规格在 config/mapping.json 的 duct_insulation 配置 thickness，mm）：%s" % "、".join(insul_missing[:12]))
    elif insul_missing:
        notes.append("以下风管规格未录入保温厚度，未输出保温量：%s" % "、".join(insul_missing[:12]))

    return {"rows": rows, "notes": notes}
