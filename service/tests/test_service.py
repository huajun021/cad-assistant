# -*- coding: utf-8 -*-
"""离线冒烟测试 Python 服务：读取 tray_entities.txt / tray_fittings.txt 拼成 qto.tray 请求。"""
import json
import subprocess
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
svc = os.path.join(HERE, "..", "cadzns_service", "service.py")


def kv(line):
    d = {}
    for part in line.strip().split("|"):
        if "=" in part:
            k, _, v = part.partition("=")
            d[k] = v
    return d


items = []
for line in open(os.path.join(ROOT, "tray_entities.txt"), encoding="utf-8"):
    p = line.strip().split("|")
    if len(p) < 3:
        continue
    d = kv(line)
    items.append({
        "handle": p[0], "kind": "cabletray", "layer": p[1],
        "style": d.get("Style", ""), "type": d.get("Type", ""),
        "width": float(d.get("W", 0)), "height": float(d.get("H", 0)),
        "width2": 0, "height2": 0, "length": 10000.0,
        "coverOn": d.get("CoverOn", ""), "shelfL": float(d.get("SHELFL", 0) or 0),
        "shelfBtw": float(d.get("SHELFBTW", 0) or 0),
    })
for line in open(os.path.join(ROOT, "tray_fittings.txt"), encoding="utf-8"):
    p = line.strip().split("|")
    if len(p) < 3:
        continue
    d = kv(line)
    items.append({
        "handle": p[0], "kind": "trayfitting", "layer": p[1],
        "style": d.get("Style", ""), "type": d.get("Type", ""),
        "width": float(d.get("W", 0)), "height": float(d.get("H", 0)),
        "width2": float(d.get("W2", 0)), "height2": float(d.get("H2", 0)),
        "length": 1500.0,
        "coverOn": d.get("CoverOn", ""), "shelfL": 0.0, "shelfBtw": 0.0,
    })

req = {"id": 1, "method": "qto.tray", "params": {"items": items}}
p = subprocess.run([sys.executable, "-u", svc], input=(json.dumps(req) + "\n").encode("utf-8"),
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
print("rc", p.returncode, "stderr", p.stderr.decode("utf-8", "replace")[:500])
resp = json.loads(p.stdout.decode("utf-8"))
if not resp.get("ok"):
    print("ERROR", resp)
    raise SystemExit(1)
res = resp["result"]
print("rows", len(res["rows"]), "notes", res["notes"])
tot = 0.0
for r in res["rows"]:
    tot += r["qty"]
    print("%-28s %10.3f %s  %s  [%d]" % (r["spec"], r["qty"], r["unit"], r["detail"], r["sourceCount"]))
print("total m =", round(tot, 3), " expected:", (196 * 10 + 121 * 1.5))
