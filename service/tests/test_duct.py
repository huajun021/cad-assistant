# -*- coding: utf-8 -*-
"""离线冒烟测试 qto.duct：用 tgprobe12.utf8.txt（暖通样本全量探针）拼请求，并独立复算总面积对账。"""
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
svc = os.path.join(HERE, "..", "cadzns_service", "service.py")

KV = re.compile(r'(\w+)=("[^"]*"|\S+)')
items = []
exp_duct = 0.0
exp_elbow = 0.0
for line in open(os.path.join(ROOT, "tgprobe12.utf8.txt"), encoding="utf-8"):
    if not line.startswith(("D h=", "F h=")):
        continue
    d = {k: v.strip('"') for k, v in KV.findall(line)}
    if line.startswith("D "):
        w, h, L = float(d["R2"]), float(d["R3"]), float(d["len"])
        items.append({"handle": d["h"], "kind": "duct", "layer": d["layer"], "material": d["S2"],
                      "system": d["S3"], "width": w, "height": h, "length": L})
        if w > 0 and h > 0 and L > 0:
            exp_duct += 2.0 * (w + h) * L / 1e6
    else:
        rt = int(float(d["rt"]))
        items.append({"handle": d["h"], "kind": "fitting", "layer": d["layer"], "material": d["S2"],
                      "system": d["S3"], "runtime": rt, "r3": float(d["R3"]), "r5": float(d["R5"]),
                      "r21": 1.0})
        if rt == 2:
            w, h = float(d["R5"]), float(d["R3"])
            exp_elbow += 2.0 * (w + h) * (math.pi / 2.0 * w) / 1e6

req = {"id": 1, "method": "qto.duct", "params": {"items": items}}
p = subprocess.run([sys.executable, "-u", svc], input=(json.dumps(req) + "\n").encode("utf-8"),
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
print("rc", p.returncode, "stderr", p.stderr.decode("utf-8", "replace")[:500])
resp = json.loads(p.stdout.decode("utf-8"))
if not resp.get("ok"):
    print("ERROR", resp)
    raise SystemExit(1)
res = resp["result"]
tot = 0.0
for r in res["rows"]:
    if r["unit"] == "m²":
        tot += r["qty"]
    print("%-26s %-22s %10s %s  %s [%d]" % (r["name"], r["spec"], r["qty"], r["unit"], r["detail"], r["sourceCount"]))
for n in res["notes"]:
    print("NOTE", n)
exp = exp_duct + exp_elbow
print("rows=%d total m2=%.3f expected=%.3f (duct %.3f + elbow %.3f) diff=%.3f" % (
    len(res["rows"]), tot, exp, exp_duct, exp_elbow, tot - round(exp, 3)))
