# -*- coding: utf-8 -*-
"""离线冒烟测试 qto.plumb_t3：用模型空间高精度夹具 t3_fixture.tsv + block_defs 拼请求，服务返回结果对账。"""
import csv
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
svc = os.path.join(HERE, "..", "cadzns_service", "service.py")

hints = {}
cur = None
raw = open(os.path.join(ROOT, "block_defs.txt"), "rb").read()
try:
    txt = raw.decode("utf-8-sig")
except UnicodeDecodeError:
    txt = raw.decode("gbk")
for line in txt.splitlines():
    if line.startswith("B\t"):
        cur = line.split("\t")[1]
        hints[cur] = []
    elif cur and ("ATTRDEF:" in line or line.lstrip().startswith("AcDbText")):
        parts = line.split("|", 2)
        hints[cur].append(parts[2].replace("ATTRDEF:", "").strip() if len(parts) > 2 else "")
hints = {k: "|".join(v) for k, v in hints.items() if v}

items = []
n_pipe = n_text = n_ins = 0
for line in open(os.path.join(ROOT, "t3_fixture.tsv"), encoding="utf-8"):
    p = line.rstrip("\n").split("\t")
    if not p:
        continue
    if p[0] == "P":
        pts = []
        for seg in p[6].split(";"):
            if seg:
                a, b = seg.split(",")
                pts.append([float(a), float(b)])
        items.append({
            "kind": "wpipe", "handle": p[1], "layer": p[2],
            "length": float(p[3]), "closed": p[4] == "1",
            "constantWidth": float(p[5]), "pts": pts,
        })
        n_pipe += 1
    elif p[0] == "T":
        items.append({
            "kind": "wtext", "handle": p[1], "layer": p[2],
            "x": float(p[3]), "y": float(p[4]), "text": p[5],
        })
        n_text += 1
    elif p[0] == "I":
        items.append({
            "kind": "winsert", "handle": p[1], "layer": p[2], "block": p[3],
            "x": float(p[4]), "y": float(p[5]), "hints": hints.get(p[3], ""),
        })
        n_ins += 1

req = {"id": 1, "method": "qto.plumb_t3", "params": {"items": items}}
p = subprocess.run(
    [sys.executable, "-u", svc], input=(json.dumps(req, ensure_ascii=False) + "\n").encode("utf-8"),
    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
out = p.stdout.decode("utf-8").strip()
if not out:
    print("NO OUTPUT", p.stderr.decode("utf-8", "replace"))
    sys.exit(1)
resp = json.loads(out)
if not resp.get("ok"):
    print("SERVICE ERROR", resp.get("error"))
    sys.exit(1)
res = resp["result"]
rows = res["rows"]

with open(os.path.join(ROOT, "m_t3_result.utf8.txt"), "w", encoding="utf-8") as f:
    for r in rows:
        f.write("%-24s %-28s %12s %s | %s\n" % (r["name"], r["spec"], r["qty"], r["unit"], r["detail"]))
    f.write("---- NOTES ----\n")
    for n in res["notes"]:
        f.write(n + "\n")

pipe_rows = [r for r in rows if r["name"].startswith("管道(")]
pipe_total = sum(float(r["qty"]) for r in pipe_rows)
other = [r for r in rows if not r["name"].startswith("管道(")]

assert len(pipe_rows) == 39, len(pipe_rows)
assert abs(pipe_total - 4470.019) < 0.01, pipe_total
assert len(rows) == 63, len(rows)
assert abs(sum(float(r["qty"]) for r in other) - 1306) < 0.001, sum(float(r["qty"]) for r in other)
by = {(r["name"], r["spec"]): float(r["qty"]) for r in rows}
assert by[("喷头", "未注规格 (自动喷淋)")] == 965
assert by[("管道(未注材质/未注连接)", "自动喷淋 DN25")] == 819.827
assert by[("管道(未注材质/未注连接)", "自动喷淋 DN50")] == 357.25
assert by[("管道(未注材质/未注连接)", "自动喷淋 DN65")] == 91.62
assert by[("管道(未注材质/未注连接)", "消火栓 DN150")] == 679.566
assert by[("消火栓", "未注规格 (未分系统)")] == 85
assert not any(r["name"] == "喷淋设备" for r in rows)
assert any("管线 2440 段 / 5003.215 m" in n for n in res["notes"])
assert any("直接标注 1400 段 / 4203.359 m，连通继承 404 段 / 266.659 m" in n for n in res["notes"])
assert any("未关联管径的管线 636 段 / 533.197 m" in n for n in res["notes"])

# 与 C# 内核 live 结果对账（若存在 live 回归文件）
live_csv = os.path.join(ROOT, "m3_result.utf8.txt")
if os.path.exists(live_csv):
    live = {}
    with open(live_csv, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            live[(row["名称"], row["规格"])] = float(row["数量"])
    off = {(r["name"], r["spec"]): float(r["qty"]) for r in rows}
    assert set(live) == set(off), (len(live), len(off))
    for k, v in live.items():
        assert abs(off[k] - v) < 0.0005, (k, off[k], v)

print("items", len(items), "pipe", n_pipe, "text", n_text, "ins", n_ins)
print("rows", len(rows), "pipe_rows", len(pipe_rows), "pipe_total_m", round(pipe_total, 3))
print("RESULT OK")
