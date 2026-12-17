# -*- coding: utf-8 -*-
"""离线测试 qto.tray：桥架型式归一、盖板/隔板单列与 tray_style_names 配置。"""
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
    req = {"id": 1, "method": "qto.tray", "params": {"items": items}}
    p = subprocess.run(
        [sys.executable, "-u", svc], input=json.dumps(req, ensure_ascii=False).encode("utf-8"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=os.path.dirname(svc))
    if p.returncode != 0:
        raise AssertionError("service rc=%s stderr=%s" % (p.returncode, p.stderr.decode("utf-8", "replace")))
    resp = json.loads(p.stdout.decode("utf-8").strip().splitlines()[-1])
    if not resp.get("ok"):
        raise AssertionError("rpc error: %r" % (resp,))
    return resp["result"]


def item(h, kind, style, typ, w, hgt, length, cover="否", shelf_l=0.0, shelf_btw=0.0, w2=0.0, h2=0.0):
    return {
        "handle": h, "kind": kind, "layer": "CABLE", "style": style, "type": typ,
        "width": w, "height": hgt, "width2": w2, "height2": h2, "length": length,
        "coverOn": cover, "shelfL": shelf_l, "shelfBtw": shelf_btw,
    }


items = [
    item("1", "cabletray", "盘式桥架", "P-01-15-8", 600, 150, 2000),
    item("2", "cabletray", "盘式桥架", "P-01-15-8", 600, 150, 3000, cover="是"),
    item("3", "trayfitting", "盘式桥架", "P-02A", 600, 150, 1500, cover="是"),
    item("4", "cabletray", "梯式桥架", "T-01-15-6", 400, 150, 1000, shelf_l=100),
    item("5", "cabletray", "梯式桥架", "T-01-15-6", 400, 150, 1000, shelf_btw=300),
    item("6", "cabletray", "槽式桥架", "T-02T", 200, 100, 500),
]
res = call(items)
rows = [(r["name"], r["spec"], r["unit"], r["qty"], r["sourceCount"]) for r in res["rows"]]
assert ("电缆桥架", "托盘式桥架 600×150", "m", 6.5, 3) in rows, rows
assert ("电缆桥架", "梯式桥架 400×150", "m", 2.0, 2) in rows, rows
assert ("电缆桥架", "槽式桥架 200×100", "m", 0.5, 1) in rows, rows
assert ("电缆桥架盖板", "托盘式桥架 600×150", "m", 4.5, 2) in rows, rows
assert ("电缆桥架隔板", "梯式桥架 400×150", "m", 2.0, 2) in rows, rows
assert len(rows) == 5, rows
assert any("盖板" in n and "2" in n for n in res["notes"]), res["notes"]
assert any("隔板" in n and "2" in n for n in res["notes"]), res["notes"]

# 自定义 style/type 映射规则优先于内置默认
fd, cfg = tempfile.mkstemp(suffix=".json")
os.close(fd)
with open(cfg, "w", encoding="utf-8") as f:
    json.dump({"tray_style_names": [
        {"type": "P-01-*", "name": "托盘式桥架"},
        {"style": "盘式桥架", "name": "组合式桥架"},
    ]}, f, ensure_ascii=False)
res = call(items, cfg)
specs = {r["spec"] for r in res["rows"] if r["name"] == "电缆桥架"}
assert "托盘式桥架 600×150" in specs, specs
assert not any(s.startswith("盘式桥架") for s in specs), specs
assert any(s.startswith("梯式桥架") for s in specs), specs
os.remove(cfg)

# 无盖板/隔板时不应出现对应行
res = call([item("9", "cabletray", "梯式桥架", "T-01", 300, 100, 1000)])
assert [r["name"] for r in res["rows"]] == ["电缆桥架"], res["rows"]
assert res["notes"] == [], res["notes"]

# mapping 模块级默认值
c = mapping.load_config(os.path.join(tempfile.gettempdir(), "no_such_cfg_12345.json"))
assert mapping.tray_style_name(c, "盘式桥架", "P-01") == "托盘式桥架"
assert mapping.tray_style_name(c, "未知桥架", "") == "未知桥架"

print("tray rows ok")
print("RESULT OK")
