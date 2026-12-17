using System.IO;
using System.Text;
using System.Text.Json;

namespace CadAssistant.Kernel;

public static class Report
{
    public static string DefaultCsvPath(string dwgFilename, string suffix)
    {
        if (!string.IsNullOrEmpty(dwgFilename))
        {
            var dir = Path.GetDirectoryName(dwgFilename);
            return Path.Combine(dir, Path.GetFileNameWithoutExtension(dwgFilename) + "_" + suffix + ".csv");
        }
        return Path.Combine(Measure.TempDir(), suffix + ".csv");
    }

    public static string DefaultXlsxPath(string dwgFilename, string suffix)
    {
        return Path.ChangeExtension(DefaultCsvPath(dwgFilename, suffix), ".xlsx");
    }

    private static string Esc(string s)
    {
        if (s == null) return "";
        if (s.Contains(',') || s.Contains('"') || s.Contains('\n') || s.Contains('\r'))
            return "\"" + s.Replace("\"", "\"\"") + "\"";
        return s;
    }

    public static string GetTextPublic(JsonElement obj, string key)
    {
        if (!obj.TryGetProperty(key, out var v)) return "";
        return v.ValueKind == JsonValueKind.Number ? v.GetRawText() : v.ToString();
    }

    public static void WriteTrayCsv(string path, JsonElement result) => WriteCsv(path, result);

    public static void WriteCsv(string path, JsonElement result)
    {
        var sb = new StringBuilder();
        sb.AppendLine("序号,名称,规格,单位,数量,计算口径,依据条数,明细,人工改判");
        int idx = 1;
        if (result.TryGetProperty("rows", out var rows))
        {
            foreach (var row in rows.EnumerateArray())
            {
                string overrideNote = "";
                if (row.TryGetProperty("overridden", out var ovEl) && ovEl.ValueKind == JsonValueKind.True)
                {
                    overrideNote = "原" + GetTextPublic(row, "computedQty") + "→改判"
                        + GetTextPublic(row, "qty");
                    var reason = GetTextPublic(row, "overrideReason");
                    if (!string.IsNullOrEmpty(reason)) overrideNote += "(" + reason + ")";
                }
                sb.AppendLine(string.Join(",",
                    idx.ToString(),
                    Esc(GetTextPublic(row, "name")),
                    Esc(GetTextPublic(row, "spec")),
                    Esc(GetTextPublic(row, "unit")),
                    GetTextPublic(row, "qty"),
                    Esc(GetTextPublic(row, "rule")),
                    GetTextPublic(row, "sourceCount"),
                    Esc(GetTextPublic(row, "detail")),
                    Esc(overrideNote)));
                idx++;
            }
        }
        File.WriteAllText(path, sb.ToString(), new UTF8Encoding(true));
    }
}
