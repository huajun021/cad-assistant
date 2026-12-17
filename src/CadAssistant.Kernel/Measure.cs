using System.Globalization;
using System.IO;
using System.Reflection;

namespace CadAssistant.Kernel;

/// <summary>
/// Curve length of 天正 custom curve entities is only reachable through vlax-curve in LISP,
/// so the kernel writes the handle list to a temp file and runs the shipped CADZNS_MEASURE.
/// </summary>
public static class Measure
{
    public static string TempDir()
    {
        var dir = Path.Combine(Path.GetTempPath(), "cadzns");
        Directory.CreateDirectory(dir);
        return dir;
    }

    public static string LispPath()
    {
        var dllDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? "";
        return Path.Combine(dllDir, "cadzns_measure.lsp").Replace('\\', '/');
    }

    public static Dictionary<string, double> MeasureLengths(List<EntityRef> refs, Autodesk.AutoCAD.EditorInput.Editor ed)
    {
        var result = new Dictionary<string, double>();
        if (refs.Count == 0) return result;
        var dir = TempDir();
        var fin = Path.Combine(dir, "measure_in.txt");
        var fout = Path.Combine(dir, "measure_out.txt");
        File.WriteAllLines(fin, refs.Select(r => r.Handle));
        if (File.Exists(fout)) File.Delete(fout);

        try { ed.Command("CADZNS_MEASURE"); }
        catch (Autodesk.AutoCAD.Runtime.Exception)
        {
            // LISP not loaded yet (queued async at NETLOAD): queue load and let the user re-run.
            var doc = Autodesk.AutoCAD.ApplicationServices.Application.DocumentManager.MdiActiveDocument;
            doc?.SendStringToExecute("(load \"" + LispPath() + "\") ", true, false, false);
            throw;
        }
        KLog.W("2b measure cmd returned");

        if (!File.Exists(fout)) return result;
        foreach (var line in File.ReadAllLines(fout))
        {
            var p = line.Split('|');
            if (p.Length < 2) continue;
            if (double.TryParse(p[1].Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out var len))
                result[p[0].Trim()] = len;
        }
        return result;
    }
}
