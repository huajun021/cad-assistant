# -*- coding: utf-8 -*-
"""离线测试：四类算量结果逐行携带源对象句柄(handles)作为证据链基础。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
svc = os.path.join(HERE, "..", "cadzns_service", "service.py")


def call(method, items):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("CADZNS_CONFIG", None)
    req = {"id": 1, "method": method, "params": {"items": items}}
    p = subprocess.run(
        [sys.executable, "-u", svc], input=json.dumps(req, ensure_ascii=False).encode("utf-8"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=os.path.dirname(svc), timeout=30)
    if p.returncode != 0:
        raise AssertionError("rc=%s stderr=%s" % (p.returncode, p.stderr.decode("utf-8", "replace")))
    resp = json.loads(p.stdout.decode("utf-8").strip().splitlines()[-1])
    assert resp.get("ok"), resp
    return resp["result"]


def by_name_spec(res):
    return {(r["name"], r["spec"]): r for r in res["rows"]}


# 桥架：主行/盖板/隔板均带句柄，且 sourceCount 与 handles 一致
res = call("qto.tray", [
    {"handle": "T1", "kind": "tray", "style": "槽式", "type": "", "width": 400, "height": 100,
     "length": 2000, "coverOn": "是", "shelfL": 0, "shelfBtw": 0},
    {"handle": "T2", "kind": "trayfitting", "style": "槽式", "type": "", "width": 400, "height": 100,
     "length": 500, "coverOn": "", "shelfL": 400, "shelfBtw": 0},
])
rows = by_name_spec(res)
main = rows[("电缆桥架", "槽式 400×100")]
assert main["handles"] == ["T1", "T2"], main
assert main["sourceCount"] == 2, main
assert rows[("电缆桥架盖板", "槽式 400×100")]["handles"] == ["T1"]
assert rows[("电缆桥架隔板", "槽式 400×100")]["handles"] == ["T2"]

# 风管：直段+弯头合并行、保温行都带同一组句柄；三通跨截面分组仍带句柄；设备带句柄
res = call("qto.duct", [
    {"handle": "D1", "kind": "duct", "system": "S1", "material": "镀锌钢板",
     "width": 500, "height": 200, "length": 2000},
    {"handle": "E1", "kind": "fitting", "system": "S1", "material": "镀锌钢板",
     "runtime": 2, "r3": 200, "r5": 500, "r21": 1},
    {"handle": "F0553", "kind": "fitting", "system": "S5A", "material": "镀锌钢板", "runtime": 5,
     "r3": 200, "r5": 500, "r7": 500, "r8": 0, "r9": 120, "r10": 120, "r17": 120,
     "p0x": 1000, "p0y": 200, "p2x": 300, "p2y": 200, "p3x": 500, "p3y": 0},
    {"handle": "Q1", "kind": "equipment", "system": "S1", "category": "风机", "spec": "1000m³/h"},
])
rows = by_name_spec(res)
g1 = rows[("风管(镀锌钢板)", "S1 500×200")]
assert g1["handles"] == ["D1", "E1"], g1
assert g1["sourceCount"] == 2, g1
# 三通支管 120x120 分组带同一个三通句柄
g2 = rows[("风管(镀锌钢板)", "S5A 120×120")]
assert g2["handles"] == ["F0553"], g2
g3 = rows[("风管(镀锌钢板)", "S5A 500×200")]
assert g3["handles"] == ["F0553"] and g3["detail"].startswith("三通1"), g3
assert rows[("风机", "1000m³/h (S1)")]["handles"] == ["Q1"]

# 给排水原生对象：管道/管件/阀门/设备各类行均带句柄
res = call("qto.plumb", [
    {"handle": "P1", "kind": "pipe", "modelType": "模型图", "length": 1000, "system": "给水",
     "dnType": "DN", "dn": 25, "material": "镀锌钢管", "join": "螺纹连接", "layer": "给水管"},
    {"handle": "F1", "kind": "fitting", "system": "给水", "fittingType": "弯头", "layer": "给水管"},
    {"handle": "V1", "kind": "valve", "system": "给水", "valveBlock": "VALVE1", "layer": "给水阀"},
    {"handle": "E1", "kind": "equipment", "system": "给水", "category": "水泵", "equipBlock": "PUMP",
     "layer": "设备", "spec": "Q=10", "unit": "台"},
])
rows = res["rows"]
assert any(r["name"].startswith("管道") and r["spec"] == "给水 DN25" and r["handles"] == ["P1"] for r in rows), rows
assert any(r["name"] == "管件-弯头" and r["handles"] == ["F1"] for r in rows), rows
assert any(r["name"] == "阀门" and r["handles"] == ["V1"] for r in rows), rows
assert any(r["name"] == "水泵" and r["spec"].endswith("(给水)") and r["handles"] == ["E1"] for r in rows), rows

# t3 导出图：管线/喷头均带句柄
res = call("qto.plumb_t3", [
    {"handle": "P1", "kind": "wpipe", "layer": "WP_ZP", "closed": False, "constantWidth": 50,
     "length": 1000, "pts": [[0, 0], [1000, 0]]},
    {"handle": "T1", "kind": "wtext", "layer": "WP_ZP_DN", "text": "DN25", "x": 500, "y": 0},
    {"handle": "I1", "kind": "winsert", "layer": "WP_EQUIP_喷头", "block": "NOZ", "x": 200, "y": 0},
])
rows = by_name_spec(res)
prow = rows[("管道(未注材质/未注连接)", "自动喷淋 DN25")]
assert prow["handles"] == ["P1"], prow
assert any(r["name"] == "喷头" and r["handles"] == ["I1"] for r in res["rows"]), res["rows"]

print("evidence handles ok")
print("RESULT OK")
