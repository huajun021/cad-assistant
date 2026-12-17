using System.Globalization;
using System.Reflection;

namespace CadAssistant.Kernel;

public static class ComBridge
{
    private static object Prop(object o, string name)
    {
        if (o == null) return null;
        try { return o.GetType().InvokeMember(name, BindingFlags.GetProperty, null, o, null); }
        catch { return null; }
    }

    private static object Call(object o, string name, params object[] args)
    {
        if (o == null) return null;
        try { return o.GetType().InvokeMember(name, BindingFlags.InvokeMethod, null, o, args); }
        catch { return null; }
    }

    private static string Str(object o, string name)
    {
        var v = Prop(o, name);
        return v == null ? "" : v.ToString().Trim();
    }

    private static double Num(object o, string name)
    {
        var v = Prop(o, name);
        if (v == null) return 0;
        try
        {
            double d = Convert.ToDouble(v);
            return (double.IsNaN(d) || double.IsInfinity(d)) ? 0 : d;
        }
        catch { return 0; }
    }

    private static void Point(object o, string name, out double x, out double y)
    {
        x = 0; y = 0;
        var v = Prop(o, name);
        if (v == null) return;
        try
        {
            if (v is double[] da)
            {
                if (da.Length >= 2) { x = da[0]; y = da[1]; }
            }
            else if (v is float[] fa)
            {
                if (fa.Length >= 2) { x = fa[0]; y = fa[1]; }
            }
            else if (v is Array arr && arr.Rank == 1 && arr.Length >= 2)
            {
                x = Convert.ToDouble(arr.GetValue(0));
                y = Convert.ToDouble(arr.GetValue(1));
            }
            else if (v is object[] oa && oa.Length >= 2)
            {
                x = Convert.ToDouble(oa[0]);
                y = Convert.ToDouble(oa[1]);
            }
            if (double.IsNaN(x) || double.IsInfinity(x) || double.IsNaN(y) || double.IsInfinity(y))
            {
                x = 0; y = 0;
            }
        }
        catch { x = 0; y = 0; }
    }

    public static object GetActiveDocument()
    {
        var app = Autodesk.AutoCAD.ApplicationServices.Application.AcadApplication;
        return Prop(app, "ActiveDocument");
    }

    public static TrayItem ReadTray(object comDoc, EntityRef r)
    {
        var t = new TrayItem
        {
            handle = r.Handle,
            layer = "",
            style = "",
            type = "",
            coverOn = "",
            minX = r.MinX, minY = r.MinY, maxX = r.MaxX, maxY = r.MaxY, z = r.Z
        };
        object o = Call(comDoc, "HandleToObject", r.Handle);
        if (o == null) return t;
        t.layer = Str(o, "Layer");
        if (r.DxfName == "TCH_CABLETRY")
        {
            t.kind = "cabletray";
            t.style = Str(o, "Style");
            t.type = Str(o, "Type");
            t.width = Num(o, "Width");
            t.height = Num(o, "Height");
            t.startEl = Num(o, "StartEl");
            t.endEl = Num(o, "EndEl");
            t.cnEl = Num(o, "CnEl");
            t.segLen = Num(o, "SegLen");
            t.coverOn = Str(o, "CoverOn");
            t.shelfL = Num(o, "SHELFL");
            t.shelfBtw = Num(o, "SHELFBTW");
        }
        else
        {
            t.kind = "trayfitting";
            t.style = Str(o, "Style");
            t.type = Str(o, "Type");
            t.width = Num(o, "Width");
            t.width2 = Num(o, "Width2");
            t.height = Num(o, "Height");
            t.height2 = Num(o, "Height2");
            t.cnEl = Num(o, "CnEl");
            t.coverOn = Str(o, "CoverOn");
        }
        return t;
    }

    public static HvacItem ReadHvac(object comDoc, EntityRef r)
    {
        var it = new HvacItem
        {
            handle = r.Handle,
            layer = "",
            material = "",
            system = "",
            category = "",
            spec = ""
        };
        object o = Call(comDoc, "HandleToObject", r.Handle);
        if (o == null) return it;
        it.layer = Str(o, "Layer");
        if (r.DxfName == "TCH_DBHVACDUCT")
        {
            it.kind = "duct";
            it.runtime = 1;
            it.width = Num(o, "Hvac_R2");
            it.height = Num(o, "Hvac_R3");
            it.material = Str(o, "Hvac_S2");
            it.system = Str(o, "Hvac_S3");
            it.length = r.HasCurveLen ? r.CurveLen : 0;
        }
        else if (r.DxfName == "TCH_DBHFITTING")
        {
            it.kind = "fitting";
            it.runtime = (int)System.Math.Round(Num(o, "Hvac_Runtime"));
            it.material = Str(o, "Hvac_S2");
            it.system = Str(o, "Hvac_S3");
            it.r3 = Num(o, "Hvac_R3");
            it.r5 = Num(o, "Hvac_R5");
            it.r6 = Num(o, "Hvac_R6");
            it.r7 = Num(o, "Hvac_R7");
            it.r8 = Num(o, "Hvac_R8");
            it.r9 = Num(o, "Hvac_R9");
            it.r10 = Num(o, "Hvac_R10");
            it.r11 = Num(o, "Hvac_R11");
            it.r12 = Num(o, "Hvac_R12");
            it.r13 = Num(o, "Hvac_R13");
            it.r14 = Num(o, "Hvac_R14");
            it.r15 = Num(o, "Hvac_R15");
            it.r16 = Num(o, "Hvac_R16");
            it.r17 = Num(o, "Hvac_R17");
            it.r18 = Num(o, "Hvac_R18");
            it.r19 = Num(o, "Hvac_R19");
            it.r21 = Num(o, "Hvac_R21");
            it.r28 = Num(o, "Hvac_R28");
            it.r34 = Num(o, "Hvac_R34");
            Point(o, "Hvac_Pt0", out it.p0x, out it.p0y);
            Point(o, "Hvac_Pt2", out it.p2x, out it.p2y);
            Point(o, "Hvac_Pt3", out it.p3x, out it.p3y);
            Point(o, "Hvac_Pt4", out it.p4x, out it.p4y);
            Point(o, "Hvac_Pt5", out it.p5x, out it.p5y);
        }
        else
        {
            it.kind = "equipment";
            it.system = Str(o, "Hvac_S3");
            it.category = Str(o, "Hvac_S4");
            it.spec = Str(o, "Hvac_S5");
        }
        return it;
    }

    private static double ParseNum(string s)
    {
        double d;
        return double.TryParse((s ?? "").Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out d)
               && !double.IsNaN(d) && !double.IsInfinity(d) ? d : 0;
    }

    public static PlumbItem ReadPlumb(object comDoc, EntityRef r, PlumbAttr a,
        Dictionary<string, Dictionary<string, string>> attdefs)
    {
        var it = new PlumbItem { handle = r.Handle, layer = "", system = "", dnType = "", fittingType = "" };
        object o = Call(comDoc, "HandleToObject", r.Handle);
        if (o != null) it.layer = Str(o, "Layer");
        if (r.DxfName == "TCH_PIPE")
        {
            it.kind = "pipe";
            it.dnType = a != null ? a.DnType : "";
            it.wallThick = a != null ? ParseNum(a.Thick) : 0;
            if (o != null)
            {
                it.system = Str(o, "SysType");
                it.dn = Num(o, "DNDiameter");
                it.length = Num(o, "Length");
                it.startEl = Num(o, "SElevation");
                it.endEl = Num(o, "EElevation");
                it.modelType = Str(o, "ModelType");
                it.pscale = Num(o, "PScale");
                it.pipeWeight = Str(o, "PipeWeight");
                it.insulateMaterial = Str(o, "InsulateMaterial");
                it.insulateThick = Num(o, "InsulateThick");
                it.flowDir = Str(o, "FlowDir");
                it.gradient = Num(o, "Gradient");
            }
            if (it.length <= 0 && r.HasCurveLen) it.length = r.CurveLen;
        }
        else if (r.DxfName == "TCH_PIPEFITTING")
        {
            it.kind = "fitting";
            if (o != null) it.fittingType = Str(o, "FittingType");
        }
        else if (r.DxfName == "TCH_PIPEVALVE")
        {
            it.kind = "valve";
            if (a != null)
            {
                it.system = a.Sys;
                it.valveBlock = a.Block;
                it.valveRatio = ParseNum(a.R141);
            }
            if (o != null) it.valveWidth = Num(o, "Width");
            if (it.valveWidth <= 0 && a != null) it.valveWidth = ParseNum(a.R140);
        }
        else if (r.DxfName == "TCH_EQUIPMENT")
        {
            it.kind = "equipment";
            it.category = a != null ? a.Category : "";
            it.equipBlock = a != null ? a.Block : "";
            Dictionary<string, string> att;
            if (attdefs != null && !string.IsNullOrEmpty(it.equipBlock)
                && attdefs.TryGetValue(it.equipBlock, out att))
            {
                string v;
                if (att.TryGetValue("WHAT", out v)) it.what = v;
                if (att.TryGetValue("SPEC", out v)) it.spec = v;
                if (att.TryGetValue("UNIT", out v)) it.unit = v;
            }
        }
        return it;
    }
}
