# -*- coding: utf-8 -*-
"""离线测试通用映射配置 RPC：config.rules.list / config.rule.set 覆盖各配置段。"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
svc = os.path.join(HERE, "..", "cadzns_service", "service.py")


def rpc(method, params, cfg_path):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["CADZNS_CONFIG"] = cfg_path
    req = {"id": 1, "method": method, "params": params}
    p = subprocess.run(
        [sys.executable, "-u", svc], input=json.dumps(req, ensure_ascii=False).encode("utf-8"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=os.path.dirname(svc), timeout=30)
    if p.returncode != 0:
        raise AssertionError("rc=%s stderr=%s" % (p.returncode, p.stderr.decode("utf-8", "replace")))
    return json.loads(p.stdout.decode("utf-8").strip().splitlines()[-1])


fd, cfg = tempfile.mkstemp(suffix=".json")
os.close(fd)
with open(cfg, "w", encoding="utf-8") as f:
    json.dump({
        "_说明": "keep me",
        "system_names": {"ZP": "自动喷淋"},
        "pipe_material": [{"system": "给水", "material": "PP-R给水管"}],
        "valve_names": [],
        "equipment_names": [],
        "tray_style_names": [],
        "duct_insulation": [{"system": "新风*", "thickness": 20}],
    }, f, ensure_ascii=False)

# 列表
r = rpc("config.rules.list", {}, cfg)
assert r["ok"], r
secs = r["result"]["sections"]
assert secs["system_names"] == [{"code": "ZP", "name": "自动喷淋"}], secs
assert secs["pipe_material"] == [{"system": "给水", "material": "PP-R给水管"}], secs
assert secs["duct_insulation"] == [{"system": "新风*", "thickness": 20}], secs

# system_names 新增/更新/删除
r = rpc("config.rule.set", {"section": "system_names", "match": {"code": "dw"}, "values": {"name": "中水"}}, cfg)
assert r["ok"] and r["result"]["rules"] == [{"code": "ZP", "name": "自动喷淋"}, {"code": "DW", "name": "中水"}], r
r = rpc("config.rule.set", {"section": "system_names", "match": {"code": "DW"}, "values": {"name": "中水回用"}}, cfg)
assert r["ok"] and {"code": "DW", "name": "中水回用"} in r["result"]["rules"], r
r = rpc("config.rule.set", {"section": "system_names", "match": {"code": "DW"}, "values": {"name": ""}}, cfg)
assert r["ok"] and all(x["code"] != "DW" for x in r["result"]["rules"]), r

# pipe_material 新规则插到首位
r = rpc("config.rule.set", {"section": "pipe_material",
                            "match": {"system": "给水*", "dnType": "De"},
                            "values": {"material": "PP-R给水管", "join": "热熔连接"}}, cfg)
assert r["ok"], r
assert r["result"]["rules"][0] == {"system": "给水*", "dnType": "De", "material": "PP-R给水管", "join": "热熔连接"}, r
assert r["result"]["rules"][1] == {"system": "给水", "material": "PP-R给水管"}, r

# valve_names / equipment_names 带 override
r = rpc("config.rule.set", {"section": "valve_names", "match": {"layer": "*_EVALVE"},
                            "values": {"name": "电动阀", "override": "true"}}, cfg)
assert r["ok"] and r["result"]["rules"] == [{"layer": "*_EVALVE", "name": "电动阀", "override": True}], r
r = rpc("config.rule.set", {"section": "equipment_names", "match": {"block": "$TwtSys$00000283*"},
                            "values": {"name": "喷淋泵", "spec": "Q=30L/s", "unit": "台"}}, cfg)
assert r["ok"] and r["result"]["rules"] == [{"block": "$TwtSys$00000283*", "name": "喷淋泵", "spec": "Q=30L/s", "unit": "台"}], r

# tray_style_names 配置优先于内置默认
r = rpc("config.rule.set", {"section": "tray_style_names", "match": {"style": "盘式桥架"},
                            "values": {"name": "槽式桥架"}}, cfg)
assert r["ok"] and r["result"]["rules"] == [{"style": "盘式桥架", "name": "槽式桥架"}], r
r = rpc("qto.tray", {"items": [{"handle": "T1", "kind": "tray", "style": "盘式桥架", "width": 200,
                                "height": 100, "length": 1000}]}, cfg)
assert r["ok"], r
assert any(row["spec"].startswith("槽式桥架") for row in r["result"]["rows"]), r["result"]["rows"]

# duct_insulation 也可走通用接口，厚度 0 删除
r = rpc("config.rule.set", {"section": "duct_insulation", "match": {"system": "排风", "spec": "500×200"},
                            "values": {"thickness": 30}}, cfg)
assert r["ok"] and r["result"]["rules"][0] == {"system": "排风", "spec": "500×200", "thickness": 30}, r
r = rpc("config.rule.set", {"section": "duct_insulation", "match": {"system": "排风", "spec": "500×200"},
                            "values": {"thickness": 0}}, cfg)
assert r["ok"] and r["result"]["rules"] == [{"system": "新风*", "thickness": 20}], r

# 删除精确规则
r = rpc("config.rule.set", {"section": "valve_names", "match": {"layer": "*_EVALVE"},
                            "values": {}, "delete": True}, cfg)
assert r["ok"] and r["result"]["rules"] == [], r

# 保留其他段与说明
raw = json.load(open(cfg, encoding="utf-8"))
assert raw["_说明"] == "keep me", raw
assert raw["system_names"] == {"ZP": "自动喷淋"}, raw
assert raw["pipe_material"][0]["join"] == "热熔连接", raw

# 按段查询
r = rpc("config.rules.list", {"section": "equipment_names"}, cfg)
assert r["ok"] and r["result"]["section"] == "equipment_names", r
assert r["result"]["rules"][0]["name"] == "喷淋泵", r

# 错误场景
for params in (
    {"section": "nope", "match": {"x": "1"}, "values": {"name": "a"}},
    {"section": "pipe_material", "match": {"system": "", "layer": ""}, "values": {"material": "x"}},
    {"section": "system_names", "match": {"code": ""}, "values": {"name": "x"}},
    {"section": "duct_insulation", "match": {"system": "排风"}, "values": {"thickness": -1}},
    {"section": "duct_insulation", "match": {"system": "排风"}, "values": {"thickness": "abc"}},
):
    r = rpc("config.rule.set", params, cfg)
    assert not r["ok"], (params, r)
r = rpc("config.rules.list", {"section": "nope"}, cfg)
assert not r["ok"], r

os.remove(cfg)
print("config rules ok")
print("RESULT OK")
