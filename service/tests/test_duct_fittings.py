# -*- coding: utf-8 -*-
"""离线测试风管 RT=4/5/7 管件展开面积：用实机探针几何（rt_geom）构造请求并独立复算。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SVC_DIR = os.path.abspath(os.path.join(HERE, "..", "cadzns_service"))
svc = os.path.join(SVC_DIR, "service.py")
sys.path.insert(0, SVC_DIR)


def call(items):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("CADZNS_CONFIG", None)
    req = {"id": 1, "method": "qto.duct", "params": {"items": items}}
    p = subprocess.run(
        [sys.executable, "-u", svc], input=json.dumps(req, ensure_ascii=False).encode("utf-8"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=os.path.dirname(svc), timeout=30)
    if p.returncode != 0:
        raise AssertionError("service rc=%s stderr=%s" % (p.returncode, p.stderr.decode("utf-8", "replace")))
    resp = json.loads(p.stdout.decode("utf-8").strip().splitlines()[-1])
    if not resp.get("ok"):
        raise AssertionError("rpc error: %r" % (resp,))
    return resp["result"]


# RT5 F0553 等径主管 500x200，支管 120x120; 中心=(2721148.288,107693.389)
fit_tee = {
    "handle": "F0553", "kind": "fitting", "system": "S5A", "material": "镀锌钢板", "runtime": 5,
    "r3": 200, "r5": 500, "r7": 500, "r8": 0, "r9": 120, "r10": 120, "r17": 120,
    "p0x": 2721318.288, "p0y": 107693.389,
    "p2x": 2720988.288, "p2y": 107693.389,
    "p3x": 2721148.288, "p3y": 107333.389,
}
# RT5 9B1F4 变径主管 500x200 / 250x200，支管 400x200; 中心=(2701349.998,107693.389)
fit_tee2 = {
    "handle": "9B1F4", "kind": "fitting", "system": "S5B", "material": "镀锌钢板", "runtime": 5,
    "r3": 200, "r5": 500, "r7": 250, "r8": 200, "r9": 400, "r10": 200, "r17": 400,
    "p0x": 2701799.998, "p0y": 107693.389,
    "p2x": 2701049.998, "p2y": 107693.389,
    "p3x": 2701349.998, "p3y": 108193.389,
}
# RT7 9B0DE 四通: 主管 250x200，支管 Pt4=120x120, Pt5=200x120; 中心=(2687940.225,-33805.652)
fit_cross = {
    "handle": "9B0DE", "kind": "fitting", "system": "S7", "material": "镀锌钢板", "runtime": 7,
    "r3": 200, "r5": 250, "r7": 250, "r8": 200,
    "r11": 120, "r12": 120, "r13": 200, "r14": 120,
    "r18": 120, "r19": 200,
    "p0x": 2688190.225, "p0y": -33805.652,
    "p2x": 2687740.225, "p2y": -33805.652,
    "p4x": 2687940.225, "p4y": -34040.652,
    "p5x": 2687940.225, "p5y": -33530.652,
}
# RT4 变径管 5EE0D: 800x200 -> 500x200, R28=550（不提供点，走 R28 路径）
fit_red = {
    "handle": "5EE0D", "kind": "fitting", "system": "S4A", "material": "镀锌钢板", "runtime": 4,
    "r5": 800, "r6": 200, "r7": 500, "r8": 200, "r28": 550, "r34": 1.047198,
}
# RT4 5EE05: 500x500 -> 800x200，两端周长同为 2000，按面积取大端 500x500
fit_red2 = {
    "handle": "5EE05", "kind": "fitting", "system": "S4B", "material": "镀锌钢板", "runtime": 4,
    "r5": 500, "r6": 500, "r7": 800, "r8": 200, "r28": 550,
}
# RT5 缺几何点：不得计入，只提示
fit_bad = {
    "handle": "BAD5", "kind": "fitting", "system": "S5A", "material": "镀锌钢板", "runtime": 5,
    "r3": 200, "r5": 500, "r7": 500, "r9": 120, "r10": 120,
}

res = call([fit_tee, fit_tee2, fit_cross, fit_red, fit_red2, fit_bad])
rows = {r["spec"]: r for r in res["rows"]}
expect = {
    "S5A 500×200": 0.462,
    "S5A 120×120": 0.173,
    "S5B 500×200": 0.630,
    "S5B 250×200": 0.270,
    "S5B 400×200": 0.600,
    "S7 250×200": 0.405,
    "S7 120×120": 0.113,
    "S7 200×120": 0.176,
    "S4A 800×200": 1.100,
    "S4B 500×500": 1.100,
}
assert set(rows) == set(expect), (set(rows), set(expect))
for spec, q in expect.items():
    assert rows[spec]["qty"] == q, (spec, rows[spec]["qty"], q)
    assert rows[spec]["unit"] == "m²", rows[spec]
assert rows["S5A 500×200"]["detail"] == "三通1", rows["S5A 500×200"]
assert rows["S5A 120×120"]["detail"] == "三通1", rows["S5A 120×120"]
assert rows["S5A 500×200"]["sourceCount"] == 1, rows["S5A 500×200"]
assert rows["S7 250×200"]["sourceCount"] == 1, rows["S7 250×200"]
assert rows["S4A 800×200"]["detail"] == "变径1", rows["S4A 800×200"]
assert "三通" in rows["S5A 500×200"]["rule"], rows["S5A 500×200"]["rule"]
assert "大端周长" in rows["S4A 800×200"]["rule"], rows["S4A 800×200"]["rule"]
notes = " ".join(res["notes"])
assert "三通(Runtime=5) 1 只" in notes, res["notes"]
assert "缺少几何端点" in notes, res["notes"]
assert abs(sum(rows[k]["qty"] for k in expect) - 5.029) < 1e-9, sum(
    rows[k]["qty"] for k in expect)

# RT4 仅有两点坐标且 R28=0 时，用点距作为中心线长
fit_red3 = dict(fit_red)
fit_red3.update({"handle": "R4PTS", "system": "S4C", "r28": 0,
                 "p0x": 1000, "p0y": 2000, "p2x": 1000, "p2y": 2550})
res = call([fit_red3])
rows = {r["spec"]: r for r in res["rows"]}
assert rows["S4C 800×200"]["qty"] == 1.100, rows

print("duct fittings ok")
print("RESULT OK")
