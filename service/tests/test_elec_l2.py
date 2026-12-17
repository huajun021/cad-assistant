# -*- coding: utf-8 -*-
"""qto.elec L2 离线测试：防雷接地 / 避雷带支架 / 配电箱柜去重 / 配管管径 / 混合场景。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SVC = os.path.join(HERE, "..", "cadzns_service", "service.py")


def call(items):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    req = json.dumps({"id": 1, "method": "qto.elec", "params": {"items": items}}, ensure_ascii=False)
    p = subprocess.run([sys.executable, "-u", SVC], input=(req + "\n").encode("utf-8"),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                       cwd=os.path.dirname(SVC), timeout=30)
    if p.returncode != 0:
        raise AssertionError(p.stderr.decode("utf-8", "replace"))
    resp = json.loads(p.stdout.decode("utf-8").splitlines()[0])
    assert resp["ok"], resp
    return resp["result"]


def test_lightning():
    items = [
        {"kind": "ground", "handle": "G1", "layer": "WIRE-避雷", "length": 620525.227},
        {"kind": "ground", "handle": "G2", "layer": "WIRE-接地", "length": 12000.0},
        {"kind": "ground", "handle": "G3", "layer": "LEB-等电位", "length": 3000.0},
        {"kind": "support", "handle": "S1", "layer": "LWIRE", "block": "$TelecSys$00000009"},
        {"kind": "support", "handle": "S2", "layer": "LWIRE", "block": "$TelecSys$00000009"},
        {"kind": "support", "handle": "S3", "layer": "LWIRE", "block": "$TelecSys$00000009"},
    ]
    res = call(items)
    by = {(r["name"], r["spec"]): r for r in res["rows"]}
    g = by[("接闪带(避雷带)", "")]
    assert g["qty"] == 620.525 and g["unit"] == "m" and g["handles"] == ["G1"], g
    assert by[("接地母线", "")]["qty"] == 12.0
    assert by[("等电位联结", "")]["qty"] == 3.0
    s = by[("避雷带支架", "")]
    assert s["qty"] == 3 and s["unit"] == "个" and s["handles"] == ["S1", "S2", "S3"], s
    flat = "".join(res["notes"])
    assert "防雷接地 3 段" in flat and "支架 3 个" in flat, res["notes"]


def test_cabinet_dedupe():
    items = [
        {"kind": "cabinet", "handle": "C1", "layer": "TEL_CABINET", "block": "$TelecSys$00000092",
         "attrs": {"NAME": "0162AA8801"}},
        {"kind": "cabinet", "handle": "C2", "layer": "TEL_CABINET", "block": "$TelecSys$00000092",
         "attrs": {"NAME": "0162AA8801"}},
        {"kind": "cabinet", "handle": "C3", "layer": "TEL_CABINET", "block": "$TelecSys$00000092",
         "attrs": {"NAME": "0162AA8802"}},
        {"kind": "cabinet", "handle": "C4", "layer": "配电箱", "block": "AL1", "attrs": {"NO": "AL-1"}},
    ]
    res = call(items)
    cab = [r for r in res["rows"] if r["name"] == "配电箱/柜"][0]
    assert cab["qty"] == 3 and cab["unit"] == "台" and cab["sourceCount"] == 4, cab
    assert cab["handles"] == ["C1", "C3", "C4"], cab
    assert "0162AA8801" in cab["detail"] and "重复插入 1 处已合并" in cab["detail"], cab


def test_conduit_specs():
    items = [
        {"kind": "conduit", "handle": "P1", "layer": "电气配管", "length": 15000.0, "spec": "sc20"},
        {"kind": "conduit", "handle": "P2", "layer": "电气配管", "length": 5000.0, "spec": "SC 20"},
        {"kind": "conduit", "handle": "P3", "layer": "电气配管", "length": 8000.0, "spec": "JDG25"},
        {"kind": "conduit", "handle": "P4", "layer": "电气配管", "length": 2000.0, "spec": ""},
        {"kind": "conduit", "handle": "P5", "layer": "电气配管", "length": 0.0, "spec": "SC20"},
    ]
    res = call(items)
    by = {(r["name"], r["spec"]): r for r in res["rows"]}
    p20 = by[("电气配管", "SC20")]
    assert p20["qty"] == 20.0 and p20["unit"] == "m" and p20["handles"] == ["P1", "P2"], p20
    assert by[("电气配管", "JDG25")]["qty"] == 8.0
    nos = by[("电气配管", "未注管径")]
    assert nos["qty"] == 2.0 and "5m" in nos["detail"], nos
    assert "配管 4 段(未注管径 1 段)" in "".join(res["notes"]), res["notes"]


def test_support_without_ground():
    res = call([{"kind": "support", "handle": "S1", "layer": "LWIRE", "block": "X"}])
    assert res["rows"][0]["name"] == "电气支架", res["rows"]


if __name__ == "__main__":
    test_lightning()
    test_cabinet_dedupe()
    test_conduit_specs()
    test_support_without_ground()
    print("RESULT OK")
