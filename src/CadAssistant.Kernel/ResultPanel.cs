using System.Diagnostics;
using System.Globalization;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Media;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.Windows;
using AcadApp = Autodesk.AutoCAD.ApplicationServices.Application;
using MessageBox = System.Windows.MessageBox;
using Window = System.Windows.Window;

namespace CadAssistant.Kernel;

public static class PaletteManager
{
    private static PaletteSet _ps;
    private static ResultPanel _panel;

    public static void Show()
    {
        var doc = AcadApp.DocumentManager.MdiActiveDocument;
        if (_ps == null)
        {
            _ps = new PaletteSet("CAD智能助手");
            _ps.Style = PaletteSetStyles.ShowAutoHideButton | PaletteSetStyles.ShowCloseButton | PaletteSetStyles.ShowPropertiesMenu;
            _ps.MinimumSize = new System.Drawing.Size(820, 460);
            _panel = new ResultPanel();
            _ps.AddVisual("算量结果", _panel);
            _ps.StateChanged += (s, e) => { if (_ps.Visible) _panel?.RefreshFromDoc(AcadApp.DocumentManager.MdiActiveDocument); };
        }
        _panel.RefreshFromDoc(doc);
        _ps.Visible = true;
    }

    public static void RefreshIfVisible()
    {
        if (_ps == null || !_ps.Visible) return;
        try { _panel?.RefreshFromDoc(AcadApp.DocumentManager.MdiActiveDocument); } catch { }
    }
}

public sealed class ResultPanel : System.Windows.Controls.UserControl
{
    private static readonly Brush OverrideBrush = new SolidColorBrush(Color.FromRgb(255, 244, 214));
    private static readonly Brush ClearBrush = Brushes.Transparent;

    private readonly TextBlock _lblInfo;
    private readonly DataGrid _grid;
    private Document _doc;

    public ResultPanel()
    {
        var root = new Grid { Margin = new Thickness(6) };
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        root.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });

        _lblInfo = new TextBlock { Text = "尚未算量", Margin = new Thickness(2, 2, 2, 6), TextTrimming = TextTrimming.CharacterEllipsis };
        Grid.SetRow(_lblInfo, 0);
        root.Children.Add(_lblInfo);

        var bar = new WrapPanel { Margin = new Thickness(0, 0, 0, 6) };
        bar.Children.Add(MakeButton("刷新", (s, e) => RefreshFromDoc(AcadApp.DocumentManager.MdiActiveDocument)));
        bar.Children.Add(MakeButton("桥架算量", (s, e) => RunCommand("CADZNS_TRAY")));
        bar.Children.Add(MakeButton("风管算量", (s, e) => RunCommand("CADZNS_DUCT")));
        bar.Children.Add(MakeButton("给排水算量", (s, e) => RunCommand("CADZNS_PLUMB")));
        bar.Children.Add(MakeButton("电气算量", (s, e) => RunCommand("CADZNS_ELEC")));
        bar.Children.Add(MakeButton("人工改判", OnOverride));
        bar.Children.Add(MakeButton("恢复改判", OnClearOverride));
        bar.Children.Add(MakeButton("证据定位", OnEvidence));
        bar.Children.Add(MakeButton("保温厚度", (s, e) => RunCommand("CADZNS_INSUL")));
        bar.Children.Add(MakeButton("映射规则", (s, e) => RunCommand("CADZNS_MAP")));
        bar.Children.Add(MakeButton("配置查看", (s, e) => RunCommand("CADZNS_CONFIG")));
        bar.Children.Add(MakeButton("导出Excel", (s, e) => RunCommand("CADZNS_EXPORT")));
        bar.Children.Add(MakeButton("帮助", (s, e) => RunCommand("CADZNS_HELP")));
        Grid.SetRow(bar, 1);
        root.Children.Add(bar);

        _grid = new DataGrid
        {
            AutoGenerateColumns = false,
            IsReadOnly = true,
            CanUserAddRows = false,
            CanUserDeleteRows = false,
            CanUserResizeRows = false,
            CanUserReorderColumns = false,
            SelectionMode = DataGridSelectionMode.Single,
            SelectionUnit = DataGridSelectionUnit.FullRow,
            HeadersVisibility = DataGridHeadersVisibility.Column,
            GridLinesVisibility = DataGridGridLinesVisibility.All,
            RowHeight = 22,
            Background = Brushes.White
        };
        var rowStyle = new Style(typeof(DataGridRow));
        rowStyle.Setters.Add(new Setter(DataGridRow.BackgroundProperty, new Binding("RowBrush")));
        _grid.RowStyle = rowStyle;

        AddCol("序号", "Idx", 42);
        AddCol("名称", "Name", 150);
        AddCol("规格", "Spec", 180);
        AddCol("单位", "Unit", 44);
        AddCol("数量", "Qty", 76);
        AddCol("原计算值", "Orig", 76);
        AddCol("依据条数", "SrcCount", 64);
        AddCol("明细", "Detail", 260);
        AddCol("改判原因", "Reason", 120);
        Grid.SetRow(_grid, 2);
        root.Children.Add(_grid);

        Content = root;
        FontSize = 12;
    }

    private static Button MakeButton(string text, RoutedEventHandler handler)
    {
        var b = new Button { Content = text, Padding = new Thickness(8, 3, 8, 3), Margin = new Thickness(0, 0, 4, 2), MinHeight = 24 };
        b.Click += handler;
        return b;
    }

    private void AddCol(string header, string path, double width)
    {
        var col = new DataGridTextColumn
        {
            Header = header,
            Binding = new Binding(path),
            Width = new DataGridLength(width),
            CanUserSort = false
        };
        _grid.Columns.Add(col);
    }

    private static string DisciplineLabel(string d)
    {
        if (d == "tray") return "桥架";
        if (d == "duct") return "通风";
        if (d == "elec") return "电气";
        if (d == "plumb_t3") return "给排水(t3导出图)";
        return "给排水";
    }

    private static string RowText(JsonObject row, string key)
    {
        var n = row?[key];
        if (n == null) return "";
        if (n is JsonValue v && v.TryGetValue<string>(out var s)) return s ?? "";
        return n.ToString();
    }

    private sealed class RowVm
    {
        public int Index { get; set; }
        public string Idx { get; set; } = "";
        public string Name { get; set; } = "";
        public string Spec { get; set; } = "";
        public string Unit { get; set; } = "";
        public string Qty { get; set; } = "";
        public string Orig { get; set; } = "";
        public string SrcCount { get; set; } = "";
        public string Detail { get; set; } = "";
        public string Reason { get; set; } = "";
        public Brush RowBrush { get; set; }
    }

    public void RefreshFromDoc(Document doc)
    {
        _doc = doc;
        _grid.ItemsSource = null;
        if (doc == null)
        {
            _lblInfo.Text = "没有活动图纸";
            return;
        }
        LatestState state;
        try { state = ResultStore.LoadLatest(doc); }
        catch (System.Exception ex)
        {
            _lblInfo.Text = "读取结果失败: " + ex.Message;
            return;
        }
        if (state == null || state.Applied["rows"] is not JsonArray rows || rows.Count == 0)
        {
            _lblInfo.Text = "图纸: " + doc.Name + " | 尚未算量，请点击上方算量按钮或运行 CADZNS_* 命令";
            return;
        }
        _lblInfo.Text = "图纸: " + doc.Name + " | 最近: " + DisciplineLabel(state.Discipline) + " " + state.Time
            + " | 行数: " + rows.Count + " | 改判: " + state.OverridesApplied;
        var list = new List<RowVm>();
        int idx = 0;
        foreach (var node in rows)
        {
            idx++;
            if (node is not JsonObject row) continue;
            bool overridden = row["overridden"] is JsonValue ov && ov.TryGetValue<bool>(out var b) && b;
            string reason = overridden ? ("已改判 原" + RowText(row, "computedQty") + (RowText(row, "overrideReason") == "" ? "" : " " + RowText(row, "overrideReason"))) : "";
            list.Add(new RowVm
            {
                Index = idx,
                Idx = idx.ToString(),
                Name = RowText(row, "name"),
                Spec = RowText(row, "spec"),
                Unit = RowText(row, "unit"),
                Qty = RowText(row, "qty"),
                Orig = overridden ? RowText(row, "computedQty") : "",
                SrcCount = RowText(row, "sourceCount"),
                Detail = RowText(row, "detail"),
                Reason = reason,
                RowBrush = overridden ? OverrideBrush : ClearBrush
            });
        }
        _grid.ItemsSource = list;
    }

    private void RunCommand(string cmd)
    {
        try
        {
            var doc = AcadApp.DocumentManager.MdiActiveDocument;
            doc?.SendStringToExecute(cmd + " ", true, false, false);
        }
        catch (System.Exception ex) { MessageBox.Show("命令发送失败: " + ex.Message); }
    }

    private bool EnsureSelection(out Document doc, out LatestState state, out int idx)
    {
        doc = AcadApp.DocumentManager.MdiActiveDocument ?? _doc;
        state = null;
        idx = _grid.SelectedItem is RowVm vm ? vm.Index : 0;
        if (doc == null) { MessageBox.Show("没有活动图纸"); return false; }
        if (idx <= 0) { MessageBox.Show("请先在表格中选择一行"); return false; }
        state = ResultStore.LoadLatest(doc);
        if (state == null || state.Raw["rows"] is not JsonArray rows || idx > rows.Count)
        {
            MessageBox.Show("结果已变化，请刷新后重试");
            return false;
        }
        return true;
    }

    private void OnOverride(object sender, RoutedEventArgs e)
    {
        if (!EnsureSelection(out var doc, out var state, out int idx)) return;
        var row = state.Applied["rows"][idx - 1] as JsonObject;
        string qty = RowText(row, "qty");
        string reason = RowText(row, "overrideReason");
        var dlg = new OverrideDialog(idx, RowText(row, "name") + " " + RowText(row, "spec"), qty, reason)
        {
            Owner = Window.GetWindow(this)
        };
        if (dlg.ShowDialog() != true) return;
        try
        {
            ResultStore.SetOverride(doc, state, idx, dlg.NewQty, dlg.Reason);
            doc.Editor.WriteMessage(dlg.NewQty.HasValue
                ? "\n[CAD智能助手] 已保存人工改判: 第" + idx + "行 新数量=" + dlg.NewQty.Value.ToString(CultureInfo.InvariantCulture)
                : "\n[CAD智能助手] 已取消第" + idx + "行人工改判");
            RefreshFromDoc(doc);
        }
        catch (System.Exception ex) { MessageBox.Show("改判保存失败: " + ex.Message); }
    }

    private void OnClearOverride(object sender, RoutedEventArgs e)
    {
        if (!EnsureSelection(out var doc, out var state, out int idx)) return;
        try
        {
            ResultStore.SetOverride(doc, state, idx, null, "");
            doc.Editor.WriteMessage("\n[CAD智能助手] 已取消第" + idx + "行人工改判");
            RefreshFromDoc(doc);
        }
        catch (System.Exception ex) { MessageBox.Show("取消改判失败: " + ex.Message); }
    }

    private void OnEvidence(object sender, RoutedEventArgs e)
    {
        if (!EnsureSelection(out var doc, out var state, out int idx)) return;
        try
        {
            var row = state.Applied["rows"][idx - 1] as JsonObject;
            var handles = new List<string>();
            if (row?["handles"] is JsonArray hs)
                foreach (var h in hs)
                {
                    var s = h?.ToString() ?? "";
                    if (s.Length > 0) handles.Add(s);
                }
            if (handles.Count == 0) { MessageBox.Show("该行没有句柄证据，请重新运行算量"); return; }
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
                doc.Editor.SetImpliedSelection(ids.ToArray());
                doc.Editor.WriteMessage("\n[CAD智能助手] 已在图中选中 " + ids.Count + " 个源对象（行 " + idx + "）");
            }
            else MessageBox.Show("未找到对应对象（可能已被删除或句柄失效）");
        }
        catch (System.Exception ex) { MessageBox.Show("证据定位失败: " + ex.Message); }
    }

    private sealed class OverrideDialog : Window
    {
        public double? NewQty { get; private set; }
        public string Reason { get; private set; } = "";
        private readonly TextBox _qty;
        private readonly TextBox _reason;

        public OverrideDialog(int idx, string title, string currentQty, string currentReason)
        {
            Title = "人工改判 - 第" + idx + "行";
            ResizeMode = ResizeMode.NoResize;
            WindowStartupLocation = WindowStartupLocation.CenterOwner;
            ShowInTaskbar = false;
            Width = 460;
            Height = 215;
            FontSize = 12;

            var grid = new Grid { Margin = new Thickness(12) };
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(150) });
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            for (int i = 0; i < 5; i++) grid.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });

            var lbl = new TextBlock { Text = title, TextTrimming = TextTrimming.CharacterEllipsis, Margin = new Thickness(0, 0, 0, 10) };
            Grid.SetRow(lbl, 0); Grid.SetColumnSpan(lbl, 2); grid.Children.Add(lbl);

            var l1 = new TextBlock { Text = "新数量（留空=取消改判）:", VerticalAlignment = VerticalAlignment.Center };
            Grid.SetRow(l1, 1); grid.Children.Add(l1);
            _qty = new TextBox { Text = currentQty, Margin = new Thickness(0, 3, 0, 3), Width = 110, HorizontalAlignment = HorizontalAlignment.Left };
            Grid.SetRow(_qty, 1); Grid.SetColumn(_qty, 1); grid.Children.Add(_qty);

            var l2 = new TextBlock { Text = "改判原因:", VerticalAlignment = VerticalAlignment.Center };
            Grid.SetRow(l2, 2); grid.Children.Add(l2);
            _reason = new TextBox { Text = currentReason, Margin = new Thickness(0, 3, 0, 3) };
            Grid.SetRow(_reason, 2); Grid.SetColumn(_reason, 1); grid.Children.Add(_reason);

            var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 14, 0, 0) };
            var ok = new Button { Content = "确定", Width = 80, Margin = new Thickness(0, 0, 8, 0), IsDefault = true };
            var cancel = new Button { Content = "取消", Width = 80, IsCancel = true };
            ok.Click += (s, e) =>
            {
                string q = _qty.Text.Trim();
                if (q == "")
                {
                    NewQty = null;
                    Reason = "";
                    DialogResult = true;
                    return;
                }
                if (!double.TryParse(q, NumberStyles.Float, CultureInfo.InvariantCulture, out double v) || v < 0)
                {
                    MessageBox.Show(this, "数量必须是 >=0 的数字", "人工改判", MessageBoxButton.OK, MessageBoxImage.Warning);
                    return;
                }
                NewQty = v;
                Reason = _reason.Text.Trim();
                DialogResult = true;
            };
            buttons.Children.Add(ok);
            buttons.Children.Add(cancel);
            Grid.SetRow(buttons, 4); Grid.SetColumnSpan(buttons, 2); grid.Children.Add(buttons);

            Content = grid;
        }
    }
}
