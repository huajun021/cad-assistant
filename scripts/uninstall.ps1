param(
  [string]$Target = '',
  [string]$AppDataPlugins = ''
)
$ErrorActionPreference = 'Stop'
if (-not $AppDataPlugins) { $AppDataPlugins = Join-Path $env:APPDATA 'Autodesk\ApplicationPlugins' }
$link = Join-Path $AppDataPlugins 'CadAssistant.bundle'
if (-not $Target) {
  if (Test-Path 'D:\') { $Target = 'D:\CadAssistant\CadAssistant.bundle' } else { $Target = $link }
}
$Target = [System.IO.Path]::GetFullPath($Target)
if ((Test-Path -LiteralPath $Target) -and -not (Test-Path (Join-Path $Target 'PackageContents.xml'))) {
  throw "目标目录不是 CAD智能助手 插件目录，拒绝删除: $Target"
}
$same = ($Target.TrimEnd('\') -ieq $link.TrimEnd('\'))
if ((-not $same) -and (Test-Path -LiteralPath $link)) {
  $item = Get-Item -LiteralPath $link -Force
  if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
    cmd /c rmdir "`"$link`"" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "无法移除自动加载目录联接: $link" }
    Write-Host "[uninstall] 已移除自动加载联接 $link"
  } elseif (Test-Path (Join-Path $link 'PackageContents.xml')) {
    Remove-Item -LiteralPath $link -Recurse -Force
  }
}
if (Test-Path -LiteralPath $Target) {
  Remove-Item -LiteralPath $Target -Recurse -Force
  $parent = Split-Path -Parent $Target
  if ($parent -and ((Split-Path -Leaf $parent) -ieq 'CadAssistant') -and (Test-Path -LiteralPath $parent)) {
    if (@(Get-ChildItem -LiteralPath $parent -Force).Count -eq 0) { Remove-Item -LiteralPath $parent -Force }
  }
  Write-Host "[uninstall] 已移除 $Target（重启 AutoCAD 生效）"
} else {
  Write-Host "[uninstall] 未安装: $Target"
}
