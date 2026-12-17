# -*- coding: utf-8 -*-
"""纯标准库 xlsx 导出：把算量结果(applied)写成 汇总 / 证据 / 说明 三个工作表。

不依赖 openpyxl 或任何第三方库；使用 inlineStr 避免 sharedStrings 复杂度。
"""
import datetime
import os
import zipfile
from xml.sax.saxutils import escape

DISCIPLINE_LABELS = {
    "tray": "桥架",
    "duct": "通风",
    "elec": "电气",
    "plumb_t3": "给排水(t3导出图)",
    "plumb": "给排水",
}

BAD_XML_CHARS = set(range(0x00, 0x08)) | {0x0B, 0x0C} | set(range(0x0E, 0x20))


def label_for(discipline):
    return DISCIPLINE_LABELS.get(discipline, "给排水")


def _clean_text(s):
    if s is None:
        return ""
    if not isinstance(s, str):
        s = str(s)
    return "".join(ch for ch in s if ord(ch) not in BAD_XML_CHARS)


def _col_name(idx):
    """1-based column index -> A, B, ..., AA"""
    name = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        name = chr(65 + rem) + name
    return name


def _cell_xml(ref, value, style=0):
    style_attr = ' s="%d"' % style if style else ""
    if value is None:
        return '<c r="%s"%s/>' % (ref, style_attr)
    if isinstance(value, bool):
        return '<c r="%s" t="b"%s><v>%d</v></c>' % (ref, style_attr, 1 if value else 0)
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value != value:
            value = 0
        return '<c r="%s"%s><v>%s</v></c>' % (ref, style_attr, repr(value) if isinstance(value, float) else str(value))
    text = escape(_clean_text(value))
    return '<c r="%s" t="inlineStr"%s><is><t xml:space="preserve">%s</t></is></c>' % (ref, style_attr, text)


def _num_or_text(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        s = v.strip()
        if s:
            try:
                f = float(s)
                if f == f and abs(f) != float("inf"):
                    return f
            except ValueError:
                pass
    return v


def _sheet_xml(rows, col_widths=None, freeze_rows=0, freeze_cols=0, merges=None):
    """rows: list of list of cell values (None = empty). 第一行为表头(style=1)。"""
    max_cols = 0
    for r in rows:
        if len(r) > max_cols:
            max_cols = len(r)
    parts = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
    if freeze_rows or freeze_cols:
        tl_cell = "%s%d" % (_col_name(freeze_cols + 1), freeze_rows + 1)
        active_pane = "bottomRight" if (freeze_rows and freeze_cols) else ("bottomLeft" if freeze_rows else "topRight")
        pane_attrs = []
        if freeze_cols:
            pane_attrs.append('xSplit="%d"' % freeze_cols)
        if freeze_rows:
            pane_attrs.append('ySplit="%d"' % freeze_rows)
        parts.append('<sheetViews><sheetView workbookViewId="0"><pane %s topLeftCell="%s" activePane="%s" state="frozen"/></sheetView></sheetViews>'
                     % (" ".join(pane_attrs), tl_cell, active_pane))
    else:
        parts.append('<sheetViews><sheetView workbookViewId="0"/></sheetViews>')
    parts.append('<sheetFormatPr defaultRowHeight="16.5"/>')
    if col_widths:
        parts.append("<cols>")
        for i, w in enumerate(col_widths, start=1):
            if w and w > 0:
                parts.append('<col min="%d" max="%d" width="%.1f" customWidth="1"/>' % (i, i, float(w)))
        parts.append("</cols>")
    parts.append("<sheetData>")
    for r_idx, row in enumerate(rows, start=1):
        if not row:
            parts.append('<row r="%d"/>' % r_idx)
            continue
        cells = []
        for c_idx, val in enumerate(row, start=1):
            if val is None:
                continue
            style = 1 if r_idx == 1 else 0
            cells.append(_cell_xml("%s%d" % (_col_name(c_idx), r_idx), val, style))
        ht = ' ht="20" customHeight="1"' if r_idx == 1 else ""
        parts.append('<row r="%d"%s>%s</row>' % (r_idx, ht, "".join(cells)))
    parts.append("</sheetData>")
    if merges:
        parts.append('<mergeCells count="%d">' % len(merges))
        for m in merges:
            parts.append('<mergeCell ref="%s"/>' % m)
        parts.append("</mergeCells>")
    parts.append("</worksheet>")
    return "".join(parts)


def _row_text(row, key):
    if not isinstance(row, dict):
        return ""
    v = row.get(key)
    if v is None:
        return ""
    return v if isinstance(v, str) else str(v)


def build_sheets(payload):
    discipline = payload.get("discipline") or ""
    drawing = payload.get("drawing") or ""
    calc_time = payload.get("time") or ""
    exported_at = payload.get("exportedAt") or datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    overrides = int(payload.get("overrides") or 0)
    result = payload.get("result") or {}
    rows = result.get("rows") or []
    notes = result.get("notes") or []

    header = ["序号", "名称", "规格", "单位", "数量", "计算口径", "依据条数", "明细", "人工改判", "原计算值", "改判原因"]
    summary = [header]
    evidence = [["序号", "名称", "规格", "源对象句柄", "数量"]]
    evidence_rows = 0
    for i, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            continue
        overridden = bool(row.get("overridden"))
        summary.append([
            i,
            _row_text(row, "name"),
            _row_text(row, "spec"),
            _row_text(row, "unit"),
            _num_or_text(row.get("qty")),
            _row_text(row, "rule"),
            _num_or_text(row.get("sourceCount")),
            _row_text(row, "detail"),
            "是" if overridden else "",
            _num_or_text(row.get("computedQty")) if overridden else "",
            _row_text(row, "overrideReason") if overridden else "",
        ])
        handles = row.get("handles") or []
        if isinstance(handles, list):
            for h in handles:
                if h is None or h == "":
                    continue
                evidence.append([i, _row_text(row, "name"), _row_text(row, "spec"), str(h), _num_or_text(row.get("qty"))])
                evidence_rows += 1

    info = [
        ["项目", "内容"],
        ["图纸", drawing],
        ["专业", label_for(discipline)],
        ["算量时间", calc_time],
        ["导出时间", exported_at],
        ["结果行数", len(rows)],
        ["证据条数", evidence_rows],
        ["人工改判行数", overrides],
        ["导出文件", payload.get("fileName") or ""],
        [],
        ["算量备注", ""],
    ]
    if notes:
        for n in notes:
            info.append(["", _clean_text(n)])
    else:
        info.append(["", "无"])
    return [
        ("汇总", summary, [6, 20, 24, 6, 12, 52, 10, 60, 10, 12, 24], 1, 1, None),
        ("证据", evidence, [6, 20, 24, 14, 12], 1, 0, None),
        ("说明", info, [16, 80], 1, 0, None),
    ]


STYLES_XML = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="2">'
    '<font><sz val="11"/><name val="宋体"/></font>'
    '<font><b/><sz val="11"/><name val="宋体"/></font>'
    '</fonts>'
    '<fills count="3">'
    '<fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FFD9E1F2"/><bgColor indexed="64"/></patternFill></fill>'
    '</fills>'
    '<borders count="2">'
    '<border><left/><right/><top/><bottom/><diagonal/></border>'
    '<border><left style="thin"><color rgb="FFBFBFBF"/></left><right style="thin"><color rgb="FFBFBFBF"/></right>'
    '<top style="thin"><color rgb="FFBFBFBF"/></top><bottom style="thin"><color rgb="FFBFBFBF"/></bottom><diagonal/></border>'
    '</borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="2">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf>'
    '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
    '<alignment horizontal="center" vertical="center" wrapText="1"/></xf>'
    '</cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '</styleSheet>'
)


def export_workbook(path, payload):
    sheets = build_sheets(payload)
    sheet_xmls = []
    for (name, rows, widths, freeze_rows, freeze_cols, merges) in sheets:
        sheet_xmls.append(_sheet_xml(rows, widths, freeze_rows, freeze_cols, merges))

    n = len(sheets)
    content_types = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
                     '<Default Extension="xml" ContentType="application/xml"/>',
                     '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
                     '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>']
    for i in range(1, n + 1):
        content_types.append('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i)
    content_types.append("</Types>")

    root_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                 '</Relationships>')

    wb = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
          '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
          "<sheets>"]
    wb_rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">']
    for i, (name, *_rest) in enumerate(sheets, start=1):
        wb.append('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(_clean_text(name)), i, i))
        wb_rels.append('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, i))
    wb.append("</sheets></workbook>")
    wb_rels.append('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>' % (n + 1))
    wb_rels.append("</Relationships>")

    parent = os.path.dirname(os.path.abspath(path))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "".join(content_types))
        z.writestr("_rels/.rels", root_rels)
        z.writestr("xl/workbook.xml", "".join(wb))
        z.writestr("xl/_rels/workbook.xml.rels", "".join(wb_rels))
        z.writestr("xl/styles.xml", STYLES_XML)
        for i, xml in enumerate(sheet_xmls, start=1):
            z.writestr("xl/worksheets/sheet%d.xml" % i, xml)
    os.replace(tmp, path)
    return path
