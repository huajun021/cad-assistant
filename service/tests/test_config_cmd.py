# -*- coding: utf-8 -*-
"""离线测试配置录入 RPC：新增/更新/删除风管保温规则，并验证立即作用于 qto.duct。"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
svc = os.path.join(HERE, "..", "cadzns_service", "service.py")


def rpc(req, cfg_path):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["CADZNS_CONFIG"] = cfg_path
    p = subprocess.run(
        [sys.executable, "-u", svc], input=json.dumps(req, ensure_ascii=False).encode("utf-8"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=os.path.dirname(svc), timeout=30)
    if p.returncode != 0:
        raise AssertionError("rc=%s stderr=%s" % (p.returncode, p.stderr.decode("utf-8", "replace")))
    return json.loads(p.stdout.decode("utf-8").strip().splitlines()[-1])


fd, cfg = tempfile.mkstemp(suffix=".json")
os.close(fd)
with open(cfg, "w", encoding="utf-8") as f:
    json.dump({"_说明": "keep me", "system_names": {"ZP": "自动喷淋"},
               "duct_insulation": [{"system": "新风*", "thickness": 20}]}, f, ensure_ascii=False)

# 新增精确规则应排在通配规则前并立即生效
r = rpc({"id": 1, "method": "config.duct_insulation.set",
         "params": {"system": "新风系统", "spec": "500×200", "thickness": 25}}, cfg)
assert r["ok"], r
res = r["result"]
assert res["configPath"] == cfg, res
assert res["rules"][0] == {"system": "新风系统", "spec": "500×200", "thickness": 25}, res
assert res["rules"][1] == {"system": "新风*", "thickness": 20}, res

items = [
    {"handle": "d1", "kind": "duct", "system": "新风系统", "material": "镀锌钢板",
     "width": 500, "height": 200, "length": 2000},
    {"handle": "d2", "kind": "duct", "system": "新风系统", "material": "镀锌钢板",
     "width": 400, "height": 200, "length": 1000},
]
r = rpc({"id": 2, "method": "qto.duct", "params": {"items": items}}, cfg)
assert r["ok"], r
ins = {x["spec"]: x for x in r["result"]["rows"] if x["name"] == "风管保温"}
assert set(ins) == {"新风系统 500×200 δ=25mm", "新风系统 400×200 δ=20mm"}, ins
assert ins["新风系统 500×200 δ=25mm"]["qty"] == 2.8, ins
assert ins["新风系统 400×200 δ=20mm"]["qty"] == 1.2, ins

# 更新已有规则厚度（保持在首位）
r = rpc({"id": 3, "method": "config.duct_insulation.set",
         "params": {"system": "新风系统", "spec": "500×200", "thickness": 30}}, cfg)
assert r["ok"], r
assert r["result"]["rules"][0] == {"system": "新风系统", "spec": "500×200", "thickness": 30}, r
assert len(r["result"]["rules"]) == 2, r

# 保留其他段与说明
raw = json.load(open(cfg, encoding="utf-8"))
assert raw["_说明"] == "keep me" and raw["system_names"] == {"ZP": "自动喷淋"}, raw

# 删除精确规则后回落到通配规则
r = rpc({"id": 4, "method": "config.duct_insulation.set",
         "params": {"system": "新风系统", "spec": "500×200", "thickness": 0}}, cfg)
assert r["ok"], r
assert r["result"]["rules"] == [{"system": "新风*", "thickness": 20}], r

# 列表接口
r = rpc({"id": 5, "method": "config.duct_insulation.list", "params": {}}, cfg)
assert r["ok"] and r["result"]["rules"] == [{"system": "新风*", "thickness": 20}], r
assert r["result"]["configPath"] == cfg

# 空条件与负厚度报错
for params in ({"system": "", "spec": "", "thickness": 10},
               {"system": "新风*", "thickness": -1},
               {"system": "新风*", "thickness": "abc"}):
    r = rpc({"id": 6, "method": "config.duct_insulation.set", "params": params}, cfg)
    assert not r["ok"], (params, r)

# 配置文件不存在时也能新建
missing = os.path.join(tempfile.gettempdir(), "cadzns_new_cfg_12345.json")
if os.path.exists(missing):
    os.remove(missing)
try:
    r = rpc({"id": 7, "method": "config.duct_insulation.set",
             "params": {"system": "排风系统", "thickness": 40}}, missing)
    assert r["ok"] and r["result"]["rules"] == [{"system": "排风系统", "thickness": 40}], r
    assert json.load(open(missing, encoding="utf-8"))["duct_insulation"] == [
        {"system": "排风系统", "thickness": 40}]
finally:
    if os.path.exists(missing):
        os.remove(missing)
os.remove(cfg)

print("config cmd ok")
print("RESULT OK")
