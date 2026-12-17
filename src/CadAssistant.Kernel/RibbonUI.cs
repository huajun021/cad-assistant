using System.Windows.Input;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.Windows;

namespace CadAssistant.Kernel;

public static class RibbonUI
{
    private const string TabId = "CADZNS_TAB";
    private static bool _hooked;

    public static void Initialize()
    {
        if (_hooked) return;
        _hooked = true;
        try { ComponentManager.ItemInitialized += OnItemInitialized; } catch { }
        try { EnsureTab(); } catch { }
    }

    public static void Dispose()
    {
        if (!_hooked) return;
        _hooked = false;
        try { ComponentManager.ItemInitialized -= OnItemInitialized; } catch { }
        try
        {
            var ribbon = ComponentManager.Ribbon;
            if (ribbon == null) return;
            foreach (var tab in ribbon.Tabs)
            {
                if (tab.Id == TabId)
                {
                    ribbon.Tabs.Remove(tab);
                    break;
                }
            }
        }
        catch { }
    }

    private static void OnItemInitialized(object sender, RibbonItemEventArgs e)
    {
        try { EnsureTab(); } catch { }
    }

    private static void EnsureTab()
    {
        var ribbon = ComponentManager.Ribbon;
        if (ribbon == null) return;
        foreach (var t in ribbon.Tabs)
            if (t.Id == TabId) return;

        var tab = new RibbonTab { Title = "CAD智能助手", Id = TabId };
        ribbon.Tabs.Add(tab);

        tab.Panels.Add(MakePanel("算量", "CADZNS_PANEL_CALC", new[]
        {
            MakeButton("桥架算量", "CADZNS_TRAY"),
            MakeButton("风管算量", "CADZNS_DUCT"),
            MakeButton("给排水算量", "CADZNS_PLUMB"),
            MakeButton("电气算量", "CADZNS_ELEC")
        }));
        tab.Panels.Add(MakePanel("结果与配置", "CADZNS_PANEL_RESULT", new[]
        {
            MakeButton("结果面板", "CADZNS_PANEL"),
            MakeButton("人工改判", "CADZNS_OVERRIDE"),
            MakeButton("证据定位", "CADZNS_EVIDENCE"),
            MakeButton("保温厚度", "CADZNS_INSUL"),
            MakeButton("映射规则", "CADZNS_MAP"),
            MakeButton("配置查看", "CADZNS_CONFIG"),
            MakeButton("导出Excel", "CADZNS_EXPORT"),
            MakeButton("帮助", "CADZNS_HELP")
        }));
    }

    private static RibbonPanel MakePanel(string title, string id, RibbonButton[] buttons)
    {
        var source = new RibbonPanelSource { Title = title, Id = id };
        var panel = new RibbonPanel { Source = source };
        foreach (var b in buttons) source.Items.Add(b);
        return panel;
    }

    private static RibbonButton MakeButton(string text, string command)
    {
        var b = new RibbonButton
        {
            Id = "CADZNS_BTN_" + command,
            Text = text,
            ShowText = true,
            Size = RibbonItemSize.Large,
            Orientation = System.Windows.Controls.Orientation.Vertical,
            CommandParameter = command,
            CommandHandler = new RelayCommand(p =>
            {
                KLog.W("ribbon exec param=" + (p == null ? "<null>" : p.GetType().Name + ":" + p.ToString()));
                ExecuteCommand(p as string ?? command);
            })
        };
        return b;
    }

    private static void ExecuteCommand(string cmd)
    {
        try
        {
            if (string.IsNullOrEmpty(cmd)) return;
            var doc = Application.DocumentManager.MdiActiveDocument;
            KLog.W("ribbon click: " + cmd + " doc=" + (doc != null ? doc.Name : "<null>"));
            if (doc != null) doc.SendStringToExecute(cmd + "\n", true, false, false);
        }
        catch (System.Exception ex)
        {
            KLog.W("ribbon err: " + ex);
        }
    }

    private sealed class RelayCommand : ICommand
    {
        private readonly Action<object> _execute;
        public RelayCommand(Action<object> execute) { _execute = execute; }
        public event EventHandler CanExecuteChanged { add { } remove { } }
        public bool CanExecute(object parameter) => true;
        public void Execute(object parameter) { _execute(parameter); }
    }
}
