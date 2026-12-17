# -*- coding: utf-8 -*-
"""离线测试风管保温：厚度按系统/规格配置，未录入只提示不输出。"""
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


def call(items, cfg_path=None):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    if cfg_path is None:
        env.pop("CADZNS_CONFIG", None)
    else:
        env["CADZNS_CONFIG"] = cfg_path
    req = {"id": 1, "method": "qto.duct", "params": {"items": items}}
    p = subprocess.run(
        [sys.executable, "-u", svc], input=json.dumps(req, ensure_ascii=False).encode("utf-8"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=os.path.dirname(svc))
    if p.returncode != 0:
        raise AssertionError("service rc=%s stderr=%s" % (p.returncode, p.stderr.decode("utf-8", "replace")))
    resp = json.loads(p.stdout.decode("utf-8").strip().splitlines()[-1])
    if not resp.get("ok"):
        raise AssertionError("rpc error: %r" % (resp,))
    return resp["result"]


items = [
    {"handle": "d1", "kind": "duct", "system": "送风系统", "material": "镀锌钢板", "width": 400, "height": 200, "length": 2000},
    {"handle": "d2", "kind": "duct", "system": "新风系统", "material": "镀锌钢板", "width": 500, "height": 200, "length": 3000},
    {"handle": "d3", "kind": "duct", "system": "排风系统", "material": "镀锌钢板", "width": 300, "height": 200, "length": 1000},
]

res = call(items)
assert not any(r["name"] == "风管保温" for r in res["rows"]), res["rows"]
assert any("保温厚度未录入" in n and "送风系统 400×200" in n for n in res["notes"]), res["notes"]

fd, cfg = tempfile.mkstemp(suffix=".json")
os.close(fd)
with open(cfg, "w", encoding="utf-8") as f:
    json.dump({"duct_insulation": [
        {"system": "送风系统", "thickness": 30},
        {"system": "新风*", "spec": "500×200", "thickness": 25},
    ]}, f, ensure_ascii=False)
res = call(items, cfg)
ins = {r["spec"]: r for r in res["rows"] if r["name"] == "风管保温"}
assert set(ins) == {"送风系统 400×200 δ=30mm", "新风系统 500×200 δ=25mm"}, ins
assert ins["送风系统 400×200 δ=30mm"]["qty"] == 2.4, ins
assert ins["新风系统 500×200 δ=25mm"]["qty"] == 4.2, ins
assert all(r["unit"] == "m²" for r in ins.values())
assert any("排风系统 300×200" in n for n in res["notes"]), res["notes"]
os.remove(cfg)

c = mapping.load_config(os.path.join(tempfile.gettempdir(), "no_such_cfg_12345.json"))
assert mapping.duct_insulation(c, "新风系统", "500×200") == 0.0

print("insulation ok")
print("RESULT OK")
