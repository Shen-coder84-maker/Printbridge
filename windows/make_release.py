#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
生成 Windows 端的"双击即用"发布目录。

为什么要这个脚本：
  .bat / .vbs 在中文 Windows 上必须是 GBK（cp936）编码，否则 cmd 解析会错乱
  （典型症状：'cho' 不是内部或外部命令）。仓库里这些脚本以 UTF-8 存放便于阅读和 diff，
  本脚本负责转成 GBK 再发布。

用法：
  python make_release.py                # 只生成脚本 + 目录结构（轻量）
  python make_release.py --build-exe    # 额外用 PyInstaller 打包成单目录 exe（需 pyinstaller）
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "release", "PrintBridge-Windows")
SUMARRA_CANDIDATES = [
    os.path.join(ROOT, "tools", "SumatraPDF.exe"),
    os.path.join(HERE, "tools", "SumatraPDF.exe"),
]


def log(msg):
    print("[make_release] %s" % msg, flush=True)


def copy_scripts():
    """把 UTF-8 的 .bat/.vbs 转成 GBK 写到发布目录"""
    os.makedirs(OUT, exist_ok=True)
    count = 0
    for pattern in ("*.bat", "*.vbs"):
        for src in sorted(glob.glob(os.path.join(HERE, pattern))):
            text = open(src, "r", encoding="utf-8-sig").read()
            name = os.path.basename(src)
            # autostart.vbs 里的安装目录占位符替换成真实路径（VBS 字符串里 \ 无需转义）
            if name == "autostart.vbs":
                text = text.replace("__INSTALL_DIR__", OUT)
            text = text.replace("\r\n", "\n").replace("\n", "\r\n")
            dst = os.path.join(OUT, name)
            with open(dst, "wb") as f:
                f.write(text.encode("gbk", "replace"))   # GBK 失败字符用 ? 兜底
            count += 1
            log("脚本 -> %s" % name)

    # guard.vbs：守护脚本的 ASCII 副本，供 autostart.vbs 与外部引用
    guard_src = os.path.join(HERE, "守护启动.vbs")
    if os.path.isfile(guard_src):
        t = open(guard_src, "r", encoding="utf-8-sig").read()
        t = t.replace("\r\n", "\n").replace("\n", "\r\n")
        with open(os.path.join(OUT, "guard.vbs"), "wb") as f:
            f.write(t.encode("gbk", "replace"))
        count += 1
        log("脚本 -> guard.vbs（守护副本）")
    return count


def ensure_icon():
    """生成 exe 图标（ico 不入库）"""
    try:
        from PIL import Image
    except ImportError:
        log("未安装 Pillow，跳过图标（pip install pillow）")
        return None
    png = os.path.join(ROOT, "android", "app", "src", "main", "res", "drawable", "ic_app.png")
    if not os.path.isfile(png):
        log("图标源缺失，请先运行 android/make_icon.py")
        return None
    ico = os.path.join(HERE, "app.ico")
    Image.open(png).save(ico, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    log("图标 -> app.ico")
    return ico


def find_sumatra():
    for p in SUMARRA_CANDIDATES:
        if os.path.isfile(p):
            return p
    return None


def build_exe(ico):
    """PyInstaller onedir 打包（不要用 onefile：解包残留会导致重启失败）"""
    sumatra = find_sumatra()
    if not sumatra:
        log("！未找到 tools/SumatraPDF.exe —— 仍可打包，但 PDF 将只能走 pdfium")
        log("  下载：https://www.sumatrapdfreader.org/download-free-pdf-viewer")
    args = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onedir", "--windowed", "--name", "PrintBridge",
        "--add-data", "%s%sweb" % (os.path.join(HERE, "web"), os.pathsep),
        "--collect-all", "pypdfium2",
        "--hidden-import", "PIL.Image",
        "--hidden-import", "pypdf",
        "--exclude-module", "tkinter",
        "--distpath", os.path.join(ROOT, "release", "_build"),
        "--workpath", os.path.join(ROOT, "release", "_work"),
        "--specpath", os.path.join(ROOT, "release", "_work"),
        os.path.join(HERE, "server.py"),
    ]
    if ico:
        args[args.index("--name"):args.index("--name")] = ["--icon", ico]
    if sumatra:
        args[args.index("--collect-all"):args.index("--collect-all")] = [
            "--add-data", "%s%stools" % (sumatra, os.pathsep)]
    log("开始 PyInstaller 打包…")
    subprocess.run(args, check=True)
    built = os.path.join(ROOT, "release", "_build", "PrintBridge")
    for name in os.listdir(built):
        src = os.path.join(built, name)
        dst = os.path.join(OUT, name)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)
    shutil.rmtree(os.path.join(ROOT, "release", "_build"), ignore_errors=True)
    shutil.rmtree(os.path.join(ROOT, "release", "_work"), ignore_errors=True)
    log("exe 已放入发布目录")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build-exe", action="store_true", help="用 PyInstaller 打包 exe")
    a = ap.parse_args()

    shutil.rmtree(OUT, ignore_errors=True)
    n = copy_scripts()
    log("共转换 %d 个脚本（UTF-8 -> GBK）" % n)
    ico = ensure_icon() if a.build_exe else None
    if a.build_exe:
        build_exe(ico)
    log("完成：%s" % OUT)
    log("把整个 PrintBridge-Windows 文件夹拷到目标电脑，右键【放行防火墙.bat】管理员运行一次，再双击【启动服务.bat】")


if __name__ == "__main__":
    main()
