# -*- coding: utf-8 -*-
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SVC = os.path.join(HERE, "..", "cadzns_service", "service.py")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def call_service(req):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run([sys.executable, SVC], input=(json.dumps(req, ensure_ascii=False) + "\n").encode("utf-8"),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=os.path.dirname(SVC), env=env)
    if not p.stdout.strip():
        raise AssertionError("no stdout; stderr=" + p.stderr.decode("utf-8", "replace"))
    return json.loads(p.stdout.decode("utf-8").strip().splitlines()[-1])


def sheet_rows(zf, name):
    root = ET.fromstring(zf.read(name))
    out = []
    for row in root.findall(".//m:sheetData/m:row", NS):
        vals = []
        cells = {}
        for c in row.findall("m:c", NS):
            ref = c.attrib["r"]
            col = "".join(ch for ch in ref if ch.isalpha())
            idx = 0
            for ch in col:
                idx = idx * 26 + (ord(ch) - 64)
            t = c.attrib.get("t", "")
            if t == "inlineStr":
                tnode = c.find("m:is/m:t", NS)
                v = tnode.text if tnode is not None and tnode.text is not None else ""
            else:
                vnode = c.find("m:v", NS)
                v = vnode.text if vnode is not None else ""
            cells[idx - 1] = v
        if cells:
            mx = max(cells) + 1
            vals = [cells.get(i, "") for i in range(mx)]
        out.append(vals)
    return out


class ExportXlsxTest(unittest.TestCase):
    def _payload(self, path):
        return {
            "path": path,
            "discipline": "duct",
            "drawing": "暖通样本.dwg",
            "time": "2026-12-16T10:00:00",
            "overrides": 1,
            "fileName": os.path.basename(path),
            "result": {
                "rows": [
                    {
                        "name": "风管(镀锌钢板)", "spec": "排风系统 120×120", "unit": "m2", "qty": 21.272,
                        "rule": "GB50856 风管展开面积", "sourceCount": 84, "detail": "直段 12；弯头 3",
                        "handles": ["A1", "A2"], "calcRule": "x"
                    },
                    {
                        "name": "风管(镀锌钢板)", "spec": "新风系统 500×200<&>", "unit": "m2", "qty": 9.5,
                        "computedQty": 8.0, "overridden": True, "overrideReason": "现场复核",
                        "rule": "GB50856 风管展开面积", "sourceCount": 5, "detail": "直段 5",
                        "handles": ["B1"]
                    }
                ],
                "notes": ["仅统计模型空间", "未录入保温厚度<不>"],
            },
        }

    def test_export_workbook_structure_and_values(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "成果.xlsx")
            resp = call_service({"id": 1, "method": "export.xlsx", "params": self._payload(path)})
            self.assertTrue(resp["ok"], resp)
            self.assertEqual(resp["result"]["rows"], 2)
            self.assertEqual(resp["result"]["evidence"], 3)
            self.assertTrue(os.path.exists(path))
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())
                for need in ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
                             "xl/_rels/workbook.xml.rels", "xl/styles.xml",
                             "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml", "xl/worksheets/sheet3.xml"):
                    self.assertIn(need, names)
                wb = ET.fromstring(z.read("xl/workbook.xml"))
                sheets = [s.attrib["name"] for s in wb.findall(".//m:sheet", NS)]
                self.assertEqual(sheets, ["汇总", "证据", "说明"])
                for i in (1, 2, 3):
                    ET.fromstring(z.read("xl/worksheets/sheet%d.xml" % i))
                summary = sheet_rows(z, "xl/worksheets/sheet1.xml")
                self.assertEqual(summary[0][:5], ["序号", "名称", "规格", "单位", "数量"])
                self.assertEqual(len(summary), 3)
                self.assertEqual(summary[1][0], "1")
                self.assertEqual(summary[1][1], "风管(镀锌钢板)")
                self.assertEqual(summary[1][4], "21.272")
                self.assertEqual(summary[2][2], "新风系统 500×200<&>")
                self.assertEqual(summary[2][4], "9.5")
                self.assertEqual(summary[2][8], "是")
                self.assertEqual(float(summary[2][9]), 8.0)
                self.assertEqual(summary[2][10], "现场复核")
                evidence = sheet_rows(z, "xl/worksheets/sheet2.xml")
                self.assertEqual(evidence[0], ["序号", "名称", "规格", "源对象句柄", "数量"])
                self.assertEqual([r[3] for r in evidence[1:]], ["A1", "A2", "B1"])
                self.assertEqual([r[0] for r in evidence[1:]], ["1", "1", "2"])
                info = sheet_rows(z, "xl/worksheets/sheet3.xml")
                flat = "\n".join("|".join(r) for r in info)
                self.assertIn("暖通样本.dwg", flat)
                self.assertIn("通风", flat)
                self.assertIn("仅统计模型空间", flat)
                self.assertIn("未录入保温厚度<不>", flat)
                self.assertIn("2026-12-16T10:00:00", flat)

    def test_export_openpyxl_readable(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl not installed")
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "openpyxl_check.xlsx")
            resp = call_service({"id": 1, "method": "export.xlsx", "params": self._payload(path)})
            self.assertTrue(resp["ok"], resp)
            wb = openpyxl.load_workbook(path)
            self.assertEqual(wb.sheetnames, ["汇总", "证据", "说明"])
            ws = wb["汇总"]
            self.assertEqual(ws["A1"].value, "序号")
            self.assertEqual(ws["B2"].value, "风管(镀锌钢板)")
            self.assertEqual(ws["E2"].value, 21.272)
            self.assertEqual(ws["I3"].value, "是")
            self.assertEqual(ws["K3"].value, "现场复核")
            self.assertEqual(ws.freeze_panes, "B2")
            self.assertTrue(ws["A1"].font.bold)
            ws_ev = wb["证据"]
            self.assertEqual(ws_ev.max_row, 4)

    def test_export_errors(self):
        resp = call_service({"id": 1, "method": "export.xlsx", "params": {}})
        self.assertFalse(resp["ok"])
        self.assertIn("missing", resp["error"])

    def test_export_empty_rows_and_control_chars(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "sub", "empty.xlsx")
            payload = self._payload(path)
            payload["result"] = {"rows": [], "notes": []}
            payload["discipline"] = "plumb_t3"
            resp = call_service({"id": 1, "method": "export.xlsx", "params": payload})
            self.assertTrue(resp["ok"], resp)
            with zipfile.ZipFile(path) as z:
                summary = sheet_rows(z, "xl/worksheets/sheet1.xml")
                self.assertEqual(len(summary), 1)
                info = sheet_rows(z, "xl/worksheets/sheet3.xml")
                flat = "\n".join("|".join(r) for r in info)
                self.assertIn("给排水(t3导出图)", flat)
                self.assertIn("无", flat)
            # 控制字符清理
            path2 = os.path.join(td, "ctrl.xlsx")
            payload = self._payload(path2)
            payload["result"]["rows"][0]["detail"] = "a\x00b\x07c"
            resp = call_service({"id": 1, "method": "export.xlsx", "params": payload})
            self.assertTrue(resp["ok"], resp)
            with zipfile.ZipFile(path2) as z:
                summary = sheet_rows(z, "xl/worksheets/sheet1.xml")
                self.assertEqual(summary[1][7], "abc")


if __name__ == "__main__":
    unittest.main(verbosity=2)
