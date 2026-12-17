namespace CadAssistant.Kernel;

public sealed class EntityRef
{
    public string Handle;
    public string DxfName;
    public double MinX, MinY, MaxX, MaxY, Z;
    public bool HasExtents;
    public double CurveLen;
    public bool HasCurveLen;
}

public sealed class TrayItem
{
    public string handle;
    public string kind;      // cabletray | trayfitting
    public string layer;
    public string style;
    public string type;
    public double width;
    public double height;
    public double width2;
    public double height2;
    public double startEl;
    public double endEl;
    public double cnEl;
    public double segLen;
    public string coverOn;
    public double shelfL;
    public double shelfBtw;
    public double length;    // mm, curve centre-line length
    public double minX, minY, maxX, maxY, z;
}

public sealed class HvacItem
{
    public string handle;
    public string kind;      // duct | fitting | equipment
    public string layer;
    public string material;  // Hvac_S2
    public string system;    // Hvac_S3
    public int runtime;      // 1 duct; fitting Hvac_Runtime; 0 equipment
    public double width;     // duct: Hvac_R2 (宽)
    public double height;    // duct: Hvac_R3 (高)
    public double length;    // mm, duct curve length
    public string category;  // equipment: Hvac_S4 (类别)
    public string spec;      // equipment: Hvac_S5 (规格)
    // raw fitting slots (semantics depend on runtime; see engine/duct.py)
    public double r3, r5, r6, r7, r8, r9, r10, r11, r12, r13, r14, r15, r16, r17, r18, r19, r21, r28, r34;
    // fitting arm endpoints (Hvac_Pt0/2/3/4/5) in drawing units(mm)
    public double p0x, p0y, p2x, p2y, p3x, p3y, p4x, p4y, p5x, p5y;
}

public sealed class PlumbItem
{
    public string handle;
    public string kind;            // pipe | fitting | valve | equipment
    public string layer;
    public string system;
    // pipe
    public string dnType;          // DN / dn / De (entget 301)
    public double dn;
    public double wallThick;
    public double length;          // mm, COM Length (== curve length)
    public double startEl, endEl;
    public string modelType;       // 模型图 / 系统图
    public double pscale;
    public string pipeWeight;
    public string insulateMaterial;
    public double insulateThick;
    public string flowDir;
    public double gradient;
    public string material;
    public string join;
    // fitting
    public string fittingType;
    // valve
    public string valveBlock;
    public double valveWidth;
    public double valveRatio;
    // equipment
    public string category;        // entget 300
    public string equipBlock;      // entget 2
    public string what, spec, unit; // block ATTDEF defaults (WHAT/SPEC/UNIT)
}

public sealed class T3PlumbItem
{
    public string kind = "";       // wpipe | wtext | winsert
    public string handle = "";
    public string layer = "";
    // wpipe
    public double length;          // mm, curve length
    public List<double[]> pts;     // vertices [[x,y],...]
    public bool closed;
    public double constantWidth;
    // wtext
    public string text = "";
    // winsert
    public string block = "";
    public string hints = "";      // block-def TEXT/ATTDEF defaults joined by '|'
    public double x, y;
}

public sealed class ElecItem
{
    public string kind = "";       // wire | device | ground | support | cabinet | conduit
    public string handle = "";
    public string layer = "";
    public string block = "";
    public string name = "";
    public string spec = "";       // conduit spec parsed from nearby text, e.g. SC20
    public Dictionary<string, string> attrs; // block attributes (cabinet etc.)
    public double length;          // mm, curve length (wire/ground/conduit)
}
