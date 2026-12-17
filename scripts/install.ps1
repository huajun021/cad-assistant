param(
  [string]$Source = '',
  [string]$Target = '',
  [string]$AppDataPlugins = ''
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $Source) { $Source = Join-Path $root 'dist\CadAssistant.bundle' }
if (-not (Test-Path (Join-Path $Source 'PackageContents.xml'))) {
  $alt = Join-Path $root 'CadAssistant.bundle'
  if (Test-Path (Join-Path $alt 'PackageContents.xml')) { $Source = $alt }
}
if (-not $AppDataPlugins) { $AppDataPlugins = Join-Path $env:APPDATA 'Autodesk\ApplicationPlugins' }
$link = Join-Path $AppDataPlugins 'CadAssistant.bundle'
if (-not $Target) {
  if (Test-Path 'D:\') { $Target = 'D:\CadAssistant\CadAssistant.bundle' } else { $Target = $link }
}
$Target = [System.IO.Path]::GetFullPath($Target)

if (-not (Test-Path (Join-Path $Source 'PackageContents.xml'))) {
  throw "未找到插件包 $Source，请先运行 scripts\package.ps1"
}
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
  Write-Warning '未检测到 python 命令；算量服务需要 Python 3.8+（并加入 PATH）。'
} else {
  Write-Host "[install] python: $($py.Source)"
}

$same = ($Target.TrimEnd('\') -ieq $link.TrimEnd('\'))
if (-not $same) {
  New-Item -ItemType Directory -Force -Path $AppDataPlugins | Out-Null
  if (Test-Path -LiteralPath $link) {
    $item = Get-Item -LiteralPath $link -Force
    if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
      cmd /c rmdir "`"$link`"" | Out-Null
      if ($LASTEXITCODE -ne 0) { throw "无法移除旧的自动加载目录联接: $link" }
    } elseif (Test-Path (Join-Path $link 'PackageContents.xml')) {
      Remove-Item -LiteralPath $link -Recurse -Force
    } else {
      throw "自动加载路径已存在且不是 CAD智能助手: $link"
    }
  }
}
$parent = Split-Path -Parent $Target
if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
if (Test-Path -LiteralPath $Target) { Remove-Item -LiteralPath $Target -Recurse -Force }
Copy-Item -Path $Source -Destination $Target -Recurse -Force
if (-not $same) {
  cmd /c mklink /J "`"$link`"" "`"$Target`"" | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "创建 AutoCAD 自动加载目录联接失败: $link -> $Target" }
  Write-Host "[install] 自动加载联接: $link -> $Target"
}
Write-Host "[install] 已安装到 $Target"
Write-Host '[install] 重新启动 AutoCAD 后将自动加载；命令: CADZNS_TRAY / CADZNS_DUCT / CADZNS_PLUMB / CADZNS_ELEC / CADZNS_PANEL / CADZNS_OVERRIDE / CADZNS_EVIDENCE / CADZNS_INSUL / CADZNS_MAP / CADZNS_CONFIG / CADZNS_EXPORT / CADZNS_HELP'
