# -*- coding: utf-8 -*-
"""qto.elec 离线测试：配线按图层系统汇总(m)，设备按块属性名称计数(个)。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SVC = os.path.join(HERE, "..", "cadzns_service", "service.py")

items = [
    {"kind": "wire", "handle": "W1", "layer": "WIRE-消防", "length": 10000.0},
    {"kind": "wire", "handle": "W2", "layer": "WIRE-消防", "length": 2500.0},
    {"kind": "wire", "handle": "W3", "layer": "WIRE-消防广播", "length": 4000.0},
    {"kind": "wire", "handle": "W4", "layer": "WIRE-消防", "length": 0.0},
    {"kind": "device", "handle": "D1", "layer": "EQUIP-消防", "block": "$equip$00001700", "name": "感烟探测器"},
    {"kind": "device", "handle": "D2", "layer": "EQUIP-消防", "block": "$equip$00001700", "name": "感烟探测器"},
    {"kind": "device", "handle": "D3", "layer": "EQUIP-消防", "block": "$equip$00001712", "name": "消火栓起泵按钮"},
    {"kind": "device", "handle": "D4", "layer": "EQUIP-消防", "block": "PFZ4", "name": ""},
]
env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
req = json.dumps({"id": 1, "method": "qto.elec", "params": {"items": items}}, ensure_ascii=False)
p = subprocess.run([sys.executable, "-u", SVC], input=(req + "\n").encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=os.path.dirname(SVC), timeout=30)
if p.returncode != 0:
    raise AssertionError(p.stderr.decode("utf-8", "replace"))
resp = json.loads(p.stdout.decode("utf-8").splitlines()[0])
assert resp["ok"], resp
rows = resp["result"]["rows"]
by = {(r["name"], r["spec"]): r for r in rows}

w = by[("配线", "消防")]
assert w["qty"] == 12.5 and w["unit"] == "m" and w["sourceCount"] == 2, w
assert w["handles"] == ["W1", "W2"], w
wb = by[("配线", "消防广播")]
assert wb["qty"] == 4.0 and wb["sourceCount"] == 1 and wb["handles"] == ["W3"], wb

d = by[("感烟探测器", "")]
assert d["qty"] == 2 and d["unit"] == "个" and d["sourceCount"] == 2, d
assert d["handles"] == ["D1", "D2"] and "$equip$00001700" in d["detail"], d
assert by[("消火栓起泵按钮", "")]["qty"] == 1
assert by[("PFZ4", "")]["qty"] == 1, rows
assert all("calcRule" in r and "handles" in r for r in rows)
print("RESULT OK")
