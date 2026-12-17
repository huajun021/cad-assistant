using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;

namespace CadAssistant.Kernel;

/// <summary>
/// Line-delimited JSON-RPC over stdin/stdout of the Python service process (one request per invocation for M0).
/// </summary>
public static class ServiceClient
{
    public static readonly JsonSerializerOptions JsonOpts = new JsonSerializerOptions
    {
        IncludeFields = true,
        PropertyNamingPolicy = null,
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping
    };

    public static string FindServiceScript()
    {
        var env = Environment.GetEnvironmentVariable("CADZNS_SERVICE");
        if (!string.IsNullOrEmpty(env) && File.Exists(env)) return env;
        var roots = new List<string> { Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location), AppContext.BaseDirectory, Directory.GetCurrentDirectory() };
        for (int r = 0; r < roots.Count; r++)
        {
            var root = roots[r];
            KLog.W("svc root[" + r + "]=" + (root ?? "(null)"));
            var dir = root?.TrimEnd('\\', '/');
            for (int i = 0; i < 10 && !string.IsNullOrEmpty(dir); i++)
            {
                var cand = Path.Combine(dir, "service", "cadzns_service", "service.py");
                if (File.Exists(cand)) return cand;
                dir = Path.GetDirectoryName(dir);
            }
        }
        return null;
    }

    public static JsonElement CallTray(List<TrayItem> items) =>
        Call("qto.tray", new Dictionary<string, object> { ["items"] = items });

    public static JsonElement CallDuct(List<HvacItem> items) =>
        Call("qto.duct", new Dictionary<string, object> { ["items"] = items });

    public static JsonElement CallPlumb(List<PlumbItem> items) =>
        Call("qto.plumb", new Dictionary<string, object> { ["items"] = items });

    public static JsonElement CallPlumbT3(List<T3PlumbItem> items) =>
        Call("qto.plumb_t3", new Dictionary<string, object> { ["items"] = items });

    public static JsonElement CallElec(List<ElecItem> items) =>
        Call("qto.elec", new Dictionary<string, object> { ["items"] = items });

    public static JsonElement CallExport(Dictionary<string, object> parameters) =>
        Call("export.xlsx", parameters);

    public static JsonElement CallConfig(string method, Dictionary<string, object> parameters) =>
        Call(method, parameters);

    private static JsonElement Call(string method, Dictionary<string, object> parameters)
    {
        var svc = FindServiceScript();
        if (svc == null)
            throw new FileNotFoundException("找不到 service/cadzns_service/service.py（可用环境变量 CADZNS_SERVICE 指定）");

        var request = new Dictionary<string, object>
        {
            ["id"] = 1,
            ["method"] = method,
            ["params"] = parameters
        };
        string reqLine = JsonSerializer.Serialize(request, JsonOpts);

        var psi = new ProcessStartInfo("python", "-u \"" + svc + "\"")
        {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = new UTF8Encoding(false),
            StandardInputEncoding = new UTF8Encoding(false)
        };
        using var p = Process.Start(psi);
        if (p == null) throw new InvalidOperationException("无法启动 python 进程");
        p.StandardInput.WriteLine(reqLine);
        p.StandardInput.Close();
        string respLine = p.StandardOutput.ReadLine();
        string err = p.StandardError.ReadToEnd();
        p.WaitForExit(15000);
        if (string.IsNullOrEmpty(respLine))
            throw new InvalidOperationException("Python 服务无响应: " + (string.IsNullOrEmpty(err) ? "(stderr 为空)" : err.Trim()));
        using var doc = JsonDocument.Parse(respLine);
        var root = doc.RootElement;
        bool ok = root.TryGetProperty("ok", out var okEl) && okEl.GetBoolean();
        if (!ok)
        {
            string e = root.TryGetProperty("error", out var eEl) ? eEl.ToString() : "未知错误";
            throw new InvalidOperationException("Python 服务返回错误: " + e);
        }
        return root.GetProperty("result").Clone();
    }
}
