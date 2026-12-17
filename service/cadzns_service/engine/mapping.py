# -*- coding: utf-8 -*-
"""用户可配置的分类映射表：系统代号名称、管道材质/连接方式、阀门/设备图例块名称。

配置文件默认位于 service/cadzns_service/config/mapping.json，可用环境变量
CADZNS_CONFIG 指定其他路径。规则字段支持 fnmatch 通配符（*、?），按列表顺序
取首个命中；中文按原文匹配，英文不区分大小写。

结构：
{
  "system_names": {"DW": "中水", ...},
  "pipe_material": [
    {"system": "给水", "dnType": "De", "material": "PP-R给水管", "join": "热熔连接"}
  ],
  "valve_names": [
    {"block": "$VA005_*", "name": "止回阀"},
    {"layer": "*_EVALVE", "name": "电动阀", "override": true}
  ],
  "equipment_names": [
    {"block": "$TwtSys$00000283*", "name": "喷淋泵", "spec": "Q=30L/s", "unit": "台"}
  ],
  "tray_style_names": [
    {"style": "盘式桥架", "name": "托盘式桥架"}
  ],
  "duct_insulation": [
    {"system": "新风系统", "spec": "500×200", "thickness": 30}
  ]
}

约定：标注/字段/块提示已有的材质、名称优先（口径 #10）；映射只填空缺或泛称
（“未注材质”“阀门”“附件”“设备(...)”“普通设备(...)”），规则写 "override": true
才强制覆盖。
"""
import fnmatch
import json
import os

DEFAULT_SECTIONS = ("system_names", "pipe_material", "valve_names", "equipment_names",
                    "tray_style_names", "duct_insulation")

TRAY_STYLE_DEFAULTS = {
    "盘式桥架": "托盘式桥架",
    "槽式桥架": "槽式桥架",
    "梯式桥架": "梯式桥架",
}

GENERIC_VALVE_NAMES = {"", "阀门", "附件", "电动阀"}
GENERIC_EQUIP_PREFIXES = ("设备(", "普通设备")


def default_config_path():
    custom = os.environ.get("CADZNS_CONFIG", "").strip()
    if custom:
        return custom
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(here, "..", "config", "mapping.json"))


def load_config(path=None):
    cfg = {k: ({} if k == "system_names" else []) for k in DEFAULT_SECTIONS}
    p = path or default_config_path()
    if not p or not os.path.isfile(p):
        return cfg
    try:
        with open(p, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return cfg
    if not isinstance(raw, dict):
        return cfg
    names = raw.get("system_names")
    if isinstance(names, dict):
        for k, v in names.items():
            code = str(k).strip().upper()
            name = str(v).strip() if v is not None else ""
            if code and name:
                cfg["system_names"][code] = name
    for sec in ("pipe_material", "valve_names", "equipment_names", "tray_style_names", "duct_insulation"):
        rules = raw.get(sec)
        if isinstance(rules, list):
            cfg[sec] = [r for r in rules if isinstance(r, dict)]
    return cfg


def _wild(value, pattern):
    v = "" if value is None else str(value)
    p = "" if pattern is None else str(pattern)
    return fnmatch.fnmatchcase(v.casefold(), p.casefold())


def _match(rule, ctx):
    for key in ("system", "dnType", "dn_type", "layer", "block", "code", "style", "type"):
        pat = rule.get(key)
        if pat is None or pat == "":
            continue
        field = "dnType" if key == "dn_type" else key
        if not _wild(ctx.get(field, ""), pat):
            return False
    return True


def tray_style_name(cfg, style, type_code=""):
    """天正桥架 Style/Type 归一为国标桥架型式（槽式/托盘式/梯式）；配置规则优先于内置默认。"""
    cur = (style or "").strip()
    ctx = {"style": cur, "type": (type_code or "").strip()}
    for rule in cfg.get("tray_style_names") or []:
        if not _match(rule, ctx):
            continue
        name = str(rule.get("name") or "").strip()
        if name:
            return name
    return TRAY_STYLE_DEFAULTS.get(cur, cur)


def duct_insulation(cfg, system, spec, material=""):
    """风管保温厚度(mm)：按系统/规格/材质规则取首个命中，未配置返回 0。"""
    ctx = {"system": system, "spec": spec, "material": material}
    for rule in cfg.get("duct_insulation") or []:
        if not _match(rule, ctx):
            continue
        pat = rule.get("spec")
        if pat and not _wild(spec, pat):
            continue
        pat = rule.get("material")
        if pat and not _wild(material, pat):
            continue
        try:
            t = float(rule.get("thickness"))
        except (TypeError, ValueError):
            continue
        if t > 0:
            return t
    return 0.0


def system_names(cfg, defaults):
    out = dict(defaults)
    out.update(cfg.get("system_names") or {})
    return out


def pipe_material(cfg, system, dn_type, layer=""):
    """返回匹配到的 (material, join)，未命中/未填的字段为空串。"""
    material = ""
    join = ""
    ctx = {"system": system, "dnType": dn_type, "layer": layer}
    for rule in cfg.get("pipe_material") or []:
        if not _match(rule, ctx):
            continue
        if not material:
            material = str(rule.get("material") or "").strip()
        if not join:
            join = str(rule.get("join") or "").strip()
        if material and join:
            break
    return material, join


def valve_name(cfg, block, layer, current=""):
    cur = (current or "").strip()
    ctx = {"block": block, "layer": layer}
    generic = cur in GENERIC_VALVE_NAMES or cur.startswith("阀门(")
    for rule in cfg.get("valve_names") or []:
        if not _match(rule, ctx):
            continue
        name = str(rule.get("name") or "").strip()
        if not name:
            continue
        if rule.get("override") or generic:
            return name
    return cur


def equipment_name(cfg, block, layer, current, spec="", unit=""):
    """返回 (name, spec, unit)；仅填空缺/泛称（或规则 override=true）。"""
    cur = (current or "").strip()
    generic = (not cur) or cur.startswith(GENERIC_EQUIP_PREFIXES)
    ctx = {"block": block, "layer": layer}
    for rule in cfg.get("equipment_names") or []:
        if not _match(rule, ctx):
            continue
        if not (rule.get("override") or generic):
            continue
        name = str(rule.get("name") or "").strip() or cur
        spec2 = str(rule.get("spec") or "").strip() or spec
        unit2 = str(rule.get("unit") or "").strip() or unit
        return name, spec2, unit2
    return cur, spec, unit


def _read_raw_config(path):
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def list_duct_insulation(path=None):
    """返回 (配置文件路径, 当前 duct_insulation 规则列表)。"""
    p = path or default_config_path()
    raw = _read_raw_config(p)
    rules = raw.get("duct_insulation")
    rules = [r for r in rules if isinstance(r, dict)] if isinstance(rules, list) else []
    return p, rules


def set_duct_insulation(system="", spec="", material="", thickness=0.0, path=None):
    """新增/更新/删除风管保温厚度规则；thickness<=0 删除精确匹配规则。

    精确匹配 system/spec/material 三个字段（缺省视为空串）；新规则插入列表首位，
    保证后录入的规则优先于已有通配规则。返回 (路径, 规则列表)。
    """
    target = {}
    for key, val in (("system", system), ("spec", spec), ("material", material)):
        v = "" if val is None else str(val).strip()
        if v:
            target[key] = v
    if not target:
        raise ValueError("系统、规格、材质不能同时为空（至少填写一项，或填 * 作为通配）")
    try:
        t = float(thickness)
    except (TypeError, ValueError):
        raise ValueError("保温厚度必须是数字")
    if t < 0:
        raise ValueError("保温厚度不能为负数")

    p = path or default_config_path()
    raw = _read_raw_config(p)

    def _field(r, k):
        return str(r.get(k) or "").strip()

    rules = raw.get("duct_insulation")
    rules = [r for r in rules if isinstance(r, dict)] if isinstance(rules, list) else []
    kept = []
    for r in rules:
        same = all(_field(r, k) == target.get(k, "") for k in ("system", "spec", "material"))
        if not same:
            kept.append(r)
    if t > 0:
        rule = dict(target)
        rule["thickness"] = int(t) if t.is_integer() else t
        kept.insert(0, rule)
    raw["duct_insulation"] = kept

    parent = os.path.dirname(os.path.abspath(p))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, p)
    return p, kept


RULE_SECTIONS = {
    "system_names": {"match": ["code"], "values": ["name"]},
    "pipe_material": {"match": ["system", "dnType", "layer"], "values": ["material", "join"]},
    "valve_names": {"match": ["block", "layer"], "values": ["name", "override"]},
    "equipment_names": {"match": ["block", "layer"], "values": ["name", "spec", "unit", "override"]},
    "tray_style_names": {"match": ["style", "type"], "values": ["name"]},
    "duct_insulation": {"match": ["system", "spec", "material"], "values": ["thickness"]},
}


def _str(v):
    return "" if v is None else str(v).strip()


def _bool(v):
    if isinstance(v, bool):
        return v
    return _str(v).lower() in ("1", "true", "yes", "y", "是")


def _normalize_system_names(raw):
    out = []
    names = raw.get("system_names")
    if isinstance(names, dict):
        for k, v in names.items():
            code = _str(k).upper()
            name = _str(v)
            if code and name:
                out.append({"code": code, "name": name})
    return out


def list_rules(section=None, path=None):
    """返回 (配置文件路径, 规则数据)。

    section 为空时返回 dict：各段规则列表（system_names 规范化为 [{code,name}]）；
    指定 section 时只返回该段列表。未知 section 抛 ValueError。
    """
    if section and section not in RULE_SECTIONS:
        raise ValueError("未知配置段: %s" % section)
    p = path or default_config_path()
    raw = _read_raw_config(p)

    def _sec(sec):
        if sec == "system_names":
            return _normalize_system_names(raw)
        rules = raw.get(sec)
        return [r for r in rules if isinstance(r, dict)] if isinstance(rules, list) else []

    if section:
        return p, _sec(section)
    return p, {sec: _sec(sec) for sec in RULE_SECTIONS}


def set_rule(section, match=None, values=None, delete=False, path=None):
    """新增/更新/删除任意配置段规则，返回 (路径, 该段最新规则列表)。

    match 为该段 match 字段（空字段视为不约束），values 为 values 字段；
    delete=true、或值全空/厚度<=0 时删除精确匹配的规则（删除只按 match 字段）。
    新规则插入该段列表首位，保证后录入的规则优先。system_names 按代号更新。
    """
    if section not in RULE_SECTIONS:
        raise ValueError("未知配置段: %s" % section)
    meta = RULE_SECTIONS[section]
    match = match if isinstance(match, dict) else {}
    values = values if isinstance(values, dict) else {}
    p = path or default_config_path()
    raw = _read_raw_config(p)

    if section == "system_names":
        code = _str(match.get("code") or values.get("code")).upper()
        if not code:
            raise ValueError("system_names 需要填写系统代号 code")
        name = _str(values.get("name"))
        names = raw.get("system_names")
        names = dict(names) if isinstance(names, dict) else {}
        if delete or not name:
            for k in list(names.keys()):
                if _str(k).upper() == code:
                    names.pop(k, None)
        else:
            for k in list(names.keys()):
                if _str(k).upper() == code:
                    names.pop(k, None)
            names[code] = name
        raw["system_names"] = names
        _write_raw_config(p, raw)
        return p, _normalize_system_names(raw)

    target_match = {}
    for key in meta["match"]:
        v = _str(match.get(key))
        if v:
            target_match[key] = v
    if not target_match:
        raise ValueError("匹配条件不能全部为空（%s 至少填写一个字段，或填 * 作为通配）" % "/".join(meta["match"]))

    is_delete = delete
    rule = dict(target_match)
    if section == "duct_insulation":
        raw_th = values.get("thickness")
        if raw_th is None or _str(raw_th) == "":
            raw_th = 0
        try:
            t = float(raw_th)
        except (TypeError, ValueError):
            raise ValueError("保温厚度必须是数字")
        if t < 0:
            raise ValueError("保温厚度不能为负数")
        if t <= 0:
            is_delete = True
        else:
            rule["thickness"] = int(t) if t.is_integer() else t
    else:
        for key in meta["values"]:
            if key == "override":
                if _bool(values.get("override")):
                    rule["override"] = True
                continue
            v = _str(values.get(key))
            if v:
                rule[key] = v
        if not any(k in rule for k in meta["values"] if k != "override"):
            is_delete = True

    rules = raw.get(section)
    rules = [r for r in rules if isinstance(r, dict)] if isinstance(rules, list) else []
    kept = []
    for r in rules:
        same = all(_str(r.get(k)) == target_match.get(k, "") for k in meta["match"])
        if not same:
            kept.append(r)
    if not is_delete:
        kept.insert(0, rule)
    raw[section] = kept
    _write_raw_config(p, raw)
    return p, kept


def _write_raw_config(path, raw):
    parent = os.path.dirname(os.path.abspath(path))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)
