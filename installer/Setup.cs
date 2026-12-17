using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Win32;

namespace CadAssistant.Setup
{
    internal sealed class Options
    {
        public bool Silent;
        public bool Uninstall;
        public bool NoShortcut;
        public string Target;
    }

    internal static class Program
    {
        [STAThread]
        private static int Main(string[] args)
        {
            Options opts = ParseArgs(args);
            if (opts.Silent)
            {
                if (opts.Uninstall) return Uninstaller.Run(opts.Target);
                return Installer.Run(opts.Target, !opts.NoShortcut, null);
            }
            if (opts.Uninstall)
            {
                DialogResult r = MessageBox.Show(
                    "确定要卸载 CAD智能助手 吗？\r\n\r\n将移除插件目录与开始菜单快捷方式，不影响图纸内的算量数据。",
                    "卸载 CAD智能助手", MessageBoxButtons.YesNo, MessageBoxIcon.Question);
                if (r != DialogResult.Yes) return 0;
                int rc = Uninstaller.Run(opts.Target);
                if (rc == 0)
                    MessageBox.Show("卸载完成。若 AutoCAD 正在运行，请重启 AutoCAD。", "CAD智能助手", MessageBoxButtons.OK, MessageBoxIcon.Information);
                else if (rc == 2)
                    MessageBox.Show("检测到 AutoCAD 正在运行，请先关闭 AutoCAD 后重试卸载。", "CAD智能助手", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                else
                    MessageBox.Show("卸载未完全成功，请查看是否缺少权限或文件被占用。", "CAD智能助手", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return rc;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupForm(opts.Target));
            return 0;
        }

        private static Options ParseArgs(string[] args)
        {
            Options o = new Options();
            o.Target = Installer.DefaultTarget();
            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i];
                if (a == "--silent" || a == "/S") o.Silent = true;
                else if (a == "--uninstall") o.Uninstall = true;
                else if (a == "--no-shortcut") o.NoShortcut = true;
                else if (a == "--target" && i + 1 < args.Length) { o.Target = args[++i]; }
                else if (a.StartsWith("--target=")) o.Target = a.Substring("--target=".Length);
            }
            if (string.IsNullOrEmpty(o.Target)) o.Target = Installer.DefaultTarget();
            return o;
        }
    }

    internal static class Installer
    {
        public const string ProductName = "CAD智能助手";
        public const string AppVersion = "0.1.0";
        private const string ResourceName = "payload.zip";
        private const string UninstallRegPath = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\CadAssistant";

        public static string AppDataBundleTarget()
        {
            string appData = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
            return Path.Combine(appData, @"Autodesk\ApplicationPlugins\CadAssistant.bundle");
        }

        public static string DefaultTarget()
        {
            try
            {
                if (Directory.Exists("D:\\")) return @"D:\CadAssistant\CadAssistant.bundle";
            }
            catch { }
            return AppDataBundleTarget();
        }

        private static bool EntryExists(string path)
        {
            try { File.GetAttributes(path); return true; }
            catch { return false; }
        }

        public static bool IsReparsePoint(string path)
        {
            try { return (File.GetAttributes(path) & FileAttributes.ReparsePoint) == FileAttributes.ReparsePoint; }
            catch { return false; }
        }

        private static int RunCmd(string args, out string output)
        {
            ProcessStartInfo psi = new ProcessStartInfo("cmd.exe", "/c " + args);
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            using (Process p = Process.Start(psi))
            {
                string o = p.StandardOutput.ReadToEnd();
                string e = p.StandardError.ReadToEnd();
                p.WaitForExit();
                output = (o + " " + e).Trim();
                return p.ExitCode;
            }
        }

        public static void EnsureAutoLoadLink(string target, Action<string> log)
        {
            string link = AppDataBundleTarget();
            if (string.Equals(Path.GetFullPath(target).TrimEnd('\\'), Path.GetFullPath(link).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                return;
            string linkParent = Path.GetDirectoryName(link);
            if (!string.IsNullOrEmpty(linkParent)) Directory.CreateDirectory(linkParent);
            if (EntryExists(link))
            {
                if (IsReparsePoint(link))
                {
                    string rmOut;
                    if (RunCmd("rmdir \"" + link + "\"", out rmOut) != 0)
                        throw new IOException("无法替换旧的自动加载联接: " + rmOut);
                }
                else if (File.Exists(Path.Combine(link, "PackageContents.xml")))
                {
                    Directory.Delete(link, true);
                }
                else
                {
                    throw new IOException("自动加载路径已存在且不是 " + ProductName + ": " + link);
                }
            }
            string outText;
            int rc = RunCmd("mklink /J \"" + link + "\" \"" + target + "\"", out outText);
            if (rc != 0)
                throw new IOException("创建 AutoCAD 自动加载联接失败: " + outText);
            log("已建立 AutoCAD 自动加载目录联接: " + link + " -> " + target);
        }

        public static bool RemoveAutoLoadLink(string target)
        {
            string link = AppDataBundleTarget();
            if (string.Equals(Path.GetFullPath(target).TrimEnd('\\'), Path.GetFullPath(link).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                return true;
            if (!EntryExists(link)) return true;
            if (IsReparsePoint(link))
            {
                string outText;
                if (RunCmd("rmdir \"" + link + "\"", out outText) != 0) return false;
                return true;
            }
            if (File.Exists(Path.Combine(link, "PackageContents.xml")))
                Directory.Delete(link, true);
            return true;
        }

        public static string NormalizeTarget(string target)
        {
            if (string.IsNullOrEmpty(target)) target = DefaultTarget();
            target = Path.GetFullPath(target).TrimEnd(new char[] { '\\', '/' });
            if (target.EndsWith("ApplicationPlugins", StringComparison.OrdinalIgnoreCase) || target.EndsWith("Autodesk", StringComparison.OrdinalIgnoreCase))
                target = Path.Combine(target, "CadAssistant.bundle");
            return target;
        }

        public static string MenuFolder()
        {
            string programs = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
            return Path.Combine(programs, ProductName);
        }

        public static bool AutoCadRunning()
        {
            try { return Process.GetProcessesByName("acad").Length > 0; }
            catch { return false; }
        }

        public static string DetectAutoCad()
        {
            try
            {
                List<string> supported = new List<string>();
                List<string> other = new List<string>();
                using (RegistryKey root = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Autodesk\AutoCAD"))
                {
                    if (root != null)
                    {
                        foreach (string name in root.GetSubKeyNames())
                        {
                            if (name == "R25.1" || name == "R26.0") supported.Add(name);
                            else if (name.StartsWith("R")) other.Add(name);
                        }
                    }
                }
                if (supported.Count > 0)
                    return "已检测到受支持的 AutoCAD (" + string.Join(", ", supported.ToArray()) + "，对应 AutoCAD 2025/2026)";
                if (other.Count > 0)
                    return "仅检测到 " + string.Join(", ", other.ToArray()) + "，本插件要求 AutoCAD 2025/2026 (R25.1/R26.0)";
                return "未检测到 AutoCAD 2025/2026 (R25.1/R26.0)，安装后请确认宿主版本";
            }
            catch (Exception ex)
            {
                return "AutoCAD 检测失败: " + ex.Message;
            }
        }

        public static string DetectPython()
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo("python", "--version");
                psi.UseShellExecute = false;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                psi.CreateNoWindow = true;
                using (Process p = Process.Start(psi))
                {
                    string outp = p.StandardOutput.ReadToEnd();
                    string err = p.StandardError.ReadToEnd();
                    if (!p.WaitForExit(4000))
                    {
                        try { p.Kill(); } catch { }
                        return "python 检查超时";
                    }
                    string text = (outp + " " + err).Trim();
                    if (p.ExitCode == 0 && text.Length > 0)
                        return text + "（可用）";
                    return "未检测到可用的 python 命令（算量服务需要 Python 3.8+ 并加入 PATH）";
                }
            }
            catch
            {
                return "未检测到 python 命令（算量服务需要 Python 3.8+ 并加入 PATH）";
            }
        }

        public static bool IsInstalled(string target)
        {
            try { return File.Exists(Path.Combine(target, "PackageContents.xml")); }
            catch { return false; }
        }

        public static string InstalledVersion(string target)
        {
            try
            {
                string xml = File.ReadAllText(Path.Combine(target, "PackageContents.xml"), Encoding.UTF8);
                Match m = Regex.Match(xml, "AppVersion=\"([^\"]+)\"");
                return m.Success ? m.Groups[1].Value : "";
            }
            catch { return ""; }
        }

        private static void CopyDirectory(string src, string dst)
        {
            Directory.CreateDirectory(dst);
            foreach (string file in Directory.GetFiles(src))
            {
                string name = Path.GetFileName(file);
                File.Copy(file, Path.Combine(dst, name), true);
            }
            foreach (string dir in Directory.GetDirectories(src))
            {
                CopyDirectory(dir, Path.Combine(dst, Path.GetFileName(dir)));
            }
        }

        private static long DirectorySize(string dir)
        {
            long total = 0;
            foreach (string f in Directory.GetFiles(dir, "*", SearchOption.AllDirectories))
            {
                try { total += new FileInfo(f).Length; } catch { }
            }
            return total;
        }

        private static void CreateShortcut(string lnkPath, string targetPath, string arguments, string workingDir, string description)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(lnkPath));
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType == null) return;
            object shell = Activator.CreateInstance(shellType);
            object shortcut = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { lnkPath });
            Type scType = shortcut.GetType();
            scType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut, new object[] { targetPath });
            if (!string.IsNullOrEmpty(arguments))
                scType.InvokeMember("Arguments", BindingFlags.SetProperty, null, shortcut, new object[] { arguments });
            if (!string.IsNullOrEmpty(workingDir))
                scType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut, new object[] { workingDir });
            if (!string.IsNullOrEmpty(description))
                scType.InvokeMember("Description", BindingFlags.SetProperty, null, shortcut, new object[] { description });
            scType.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
        }

        private static void RegisterUninstall(string target, string setupCopy)
        {
            using (RegistryKey key = Registry.CurrentUser.CreateSubKey(UninstallRegPath))
            {
                if (key == null) return;
                key.SetValue("DisplayName", ProductName + " " + AppVersion);
                key.SetValue("DisplayVersion", AppVersion);
                key.SetValue("Publisher", ProductName);
                key.SetValue("InstallLocation", target);
                key.SetValue("UninstallString", "\"" + setupCopy + "\" --uninstall --target \"" + target + "\"");
                key.SetValue("QuietUninstallString", "\"" + setupCopy + "\" --uninstall --silent --target \"" + target + "\"");
                key.SetValue("DisplayIcon", setupCopy);
                key.SetValue("NoModify", 1, RegistryValueKind.DWord);
                key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                try { key.SetValue("EstimatedSize", (int)(DirectorySize(target) / 1024), RegistryValueKind.DWord); } catch { }
            }
        }

        public static int Run(string target, bool createShortcut, Action<string> log)
        {
            target = NormalizeTarget(target);
            Action<string> L = log != null ? log : delegate(string s) { };
            if (AutoCadRunning())
            {
                L("检测到 AutoCAD 正在运行，安装/升级前请先关闭 AutoCAD。");
                return 2;
            }
            string tempRoot = Path.Combine(Path.GetTempPath(), "CadAssistantSetup_" + Guid.NewGuid().ToString("N"));
            try
            {
                L("正在准备安装文件...");
                Stream res = Assembly.GetExecutingAssembly().GetManifestResourceStream(ResourceName);
                if (res == null) { L("安装包损坏：未找到内嵌资源 " + ResourceName); return 1; }
                Directory.CreateDirectory(tempRoot);
                string zipPath = Path.Combine(tempRoot, "payload.zip");
                using (FileStream fs = File.Create(zipPath)) { res.CopyTo(fs); }
                res.Close();
                string extractDir = Path.Combine(tempRoot, "extract");
                ZipFile.ExtractToDirectory(zipPath, extractDir);
                string srcBundle = Path.Combine(extractDir, "CadAssistant.bundle");
                if (!Directory.Exists(srcBundle)) { L("安装包损坏：缺少 CadAssistant.bundle"); return 1; }

                L("正在安装到 " + target);
                string parent = Path.GetDirectoryName(target);
                if (!string.IsNullOrEmpty(parent)) Directory.CreateDirectory(parent);
                if (Directory.Exists(target)) Directory.Delete(target, true);
                CopyDirectory(srcBundle, target);
                L("插件文件已复制 (" + Directory.GetFiles(target, "*", SearchOption.AllDirectories).Length + " 个文件)");
                EnsureAutoLoadLink(target, L);

                string localApp = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                string setupDir = Path.Combine(localApp, "CadAssistant");
                Directory.CreateDirectory(setupDir);
                string setupCopy = Path.Combine(setupDir, "CadAssistantSetup.exe");
                string currentExe = Assembly.GetExecutingAssembly().Location;
                if (!string.Equals(Path.GetFullPath(currentExe), Path.GetFullPath(setupCopy), StringComparison.OrdinalIgnoreCase))
                {
                    try { File.Copy(currentExe, setupCopy, true); } catch (Exception ex) { L("复制卸载程序失败: " + ex.Message); }
                }
                try { RegisterUninstall(target, setupCopy); }
                catch (Exception ex) { L("写入卸载信息失败: " + ex.Message); }

                if (createShortcut)
                {
                    try
                    {
                        string manual = Path.Combine(target, @"Contents\docs\用户手册.html");
                        string folder = MenuFolder();
                        CreateShortcut(Path.Combine(folder, "使用手册.lnk"), manual, "", Path.GetDirectoryName(manual), ProductName + " 用户手册");
                        CreateShortcut(Path.Combine(folder, "卸载 " + ProductName + ".lnk"), setupCopy, "--uninstall --target \"" + target + "\"", "", "卸载 " + ProductName);
                        L("已创建开始菜单快捷方式");
                    }
                    catch (Exception ex) { L("创建快捷方式失败: " + ex.Message); }
                }
                L("安装完成。请重新启动 AutoCAD，插件将自动加载。");
                return 0;
            }
            catch (Exception ex)
            {
                L("安装失败: " + ex.Message);
                return 1;
            }
            finally
            {
                try { if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, true); } catch { }
            }
        }
    }

    internal static class Uninstaller
    {
        public static int Run(string target)
        {
            target = Installer.NormalizeTarget(target);
            if (Installer.AutoCadRunning()) return 2;
            try
            {
                if (Directory.Exists(target) && !File.Exists(Path.Combine(target, "PackageContents.xml"))) return 1;
                if (!Installer.RemoveAutoLoadLink(target)) return 1;
                if (Directory.Exists(target)) Directory.Delete(target, true);
                string targetParent = Path.GetDirectoryName(target);
                if (!string.IsNullOrEmpty(targetParent) && string.Equals(Path.GetFileName(targetParent), "CadAssistant", StringComparison.OrdinalIgnoreCase) && Directory.Exists(targetParent))
                {
                    try { if (Directory.GetFileSystemEntries(targetParent).Length == 0) Directory.Delete(targetParent); }
                    catch { }
                }
                string menu = Installer.MenuFolder();
                if (Directory.Exists(menu)) Directory.Delete(menu, true);
                try { Registry.CurrentUser.DeleteSubKeyTree(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\CadAssistant", false); }
                catch { }
                string setupDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "CadAssistant");
                string currentDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? "";
                if (Directory.Exists(setupDir))
                {
                    if (string.Equals(Path.GetFullPath(setupDir).TrimEnd('\\'), Path.GetFullPath(currentDir).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                    {
                        try
                        {
                            ProcessStartInfo psi = new ProcessStartInfo("cmd.exe", "/c timeout /t 2 /nobreak >nul & rmdir /s /q \"" + setupDir + "\"");
                            psi.CreateNoWindow = true;
                            psi.UseShellExecute = false;
                            psi.WindowStyle = ProcessWindowStyle.Hidden;
                            Process.Start(psi);
                        }
                        catch { }
                    }
                    else
                    {
                        try { Directory.Delete(setupDir, true); } catch { }
                    }
                }
                return 0;
            }
            catch
            {
                return 1;
            }
        }
    }

    internal sealed class SetupForm : Form
    {
        private TextBox targetBox;
        private Label lblAutoCad;
        private Label lblPython;
        private Label lblInstalled;
        private CheckBox chkShortcut;
        private Button btnInstall;
        private Button btnUninstall;
        private Button btnManual;
        private Button btnOpenDir;
        private TextBox logBox;

        public SetupForm(string target)
        {
            Text = Installer.ProductName + " 安装程序 v" + Installer.AppVersion;
            ClientSize = new Size(640, 530);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            Font = new Font("Microsoft YaHei UI", 9F);

            Panel header = new Panel();
            header.Dock = DockStyle.Top;
            header.Height = 72;
            header.BackColor = Color.FromArgb(47, 85, 151);
            Label title = new Label();
            title.Text = Installer.ProductName + " 安装程序";
            title.ForeColor = Color.White;
            title.Font = new Font("Microsoft YaHei UI", 15F, FontStyle.Bold);
            title.AutoSize = true;
            title.Location = new Point(20, 10);
            header.Controls.Add(title);
            Label sub = new Label();
            sub.Text = "安装专业算量插件 · 版本 " + Installer.AppVersion + " · 支持 AutoCAD 2025/2026 (Win64)";
            sub.ForeColor = Color.FromArgb(220, 230, 245);
            sub.AutoSize = true;
            sub.Location = new Point(22, 42);
            header.Controls.Add(sub);
            Controls.Add(header);

            GroupBox grp = new GroupBox();
            grp.Text = "环境检测";
            grp.Location = new Point(20, 84);
            grp.Size = new Size(600, 108);
            lblAutoCad = new Label();
            lblAutoCad.AutoSize = true;
            lblAutoCad.Location = new Point(14, 24);
            grp.Controls.Add(lblAutoCad);
            lblPython = new Label();
            lblPython.AutoSize = true;
            lblPython.Location = new Point(14, 50);
            grp.Controls.Add(lblPython);
            lblInstalled = new Label();
            lblInstalled.AutoSize = true;
            lblInstalled.Location = new Point(14, 76);
            grp.Controls.Add(lblInstalled);
            Controls.Add(grp);

            Label lblTarget = new Label();
            lblTarget.Text = "安装目录:";
            lblTarget.AutoSize = true;
            lblTarget.Location = new Point(20, 208);
            Controls.Add(lblTarget);
            targetBox = new TextBox();
            targetBox.Text = target;
            targetBox.Location = new Point(92, 204);
            targetBox.Size = new Size(426, 24);
            Controls.Add(targetBox);
            Button btnBrowse = new Button();
            btnBrowse.Text = "浏览...";
            btnBrowse.Location = new Point(524, 203);
            btnBrowse.Size = new Size(96, 26);
            btnBrowse.Click += delegate
            {
                using (FolderBrowserDialog dlg = new FolderBrowserDialog())
                {
                    dlg.Description = "选择安装父目录（将在其中创建 CadAssistant.bundle）";
                    string cur = targetBox.Text.Trim();
                    string curParent = Path.GetDirectoryName(cur);
                    if (Directory.Exists(curParent)) dlg.SelectedPath = curParent;
                    if (dlg.ShowDialog(this) == DialogResult.OK)
                        targetBox.Text = Path.Combine(dlg.SelectedPath, "CadAssistant.bundle");
                }
            };
            Controls.Add(btnBrowse);

            chkShortcut = new CheckBox();
            chkShortcut.Text = "创建开始菜单快捷方式（使用手册 / 卸载）";
            chkShortcut.AutoSize = true;
            chkShortcut.Checked = true;
            chkShortcut.Location = new Point(92, 236);
            Controls.Add(chkShortcut);

            btnInstall = new Button();
            btnInstall.Text = "安装 / 更新";
            btnInstall.Location = new Point(20, 270);
            btnInstall.Size = new Size(132, 36);
            btnInstall.BackColor = Color.FromArgb(47, 85, 151);
            btnInstall.ForeColor = Color.White;
            btnInstall.FlatStyle = FlatStyle.Flat;
            btnInstall.Click += delegate { DoInstall(); };
            Controls.Add(btnInstall);
            btnUninstall = new Button();
            btnUninstall.Text = "卸载";
            btnUninstall.Location = new Point(162, 270);
            btnUninstall.Size = new Size(100, 36);
            btnUninstall.Click += delegate { DoUninstall(); };
            Controls.Add(btnUninstall);
            btnManual = new Button();
            btnManual.Text = "打开用户手册";
            btnManual.Location = new Point(272, 270);
            btnManual.Size = new Size(120, 36);
            btnManual.Click += delegate { OpenManual(); };
            Controls.Add(btnManual);
            btnOpenDir = new Button();
            btnOpenDir.Text = "打开安装目录";
            btnOpenDir.Location = new Point(402, 270);
            btnOpenDir.Size = new Size(120, 36);
            btnOpenDir.Click += delegate { OpenFolder(); };
            Controls.Add(btnOpenDir);

            Label lblLog = new Label();
            lblLog.Text = "日志:";
            lblLog.AutoSize = true;
            lblLog.Location = new Point(20, 318);
            Controls.Add(lblLog);
            logBox = new TextBox();
            logBox.Multiline = true;
            logBox.ReadOnly = true;
            logBox.ScrollBars = ScrollBars.Vertical;
            logBox.Location = new Point(20, 340);
            logBox.Size = new Size(600, 175);
            logBox.BackColor = Color.FromArgb(248, 249, 251);
            Controls.Add(logBox);

            Shown += delegate { UpdateStatus(); };
        }

        private void AppendLog(string msg)
        {
            logBox.AppendText("[" + DateTime.Now.ToString("HH:mm:ss") + "] " + msg + "\r\n");
        }

        private void UpdateStatus()
        {
            lblAutoCad.Text = "AutoCAD：" + Installer.DetectAutoCad();
            lblPython.Text = "Python：" + Installer.DetectPython();
            string target = targetBox.Text.Trim();
            bool installed = Installer.IsInstalled(target);
            string ver = installed ? Installer.InstalledVersion(target) : "";
            if (installed)
                lblInstalled.Text = "安装状态：已安装" + (ver.Length > 0 ? " (v" + ver + ")" : "") + "，可点击「安装 / 更新」覆盖升级";
            else
                lblInstalled.Text = "安装状态：未安装";
            btnInstall.Text = installed ? "更新 / 重装" : "安装";
            btnUninstall.Enabled = installed;
            btnManual.Enabled = installed;
            btnOpenDir.Enabled = Directory.Exists(target);
        }

        private void SetBusy(bool busy)
        {
            UseWaitCursor = busy;
            btnInstall.Enabled = !busy;
            btnUninstall.Enabled = !busy;
            btnManual.Enabled = !busy;
            btnOpenDir.Enabled = !busy;
            chkShortcut.Enabled = !busy;
            targetBox.Enabled = !busy;
            Application.DoEvents();
        }

        private void DoInstall()
        {
            if (Installer.AutoCadRunning())
            {
                MessageBox.Show(this, "检测到 AutoCAD 正在运行。\r\n请先关闭 AutoCAD 再安装或更新插件（否则 DLL 被占用无法覆盖）。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            string target = targetBox.Text.Trim();
            if (target.Length == 0)
            {
                MessageBox.Show(this, "请填写安装目录。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            SetBusy(true);
            AppendLog("开始安装到: " + target);
            int rc = 1;
            try
            {
                rc = Installer.Run(target, chkShortcut.Checked, AppendLog);
            }
            catch (Exception ex)
            {
                AppendLog("异常: " + ex.Message);
            }
            SetBusy(false);
            UpdateStatus();
            if (rc == 0)
                MessageBox.Show(this, "安装完成！\r\n\r\n请重新启动 AutoCAD，插件将自动加载。\r\n命令行输入 CADZNS_HELP 可查看命令与打开用户手册。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Information);
            else if (rc == 2)
                MessageBox.Show(this, "检测到 AutoCAD 正在运行，请先关闭 AutoCAD 后重试。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            else
                MessageBox.Show(this, "安装未完成，请查看下方日志。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Error);
        }

        private void DoUninstall()
        {
            if (Installer.AutoCadRunning())
            {
                MessageBox.Show(this, "检测到 AutoCAD 正在运行，请先关闭 AutoCAD 后再卸载。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            string target = targetBox.Text.Trim();
            DialogResult r = MessageBox.Show(this, "确定卸载 " + Installer.ProductName + " 吗？\r\n将移除插件目录与开始菜单快捷方式，不影响图纸内数据。", Installer.ProductName, MessageBoxButtons.YesNo, MessageBoxIcon.Question);
            if (r != DialogResult.Yes) return;
            SetBusy(true);
            AppendLog("开始卸载: " + target);
            int rc = Uninstaller.Run(target);
            SetBusy(false);
            UpdateStatus();
            if (rc == 0)
            {
                AppendLog("卸载完成。");
                MessageBox.Show(this, "卸载完成。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Information);
            }
            else if (rc == 2)
                MessageBox.Show(this, "检测到 AutoCAD 正在运行，请先关闭 AutoCAD 后重试。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            else
            {
                AppendLog("卸载失败（可能文件被占用或无权限）。");
                MessageBox.Show(this, "卸载未完全成功，请查看日志。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private void OpenManual()
        {
            string manual = Path.Combine(targetBox.Text.Trim(), @"Contents\docs\用户手册.html");
            if (!File.Exists(manual))
            {
                MessageBox.Show(this, "未找到用户手册，请先安装插件。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            try { Process.Start(new ProcessStartInfo(manual) { UseShellExecute = true }); }
            catch (Exception ex) { AppendLog("打开手册失败: " + ex.Message); }
        }

        private void OpenFolder()
        {
            string target = targetBox.Text.Trim();
            if (!Directory.Exists(target))
            {
                MessageBox.Show(this, "安装目录尚不存在。", Installer.ProductName, MessageBoxButtons.OK, MessageBoxIcon.Information);
                return;
            }
            try { Process.Start(new ProcessStartInfo("explorer.exe", "\"" + target + "\"") { UseShellExecute = true }); }
            catch (Exception ex) { AppendLog("打开目录失败: " + ex.Message); }
        }
    }
}
