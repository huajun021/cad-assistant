using System.IO;
using System.Runtime.InteropServices;

namespace CadAssistant.Kernel;

public sealed class PlumbAttr
{
    public string Kind = "";
    public string DnType = "";
    public string Thick = "";
    public string Block = "";
    public string Category = "";
    public string Sys = "";
    public string R140 = "";
    public string R141 = "";
    public string R280 = "";
}

/// <summary>
/// Some fields of 天正给排水 custom entities (pipe DNType 301, equipment category 300/block 2,
/// valve system 301/block 2/140/141) are only in DXF group codes, not COM properties.
/// Editor.Command cannot invoke LISP commands, so CADZNS_PLUMB first queues
/// "CADZNS_PLUMB_DUMP (command CADZNS_PLUMB)" via SendStringToExecute; on the second entry
/// the dump file %TEMP%/cadzns/plumb_attrs.txt exists and is consumed (then deleted).
/// </summary>
public static class PlumbProbe
{
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern int MultiByteToWideChar(uint codePage, uint flags, byte[] src, int srcLen, char[] dst, int dstLen);

    private static string DumpPath() => Path.Combine(Measure.TempDir(), "plumb_attrs.txt");

    private static string AnsiToUnicode(byte[] b)
    {
        if (b.Length == 0) return "";
        int n = MultiByteToWideChar(936, 0, b, b.Length, null, 0);
        if (n <= 0) return System.Text.Encoding.UTF8.GetString(b);
        var c = new char[n];
        MultiByteToWideChar(936, 0, b, b.Length, c, n);
        return new string(c);
    }

    public static Dictionary<string, PlumbAttr> TryReadAttributes()
    {
        var path = DumpPath();
        if (!File.Exists(path)) return null;
        var bytes = File.ReadAllBytes(path);
        try { File.Delete(path); } catch { }
        var res = new Dictionary<string, PlumbAttr>();
        foreach (var raw in AnsiToUnicode(bytes).Split('\n'))
        {
            var p = raw.TrimEnd('\r').Split('|');
            if (p.Length < 3) continue;
            var a = new PlumbAttr { Kind = p[0] };
            if (p[0] == "P")
            {
                a.DnType = p[2];
                if (p.Length > 3) a.Thick = p[3];
            }
            else if (p[0] == "V")
            {
                a.Sys = p[2];
                if (p.Length > 3) a.Block = p[3];
                if (p.Length > 4) a.R140 = p[4];
                if (p.Length > 5) a.R141 = p[5];
            }
            else if (p[0] == "E")
            {
                a.Category = p[2];
                if (p.Length > 3) a.Block = p[3];
                if (p.Length > 4) a.R140 = p[4];
                if (p.Length > 5) a.R280 = p[5];
            }
            res[p[1]] = a;
        }
        return res;
    }

    public static void QueueDump(Autodesk.AutoCAD.ApplicationServices.Document doc, Autodesk.AutoCAD.EditorInput.Editor ed)
    {
        var path = DumpPath();
        try { if (File.Exists(path)) File.Delete(path); } catch { }
        string lisp = Measure.LispPath();
        ed.WriteMessage("\n[CAD智能助手] 正在导出天正给排水对象属性，完成后自动计算...");
        doc.SendStringToExecute(
            "(progn (if (not c:CADZNS_PLUMB_DUMP) (load \"" + lisp + "\")) (c:CADZNS_PLUMB_DUMP) (command \"CADZNS_PLUMB\")) ",
            true, false, false);
    }
}
