# -*- coding: utf-8 -*-
"""离线测试 config/mapping.json 映射表：系统名、材质/连接、阀门/设备名称、优先级与异常配置回退。"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SVC_DIR = os.path.abspath(os.path.join(HERE, "..", "cadzns_service"))
svc = os.path.join(SVC_DIR, "service.py")
sys.path.insert(0, SVC_DIR)

from engine import mapping  # noqa: E402


def call(method, items, cfg_path=None):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    if cfg_path is None:
        env.pop("CADZNS_CONFIG", None)
    else:
        env["CADZNS_CONFIG"] = cfg_path
    req = {"id": 1, "method": method, "params": {"items": items}}
    p = subprocess.run(
        [sys.executable, "-u", svc], input=json.dumps(req, ensure_ascii=False).encode("utf-8"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=os.path.dirname(svc))
    if p.returncode != 0:
        raise AssertionError("service rc=%s stderr=%s" % (p.returncode, p.stderr.decode("utf-8", "replace")))
    resp = json.loads(p.stdout.decode("utf-8").strip().splitlines()[-1])
    if not resp.get("ok"):
        raise AssertionError("rpc error: %r" % (resp,))
    return resp["result"]


def write_cfg(obj):
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    with open(path, "w", encoding="utf-8") as f:
        if isinstance(obj, str):
            f.write(obj)
        else:
            json.dump(obj, f, ensure_ascii=False)
    return path


# ---- mapping 模块单元行为 ----
cfg = {
    "system_names": {"dw": "中水"},
    "pipe_material": [
        {"system": "给水", "dnType": "DN", "material": "PP-R给水管"},
        {"system": "给水", "dnType": "DN", "join": "热熔连接"},
    ],
    "valve_names": [
        {"layer": "*_EVALVE", "name": "电动蝶阀"},
        {"block": "$VALVE$9", "name": "闸阀", "override": True},
    ],
    "equipment_names": [
        {"block": "$TwtSys$132*", "name": "喷淋泵", "spec": "Q=30L/s", "unit": "台"},
    ],
}
p = write_cfg(cfg)
os.environ["CADZNS_CONFIG"] = p
c = mapping.load_config()
assert c["system_names"] == {"DW": "中水"}, c
assert mapping.pipe_material(c, "给水", "DN") == ("PP-R给水管", "热熔连接")
assert mapping.pipe_material(c, "给水", "De") == ("", "")
assert mapping.pipe_material(c, "污水", "DN") == ("", "")
assert mapping.valve_name(c, "", "WP_ZP_EVALVE", "电动阀") == "电动蝶阀"
assert mapping.valve_name(c, "", "WP_ZP_EVALVE", "闸阀") == "闸阀"
assert mapping.valve_name(c, "$VALVE$9", "X", "普通阀") == "闸阀"
assert mapping.equipment_name(c, "$TwtSys$132A", "EQUIP", "普通设备(EQUIP)", "", "") == (
    "喷淋泵", "Q=30L/s", "台")
assert mapping.equipment_name(c, "$TwtSys$132A", "EQUIP", "喷头", "", "") == ("喷头", "", "")
cfg["equipment_names"].append({"block": "$TwtSys$132A", "name": "水雾喷头", "override": True})
assert mapping.equipment_name(cfg, "$TwtSys$132A", "EQUIP", "喷头", "", "") == ("水雾喷头", "", "")
assert mapping.system_names(c, {"ZP": "自动喷淋"}) == {"ZP": "自动喷淋", "DW": "中水"}

# 缺失 / 损坏配置回退为空配置
bad = write_cfg("{not json")
assert mapping.load_config(bad) == {"system_names": {}, "pipe_material": [], "valve_names": [], "equipment_names": [], "tray_style_names": [], "duct_insulation": []}
assert mapping.load_config(os.path.join(tempfile.gettempdir(), "no_such_cfg_12345.json"))["pipe_material"] == []
os.environ.pop("CADZNS_CONFIG", None)
os.remove(p)
os.remove(bad)

# ---- qto.plumb（天正原生）----
cfg1 = write_cfg({
    "pipe_material": [
        {"system": "给水", "dnType": "dn", "material": "PP-R给水管"},
        {"system": "给水", "dnType": "dn", "join": "热熔连接"},
        {"system": "给水", "dnType": "De", "material": "钢塑复合管", "join": "沟槽连接"},
    ],
    "valve_names": [{"block": "$VALVE$00000296", "name": "闸阀"}],
    "equipment_names": [{"block": "$TwtSys$00000132*", "name": "喷淋泵", "spec": "Q=30L/s", "unit": "台"}],
})
plumb_items = [
    {"kind": "pipe", "layer": "PIPE-给水", "modelType": "", "length": 2000.0, "insulateThick": 0,
     "system": "给水", "dnType": "dn", "dn": 25, "material": "", "join": "", "wallThick": 3.0},
    {"kind": "pipe", "layer": "PIPE-给水", "modelType": "", "length": 3000.0, "insulateThick": 0,
     "system": "给水", "dnType": "De", "dn": 32, "material": "已有材质", "join": "已有连接", "wallThick": 3.0},
    {"kind": "valve", "layer": "VALVE_给水", "system": "给水", "valveBlock": "$VALVE$00000296"},
    {"kind": "equipment", "layer": "EQUIP_喷淋", "system": "喷淋", "category": "", "what": "",
     "spec": "", "unit": "", "equipBlock": "$TwtSys$00000132"},
    {"kind": "equipment", "layer": "EQUIP_喷淋", "system": "喷淋", "category": "喷头", "what": "",
     "spec": "", "unit": "个", "equipBlock": "$TwtSys$00000125"},
]
res = call("qto.plumb", plumb_items, cfg1)
rows = {r["name"]: r for r in res["rows"]}
r1 = rows["管道(PP-R给水管/热熔连接)"]
assert r1["spec"] == "给水 dn25" and abs(r1["qty"] - 2.0) < 1e-9, r1
r2 = rows["管道(已有材质/已有连接)"]
assert r2["spec"] == "给水 De32" and abs(r2["qty"] - 3.0) < 1e-9, r2
assert ("管道(钢塑复合管/沟槽连接)", "给水 De32") not in [(r["name"], r["spec"]) for r in res["rows"]]
v = rows["闸阀"]
assert v["spec"] == "给水 (VALVE_给水)" and v["qty"] == 1, v
e = rows["喷淋泵"]
assert e["spec"] == "Q=30L/s (喷淋)" and e["unit"] == "台" and e["qty"] == 1, e
assert rows["喷头"]["qty"] == 1 and rows["喷头"]["unit"] == "个", rows["喷头"]
assert not any(n.startswith("未取到设备名称") for n in res["notes"]), res["notes"]
os.remove(cfg1)

# ---- qto.plumb_t3 ----
cfg2 = write_cfg({
    "system_names": {"DW": "中水"},
    "pipe_material": [{"system": "中水", "dnType": "De", "material": "不锈钢管", "join": "卡压连接"}],
    "valve_names": [{"block": "$EVALVE$00000027", "name": "电动蝶阀"}],
    "equipment_names": [{"block": "$TWTSYS$00000386", "name": "室内消火栓"}],
})
t3_items = [
    {"kind": "wpipe", "handle": "p1", "layer": "WP_DW", "length": 1500.0, "closed": False,
     "constantWidth": 1.0, "pts": [[0, 0], [1500, 0]]},
    {"kind": "wtext", "handle": "t1", "layer": "WP_DW_DN", "x": 500.0, "y": 10.0, "text": "De32"},
    {"kind": "winsert", "handle": "i1", "layer": "WP_ZP_EVALVE", "block": "$EVALVE$00000027",
     "x": 100.0, "y": 100.0, "hints": ""},
    {"kind": "winsert", "handle": "i2", "layer": "WP_EQUIP_消火栓", "block": "$TWTSYS$00000386",
     "x": 200.0, "y": 100.0, "hints": ""},
    {"kind": "winsert", "handle": "i3", "layer": "WP_ZP_喷头", "block": "$TwtSys$00000125",
     "x": 300.0, "y": 100.0, "hints": ""},
]
res = call("qto.plumb_t3", t3_items, cfg2)
by = {(r["name"], r["spec"], r["unit"]): r["qty"] for r in res["rows"]}
assert by[("管道(不锈钢管/卡压连接)", "中水 De32", "m")] == 1.5, by
assert by[("电动蝶阀", "自动喷淋 (WP_ZP_EVALVE)", "个")] == 1, by
assert by[("消火栓", "未注规格 (未分系统)", "个")] == 1, by
assert by[("喷头", "未注规格 (自动喷淋)", "个")] == 1, by
assert not any("含义未确认" in n for n in res["notes"]), res["notes"]
os.remove(cfg2)

# override: 非泛称设备也强制覆盖
cfg3 = write_cfg({"equipment_names": [{"block": "$TWTSYS$00000386", "name": "试验消火栓", "override": True}]})
res = call("qto.plumb_t3", [t3_items[3]], cfg3)
assert [r["name"] for r in res["rows"]] == ["试验消火栓"], res["rows"]
os.remove(cfg3)

print("mapping rows/units:", len(plumb_items), len(t3_items))
print("RESULT OK")
