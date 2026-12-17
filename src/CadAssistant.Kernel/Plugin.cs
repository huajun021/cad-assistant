using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.Runtime;

namespace CadAssistant.Kernel;

public class Plugin : IExtensionApplication
{
    public void Initialize()
    {
        try { RibbonUI.Initialize(); } catch { }
        try
        {
            var doc = Application.DocumentManager.MdiActiveDocument;
            if (doc != null)
            {
                doc.SendStringToExecute("(load \"" + Measure.LispPath() + "\") ", true, false, false);
                doc.Editor.WriteMessage("\n[CAD智能助手] 已加载。算量命令: CADZNS_TRAY(桥架) / CADZNS_DUCT(风管) / CADZNS_PLUMB(给排水) / CADZNS_ELEC(电气)；结果面板: CADZNS_PANEL；改判/证据: CADZNS_OVERRIDE / CADZNS_EVIDENCE；配置: CADZNS_INSUL / CADZNS_MAP / CADZNS_CONFIG；导出: CADZNS_EXPORT(Excel)；帮助: CADZNS_HELP");
            }
        }
        catch { }
    }

    public void Terminate()
    {
        try { RibbonUI.Dispose(); } catch { }
    }

    [CommandMethod("CADZNS_TRAY")]
    public void TrayCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        KLog.Init();
        try
        {
            KLog.W("1 scan");
            var refs = Scan.ScanTrayEntities();
            KLog.W("1 scan done refs=" + refs.Count);
            if (refs.Count == 0)
            {
                ed.WriteMessage("\n[CAD智能助手] 未找到天正桥架对象(TCH_CABLETRY / TCH_EFITTING)。");
                return;
            }
            KLog.W("2 measure");
            Dictionary<string, double> lens;
            bool managedCurveOk = refs.Any(r => r.HasCurveLen && r.CurveLen > 0);
            if (managedCurveOk)
            {
                lens = new Dictionary<string, double>();
                foreach (var r in refs) if (r.HasCurveLen) lens[r.Handle] = r.CurveLen;
                KLog.W("2 managed curve len ok: " + lens.Count);
            }
            else
            {
                lens = Measure.MeasureLengths(refs, ed);
                KLog.W("2 lisp measure done lens=" + lens.Count);
            }
            KLog.W("3 com");
            object comDoc = ComBridge.GetActiveDocument();
            KLog.W("3 com doc=" + (comDoc != null));
            var items = new List<TrayItem>();
            int noLen = 0;
            foreach (var r in refs)
            {
                var it = ComBridge.ReadTray(comDoc, r);
                if (lens.TryGetValue(r.Handle, out var L)) it.length = L;
                if (it.length <= 0) noLen++;
                items.Add(it);
            }
            KLog.W("3 com items=" + items.Count + " noLen=" + noLen);
            KLog.W("4 service");
            var rawResult = ServiceClient.CallTray(items);
            KLog.W("4 service done");
            var saved = ResultStore.SaveAndReport(doc, "tray", rawResult);
            var result = saved.Result;
            string csvPath = saved.CsvPath;
            KLog.W("5 csv " + csvPath + " tagged=" + saved.Tagged + " ov=" + saved.OverridesApplied);
            ed.WriteMessage("\n[CAD智能助手] 桥架算量完成: 天正桥架对象 " + items.Count + " 个（直段+管件合并, 口径: 不扣弯通三通四通）");
            if (noLen > 0)
                ed.WriteMessage("\n[CAD智能助手] 注意: " + noLen + " 个对象未取到曲线长度");
            if (result.TryGetProperty("rows", out var rows))
            {
                foreach (var row in rows.EnumerateArray())
                    ed.WriteMessage("\n  " + Report.GetTextPublic(row, "spec") + " : " + RowQtyText(row) + " " + Report.GetTextPublic(row, "unit"));
            }
            if (result.TryGetProperty("notes", out var notes))
            {
                foreach (var n in notes.EnumerateArray())
                    ed.WriteMessage("\n  [备注] " + n.ToString());
            }
            PrintSaveInfo(ed, saved);
            ed.WriteMessage("\n[CAD智能助手] 成果表: " + csvPath);
        }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            ed.WriteMessage("\n[CAD智能助手] 错误: " + ex.Message);
            ed.WriteMessage("\n  " + (ex.StackTrace ?? "").Split('\n')[0].Trim());
            if (ex.InnerException != null) ed.WriteMessage("\n  内层: " + ex.InnerException.Message);
        }
    }

    [CommandMethod("CADZNS_DUCT")]
    public void DuctCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        KLog.Init();
        try
        {
            KLog.W("1 scan hvac");
            var refs = Scan.ScanHvacEntities();
            KLog.W("1 scan done refs=" + refs.Count);
            if (refs.Count == 0)
            {
                ed.WriteMessage("\n[CAD智能助手] 未找到天正风管对象(TCH_DBHVACDUCT / TCH_DBHFITTING / TCH_DBHEQUIPMENT)。");
                return;
            }
            KLog.W("2 com");
            object comDoc = ComBridge.GetActiveDocument();
            var items = new List<HvacItem>();
            foreach (var r in refs) items.Add(ComBridge.ReadHvac(comDoc, r));
            int noLen = 0;
            foreach (var it in items) if (it.kind == "duct" && it.length <= 0) noLen++;
            KLog.W("2 com items=" + items.Count + " noDuctLen=" + noLen);
            KLog.W("3 service");
            var rawResult = ServiceClient.CallDuct(items);
            KLog.W("3 service done");
            var saved = ResultStore.SaveAndReport(doc, "duct", rawResult);
            var result = saved.Result;
            string csvPath = saved.CsvPath;
            KLog.W("4 csv " + csvPath + " tagged=" + saved.Tagged + " ov=" + saved.OverridesApplied);
            ed.WriteMessage("\n[CAD智能助手] 风管算量完成: 对象 " + items.Count + " 个");
            if (noLen > 0) ed.WriteMessage("\n[CAD智能助手] 注意: " + noLen + " 只风管未取到曲线长度");
            if (result.TryGetProperty("rows", out var rows))
            {
                foreach (var row in rows.EnumerateArray())
                    ed.WriteMessage("\n  " + Report.GetTextPublic(row, "name") + " " + Report.GetTextPublic(row, "spec") + " : " + RowQtyText(row) + " " + Report.GetTextPublic(row, "unit"));
            }
            if (result.TryGetProperty("notes", out var notes))
            {
                foreach (var n in notes.EnumerateArray())
                    ed.WriteMessage("\n  [备注] " + n.ToString());
            }
            PrintSaveInfo(ed, saved);
            ed.WriteMessage("\n[CAD智能助手] 成果表: " + csvPath);
        }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            ed.WriteMessage("\n[CAD智能助手] 错误: " + ex.Message);
            ed.WriteMessage("\n  " + (ex.StackTrace ?? "").Split('\n')[0].Trim());
            if (ex.InnerException != null) ed.WriteMessage("\n  内层: " + ex.InnerException.Message);
        }
    }

    [CommandMethod("CADZNS_PLUMB")]
    public void PlumbCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        KLog.Init();
        try
        {
            KLog.W("1 scan plumb");
            var refs = Scan.ScanPlumbEntities();
            KLog.W("1 scan done refs=" + refs.Count);
            if (refs.Count == 0)
            {
                KLog.W("1b t3 scan");
                var t3 = Scan.ScanT3Plumb();
                KLog.W("1b t3 done items=" + t3.Count);
                int nPipe = 0, nText = 0, nIns = 0;
                foreach (var it in t3)
                {
                    if (it.kind == "wpipe") nPipe++;
                    else if (it.kind == "wtext") nText++;
                    else if (it.kind == "winsert") nIns++;
                }
                if (t3.Count == 0 || nPipe == 0)
                {
                    ed.WriteMessage("\n[CAD智能助手] 未找到天正给排水原生对象，也未找到 t3 导出图管线图层(WP_<系统> 等)。");
                    return;
                }
                KLog.W("2 t3 service pipe=" + nPipe + " text=" + nText + " insert=" + nIns);
                var t3raw = ServiceClient.CallPlumbT3(t3);
                KLog.W("2 t3 service done");
                var t3saved = ResultStore.SaveAndReport(doc, "plumb_t3", t3raw);
                var t3result = t3saved.Result;
                string t3csv = t3saved.CsvPath;
                KLog.W("3 csv " + t3csv + " tagged=" + t3saved.Tagged + " ov=" + t3saved.OverridesApplied);
                ed.WriteMessage("\n[CAD智能助手] 给排水算量完成(t3导出图: 图层+文字识别): 管线图元 " + nPipe + " / 管径标注 " + nText + " / 块图元 " + nIns);
                if (t3result.TryGetProperty("rows", out var t3rows))
                {
                    foreach (var row in t3rows.EnumerateArray())
                        ed.WriteMessage("\n  " + Report.GetTextPublic(row, "name") + " " + Report.GetTextPublic(row, "spec") + " : " + RowQtyText(row) + " " + Report.GetTextPublic(row, "unit"));
                }
                if (t3result.TryGetProperty("notes", out var t3notes))
                {
                    foreach (var n in t3notes.EnumerateArray())
                        ed.WriteMessage("\n  [备注] " + n.ToString());
                }
                PrintSaveInfo(ed, t3saved);
                ed.WriteMessage("\n[CAD智能助手] 成果表: " + t3csv);
                return;
            }
            KLog.W("2 lisp attr dump");
            var attrs = PlumbProbe.TryReadAttributes();
            if (attrs == null)
            {
                PlumbProbe.QueueDump(doc, ed);
                KLog.W("2 attr dump queued");
                return;
            }
            KLog.W("2 attr dump done attrs=" + attrs.Count);
            var blockNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var a in attrs.Values) if (!string.IsNullOrWhiteSpace(a.Block)) blockNames.Add(a.Block.Trim());
            var attdefs = Scan.ReadBlockAttDefs(blockNames);
            KLog.W("2b block attdefs=" + attdefs.Count + " of blocks=" + blockNames.Count);
            KLog.W("3 com");
            object comDoc = ComBridge.GetActiveDocument();
            var items = new List<PlumbItem>();
            int noAttr = 0;
            int noLen = 0;
            foreach (var r in refs)
            {
                PlumbAttr a;
                attrs.TryGetValue(r.Handle, out a);
                if (a == null) noAttr++;
                var it = ComBridge.ReadPlumb(comDoc, r, a, attdefs);
                if (it.kind == "pipe" && it.length <= 0) noLen++;
                items.Add(it);
            }
            KLog.W("3 com items=" + items.Count + " noAttr=" + noAttr + " noLen=" + noLen);
            KLog.W("4 service");
            var rawResult = ServiceClient.CallPlumb(items);
            KLog.W("4 service done");
            var saved = ResultStore.SaveAndReport(doc, "plumb", rawResult);
            var result = saved.Result;
            string csvPath = saved.CsvPath;
            KLog.W("5 csv " + csvPath + " tagged=" + saved.Tagged + " ov=" + saved.OverridesApplied);
            ed.WriteMessage("\n[CAD智能助手] 给排水算量完成: 天正原生对象 " + items.Count + " 个");
            if (noAttr > 0) ed.WriteMessage("\n[CAD智能助手] 注意: " + noAttr + " 个对象未取到 entget 属性(已按 COM 可用字段处理)");
            if (noLen > 0) ed.WriteMessage("\n[CAD智能助手] 注意: " + noLen + " 根管道长度为 0");
            if (result.TryGetProperty("rows", out var rows))
            {
                foreach (var row in rows.EnumerateArray())
                    ed.WriteMessage("\n  " + Report.GetTextPublic(row, "name") + " " + Report.GetTextPublic(row, "spec") + " : " + RowQtyText(row) + " " + Report.GetTextPublic(row, "unit"));
            }
            if (result.TryGetProperty("notes", out var notes))
            {
                foreach (var n in notes.EnumerateArray())
                    ed.WriteMessage("\n  [备注] " + n.ToString());
            }
            PrintSaveInfo(ed, saved);
            ed.WriteMessage("\n[CAD智能助手] 成果表: " + csvPath);
        }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            ed.WriteMessage("\n[CAD智能助手] 错误: " + ex.Message);
            ed.WriteMessage("\n  " + (ex.StackTrace ?? "").Split('\n')[0].Trim());
            if (ex.InnerException != null) ed.WriteMessage("\n  内层: " + ex.InnerException.Message);
        }
    }

    [CommandMethod("CADZNS_ELEC")]
    public void ElecCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        KLog.Init();
        try
        {
            KLog.W("1 scan elec");
            var items = Scan.ScanElec();
            int nWire = 0, nDev = 0, nOther = 0;
            foreach (var it in items)
            {
                if (it.kind == "wire") nWire++;
                else if (it.kind == "device") nDev++;
                else nOther++;
            }
            KLog.W("1 scan done wire=" + nWire + " device=" + nDev + " other=" + nOther);
            if (items.Count == 0)
            {
                ed.WriteMessage("\n[CAD智能助手] 未找到电气配线图层(WIRE-* / *导线*)或设备块图层(EQUIP-*)。");
                return;
            }
            KLog.W("2 service");
            var raw = ServiceClient.CallElec(items);
            KLog.W("2 service done");
            var saved = ResultStore.SaveAndReport(doc, "elec", raw);
            var result = saved.Result;
            KLog.W("3 csv " + saved.CsvPath + " tagged=" + saved.Tagged + " ov=" + saved.OverridesApplied);
            ed.WriteMessage("\n[CAD智能助手] 电气算量完成(图层/块识别): 配线图元 " + nWire + " / 设备图元 " + nDev + " / 其他(防雷接地/支架/配电箱柜/配管) " + nOther);
            if (result.TryGetProperty("rows", out var rows))
            {
                foreach (var row in rows.EnumerateArray())
                    ed.WriteMessage("\n  " + Report.GetTextPublic(row, "name") + " " + Report.GetTextPublic(row, "spec") + " : " + RowQtyText(row) + " " + Report.GetTextPublic(row, "unit"));
            }
            if (result.TryGetProperty("notes", out var notes))
            {
                foreach (var n in notes.EnumerateArray())
                    ed.WriteMessage("\n  [备注] " + n.ToString());
            }
            PrintSaveInfo(ed, saved);
            ed.WriteMessage("\n[CAD智能助手] 成果表: " + saved.CsvPath);
        }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            ed.WriteMessage("\n[CAD智能助手] 错误: " + ex.Message);
            ed.WriteMessage("\n  " + (ex.StackTrace ?? "").Split('\n')[0].Trim());
            if (ex.InnerException != null) ed.WriteMessage("\n  内层: " + ex.InnerException.Message);
        }
    }

    private static string RowQtyText(JsonElement row)
    {
        string q = Report.GetTextPublic(row, "qty");
        if (row.TryGetProperty("overridden", out var o) && o.ValueKind == JsonValueKind.True)
            q += " (人工改判 原" + Report.GetTextPublic(row, "computedQty") + ")";
        return q;
    }

    private static void PrintSaveInfo(Editor ed, SaveOutcome saved)
    {
        if (saved.OverridesApplied > 0)
            ed.WriteMessage("\n[CAD智能助手] 已应用人工改判 " + saved.OverridesApplied + " 行（可用 CADZNS_OVERRIDE 修改）");
        if (saved.Tagged > 0)
            ed.WriteMessage("\n[CAD智能助手] 已用 XData(" + ResultStore.AppName + ") 标记源对象 " + saved.Tagged + " 个");
        ed.WriteMessage("\n[CAD智能助手] 证据/结果 JSON: " + saved.JsonPath);
        try { PaletteManager.RefreshIfVisible(); } catch { }
    }

    private static string DisciplineLabel(string d)
    {
        if (d == "tray") return "桥架";
        if (d == "duct") return "通风";
        if (d == "elec") return "电气";
        if (d == "plumb_t3") return "给排水(t3导出图)";
        return "给排水";
    }

    private static bool TryPrintLatestRows(Editor ed, LatestState state, bool withSourceCount)
    {
        if (state == null || state.Applied["rows"] is not JsonArray rows || rows.Count == 0) return false;
        ed.WriteMessage("\n[CAD智能助手] 最近一次算量: " + DisciplineLabel(state.Discipline) + " (" + state.Time + ")，共 " + rows.Count + " 行");
        int idx = 0;
        foreach (var node in rows)
        {
            idx++;
            if (node is not JsonObject row) continue;
            string line = "\n  [" + idx + "] " + RowText(row, "name") + " " + RowText(row, "spec") + " : "
                + RowText(row, "qty") + " " + RowText(row, "unit");
            if (withSourceCount) line += " (依据" + RowText(row, "sourceCount") + "条)";
            if (row["overridden"] is JsonValue ov && ov.TryGetValue<bool>(out var ovb) && ovb)
                line += " [已改判 原" + RowText(row, "computedQty") + "]";
            ed.WriteMessage(line);
        }
        return true;
    }

    private static string RowText(JsonObject row, string key)
    {
        var n = row?[key];
        if (n == null) return "";
        if (n is JsonValue v && v.TryGetValue<string>(out var s)) return s ?? "";
        return n.ToString();
    }

    [CommandMethod("CADZNS_PANEL")]
    public void PanelCommand()
    {
        try { PaletteManager.Show(); }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            try { Application.DocumentManager.MdiActiveDocument?.Editor.WriteMessage("\n[CAD智能助手] 错误: " + ex.Message); } catch { }
        }
    }

    [CommandMethod("CADZNS_OVERRIDE")]
    public void OverrideCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        try
        {
            var state = ResultStore.LoadLatest(doc);
            if (!TryPrintLatestRows(ed, state, false))
            {
                ed.WriteMessage("\n[CAD智能助手] 尚未保存算量结果，请先运行 CADZNS_TRAY / CADZNS_DUCT / CADZNS_PLUMB。");
                return;
            }
            string idxStr = AskString(ed, "\n请输入要人工改判的行号（回车取消）: ");
            if (string.IsNullOrEmpty(idxStr)) return;
            var rows = state.Applied["rows"] as JsonArray;
            if (!int.TryParse(idxStr, out int no) || no < 1 || no > rows.Count)
            {
                ed.WriteMessage("\n[CAD智能助手] 行号无效。");
                return;
            }
            var row = rows[no - 1] as JsonObject;
            ed.WriteMessage("\n选中: " + RowText(row, "name") + " " + RowText(row, "spec")
                + " 当前数量=" + RowText(row, "qty") + " " + RowText(row, "unit"));
            string qtyStr = AskString(ed, "\n新数量（回车=取消该行人工改判）: ");
            if (qtyStr == null) return;
            double? qty = null;
            if (qtyStr != "")
            {
                if (!double.TryParse(qtyStr, NumberStyles.Float, CultureInfo.InvariantCulture, out double qv) || qv < 0)
                {
                    ed.WriteMessage("\n[CAD智能助手] 数量必须是 >=0 的数字。");
                    return;
                }
                qty = qv;
            }
            string reason = "";
            if (qty.HasValue)
            {
                reason = AskString(ed, "\n改判原因（可空）: ");
                if (reason == null) return;
            }
            ResultStore.SetOverride(doc, state, no, qty, reason);
            if (qty.HasValue)
                ed.WriteMessage("\n[CAD智能助手] 已保存人工改判: 第" + no + "行 新数量=" + qty.Value.ToString(CultureInfo.InvariantCulture));
            else
                ed.WriteMessage("\n[CAD智能助手] 已取消第" + no + "行人工改判");
            ed.WriteMessage("\n[CAD智能助手] 成果表已更新: " + ResultStore.CsvPathFor(doc, state.Discipline));
        }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            ed.WriteMessage("\n[CAD智能助手] 错误: " + ex.Message);
        }
    }

    [CommandMethod("CADZNS_EVIDENCE")]
    public void EvidenceCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        try
        {
            var state = ResultStore.LoadLatest(doc);
            if (!TryPrintLatestRows(ed, state, true))
            {
                ed.WriteMessage("\n[CAD智能助手] 尚未保存算量结果，请先运行算量命令。");
                return;
            }
            string idxStr = AskString(ed, "\n请输入要定位源对象的行号（回车取消）: ");
            if (string.IsNullOrEmpty(idxStr)) return;
            var rows = state.Applied["rows"] as JsonArray;
            if (!int.TryParse(idxStr, out int no) || no < 1 || no > rows.Count)
            {
                ed.WriteMessage("\n[CAD智能助手] 行号无效。");
                return;
            }
            var row = rows[no - 1] as JsonObject;
            var handles = new List<string>();
            if (row?["handles"] is JsonArray hs)
            {
                foreach (var h in hs)
                {
                    var s = h?.ToString() ?? "";
                    if (s.Length > 0) handles.Add(s);
                }
            }
            if (handles.Count == 0)
            {
                ed.WriteMessage("\n[CAD智能助手] 该行没有句柄证据（旧结果或未记录句柄），请重新运行算量。");
                return;
            }
            string preview = string.Join(",", handles.GetRange(0, Math.Min(20, handles.Count)));
            if (handles.Count > 20) preview += ",...";
            ed.WriteMessage("\n[CAD智能助手] 源对象句柄(" + handles.Count + "): " + preview);
            var ids = new List<ObjectId>();
            foreach (var h in handles)
            {
                try
                {
                    if (doc.Database.TryGetObjectId(new Handle(Convert.ToInt64(h, 16)), out ObjectId id)) ids.Add(id);
                }
                catch { }
            }
            if (ids.Count > 0)
            {
                ed.SetImpliedSelection(ids.ToArray());
                ed.WriteMessage("\n[CAD智能助手] 已在图中选中 " + ids.Count + " 个源对象");
            }
            else
            {
                ed.WriteMessage("\n[CAD智能助手] 未找到对应对象（可能已被删除或句柄失效）。");
            }
        }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            ed.WriteMessage("\n[CAD智能助手] 错误: " + ex.Message);
        }
    }

    [CommandMethod("CADZNS_EXPORT")]
    public void ExportCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        KLog.Init();
        try
        {
            var state = ResultStore.LoadLatest(doc);
            if (state == null || state.Applied["rows"] is not JsonArray rows || rows.Count == 0)
            {
                ed.WriteMessage("\n[CAD智能助手] 尚未保存算量结果，请先运行 CADZNS_TRAY / CADZNS_DUCT / CADZNS_PLUMB / CADZNS_ELEC。");
                return;
            }
            string xlsxPath = ResultStore.XlsxPathFor(doc, state.Discipline);
            string dwg = string.IsNullOrEmpty(doc.Database.Filename) ? doc.Name : Path.GetFileName(doc.Database.Filename);
            var res = ServiceClient.CallExport(new Dictionary<string, object>
            {
                ["path"] = xlsxPath,
                ["discipline"] = state.Discipline,
                ["drawing"] = dwg,
                ["time"] = state.Time,
                ["overrides"] = state.OverridesApplied,
                ["fileName"] = Path.GetFileName(xlsxPath),
                ["result"] = state.Applied
            });
            KLog.W("export xlsx " + xlsxPath + " rows=" + rows.Count);
            ed.WriteMessage("\n[CAD智能助手] 已导出 Excel 工程量表(" + DisciplineLabel(state.Discipline) + "): " + xlsxPath);
            ed.WriteMessage("\n  工作表: 汇总 / 证据 / 说明；结果行 " + rows.Count + "，改判 " + state.OverridesApplied + " 行");
        }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            ed.WriteMessage("\n[CAD智能助手] 导出失败: " + ex.Message);
        }
    }

    [CommandMethod("CADZNS_HELP")]
    public void HelpCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        ed.WriteMessage("\n[CAD智能助手] 安装专业算量帮助");
        ed.WriteMessage("\n  算量: CADZNS_TRAY 桥架 / CADZNS_DUCT 风管 / CADZNS_PLUMB 给排水 / CADZNS_ELEC 电气");
        ed.WriteMessage("\n  结果: CADZNS_PANEL 面板 / CADZNS_OVERRIDE 改判 / CADZNS_EVIDENCE 证据定位 / CADZNS_EXPORT 导出Excel");
        ed.WriteMessage("\n  配置: CADZNS_INSUL 保温厚度 / CADZNS_MAP 映射规则 / CADZNS_CONFIG 配置查看");
        ed.WriteMessage("\n  说明: 只统计模型空间，最多三位小数；损耗/措施项目不计；风管保温厚度需录入后出量；电气不含回路归属。");
        string manual = FindManualPath();
        if (!string.IsNullOrEmpty(manual))
        {
            ed.WriteMessage("\n  用户手册: " + manual);
            string ans = AskString(ed, "\n是否用浏览器打开用户手册? [是/否] <是>: ");
            if (ans == null || ans == "" || IsYes(ans))
            {
                try { System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(manual) { UseShellExecute = true }); } catch { }
            }
        }
        else
        {
            ed.WriteMessage("\n  未找到用户手册文件（docs/用户手册.html）。");
        }
    }

    private static string FindManualPath()
    {
        try
        {
            var dllDir = Path.GetDirectoryName(System.Reflection.Assembly.GetExecutingAssembly().Location) ?? "";
            var candidates = new List<string>
            {
                Path.Combine(dllDir, "docs", "用户手册.html"),
                Path.Combine(dllDir, "..", "..", "docs", "用户手册.html"),
                Path.Combine(dllDir, "..", "..", "..", "docs", "用户手册.html")
            };
            foreach (var c in candidates)
            {
                var full = Path.GetFullPath(c);
                if (File.Exists(full)) return full;
            }
        }
        catch { }
        return "";
    }

    private static void PrintInsulRules(Editor ed, JsonElement res)
    {
        if (res.TryGetProperty("configPath", out var cp))
            ed.WriteMessage("\n  配置文件: " + cp);
        int n = 0;
        if (res.TryGetProperty("rules", out var rules))
        {
            foreach (var r in rules.EnumerateArray())
            {
                n++;
                string sys = Report.GetTextPublic(r, "system");
                string spec = Report.GetTextPublic(r, "spec");
                string mat = Report.GetTextPublic(r, "material");
                string th = Report.GetTextPublic(r, "thickness");
                ed.WriteMessage("\n  [" + n + "] 系统=" + (sys == "" ? "*" : sys)
                    + " 规格=" + (spec == "" ? "*" : spec)
                    + " 材质=" + (mat == "" ? "*" : mat)
                    + " 厚度=" + th + "mm");
            }
        }
        if (n == 0) ed.WriteMessage("\n  （当前无风管保温规则）");
    }

    private static string AskString(Editor ed, string msg)
    {
        var opt = new PromptStringOptions(msg) { AllowSpaces = true };
        var res = ed.GetString(opt);
        if (res.Status != PromptStatus.OK) return null;
        return (res.StringResult ?? "").Trim();
    }

    private static bool IsYes(string s)
    {
        if (string.IsNullOrEmpty(s)) return false;
        return s == "是" || s.Equals("y", StringComparison.OrdinalIgnoreCase) || s.Equals("yes", StringComparison.OrdinalIgnoreCase) || s == "1";
    }

    private static string JsonValText(JsonElement v)
    {
        if (v.ValueKind == JsonValueKind.String) return v.GetString() ?? "";
        if (v.ValueKind == JsonValueKind.True) return "是";
        if (v.ValueKind == JsonValueKind.False) return "否";
        return v.ToString();
    }

    private static void PrintRuleSection(Editor ed, string section, JsonElement res)
    {
        int n = 0;
        if (res.TryGetProperty("rules", out var rules) && rules.ValueKind == JsonValueKind.Array)
        {
            foreach (var r in rules.EnumerateArray())
            {
                n++;
                var parts = new List<string>();
                if (r.ValueKind == JsonValueKind.Object)
                    foreach (var p in r.EnumerateObject())
                        parts.Add(p.Name + "=" + JsonValText(p.Value));
                ed.WriteMessage("\n  [" + n + "] " + string.Join(" ", parts));
            }
        }
        if (n == 0) ed.WriteMessage("\n  （当前无规则）");
    }

    private static readonly string[] MapSectionIds =
    {
        "system_names", "pipe_material", "valve_names", "equipment_names", "tray_style_names", "duct_insulation"
    };

    [CommandMethod("CADZNS_MAP")]
    public void MapCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        KLog.Init();
        KLog.W("map start");
        try
        {
            ed.WriteMessage("\n[CAD智能助手] 映射规则配置（规则按列表顺序首个命中，匹配字段支持 * ? 通配；值留空=删除该精确规则）");
            string pick = AskString(ed, "\n选择配置段 [1=system_names 2=pipe_material 3=valve_names 4=equipment_names 5=tray_style_names 6=duct_insulation]: ");
            if (pick == null) return;
            string section;
            if (int.TryParse(pick, out int num) && num >= 1 && num <= MapSectionIds.Length)
                section = MapSectionIds[num - 1];
            else
                section = pick.Trim();
            if (Array.IndexOf(MapSectionIds, section) < 0)
            {
                ed.WriteMessage("\n[CAD智能助手] 未知配置段: " + section);
                return;
            }
            var match = new Dictionary<string, object>();
            var values = new Dictionary<string, object>();
            bool del = false;
            if (section == "system_names")
            {
                string code = AskString(ed, "\n系统代号 code（如 DW，必填）: ");
                if (code == null) return;
                string name = AskString(ed, "\n显示名（如 中水；留空=删除该代号映射）: ");
                if (name == null) return;
                match["code"] = code; values["name"] = name;
            }
            else if (section == "pipe_material")
            {
                string sys = AskString(ed, "\n匹配 系统（如 给水*，可空/通配 *）: "); if (sys == null) return;
                string dnt = AskString(ed, "\n匹配 管径类型 dnType（如 De/DN，可空/通配）: "); if (dnt == null) return;
                string lay = AskString(ed, "\n匹配 图层（如 WP_*，可空/通配）: "); if (lay == null) return;
                string mat = AskString(ed, "\n材质（如 PP-R给水管；材质与连接方式都留空=删除规则）: "); if (mat == null) return;
                string join = AskString(ed, "\n连接方式（如 热熔连接，可空）: "); if (join == null) return;
                match["system"] = sys; match["dnType"] = dnt; match["layer"] = lay;
                values["material"] = mat; values["join"] = join;
            }
            else if (section == "valve_names" || section == "equipment_names")
            {
                string blk = AskString(ed, "\n匹配 图块名 block（如 $VA005_*，可空/通配）: "); if (blk == null) return;
                string lay = AskString(ed, "\n匹配 图层 layer（可空/通配）: "); if (lay == null) return;
                string name = AskString(ed, section == "valve_names"
                    ? "\n阀门名称（留空=删除规则）: "
                    : "\n设备名称（留空=删除规则）: ");
                if (name == null) return;
                match["block"] = blk; match["layer"] = lay; values["name"] = name;
                if (section == "equipment_names")
                {
                    string spec = AskString(ed, "\n规格（可空）: "); if (spec == null) return;
                    string unit = AskString(ed, "\n单位（如 台/套/个，可空）: "); if (unit == null) return;
                    values["spec"] = spec; values["unit"] = unit;
                }
                string ov = AskString(ed, "\n强制覆盖已有非泛称名称? [是/否] <否>: "); if (ov == null) return;
                values["override"] = IsYes(ov);
            }
            else if (section == "tray_style_names")
            {
                string style = AskString(ed, "\n匹配 Style（如 盘式桥架，可空/通配）: "); if (style == null) return;
                string type = AskString(ed, "\n匹配 Type（如 T-*，可空/通配）: "); if (type == null) return;
                string name = AskString(ed, "\n国标型式（槽式桥架/托盘式桥架/梯式桥架；留空=删除规则）: "); if (name == null) return;
                match["style"] = style; match["type"] = type; values["name"] = name;
            }
            else if (section == "duct_insulation")
            {
                string sys = AskString(ed, "\n匹配 风管系统（如 新风系统，可空/通配）: "); if (sys == null) return;
                string spec = AskString(ed, "\n匹配 风管规格（如 500×200，可空/通配）: "); if (spec == null) return;
                string mat = AskString(ed, "\n匹配 材质（可空/通配）: "); if (mat == null) return;
                string thStr = AskString(ed, "\n保温厚度 mm（0=删除该规则）: "); if (thStr == null) return;
                double thick;
                if (!double.TryParse(thStr, NumberStyles.Float, CultureInfo.InvariantCulture, out thick) || thick < 0)
                {
                    ed.WriteMessage("\n[CAD智能助手] 保温厚度必须是 >=0 的数字（单位 mm）。");
                    return;
                }
                match["system"] = sys; match["spec"] = spec; match["material"] = mat;
                values["thickness"] = thick;
                del = thick <= 0;
            }
            var res = ServiceClient.CallConfig("config.rule.set", new Dictionary<string, object>
            {
                ["section"] = section, ["match"] = match, ["values"] = values, ["delete"] = del
            });
            ed.WriteMessage("\n[CAD智能助手] 已保存配置段 " + section + "（删除=" + (del ? "是" : "否") + "）");
            KLog.W("map saved section=" + section + " delete=" + del);
            if (res.TryGetProperty("configPath", out var cp))
                ed.WriteMessage("\n  配置文件: " + JsonValText(cp));
            PrintRuleSection(ed, section, res);
            ed.WriteMessage("\n[CAD智能助手] 重新运行对应算量命令后生效。");
        }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            ed.WriteMessage("\n[CAD智能助手] 错误: " + ex.Message);
        }
    }

    [CommandMethod("CADZNS_INSUL")]
    public void InsulCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        try
        {
            ed.WriteMessage("\n[CAD智能助手] 录入风管保温厚度（按系统/规格匹配，列表首个命中生效）");
            string sys = AskString(ed, "\n风管系统名（如 新风系统，回车=任意系统）: ");
            if (sys == null) return;
            string spec = AskString(ed, "\n风管规格 宽×高（如 500×200，回车=任意规格）: ");
            if (spec == null) return;
            if (sys == "" && spec == "")
            {
                ed.WriteMessage("\n[CAD智能助手] 系统与规格不能同时为空，请至少填写一项（通配可输入 *）。");
                return;
            }
            string thStr = AskString(ed, "\n保温厚度 mm（0=删除该规则）: ");
            if (thStr == null) return;
            double thick;
            if (!double.TryParse(thStr, NumberStyles.Float, CultureInfo.InvariantCulture, out thick) || thick < 0)
            {
                ed.WriteMessage("\n[CAD智能助手] 保温厚度必须是 >=0 的数字（单位 mm）。");
                return;
            }
            var res = ServiceClient.CallConfig("config.duct_insulation.set", new Dictionary<string, object>
            {
                ["system"] = sys,
                ["spec"] = spec,
                ["material"] = "",
                ["thickness"] = thick
            });
            if (thick > 0)
                ed.WriteMessage("\n[CAD智能助手] 已保存风管保温规则: 系统=" + (sys == "" ? "*" : sys)
                    + " 规格=" + (spec == "" ? "*" : spec) + " 厚度=" + thick.ToString(CultureInfo.InvariantCulture) + "mm");
            else
                ed.WriteMessage("\n[CAD智能助手] 已删除匹配的风管保温规则: 系统=" + (sys == "" ? "*" : sys)
                    + " 规格=" + (spec == "" ? "*" : spec));
            PrintInsulRules(ed, res);
            ed.WriteMessage("\n[CAD智能助手] 下次运行 CADZNS_DUCT 时按新规则输出风管保温量。");
        }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            ed.WriteMessage("\n[CAD智能助手] 错误: " + ex.Message);
        }
    }

    [CommandMethod("CADZNS_CONFIG")]
    public void ConfigCommand()
    {
        var doc = Application.DocumentManager.MdiActiveDocument;
        var ed = doc.Editor;
        try
        {
            var res = ServiceClient.CallConfig("config.rules.list", new Dictionary<string, object>());
            ed.WriteMessage("\n[CAD智能助手] 当前映射配置：");
            if (res.TryGetProperty("configPath", out var cp)) ed.WriteMessage("\n  配置文件: " + JsonValText(cp));
            if (res.TryGetProperty("sections", out var sections) && sections.ValueKind == JsonValueKind.Object)
            {
                foreach (var sec in sections.EnumerateObject())
                {
                    int count = sec.Value.ValueKind == JsonValueKind.Array ? sec.Value.GetArrayLength() : 0;
                    ed.WriteMessage("\n  [" + sec.Name + "] 规则 " + count + " 条");
                    int n = 0;
                    if (sec.Value.ValueKind == JsonValueKind.Array)
                    {
                        foreach (var r in sec.Value.EnumerateArray())
                        {
                            n++;
                            var parts = new List<string>();
                            if (r.ValueKind == JsonValueKind.Object)
                                foreach (var p in r.EnumerateObject())
                                    parts.Add(p.Name + "=" + JsonValText(p.Value));
                            ed.WriteMessage("\n    " + n + ". " + string.Join(" ", parts));
                        }
                    }
                }
            }
            ed.WriteMessage("\n[CAD智能助手] 录入/修改规则用 CADZNS_MAP（或 CADZNS_INSUL 快速录入保温厚度）。");
            string ans = AskString(ed, "\n是否用记事本打开配置文件手工编辑? [是/否] <否>: ");
            if (IsYes(ans))
            {
                string path = res.TryGetProperty("configPath", out var cp2) ? JsonValText(cp2) : "";
                if (!string.IsNullOrEmpty(path) && System.IO.File.Exists(path))
                {
                    System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("notepad.exe", "\"" + path + "\"")
                    {
                        UseShellExecute = true
                    });
                }
            }
        }
        catch (System.Exception ex)
        {
            KLog.W("ERR " + ex.ToString());
            ed.WriteMessage("\n[CAD智能助手] 错误: " + ex.Message);
        }
    }
}
