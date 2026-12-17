# -*- coding: utf-8 -*-
"""CAD智能助手 Python 服务入口：按行读取 JSON-RPC 请求，按行写回 JSON 响应。"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine import tray as tray_engine
from engine import duct as duct_engine
from engine import plumb as plumb_engine
from engine import plumb_t3 as plumb_t3_engine
from engine import elec as elec_engine
from engine import mapping as mapping_mod
from engine import export_xlsx as export_mod

SERVICE_NAME = "cadzns-service"
SERVICE_VERSION = "0.1.0"


def handle(req):
    method = req.get("method")
    params = req.get("params") or {}
    if method == "ping":
        return {"ok": True, "result": {"name": SERVICE_NAME, "version": SERVICE_VERSION}}
    if method == "qto.tray":
        items = params.get("items") or []
        return {"ok": True, "result": tray_engine.compute(items)}
    if method == "qto.duct":
        items = params.get("items") or []
        return {"ok": True, "result": duct_engine.compute(items)}
    if method == "qto.plumb":
        items = params.get("items") or []
        return {"ok": True, "result": plumb_engine.compute(items)}
    if method == "qto.plumb_t3":
        items = params.get("items") or []
        return {"ok": True, "result": plumb_t3_engine.compute(items)}
    if method == "qto.elec":
        items = params.get("items") or []
        return {"ok": True, "result": elec_engine.compute(items)}
    if method == "config.duct_insulation.list":
        path, rules = mapping_mod.list_duct_insulation()
        return {"ok": True, "result": {"configPath": path, "rules": rules}}
    if method == "config.duct_insulation.set":
        try:
            path, rules = mapping_mod.set_duct_insulation(
                params.get("system", ""), params.get("spec", ""), params.get("material", ""),
                params.get("thickness", 0))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "result": {"configPath": path, "rules": rules}}
    if method == "config.rules.list":
        try:
            path, data = mapping_mod.list_rules(params.get("section") or None)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        if params.get("section"):
            return {"ok": True, "result": {"configPath": path, "section": params.get("section"), "rules": data}}
        return {"ok": True, "result": {"configPath": path, "sections": data}}
    if method == "config.rule.set":
        try:
            path, rules = mapping_mod.set_rule(
                params.get("section", ""), params.get("match") or {}, params.get("values") or {},
                delete=bool(params.get("delete")))
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "result": {"configPath": path, "section": params.get("section", ""), "rules": rules}}
    if method == "export.xlsx":
        path = params.get("path") or ""
        if not path:
            return {"ok": False, "error": "missing export path"}
        try:
            out = export_mod.export_workbook(path, params)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        result = params.get("result") or {}
        rows = result.get("rows") or []
        evidence = 0
        for row in rows:
            if isinstance(row, dict):
                hs = row.get("handles") or []
                if isinstance(hs, list):
                    evidence += len([h for h in hs if h not in (None, "")])
        return {"ok": True, "result": {"path": out, "rows": len(rows), "evidence": evidence, "sheets": ["汇总", "证据", "说明"]}}
    return {"ok": False, "error": "unknown method: %s" % method}


def main():
    inp = sys.stdin.buffer
    out = sys.stdout.buffer
    for raw in inp:
        raw = raw.strip()
        if not raw:
            continue
        req = None
        try:
            req = json.loads(raw.decode("utf-8"))
            resp = handle(req)
        except Exception as exc:  # noqa: BLE001
            resp = {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        resp["id"] = req.get("id") if isinstance(req, dict) else None
        out.write((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))
        out.flush()


if __name__ == "__main__":
    main()
