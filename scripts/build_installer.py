# -*- coding: utf-8 -*-
"""用 .NET Framework 自带 csc.exe 编译桌面安装程序：嵌入 bundle 负载 + WinForms 界面。

前置：dist/CadAssistant.bundle 已由 scripts/package.ps1 生成。
输出：dist/CadAssistant-Setup-<version>.exe（单文件，无运行时依赖，Win10/11 自带 .NET Framework 4.x 即可运行）。
"""
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VERSION = "0.1.0"


def find_csc():
    candidates = [
        r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe",
        r"C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    raise SystemExit("未找到 .NET Framework csc.exe")


def main():
    bundle = os.path.join(ROOT, "dist", "CadAssistant.bundle")
    if not os.path.exists(os.path.join(bundle, "PackageContents.xml")):
        raise SystemExit("缺少 dist/CadAssistant.bundle，请先运行 scripts/package.ps1")

    work = os.path.join(ROOT, "build", "installer")
    if os.path.isdir(work):
        shutil.rmtree(work)
    os.makedirs(work)

    payload = os.path.join(work, "payload.zip")
    count = 0
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as z:
        for base, _dirs, files in os.walk(bundle):
            for fn in files:
                full = os.path.join(base, fn)
                rel = os.path.relpath(full, os.path.dirname(bundle)).replace("\\", "/")
                z.write(full, rel)
                count += 1

    ver4 = VERSION + ".0"
    ver_cs = os.path.join(work, "VersionInfo.g.cs")
    with open(ver_cs, "w", encoding="utf-8-sig", newline="\n") as f:
        f.write("[assembly: System.Reflection.AssemblyTitle(\"CAD智能助手 安装程序\")]\n")
        f.write("[assembly: System.Reflection.AssemblyProduct(\"CAD智能助手\")]\n")
        f.write("[assembly: System.Reflection.AssemblyCompany(\"CAD智能助手\")]\n")
        f.write("[assembly: System.Reflection.AssemblyDescription(\"CAD智能助手 安装程序\")]\n")
        f.write("[assembly: System.Reflection.AssemblyVersion(\"%s\")]\n" % ver4)
        f.write("[assembly: System.Reflection.AssemblyFileVersion(\"%s\")]\n" % ver4)
        f.write("[assembly: System.Reflection.AssemblyInformationalVersion(\"%s\")]\n" % VERSION)

    setup_src = os.path.join(ROOT, "installer", "Setup.cs")
    if not os.path.exists(setup_src):
        raise SystemExit("缺少 installer/Setup.cs")
    # 源文件若被编辑器保存为无 BOM，csc 会按系统代码页读中文；统一为 UTF-8 BOM
    raw = open(setup_src, "rb").read()
    if not raw.startswith(b"\xef\xbb\xbf"):
        open(setup_src, "wb").write(b"\xef\xbb\xbf" + raw)

    fw = os.path.dirname(find_csc())
    out_exe = os.path.join(ROOT, "dist", "CadAssistant-Setup-%s.exe" % VERSION)
    if os.path.exists(out_exe):
        os.remove(out_exe)
    cmd = [
        find_csc(), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/utf8output",
        "/r:" + os.path.join(fw, "System.dll"),
        "/r:" + os.path.join(fw, "System.Core.dll"),
        "/r:" + os.path.join(fw, "System.Drawing.dll"),
        "/r:" + os.path.join(fw, "System.Windows.Forms.dll"),
        "/r:" + os.path.join(fw, "System.IO.Compression.dll"),
        "/r:" + os.path.join(fw, "System.IO.Compression.FileSystem.dll"),
        "/resource:" + payload + ",payload.zip",
        "/out:" + out_exe,
        setup_src, ver_cs,
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.stdout.decode("utf-8", "replace").strip()
    if out:
        print(out)
    if p.returncode != 0 or not os.path.exists(out_exe):
        raise SystemExit("安装程序编译失败")
    print("[installer] payload files=%d zip=%d bytes" % (count, os.path.getsize(payload)))
    print("[installer] exe=%s (%d bytes)" % (out_exe, os.path.getsize(out_exe)))


if __name__ == "__main__":
    main()
