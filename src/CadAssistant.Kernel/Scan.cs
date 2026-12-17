using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using System.Text.RegularExpressions;

namespace CadAssistant.Kernel;

public static class Scan
{
    private static readonly string[] TrayDxfNames = { "TCH_CABLETRY", "TCH_EFITTING" };
    private static readonly string[] HvacDxfNames = { "TCH_DBHVACDUCT", "TCH_DBHFITTING", "TCH_DBHEQUIPMENT" };
    private static readonly string[] PlumbDxfNames = { "TCH_PIPE", "TCH_PIPEFITTING", "TCH_PIPEVALVE", "TCH_EQUIPMENT" };

    public static List<EntityRef> ScanTrayEntities() => ScanByDxfNames(TrayDxfNames);

    public static List<EntityRef> ScanHvacEntities() => ScanByDxfNames(HvacDxfNames);

    public static List<EntityRef> ScanPlumbEntities() => ScanByDxfNames(PlumbDxfNames);

    private static bool IsT3PipeLayer(string layer)
    {
        if (string.IsNullOrEmpty(layer)) return false;
        return layer.StartsWith("WP_", System.StringComparison.OrdinalIgnoreCase)
            || layer.StartsWith("W-PIPE-", System.StringComparison.OrdinalIgnoreCase)
            || layer.StartsWith("PIPE-", System.StringComparison.OrdinalIgnoreCase);
    }

    private static bool IsT3DnLayer(string layer)
    {
        if (string.IsNullOrEmpty(layer)) return false;
        return layer.StartsWith("WP_", System.StringComparison.OrdinalIgnoreCase)
            && layer.EndsWith("_DN", System.StringComparison.OrdinalIgnoreCase);
    }

    private static bool IsT3InsertLayer(string layer)
    {
        if (string.IsNullOrEmpty(layer)) return false;
        return layer.StartsWith("WP", System.StringComparison.OrdinalIgnoreCase)
            || layer.StartsWith("W-EQUIP", System.StringComparison.OrdinalIgnoreCase)
            || layer.StartsWith("W-PIPE-", System.StringComparison.OrdinalIgnoreCase)
            || layer.StartsWith("PIPE-", System.StringComparison.OrdinalIgnoreCase);
    }

    private static bool ContainsAny(string s, params string[] keys)
    {
        if (string.IsNullOrEmpty(s)) return false;
        foreach (var k in keys)
            if (s.IndexOf(k, StringComparison.OrdinalIgnoreCase) >= 0) return true;
        return false;
    }

    private static bool IsElecWireLayer(string layer)
    {
        if (string.IsNullOrEmpty(layer)) return false;
        var l = layer.Trim();
        return l.StartsWith("WIRE-", StringComparison.OrdinalIgnoreCase)
            || l.IndexOf("导线", StringComparison.OrdinalIgnoreCase) >= 0;
    }

    private static bool IsElecGroundLayer(string layer)
    {
        if (string.IsNullOrEmpty(layer)) return false;
        var l = layer.Trim();
        return ContainsAny(l, "避雷", "防雷", "接闪", "接地", "等电位", "LIGHTNING", "EARTHING", "EQUIPOTENTIAL")
            || l.StartsWith("LEB", StringComparison.OrdinalIgnoreCase)
            || l.StartsWith("MEB", StringComparison.OrdinalIgnoreCase);
    }

    private static bool IsElecSupportLayer(string layer)
    {
        if (string.IsNullOrEmpty(layer)) return false;
        var l = layer.Trim();
        return l.StartsWith("LWIRE", StringComparison.OrdinalIgnoreCase) || IsElecGroundLayer(l);
    }

    private static bool IsElecEquipLayer(string layer)
    {
        if (string.IsNullOrEmpty(layer)) return false;
        var l = layer.Trim();
        return l.StartsWith("EQUIP-", StringComparison.OrdinalIgnoreCase)
            || l.StartsWith("EQUIP_", StringComparison.OrdinalIgnoreCase);
    }

    private static bool IsElecCabinetLayer(string layer)
    {
        if (string.IsNullOrEmpty(layer)) return false;
        var l = layer.Trim();
        return ContainsAny(l, "配电箱", "配电柜", "照明箱", "动力箱", "控制箱", "电表箱", "端子箱", "箱柜", "CABINET", "SWITCHBOARD", "PANELBOARD");
    }

    private static bool IsElecConduitLayer(string layer)
    {
        if (string.IsNullOrEmpty(layer)) return false;
        var l = layer.Trim();
        if (IsElecGroundLayer(l)) return false;
        return ContainsAny(l, "配管", "穿线管", "电线管", "电气导管", "CONDUIT", "ELEC-PIPE", "E-PIPE");
    }

    private static readonly Regex ConduitSpecRegex = new Regex(@"(?:SC|JDG|KBG|PC|PVC|RC|MT|FPC|CPVC)\s*[-×xX]?\s*(\d{2,3})", RegexOptions.IgnoreCase | RegexOptions.Compiled);

    private static string ExtractConduitSpec(string text)
    {
        if (string.IsNullOrEmpty(text)) return "";
        var m = ConduitSpecRegex.Match(text);
        if (!m.Success) return "";
        return Regex.Replace(m.Value, @"\s+", "").ToUpperInvariant();
    }

    private static Dictionary<string, string> ReadBlockAttrs(BlockReference br, Transaction tr)
    {
        var d = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        try
        {
            foreach (ObjectId aid in br.AttributeCollection)
            {
                var ar = tr.GetObject(aid, OpenMode.ForRead) as AttributeReference;
                if (ar == null) continue;
                var tag = (ar.Tag ?? "").Trim().ToUpperInvariant();
                if (tag.Length == 0) continue;
                d[tag] = (ar.TextString ?? "").Trim();
            }
        }
        catch { }
        return d;
    }

    private static bool IsSimpleSupportBlock(BlockTable bt, Transaction tr, string blk, Dictionary<string, bool> cache)
    {
        if (string.IsNullOrEmpty(blk)) return false;
        if (cache.TryGetValue(blk, out bool cached)) return cached;
        bool ok = false;
        try
        {
            if (bt.Has(blk))
            {
                var brec = (BlockTableRecord)tr.GetObject(bt[blk], OpenMode.ForRead);
                int n = 0;
                bool hasAttDef = false;
                foreach (ObjectId id in brec)
                {
                    var o = tr.GetObject(id, OpenMode.ForRead, false);
                    if (o is AttributeDefinition) { hasAttDef = true; break; }
                    if (o is Entity) n++;
                }
                ok = !hasAttDef && n > 0 && n <= 4;
            }
        }
        catch { ok = false; }
        cache[blk] = ok;
        return ok;
    }

    private sealed class ConduitPending
    {
        public ElecItem Item;
        public double X;
        public double Y;
    }

    public static List<ElecItem> ScanElec()
    {
        var list = new List<ElecItem>();
        var devs = new List<ElecItem>();
        var conduitPending = new List<ConduitPending>();
        var conduitTexts = new List<Tuple<double, double, string>>();
        var blockNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var supportCache = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase);
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return list;
        var db = doc.Database;
        using (var tr = db.TransactionManager.StartTransaction())
        {
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            var ms = (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], OpenMode.ForRead);
            foreach (ObjectId id in ms)
            {
                DBObject o;
                try { o = tr.GetObject(id, OpenMode.ForRead); }
                catch { continue; }
                string layer = "";
                if (o is Entity ent)
                {
                    try { layer = ent.Layer ?? ""; } catch { }
                }
                if (o is DBText dt)
                {
                    try
                    {
                        string txt = dt.TextString ?? "";
                        if (ExtractConduitSpec(txt).Length > 0)
                            conduitTexts.Add(Tuple.Create(dt.Position.X, dt.Position.Y, txt));
                    }
                    catch { }
                    continue;
                }
                if (o is MText mt)
                {
                    try
                    {
                        string txt = mt.Text ?? "";
                        if (ExtractConduitSpec(txt).Length > 0)
                            conduitTexts.Add(Tuple.Create(mt.Location.X, mt.Location.Y, txt));
                    }
                    catch { }
                    continue;
                }
                if (o is Curve cur)
                {
                    double len = 0;
                    try { len = cur.GetDistanceAtParameter(cur.EndParam) - cur.GetDistanceAtParameter(cur.StartParam); } catch { }
                    if (double.IsNaN(len) || double.IsInfinity(len) || len <= 0) continue;
                    if (IsElecGroundLayer(layer))
                    {
                        list.Add(new ElecItem { kind = "ground", handle = cur.Handle.ToString(), layer = layer, length = len });
                    }
                    else if (IsElecWireLayer(layer))
                    {
                        list.Add(new ElecItem { kind = "wire", handle = cur.Handle.ToString(), layer = layer, length = len });
                    }
                    else if (IsElecConduitLayer(layer))
                    {
                        var it = new ElecItem { kind = "conduit", handle = cur.Handle.ToString(), layer = layer, length = len };
                        double mx = 0, my = 0;
                        try
                        {
                            var mid = cur.GetPointAtParameter((cur.StartParam + cur.EndParam) / 2.0);
                            mx = mid.X; my = mid.Y;
                        }
                        catch { }
                        conduitPending.Add(new ConduitPending { Item = it, X = mx, Y = my });
                    }
                }
                else if (o is BlockReference br)
                {
                    string blk = "";
                    try { blk = (br.Name ?? "").Trim(); } catch { }
                    if (IsElecCabinetLayer(layer))
                    {
                        var attrs = ReadBlockAttrs(br, tr);
                        string codeName = "";
                        if (attrs.TryGetValue("A", out var ca)) codeName = ca;
                        list.Add(new ElecItem
                        {
                            kind = "cabinet",
                            handle = br.Handle.ToString(),
                            layer = layer,
                            block = blk,
                            name = codeName,
                            attrs = attrs
                        });
                    }
                    else if (IsElecSupportLayer(layer) && IsSimpleSupportBlock(bt, tr, blk, supportCache))
                    {
                        list.Add(new ElecItem { kind = "support", handle = br.Handle.ToString(), layer = layer, block = blk });
                    }
                    else if (IsElecEquipLayer(layer))
                    {
                        var attrs = ReadBlockAttrs(br, tr);
                        string attrName = "";
                        if (attrs.TryGetValue("A", out var a)) attrName = a;
                        var it = new ElecItem
                        {
                            kind = "device",
                            handle = br.Handle.ToString(),
                            layer = layer,
                            block = blk,
                            name = attrName
                        };
                        devs.Add(it);
                        if (blk.Length > 0) blockNames.Add(blk);
                    }
                }
            }
            tr.Commit();
        }
        const double maxDist2 = 5000.0 * 5000.0;
        foreach (var p in conduitPending)
        {
            double best = maxDist2;
            string bestSpec = "";
            foreach (var t in conduitTexts)
            {
                double dx = t.Item1 - p.X;
                double dy = t.Item2 - p.Y;
                double d2 = dx * dx + dy * dy;
                if (d2 < best)
                {
                    best = d2;
                    bestSpec = ExtractConduitSpec(t.Item3);
                }
            }
            p.Item.spec = bestSpec;
            list.Add(p.Item);
        }
        if (blockNames.Count > 0)
        {
            var attdefs = ReadBlockAttDefs(blockNames);
            foreach (var d in devs)
            {
                if (!string.IsNullOrWhiteSpace(d.name)) continue;
                if (string.IsNullOrEmpty(d.block)) continue;
                if (attdefs.TryGetValue(d.block, out var attrs) && attrs != null)
                {
                    if (attrs.TryGetValue("A", out var a) && !string.IsNullOrWhiteSpace(a)) d.name = a.Trim();
                    else
                    {
                        foreach (var kv in attrs)
                        {
                            if (!string.IsNullOrWhiteSpace(kv.Value)) { d.name = kv.Value.Trim(); break; }
                        }
                    }
                }
            }
        }
        list.AddRange(devs);
        return list;
    }

    public static List<T3PlumbItem> ScanT3Plumb()
    {
        var list = new List<T3PlumbItem>();
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return list;
        var db = doc.Database;
        using (var tr = db.TransactionManager.StartTransaction())
        {
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            var ms = (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], OpenMode.ForRead);
            foreach (ObjectId id in ms)
            {
                DBObject o;
                try { o = tr.GetObject(id, OpenMode.ForRead); }
                catch { continue; }
                string layer = "";
                if (o is Entity ent)
                {
                    try { layer = ent.Layer ?? ""; } catch { }
                }
                if (o is Polyline pl && IsT3PipeLayer(layer))
                {
                    double len = 0;
                    try
                    {
                        len = pl.GetDistanceAtParameter(pl.EndParam) - pl.GetDistanceAtParameter(pl.StartParam);
                        if (double.IsNaN(len) || double.IsInfinity(len) || len < 0) len = 0;
                    }
                    catch { }
                    var pts = new List<double[]>();
                    try
                    {
                        for (int i = 0; i < pl.NumberOfVertices; i++)
                        {
                            var p = pl.GetPoint2dAt(i);
                            pts.Add(new double[] { p.X, p.Y });
                        }
                    }
                    catch { }
                    double cw = 0;
                    try { cw = pl.ConstantWidth; } catch { }
                    if (cw <= 0)
                    {
                        try { if (pl.NumberOfVertices >= 2) cw = pl.GetStartWidthAt(0); } catch { }
                    }
                    list.Add(new T3PlumbItem
                    {
                        kind = "wpipe",
                        handle = pl.Handle.ToString(),
                        layer = layer,
                        length = len,
                        pts = pts,
                        closed = pl.Closed,
                        constantWidth = cw
                    });
                }
                else if (o is DBText dt && IsT3DnLayer(layer))
                {
                    var p = dt.Position;
                    list.Add(new T3PlumbItem
                    {
                        kind = "wtext",
                        handle = dt.Handle.ToString(),
                        layer = layer,
                        text = (dt.TextString ?? "").Trim(),
                        x = p.X, y = p.Y
                    });
                }
                else if (o is MText mt && IsT3DnLayer(layer))
                {
                    var p = mt.Location;
                    string txt = "";
                    try { txt = (mt.Text ?? mt.Contents ?? "").Trim(); } catch { }
                    list.Add(new T3PlumbItem
                    {
                        kind = "wtext",
                        handle = mt.Handle.ToString(),
                        layer = layer,
                        text = txt,
                        x = p.X, y = p.Y
                    });
                }
                else if (o is BlockReference br && IsT3InsertLayer(layer))
                {
                    var p = br.Position;
                    string blk = "";
                    try { blk = (br.Name ?? "").Trim(); } catch { }
                    list.Add(new T3PlumbItem
                    {
                        kind = "winsert",
                        handle = br.Handle.ToString(),
                        layer = layer,
                        block = blk,
                        x = p.X, y = p.Y
                    });
                }
            }
            tr.Commit();
        }
        var blocks = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var it in list) if (it.kind == "winsert" && !string.IsNullOrEmpty(it.block)) blocks.Add(it.block);
        var hints = ReadBlockTexts(blocks);
        foreach (var it in list)
        {
            if (it.kind != "winsert" || string.IsNullOrEmpty(it.block)) continue;
            string h;
            if (hints.TryGetValue(it.block, out h)) it.hints = h;
        }
        return list;
    }

    public static Dictionary<string, string> ReadBlockTexts(IEnumerable<string> blockNames)
    {
        var result = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        var want = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var n in blockNames) if (!string.IsNullOrWhiteSpace(n)) want.Add(n.Trim());
        if (want.Count == 0) return result;
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return result;
        var db = doc.Database;
        using var tr = db.TransactionManager.StartTransaction();
        var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
        foreach (ObjectId bid in bt)
        {
            BlockTableRecord btr;
            try { btr = (BlockTableRecord)tr.GetObject(bid, OpenMode.ForRead); } catch { continue; }
            if (!want.Contains(btr.Name)) continue;
            var parts = new List<string>();
            int n = 0;
            foreach (ObjectId eid in btr)
            {
                if (++n > 500) break;
                DBObject eo;
                try { eo = tr.GetObject(eid, OpenMode.ForRead); } catch { continue; }
                if (eo is AttributeDefinition ad)
                {
                    var t = "";
                    try { t = (ad.TextString ?? "").Trim(); } catch { }
                    parts.Add(t);
                }
                else if (eo is DBText dt)
                {
                    var t = "";
                    try { t = (dt.TextString ?? "").Trim(); } catch { }
                    if (t.Length > 0) parts.Add(t);
                }
            }
            if (parts.Count > 0) result[btr.Name] = string.Join("|", parts);
            if (result.Count >= want.Count) break;
        }
        tr.Commit();
        return result;
    }

    public static Dictionary<string, Dictionary<string, string>> ReadBlockAttDefs(IEnumerable<string> blockNames)
    {
        var result = new Dictionary<string, Dictionary<string, string>>(StringComparer.OrdinalIgnoreCase);
        var want = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var n in blockNames) if (!string.IsNullOrWhiteSpace(n)) want.Add(n.Trim());
        if (want.Count == 0) return result;
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return result;
        var db = doc.Database;
        using var tr = db.TransactionManager.StartTransaction();
        var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
        foreach (ObjectId bid in bt)
        {
            BlockTableRecord btr;
            try { btr = (BlockTableRecord)tr.GetObject(bid, OpenMode.ForRead); } catch { continue; }
            if (!want.Contains(btr.Name)) continue;
            var attrs = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            int n = 0;
            foreach (ObjectId eid in btr)
            {
                if (++n > 60) break;
                DBObject eo;
                try { eo = tr.GetObject(eid, OpenMode.ForRead); } catch { continue; }
                if (eo is AttributeDefinition ad)
                {
                    var tag = (ad.Tag ?? "").Trim().ToUpperInvariant();
                    if (tag.Length > 0 && !attrs.ContainsKey(tag))
                        attrs[tag] = (ad.TextString ?? "").Trim();
                }
            }
            result[btr.Name] = attrs;
            if (result.Count >= want.Count) break;
        }
        tr.Commit();
        return result;
    }

    private static List<EntityRef> ScanByDxfNames(string[] dxfNames)
    {
        var list = new List<EntityRef>();
        var doc = Application.DocumentManager.MdiActiveDocument;
        if (doc == null) return list;
        var db = doc.Database;
        using var tr = db.TransactionManager.StartTransaction();
        var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
        var ms = (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], OpenMode.ForRead);
        foreach (ObjectId id in ms)
        {
            DBObject o;
            try { o = tr.GetObject(id, OpenMode.ForRead); }
            catch { continue; }
            string dxf = null;
            try { dxf = o.GetRXClass()?.DxfName; } catch { }
            if (dxf == null || Array.IndexOf(dxfNames, dxf) < 0) continue;
            var r = new EntityRef { Handle = o.Handle.ToString(), DxfName = dxf };
            if (list.Count == 0)
                KLog.W("scan sample: type=" + o.GetType().FullName + " isCurve=" + (o is Curve) + " isEntity=" + (o is Entity));
            if (o is Entity ent)
            {
                try
                {
                    var ext = ent.GeometricExtents;
                    r.MinX = ext.MinPoint.X; r.MinY = ext.MinPoint.Y;
                    r.MaxX = ext.MaxPoint.X; r.MaxY = ext.MaxPoint.Y;
                    r.Z = ext.MinPoint.Z;
                    r.HasExtents = true;
                }
                catch (System.Exception ex) { if (list.Count == 0) KLog.W("extents err: " + ex.Message); }
            }
            if (o is Curve cur)
            {
                try
                {
                    r.CurveLen = cur.GetDistanceAtParameter(cur.EndParam) - cur.GetDistanceAtParameter(cur.StartParam);
                    if (!double.IsNaN(r.CurveLen) && !double.IsInfinity(r.CurveLen) && r.CurveLen >= 0)
                        r.HasCurveLen = true;
                    else
                        r.CurveLen = 0;
                }
                catch (System.Exception ex)
                {
                    if (list.Count == 0) KLog.W("curve len err: " + ex.Message);
                }
            }
            list.Add(r);
        }
        tr.Commit();
        return list;
    }
}
