using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;

namespace CadAssistant.Kernel;

public sealed class SaveOutcome
{
    public JsonElement Result;
    public string CsvPath;
    public string JsonPath;
    public int Tagged;
    public int OverridesApplied;
}

public sealed class LatestState
{
    public string Discipline;
    public string Time;
    public JsonObject Raw;
    public JsonObject Applied;
    public int OverridesApplied;
}

public static class ResultStore
{
    public const string AppName = "CADZNS";
    private const string DictKey = "CADZNS";
    private const string ResultKey = "RESULT";
    private const string OverridesKey = "OVERRIDES";
    private static readonly JsonSerializerOptions PrettyJson = new JsonSerializerOptions
    {
        WriteIndented = true,
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping
    };

    public static string SuffixFor(string discipline)
    {
        switch (discipline)
        {
            case "tray": return "桥架工程量";
            case "duct": return "通风工程量";
            case "elec": return "电气工程量";
            default: return "给排水工程量";
        }
    }

    public static string CsvPathFor(Document doc, string discipline) =>
        Report.DefaultCsvPath(doc.Database.Filename, SuffixFor(discipline));

    public static string XlsxPathFor(Document doc, string discipline) =>
        Report.DefaultXlsxPath(doc.Database.Filename, SuffixFor(discipline));

    public static SaveOutcome SaveAndReport(Document doc, string discipline, JsonElement result)
    {
        var db = doc.Database;
        var raw = JsonNode.Parse(result.GetRawText()) as JsonObject ?? new JsonObject();
        string stamp = DateTime.Now.ToString("yyyy-MM-ddTHH:mm:ss");
        var envelope = new JsonObject
        {
            ["discipline"] = discipline,
            ["time"] = stamp,
            ["result"] = raw.DeepClone()
        };
        WriteRecord(db, ResultKey, envelope.ToJsonString(PrettyJson));

        var overrides = ReadOverrides(db);
        var applied = ApplyOverrides(raw, discipline, overrides, out int ovCount);
        string csvPath = CsvPathFor(doc, discipline);
        string jsonPath = Path.ChangeExtension(csvPath, ".json");
        var appliedEl = JsonSerializer.SerializeToElement(applied);
        Report.WriteCsv(csvPath, appliedEl);

        var sidecar = new JsonObject
        {
            ["discipline"] = discipline,
            ["time"] = stamp,
            ["result"] = applied.DeepClone()
        };
        File.WriteAllText(jsonPath, sidecar.ToJsonString(PrettyJson), new UTF8Encoding(false));

        var handles = CollectHandles(raw);
        int tagged = TagEntities(db, handles, discipline, stamp);
        return new SaveOutcome
        {
            Result = appliedEl,
            CsvPath = csvPath,
            JsonPath = jsonPath,
            Tagged = tagged,
            OverridesApplied = ovCount
        };
    }

    public static LatestState LoadLatest(Document doc)
    {
        string text = ReadRecord(doc.Database, ResultKey);
        if (string.IsNullOrEmpty(text)) return null;
        JsonObject env;
        try { env = JsonNode.Parse(text) as JsonObject; } catch { return null; }
        if (env == null) return null;
        var discipline = Str(env, "discipline");
        var time = Str(env, "time");
        var raw = env["result"] as JsonObject ?? new JsonObject();
        var applied = ApplyOverrides(raw, discipline, ReadOverrides(doc.Database), out int ovCount);
        return new LatestState
        {
            Discipline = discipline,
            Time = time,
            Raw = raw,
            Applied = applied,
            OverridesApplied = ovCount
        };
    }

    public static LatestState SetOverride(Document doc, LatestState state, int rowIndex, double? qty, string reason)
    {
        if (state == null || state.Raw == null) throw new ArgumentNullException(nameof(state));
        if (state.Raw["rows"] is not JsonArray rows || rowIndex < 1 || rowIndex > rows.Count)
            throw new ArgumentOutOfRangeException(nameof(rowIndex), "行号超出范围");
        var row = rows[rowIndex - 1] as JsonObject;
        if (row == null) throw new ArgumentException("结果行格式无效");
        var db = doc.Database;
        var overrides = ReadOverrides(db);
        string key = RowKey(state.Discipline, Str(row, "name"), Str(row, "spec"), Str(row, "unit"));
        if (qty.HasValue)
        {
            overrides[key] = new JsonObject
            {
                ["qty"] = qty.Value,
                ["reason"] = reason ?? "",
                ["time"] = DateTime.Now.ToString("yyyy-MM-ddTHH:mm:ss")
            };
        }
        else
        {
            overrides.Remove(key);
        }
        WriteRecord(db, OverridesKey, overrides.ToJsonString(PrettyJson));

        var applied = ApplyOverrides(state.Raw, state.Discipline, overrides, out int ovCount);
        string csvPath = CsvPathFor(doc, state.Discipline);
        string jsonPath = Path.ChangeExtension(csvPath, ".json");
        var appliedEl = JsonSerializer.SerializeToElement(applied);
        Report.WriteCsv(csvPath, appliedEl);
        var sidecar = new JsonObject
        {
            ["discipline"] = state.Discipline,
            ["time"] = state.Time,
            ["result"] = applied.DeepClone()
        };
        File.WriteAllText(jsonPath, sidecar.ToJsonString(PrettyJson), new UTF8Encoding(false));
        state.Applied = applied;
        state.OverridesApplied = ovCount;
        return state;
    }

    private static JsonObject ReadOverrides(Database db)
    {
        string text = ReadRecord(db, OverridesKey);
        if (string.IsNullOrEmpty(text)) return new JsonObject();
        try { return JsonNode.Parse(text) as JsonObject ?? new JsonObject(); }
        catch { return new JsonObject(); }
    }

    private static JsonObject ApplyOverrides(JsonObject raw, string discipline, JsonObject overrides, out int appliedCount)
    {
        appliedCount = 0;
        var applied = raw?.DeepClone() as JsonObject ?? new JsonObject();
        if (overrides == null || overrides.Count == 0) return applied;
        if (applied["rows"] is not JsonArray rows) return applied;
        foreach (var node in rows)
        {
            if (node is not JsonObject row) continue;
            string key = RowKey(discipline, Str(row, "name"), Str(row, "spec"), Str(row, "unit"));
            if (overrides.TryGetPropertyValue(key, out var ovNode) && ovNode is JsonObject ov)
            {
                double computed = Num(row["qty"]);
                row["computedQty"] = computed;
                row["qty"] = Num(ov["qty"]);
                row["overridden"] = true;
                row["overrideReason"] = Str(ov, "reason");
                appliedCount++;
            }
        }
        return applied;
    }

    private static List<string> CollectHandles(JsonObject raw)
    {
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var result = new List<string>();
        if (raw == null || raw["rows"] is not JsonArray rows) return result;
        foreach (var node in rows)
        {
            if (node is not JsonObject row) continue;
            if (row["handles"] is not JsonArray hs) continue;
            foreach (var h in hs)
            {
                var s = h?.ToString() ?? "";
                if (s.Length > 0 && seen.Add(s)) result.Add(s);
            }
        }
        return result;
    }

    private static int TagEntities(Database db, List<string> handles, string discipline, string stamp)
    {
        if (handles.Count == 0) return 0;
        int tagged = 0;
        try
        {
            using var tr = db.TransactionManager.StartTransaction();
            var rat = (RegAppTable)tr.GetObject(db.RegAppTableId, OpenMode.ForRead);
            if (!rat.Has(AppName))
            {
                rat.UpgradeOpen();
                var app = new RegAppTableRecord();
                app.Name = AppName;
                rat.Add(app);
                tr.AddNewlyCreatedDBObject(app, true);
            }
            KLog.W("tag start n=" + handles.Count);
            int skipped = 0;
            foreach (var h in handles)
            {
                try
                {
                    if (!db.TryGetObjectId(new Handle(Convert.ToInt64(h, 16)), out ObjectId id)) continue;
                    var ent = tr.GetObject(id, OpenMode.ForRead, false) as Entity;
                    if (ent == null || ent.IsErased) continue;
                    string dxf = "";
                    try { dxf = ent.GetRXClass()?.DxfName ?? ""; } catch { }
                    if (dxf.StartsWith("TCH_", StringComparison.OrdinalIgnoreCase))
                    {
                        skipped++;
                        continue;
                    }
                    ent.UpgradeOpen();
                    ent.XData = new ResultBuffer(
                        new TypedValue(1001, AppName),
                        new TypedValue(1000, discipline),
                        new TypedValue(1000, stamp));
                    tagged++;
                    if (tagged % 50 == 0) KLog.W("tag progress " + tagged);
                }
                catch (System.Exception ex)
                {
                    KLog.W("xdata skip " + h + ": " + ex.Message);
                }
            }
            KLog.W("tag loop done " + tagged + " skippedTch=" + skipped + ", committing");
            tr.Commit();
            KLog.W("tag commit done");
        }
        catch (System.Exception ex)
        {
            KLog.W("xdata tagging failed: " + ex);
        }
        return tagged;
    }

    private static void WriteRecord(Database db, string key, string text)
    {
        byte[] compressed;
        using (var ms = new MemoryStream())
        {
            using (var gz = new GZipStream(ms, CompressionLevel.Optimal, true))
            {
                var bytes = Encoding.UTF8.GetBytes(text ?? "");
                gz.Write(bytes, 0, bytes.Length);
            }
            compressed = ms.ToArray();
        }
        string b64 = Convert.ToBase64String(compressed);
        var rb = new ResultBuffer();
        rb.Add(new TypedValue(1070, 1));
        for (int i = 0; i < b64.Length; i += 200)
            rb.Add(new TypedValue(1, b64.Substring(i, Math.Min(200, b64.Length - i))));

        using var tr = db.TransactionManager.StartTransaction();
        var nod = (DBDictionary)tr.GetObject(db.NamedObjectsDictionaryId, OpenMode.ForRead);
        DBDictionary dict;
        if (nod.Contains(DictKey))
        {
            dict = (DBDictionary)tr.GetObject(nod.GetAt(DictKey), OpenMode.ForWrite);
        }
        else
        {
            nod.UpgradeOpen();
            dict = new DBDictionary();
            nod.SetAt(DictKey, dict);
            tr.AddNewlyCreatedDBObject(dict, true);
        }
        Xrecord rec;
        if (dict.Contains(key))
        {
            rec = (Xrecord)tr.GetObject(dict.GetAt(key), OpenMode.ForWrite);
        }
        else
        {
            rec = new Xrecord();
            dict.SetAt(key, rec);
            tr.AddNewlyCreatedDBObject(rec, true);
        }
        rec.Data = rb;
        tr.Commit();
    }

    private static string ReadRecord(Database db, string key)
    {
        using var tr = db.TransactionManager.StartTransaction();
        var nod = (DBDictionary)tr.GetObject(db.NamedObjectsDictionaryId, OpenMode.ForRead);
        if (!nod.Contains(DictKey)) return null;
        var dict = (DBDictionary)tr.GetObject(nod.GetAt(DictKey), OpenMode.ForRead);
        if (!dict.Contains(key)) return null;
        var rec = (Xrecord)tr.GetObject(dict.GetAt(key), OpenMode.ForRead);
        var data = rec.Data;
        if (data == null) return null;
        int ver = 0;
        var sb = new StringBuilder();
        foreach (var tv in data.AsArray())
        {
            if (tv.TypeCode == 1070) ver = Convert.ToInt32(tv.Value);
            else if (tv.TypeCode == 1) sb.Append(tv.Value as string ?? "");
        }
        if (sb.Length == 0) return null;
        if (ver != 1) return sb.ToString();
        try
        {
            using var ms = new MemoryStream(Convert.FromBase64String(sb.ToString()));
            using var gz = new GZipStream(ms, CompressionMode.Decompress);
            using var sr = new StreamReader(gz, Encoding.UTF8);
            return sr.ReadToEnd();
        }
        catch
        {
            return null;
        }
    }

    private static string RowKey(string discipline, string name, string spec, string unit) =>
        discipline + "\u001f" + name + "\u001f" + spec + "\u001f" + unit;

    private static string Str(JsonObject o, string key)
    {
        if (o == null) return "";
        var n = o[key];
        if (n == null) return "";
        if (n is JsonValue v && v.TryGetValue<string>(out var s)) return s ?? "";
        return n.ToString();
    }

    private static double Num(JsonNode n)
    {
        if (n == null) return 0;
        if (n is JsonValue v)
        {
            if (v.TryGetValue<double>(out var d)) return d;
            if (v.TryGetValue<string>(out var s)
                && double.TryParse(s, NumberStyles.Float, CultureInfo.InvariantCulture, out var d2)) return d2;
        }
        return double.TryParse(n.ToString(), NumberStyles.Float, CultureInfo.InvariantCulture, out var d3) ? d3 : 0;
    }
}
