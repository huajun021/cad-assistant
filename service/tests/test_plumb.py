# -*- coding: utf-8 -*-
"""离线冒烟测试 qto.plumb：用 tgprobe31/32/33.utf8.txt（t8 给排水原生图纸探针）拼请求，并独立复算对账。"""
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
svc = os.path.join(HERE, "..", "cadzns_service", "service.py")


def U(x):
    return x.strip('"') if x is not None else ""


items = []
exp_model_len = 0.0
exp_pipe_n = 0
exp_sysdiag_n = 0
exp_fit = 0

# ---- pipes from tgprobe31 P lines ----
for line in open(os.path.join(ROOT, "tgprobe31.utf8.txt"), encoding="utf-8"):
    if not line.startswith("P\t"):
        continue
    c = line.rstrip("\n").split("\t")
    # kind h layer sys dntype diam len sel eel thick weight insmat insthick flowdir grad pscale model curvelen color
    it = {
        "handle": c[1], "kind": "pipe", "layer": U(c[2]), "system": U(c[3]), "dnType": U(c[4]),
        "dn": float(c[5]), "length": float(c[6]), "startEl": float(c[7]), "endEl": float(c[8]),
        "wallThick": float(c[9]), "pipeWeight": U(c[10]), "insulateMaterial": U(c[11]),
        "insulateThick": float(c[12]), "flowDir": U(c[13]), "gradient": float(c[14]),
        "pscale": float(c[15]), "modelType": U(c[16]),
    }
    items.append(it)
    if it["modelType"] == "模型图":
        exp_model_len += it["length"]
        exp_pipe_n += 1
    elif it["modelType"] == "系统图":
        exp_sysdiag_n += 1

# ---- fittings / valves from tgprobe32 (FAGG / VAGG) ----
for line in open(os.path.join(ROOT, "tgprobe32.utf8.txt"), encoding="utf-8"):
    if line.startswith("FAGG\t"):
        rest = line.rstrip("\n")[5:]
        fields = rest.split("\t")
        layer, ftype, cnt = U(fields[0]), U(fields[1]), int(fields[2])
        for _ in range(cnt):
            items.append({"kind": "fitting", "layer": layer, "fittingType": ftype})
        exp_fit += cnt

# ---- valves + equipment from tgprobe33 AGG (has block names) ----
blk_attrs = {}
cur = None
for line in open(os.path.join(ROOT, "tgprobe33.utf8.txt"), encoding="utf-8"):
    line = line.rstrip("\n")
    m = re.match(r"== BLOCK (.+) ==", line)
    if m:
        cur = m.group(1)
        blk_attrs[cur] = {}
        continue
    if cur and "ATTDEF" in line:
        parts = line.strip().split("\t")
        if len(parts) >= 3 and parts[0] == "ATTDEF":
            m3 = re.match(r'"([^"]*)"/"([^"]*)"/"([^"]*)"', parts[2])
            if m3:
                blk_attrs[cur][m3.group(1).upper()] = m3.group(3)

exp_val = 0
exp_eq = 0
for line in open(os.path.join(ROOT, "tgprobe33.utf8.txt"), encoding="utf-8"):
    if not line.startswith("AGG\t"):
        continue
    fields = line.rstrip("\n").split("\t")
    typ, layer, sysv, cat, blk = U(fields[1]), U(fields[2]), U(fields[3]), U(fields[4]), U(fields[5])
    cnt = int(fields[6])
    if typ == "TCH_PIPEVALVE":
        for _ in range(cnt):
            items.append({"kind": "valve", "layer": layer, "system": sysv, "valveBlock": blk})
        exp_val += cnt
    elif typ == "TCH_EQUIPMENT":
        a = blk_attrs.get(blk, {})
        for _ in range(cnt):
            items.append({"kind": "equipment", "layer": layer, "category": cat, "equipBlock": blk,
                          "what": a.get("WHAT", ""), "spec": a.get("SPEC", ""), "unit": a.get("UNIT", "")})
        exp_eq += cnt

req = {"id": 1, "method": "qto.plumb", "params": {"items": items}}
p = subprocess.run([sys.executable, "-u", svc], input=(json.dumps(req) + "\n").encode("utf-8"),
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
print("rc", p.returncode, "stderr", p.stderr.decode("utf-8", "replace")[:500])
resp = json.loads(p.stdout.decode("utf-8"))
if not resp.get("ok"):
    print("ERROR", resp)
    raise SystemExit(1)
res = resp["result"]
tot_pipe = 0.0
tot_pipe_n = 0
tot_fit = 0
tot_val = 0
tot_eq = 0
for r in res["rows"]:
    if r["name"] == "阀门":
        tot_val += r["qty"]
    elif r["name"].startswith("管件-"):
        tot_fit += r["qty"]
    elif r["unit"] == "m":
        tot_pipe += r["qty"]
        tot_pipe_n += r["sourceCount"]
    else:
        tot_eq += r["qty"]
    print("%-30s %-28s %10s %-3s [%5d] %s" % (r["name"], r["spec"], r["qty"], r["unit"], r["sourceCount"], r["detail"][:70]))
for n in res["notes"]:
    print("NOTE", n)
print("rows=%d" % len(res["rows"]))
print("pipes   : %.3f m (%d 段) expected %.3f m (%d 段) diff %.3f" % (
    tot_pipe, tot_pipe_n, exp_model_len / 1000.0, exp_pipe_n, tot_pipe - round(exp_model_len / 1000.0, 3)))
print("fittings: %d expected %d | valves: %d expected %d | equip: %d expected %d" % (
    tot_fit, exp_fit, tot_val, exp_val, tot_eq, exp_eq))
print("sysdiag pipes excluded: %d" % exp_sysdiag_n)
ok = (abs(tot_pipe - round(exp_model_len / 1000.0, 3)) <= 0.005 * len([1 for _ in range(1)]) + 0.02 and tot_pipe_n == exp_pipe_n
      and tot_fit == exp_fit and tot_val == exp_val and tot_eq == exp_eq)
print("RESULT", "OK" if ok else "MISMATCH")
raise SystemExit(0 if ok else 2)
