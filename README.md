# CAD智能助手 v0.1.0

AutoCAD 安装专业算量插件：桥架 / 通风空调 / 给排水 / 电气（支持天正 T30 原生对象与 t3 导出图），带证据链、人工改判、映射配置与 Excel 导出。

## 环境要求

- Windows 64 位，AutoCAD 2025 或 2026（R25.1–R26.0）
- Python 3.8+，`python` 已加入 PATH（只用标准库，无需 pip 安装依赖）
- 天正 T30 可选：天正原生对象场景需配合天正；t3 炸开图可直接识别

## 从源码构建

内核源码在 `src/CadAssistant.Kernel/`（.NET 10，x64），构建时需引用本机 AutoCAD 2026 的托管程序集（仓库不包含 Autodesk DLL）：

```powershell
dotnet build src\CadAssistant.Kernel\CadAssistant.Kernel.csproj -c Release -o build\out -p:AcadDir="D:\Program Files\Autodesk\AutoCAD 2026"
```

`AcadDir` 默认值为 `D:\Program Files\Autodesk\AutoCAD 2026`，AutoCAD 安装在其他位置时请通过 `-p:AcadDir=...` 指定。打包与安装程序生成见 `scripts/package.ps1`。

> 说明：`service/tests/` 中的部分离线回归测试依赖真实图纸导出的探针夹具文件（未随仓库分发），仅用于开发期对账；核心引擎与配置测试可直接运行。

## 安装（推荐：桌面安装程序）

双击运行 `CadAssistant-Setup-0.1.0.exe`：

1. 程序自动检测 AutoCAD 版本、Python 与安装状态；
2. 点击 **「安装」**（默认安装到 `D:\CadAssistant\CadAssistant.bundle`；D 盘不存在时回退到 `%APPDATA%\Autodesk\ApplicationPlugins\CadAssistant.bundle`。安装程序会在 `%APPDATA%\Autodesk\ApplicationPlugins\CadAssistant.bundle` 建立指向实际目录的目录联接，保证 AutoCAD 自动加载；无需管理员权限）；
3. 重新启动 AutoCAD，插件自动加载（无需 NETLOAD），Ribbon 出现「CAD智能助手」选项卡。

安装程序还会创建开始菜单快捷方式（使用手册 / 卸载）并登记到 Windows「应用和功能」，可在其中直接卸载或运行安装程序点击「卸载」。

静默安装（供批量部署）：

```powershell
CadAssistant-Setup-0.1.0.exe --silent
CadAssistant-Setup-0.1.0.exe --silent --target "D:\Tools\CadAssistant.bundle" --no-shortcut
CadAssistant-Setup-0.1.0.exe --uninstall --silent
```

> 安装/升级/卸载前请先关闭 AutoCAD。安装程序为单文件 .NET Framework 4.x WinForms 程序（Win10/11 自带运行时），无需额外依赖。

备选方式（脚本安装）：解压 `CadAssistant-0.1.0.zip` 后在解压目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

## 快速使用

| 命令 | 作用 |
| --- | --- |
| `CADZNS_TRAY` | 桥架算量 |
| `CADZNS_DUCT` | 风管算量 |
| `CADZNS_PLUMB` | 给排水算量（天正原生 / t3 导出图） |
| `CADZNS_ELEC` | 电气算量（配线/设备/防雷接地/支架/配电箱柜/配管） |
| `CADZNS_PANEL` | 结果面板 |
| `CADZNS_OVERRIDE` | 人工改判 / 取消改判 |
| `CADZNS_EVIDENCE` | 证据定位（选中源对象） |
| `CADZNS_INSUL` | 风管保温厚度录入 |
| `CADZNS_MAP` | 映射规则配置（6 段数字菜单） |
| `CADZNS_CONFIG` | 查看映射配置 / 记事本打开 |
| `CADZNS_EXPORT` | 导出 Excel（汇总 / 证据 / 说明 三表） |
| `CADZNS_HELP` | 帮助与手册路径 |

运行算量后在 DWG 同目录生成 `<图名>_<专业>工程量.csv` / `.json`，导出生成 `.xlsx`。

## 卸载

- 安装程序窗口点击「卸载」；
- 或开始菜单 →「CAD智能助手」→「卸载 CAD智能助手」；
- 或 Windows 设置 → 应用 → 已安装的应用 → CAD智能助手 → 卸载；
- 或运行 `CadAssistant-Setup-0.1.0.exe --uninstall --silent`；脚本安装则运行 `scripts\uninstall.ps1`。

## 用户手册

完整说明见 [docs/用户手册.html](docs/用户手册.html)（安装、命令、口径、人工改判、映射配置、Excel 导出、FAQ）。在 AutoCAD 中运行 `CADZNS_HELP` 可直接打开。

## 已知限制

- 只统计模型空间；最多三位小数；损耗与措施项目不计。
- 电气暂未实现回路归属、末端设备→配电箱归属；照明/动力平面配管管径待实机样本验证。
- 不做 GBQ7/GCCP7 等计价文件直写，仅导出 Excel/CSV/JSON。

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
