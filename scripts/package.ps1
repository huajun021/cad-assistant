param([string]$Version = '0.1.0', [string]$OutDir = '')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $OutDir) { $OutDir = Join-Path $root 'dist' }
$build = Join-Path $root 'build\package_build'

Write-Host "[package] dotnet build -> $build"
dotnet build (Join-Path $root 'src\CadAssistant.Kernel\CadAssistant.Kernel.csproj') -c Release -o $build -v q -nologo
if ($LASTEXITCODE -ne 0) { throw 'dotnet build failed' }

$bundle = Join-Path $OutDir 'CadAssistant.bundle'
if (Test-Path $bundle) { Remove-Item $bundle -Recurse -Force }
$contents = Join-Path $bundle 'Contents'
New-Item -ItemType Directory -Force -Path $contents | Out-Null

Copy-Item (Join-Path $build 'CadAssistant.Kernel.dll') (Join-Path $contents 'CadAssistant.Kernel.dll') -Force
$lsp = Join-Path $build 'cadzns_measure.lsp'
if (-not (Test-Path $lsp)) { $lsp = Join-Path $root 'src\CadAssistant.Kernel\cadzns_measure.lsp' }
Copy-Item $lsp (Join-Path $contents 'cadzns_measure.lsp') -Force

$svcRoot = Join-Path $contents 'service'
New-Item -ItemType Directory -Force -Path $svcRoot | Out-Null
Copy-Item (Join-Path $root 'service\cadzns_service') (Join-Path $svcRoot 'cadzns_service') -Recurse -Force
Get-ChildItem -Path $svcRoot -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

$docDir = Join-Path $contents 'docs'
New-Item -ItemType Directory -Force -Path $docDir | Out-Null
Copy-Item (Join-Path $root 'docs\用户手册.html') (Join-Path $docDir '用户手册.html') -Force

$xml = [System.IO.File]::ReadAllText((Join-Path $root 'packaging\PackageContents.xml'), [System.Text.Encoding]::UTF8)
$xml = $xml.Replace('__VERSION__', $Version)
[System.IO.File]::WriteAllText((Join-Path $bundle 'PackageContents.xml'), $xml, (New-Object System.Text.UTF8Encoding($false)))

$stage = Join-Path $root 'build\package_stage'
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path (Join-Path $stage 'scripts') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $stage 'docs') | Out-Null
Copy-Item $bundle (Join-Path $stage 'CadAssistant.bundle') -Recurse -Force
Copy-Item (Join-Path $root 'scripts\install.ps1') (Join-Path $stage 'scripts\install.ps1') -Force
Copy-Item (Join-Path $root 'scripts\uninstall.ps1') (Join-Path $stage 'scripts\uninstall.ps1') -Force
Copy-Item (Join-Path $root 'docs\用户手册.html') (Join-Path $stage 'docs\用户手册.html') -Force
Copy-Item (Join-Path $root 'README.md') (Join-Path $stage 'README.md') -Force

$zip = Join-Path $OutDir ("CadAssistant-$Version.zip")
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $zip -CompressionLevel Optimal
Write-Host "[package] bundle: $bundle"
Write-Host "[package] zip   : $zip"
Write-Host "[package] 安装: 解压 zip 后运行 powershell -ExecutionPolicy Bypass -File scripts\install.ps1"
Write-Host "[package] 构建桌面安装程序 ..."
Push-Location $root
& cmd.exe /c "python scripts\build_installer.py"
$instRc = $LASTEXITCODE
Pop-Location
if ($instRc -ne 0) { throw 'installer build failed' }

