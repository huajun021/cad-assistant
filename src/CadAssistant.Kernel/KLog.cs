using System.IO;
using System.Text;

namespace CadAssistant.Kernel;

public static class KLog
{
    private static readonly string Path = System.IO.Path.Combine(Measure.TempDir(), "kernel_log.txt");

    public static void Init()
    {
        try { File.WriteAllText(Path, "== cadzns kernel log " + DateTime.Now.ToString("s") + " ==\n", new UTF8Encoding(false)); } catch { }
    }

    public static void W(string s)
    {
        try { File.AppendAllText(Path, s + "\n", new UTF8Encoding(false)); } catch { }
    }
}
