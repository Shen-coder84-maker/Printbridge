# -*- coding: utf-8 -*-
"""
打印引擎：把本地文件真正打印到 USB 打印机。
- 图片：GDI StretchDIBits 直打（不依赖第三方打印工具），支持多页 TIFF
- PDF：SumatraPDF 静默打印 -> 系统 print 动词 -> 失败抛异常
- Office/其他：系统 print / printto 动词（WPS、Office 均注册）
全部通过 ctypes 调用 Win32，无第三方依赖（图片解码可选 Pillow）。
"""
import ctypes
import os
import shutil
import subprocess
import time
from ctypes import wintypes

gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
winspool = ctypes.WinDLL("winspool.drv", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp", ".tif", ".tiff", ".dib"}
PDF_EXT = {".pdf"}

# ---------- Win32 结构体 ----------
class DOCINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_int),
        ("lpszDocName", wintypes.LPCWSTR),
        ("lpszOutput", wintypes.LPCWSTR),
        ("lpszDatatype", wintypes.LPCWSTR),
        ("fwType", wintypes.DWORD),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class PRINTER_INFO_4W(ctypes.Structure):
    _fields_ = [
        ("pPrinterName", wintypes.LPWSTR),
        ("pServerName", wintypes.LPWSTR),
        ("Attributes", wintypes.DWORD),
    ]


gdi32.CreateDCW.restype = wintypes.HDC
gdi32.CreateDCW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.StartDocW.argtypes = [wintypes.HDC, ctypes.POINTER(DOCINFOW)]
gdi32.StartPage.argtypes = [wintypes.HDC]
gdi32.EndPage.argtypes = [wintypes.HDC]
gdi32.EndDoc.argtypes = [wintypes.HDC]
gdi32.AbortDoc.argtypes = [wintypes.HDC]
gdi32.GetDeviceCaps.argtypes = [wintypes.HDC, ctypes.c_int]
gdi32.StretchDIBits.argtypes = [
    wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_void_p, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT, wintypes.DWORD,
]

HORZRES, VERTRES = 8, 10
LOGPIXELSX, LOGPIXELSY = 88, 90
PHYSICALWIDTH, PHYSICALHEIGHT = 110, 111
PHYSICALOFFSETX, PHYSICALOFFSETY = 112, 113
DIB_RGB_COLORS, SRCCOPY = 0, 0x00CC0020


class PrintError(Exception):
    pass


# ---------------- 纸张方向（DEVMODE） ----------------
DM_OUT_BUFFER = 0x2
DM_IN_BUFFER = 0x8
DM_ORIENTATION = 0x1
DMORIENT_PORTRAIT = 1
DMORIENT_LANDSCAPE = 2
DEVMODE_OFF_FIELDS = 72       # DEVMODEW: dmFields
DEVMODE_OFF_ORIENTATION = 76  # DEVMODEW: dmOrientation（union 起始）

winspool.DocumentPropertiesW.restype = ctypes.c_long
winspool.DocumentPropertiesW.argtypes = [
    wintypes.HWND, wintypes.HANDLE, wintypes.LPWSTR,
    ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
]


def _open_printer_dc(printer, landscape=False):
    """按指定纸张方向打开打印机 DC。返回 (hdc, 方向是否生效)"""
    try:
        need = winspool.DocumentPropertiesW(None, None, printer, None, None, 0)
        if need > 0:
            buf = ctypes.create_string_buffer(need)
            if winspool.DocumentPropertiesW(None, None, printer, buf, None, DM_OUT_BUFFER) >= 0:
                import struct
                fields = struct.unpack_from("<I", buf, DEVMODE_OFF_FIELDS)[0] | DM_ORIENTATION
                struct.pack_into("<I", buf, DEVMODE_OFF_FIELDS, fields)
                struct.pack_into("<h", buf, DEVMODE_OFF_ORIENTATION,
                                 DMORIENT_LANDSCAPE if landscape else DMORIENT_PORTRAIT)
                winspool.DocumentPropertiesW(None, None, printer, buf, buf,
                                             DM_IN_BUFFER | DM_OUT_BUFFER)
                hdc = gdi32.CreateDCW("WINSPOOL", printer, None, ctypes.byref(buf))
                if hdc:
                    return hdc, True
    except Exception as e:
        _log("设置纸张方向失败：%s" % e)
    return gdi32.CreateDCW("WINSPOOL", printer, None, None), False


def decide_orientation(orient, w, h):
    """返回 (paper, rotate)：paper = portrait|landscape；rotate = 是否顺时针转 90°"""
    o = (orient or "auto").strip().lower()
    if o in ("landscape", "横向", "横", "horiz", "horizontal"):
        # 纸横向；内容本身是竖的才需要转，保证铺满
        return "landscape", (w <= h)
    if o in ("portrait", "纵向", "竖", "vert", "vertical"):
        return "portrait", False
    return ("landscape" if w > h else "portrait"), False


def orient_text(orient):
    o = (orient or "auto").strip().lower()
    if o in ("landscape", "横向", "横", "horiz", "horizontal"):
        return "横向"
    if o in ("portrait", "纵向", "竖", "vert", "vertical"):
        return "纵向"
    return "自动"


LOG = None  # server 启动时注入日志函数


def _log(msg):
    if LOG:
        try:
            LOG(msg)
        except Exception:
            pass


CREATE_NO_WINDOW = 0x08000000


# ---------------- 页码范围解析 ----------------
def normalize_pages(expr):
    """'1-3,5' / 'odd' / 'even' / '全部' -> (mode, values)
    mode: all | list | odd | even"""
    if expr is None:
        return "all", []
    s = str(expr).strip().lower()
    if s in ("", "all", "*", "全部", "所有", "-"):
        return "all", []
    if s in ("odd", "奇数", "奇数页", "单页"):
        return "odd", []
    if s in ("even", "偶数", "偶数页", "双页"):
        return "even", []
    pages = set()
    valid = False
    for part in s.replace("，", ",").replace("、", ",").replace(" ", ",").replace(";", ",").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            try:
                start = int(a) if a.strip() else 1
                end = int(b) if b.strip() else 9999
            except ValueError:
                continue
            if start > end:
                start, end = end, start
            start = max(1, start)
            end = min(9999, end)
            pages.update(range(start, end + 1))
            valid = True
        else:
            try:
                v = int(part)
                if v >= 1:
                    pages.add(v)
                    valid = True
            except ValueError:
                continue
    if not valid:
        return "all", []
    return "list", sorted(pages)


def compress_ranges(values):
    """[1,2,3,5] -> '1-3,5'"""
    if not values:
        return ""
    out, start, prev = [], values[0], values[0]
    for v in values[1:]:
        if v == prev + 1:
            prev = v
            continue
        out.append(str(start) if start == prev else "%d-%d" % (start, prev))
        start = prev = v
    out.append(str(start) if start == prev else "%d-%d" % (start, prev))
    return ",".join(out)


def sumatra_pages(expr):
    """转成 SumatraPDF -print-settings 的页码语法；None 表示全部"""
    mode, values = normalize_pages(expr)
    if mode == "all":
        return None
    if mode == "odd":
        return "odd"
    if mode == "even":
        return "even"
    return compress_ranges(values)


def pick_frames(expr, total):
    """图片帧过滤：返回 0-based 索引列表。页码超范围自动忽略。"""
    mode, values = normalize_pages(expr)
    if mode == "all" or total <= 1:
        return list(range(total))
    if mode == "odd":
        return [i for i in range(total) if (i + 1) % 2 == 1]
    if mode == "even":
        return [i for i in range(total) if (i + 1) % 2 == 0]
    idx = [v - 1 for v in values if 1 <= v <= total]
    return idx or list(range(total))


def describe_pages(expr):
    mode, values = normalize_pages(expr)
    if mode == "all":
        return "全部"
    if mode == "odd":
        return "奇数页"
    if mode == "even":
        return "偶数页"
    return compress_ranges(values)



# ---------- 打印机枚举 ----------
def list_printers():
    """返回本地/已连接打印机名称列表"""
    flags = 0x2 | 0x4  # PRINTER_ENUM_LOCAL | PRINTER_ENUM_CONNECTIONS
    needed = wintypes.DWORD(0)
    returned = wintypes.DWORD(0)
    winspool.EnumPrintersW(flags, None, 4, None, 0, ctypes.byref(needed), ctypes.byref(returned))
    if needed.value == 0:
        return []
    buf = ctypes.create_string_buffer(needed.value)
    ok = winspool.EnumPrintersW(flags, None, 4, buf, needed.value,
                                ctypes.byref(needed), ctypes.byref(returned))
    if not ok:
        return []
    arr = ctypes.cast(buf, ctypes.POINTER(PRINTER_INFO_4W * returned.value)).contents
    return [arr[i].pPrinterName for i in range(returned.value)]


def default_printer():
    size = wintypes.DWORD(0)
    winspool.GetDefaultPrinterW(None, ctypes.byref(size))
    if size.value == 0:
        return None
    buf = ctypes.create_unicode_buffer(size.value)
    if not winspool.GetDefaultPrinterW(buf, ctypes.byref(size)):
        return None
    return buf.value


def resolve_printer(name=""):
    """配置为空时回退系统默认打印机"""
    if name and name.strip():
        return name.strip()
    d = default_printer()
    if not d:
        raise PrintError("未检测到任何打印机，请先在 Windows 中安装并设为默认打印机")
    return d


# ---------- 图片打印（GDI 直打） ----------
def _load_frames(path, rotate=False):
    """返回 [(width, height, bgr_bytes, row_bytes)]，多页 TIFF 返回多帧"""
    try:
        from PIL import Image
    except ImportError as e:
        raise PrintError("缺少 Pillow，无法直接渲染图片：%s" % e)

    frames = []
    with Image.open(path) as im:
        n = getattr(im, "n_frames", 1)
        for i in range(n):
            try:
                im.seek(i)
            except EOFError:
                break
            frame = im.convert("RGB")
            if rotate:
                frame = frame.rotate(-90, expand=True)  # 顺时针 90°
            w, h = frame.size
            # 24bpp BGR + 行 4 字节对齐，比 32bpp 兼容性更好
            raw = frame.tobytes("raw", "BGR")
            row = w * 3
            pad = (4 - row % 4) % 4
            if pad:
                stride = row + pad
                out = bytearray(stride * h)
                for y in range(h):
                    out[y * stride:y * stride + row] = raw[y * row:(y + 1) * row]
                raw = bytes(out)
                row = stride
            frames.append((w, h, raw, row))
    if not frames:
        raise PrintError("图片解码失败或为空：%s" % os.path.basename(path))
    return frames


def _print_frames(frames, printer, copies=1, margin_mm=5.0, fit="contain",
                  doc_name="", warn="", engine="gdi", paper="portrait"):
    """把已解码的位图帧依次送到打印机（GDI 直打）；paper 决定纸张方向"""
    printer = resolve_printer(printer)
    hdc, paper_ok = _open_printer_dc(printer, landscape=(paper == "landscape"))
    if not hdc:
        raise PrintError("无法打开打印机 '%s'（错误码 %d）" % (printer, ctypes.get_last_error()))
    if not paper_ok:
        warn = (warn + "；" if warn else "") + "打印机未接受横向设置，已按默认方向打印"
    doc = DOCINFOW(ctypes.sizeof(DOCINFOW), doc_name or "PrintBridge", None, None, 0)
    ok = False
    try:
        dpi_x = gdi32.GetDeviceCaps(hdc, LOGPIXELSX) or 300
        dpi_y = gdi32.GetDeviceCaps(hdc, LOGPIXELSY) or 300
        pw = gdi32.GetDeviceCaps(hdc, PHYSICALWIDTH) or gdi32.GetDeviceCaps(hdc, HORZRES)
        ph = gdi32.GetDeviceCaps(hdc, PHYSICALHEIGHT) or gdi32.GetDeviceCaps(hdc, VERTRES)
        off_x = gdi32.GetDeviceCaps(hdc, PHYSICALOFFSETX)
        off_y = gdi32.GetDeviceCaps(hdc, PHYSICALOFFSETY)
        margin = int(round(margin_mm / 25.4 * dpi_x))
        area_x = -off_x + margin
        area_y = -off_y + margin
        area_w = max(1, pw - 2 * margin)
        area_h = max(1, ph - 2 * margin)

        if gdi32.StartDocW(hdc, ctypes.byref(doc)) <= 0:
            raise PrintError("StartDocW 失败（错误码 %d）" % ctypes.get_last_error())

        for _ in range(max(1, int(copies))):
            for (w, h, raw, row) in frames:
                gdi32.StartPage(hdc)
                scale = min(area_w / w, area_h / h) if fit != "fill" else max(area_w / w, area_h / h)
                dw, dh = max(1, int(w * scale)), max(1, int(h * scale))
                dx = area_x + (area_w - dw) // 2
                dy = area_y + (area_h - dh) // 2
                bi = BITMAPINFOHEADER()
                bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
                bi.biWidth = w
                bi.biHeight = -h  # 负数 = 自上而下
                bi.biPlanes = 1
                bi.biBitCount = 24
                bi.biCompression = 0  # BI_RGB
                bi.biSizeImage = len(raw)
                buf = ctypes.create_string_buffer(raw, len(raw))
                r = gdi32.StretchDIBits(hdc, dx, dy, dw, dh, 0, 0, w, h,
                                        buf, ctypes.byref(bi), DIB_RGB_COLORS, SRCCOPY)
                if r == 0 or r == -1:
                    gdi32.EndPage(hdc)
                    raise PrintError("StretchDIBits 渲染失败（错误码 %d）" % ctypes.get_last_error())
                gdi32.EndPage(hdc)

        if gdi32.EndDoc(hdc) <= 0:
            raise PrintError("EndDoc 失败（错误码 %d）" % ctypes.get_last_error())
        ok = True
    finally:
        if not ok:
            try:
                gdi32.AbortDoc(hdc)
            except Exception:
                pass
        gdi32.DeleteDC(hdc)
    return {"engine": engine, "pages": len(frames) * max(1, int(copies)),
            "printer": printer, "warning": warn, "paper": paper}


def print_image(path, printer, copies=1, margin_mm=5.0, fit="contain", doc_name=None,
                pages=None, orient="auto"):
    # 先按原图尺寸决定纸向与是否旋转，再解码
    try:
        from PIL import Image
        with Image.open(path) as im:
            w0, h0 = im.size
    except Exception:
        w0 = h0 = 1
    paper, rotate = decide_orientation(orient, w0, h0)

    all_frames = _load_frames(path, rotate=rotate)
    picked = pick_frames(pages, len(all_frames))
    frames = [all_frames[i] for i in picked]
    warn = ""
    if pages and len(picked) < len(all_frames):
        warn = "已按页码范围打印 %d/%d 页" % (len(picked), len(all_frames))
    return _print_frames(frames, printer, copies, margin_mm, fit,
                         doc_name or os.path.basename(path), warn, "gdi", paper)


def _pil_to_frame(pil):
    """PIL 图像 -> GDI 可用帧 (w, h, BGR 字节, 行宽)；行按 4 字节对齐"""
    pil = pil.convert("RGB")
    w, h = pil.size
    raw = pil.tobytes("raw", "BGR")
    row = w * 3
    pad = (4 - row % 4) % 4
    if pad:
        stride = row + pad
        out = bytearray(stride * h)
        for y in range(h):
            out[y * stride:y * stride + row] = raw[y * row:(y + 1) * row]
        raw = bytes(out)
        row = stride
    return (w, h, raw, row)


def print_pdf_pdfium(path, printer, copies=1, config=None, pages=None, orient="auto"):
    """PDF：用 pdfium 在进程内渲染成位图再走 GDI —— 不依赖外部程序，页码精确"""
    config = config or {}
    try:
        import pypdfium2 as pdfium
    except ImportError as e:
        raise PrintError("缺少 pypdfium2（%s）" % e)
    try:
        pdf = pdfium.PdfDocument(path)
    except Exception as e:
        raise PrintError("PDF 打开失败（可能已加密或损坏）：%s" % e)
    try:
        total = len(pdf)
        if total <= 0:
            raise PrintError("PDF 没有可打印页面")
        idx = pick_frames(pages, total)
        # 用第一页的页面尺寸（点）决定纸向与是否需要旋转
        try:
            w0 = float(pdf[idx[0]].get_width())
            h0 = float(pdf[idx[0]].get_height())
        except Exception:
            w0 = h0 = 1.0
        paper, rotate = decide_orientation(orient, w0, h0)

        dpi = int(config.get("pdf_dpi", 200))
        scale = dpi / 72.0
        frames = []
        for i in idx:
            pil = pdf[i].render(scale=scale).to_pil()
            if rotate:
                pil = pil.rotate(-90, expand=True)  # 顺时针 90°
            frames.append(_pil_to_frame(pil))
        warn = ""
        if pages and len(idx) < total:
            warn = "已按页码范围打印 %d/%d 页" % (len(idx), total)
        return _print_frames(frames, printer, copies,
                             margin_mm=float(config.get("margin_mm", 5.0)),
                             fit=config.get("image_fit", "contain"),
                             doc_name=os.path.basename(path), warn=warn,
                             engine="pdfium", paper=paper)
    finally:
        try:
            pdf.close()
        except Exception:
            pass


# ---------- Shell 打印动词 ----------
def shell_print(path, printer, verb="print", args=None):
    """调用关联程序的 print/printto 动词。返回 (ok, 说明)"""
    workdir = os.path.dirname(path)
    rc = shell32.ShellExecuteW(None, verb, path, args, workdir, 0)  # SW_HIDE
    if rc > 32:
        return True, "%s 动词已提交（返回 %d）" % (verb, rc)
    return False, "%s 动词失败（返回 %d）" % (verb, rc)


def _find_sumatra(config):
    """定位 SumatraPDF：配置 > tools 目录 > 常见安装路径"""
    cands = []
    if config.get("sumatra_path"):
        cands.append(config["sumatra_path"])
    import sys as _sys
    if getattr(_sys, "frozen", False):
        app_dir = os.path.dirname(_sys.executable)
        cands += [os.path.join(app_dir, "tools", "SumatraPDF.exe"),
                  os.path.join(app_dir, "SumatraPDF.exe")]
    base = os.path.dirname(os.path.abspath(__file__))
    cands += [
        os.path.join(base, "tools", "SumatraPDF.exe"),
        os.path.join(base, "SumatraPDF.exe"),
        os.path.join(getattr(_sys, "_MEIPASS", base), "tools", "SumatraPDF.exe"),
        r"C:\Program Files\SumatraPDF\SumatraPDF.exe",
        r"C:\Program Files (x86)\SumatraPDF\SumatraPDF.exe",
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    found = shutil.which("SumatraPDF.exe")
    return found


def print_pdf(path, printer, copies=1, config=None, duplex=False, pages=None, orient="auto"):
    config = config or {}
    printer = resolve_printer(printer)
    engine_pref = (config.get("pdf_engine") or "auto").lower()
    page_expr = sumatra_pages(pages)
    sumatra_fail = ""

    # 首选 pdfium：在服务进程内渲染成位图，不依赖外部 exe，页码最准
    if engine_pref in ("auto", "pdfium"):
        try:
            return print_pdf_pdfium(path, printer, copies, config, pages, orient)
        except PrintError as e:
            _log("pdfium 打印失败：%s" % e)
            if engine_pref == "pdfium":
                raise

    if engine_pref in ("auto", "sumatra"):
        exe = _find_sumatra(config)
        if exe:
            settings = []
            if int(copies) > 1:
                settings.append("%dx" % int(copies))
            if page_expr:
                settings.append(page_expr)
            if duplex:
                settings.append("duplexshort")
            o = (orient or "auto").strip().lower()
            if o in ("landscape", "横向", "横", "horiz", "horizontal"):
                settings.append("landscape")
            elif o in ("portrait", "纵向", "竖", "vert", "vertical"):
                settings.append("portrait")
            cmd = [exe, "-print-to", printer, "-silent", "-exit-when-done"]
            if settings:
                cmd += ["-print-settings", ",".join(settings)]
            cmd.append(path)

            # 打印机忙（上一单还没打完）时 Sumatra 会失败，多次退避重试
            delays = [3, 8, 15]
            for attempt in range(len(delays) + 1):
                try:
                    p = subprocess.run(cmd, timeout=300, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       creationflags=CREATE_NO_WINDOW)
                    if p.returncode == 0:
                        return {"engine": "sumatra", "pages": None, "printer": printer,
                                "warning": ""}
                    out = (p.stderr or p.stdout).decode("utf-8", "ignore").strip()
                    sumatra_fail = "返回码 %s%s" % (p.returncode, ("：" + out[:200]) if out else "")
                    _log("SumatraPDF %s（第 %d 次尝试）" % (sumatra_fail, attempt + 1))
                    if attempt == 0:
                        try:
                            import json as _json
                            diag = {"cmd": cmd, "cwd": os.getcwd(), "rc": p.returncode,
                                    "stdout": p.stdout.decode("utf-8", "ignore"),
                                    "stderr": p.stderr.decode("utf-8", "ignore"),
                                    "TEMP": os.environ.get("TEMP"), "TMP": os.environ.get("TMP"),
                                    "file_exists": os.path.isfile(path),
                                    "printer": printer,
                                    "printers": list_printers()}
                            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                   "sumatra_diag.json"), "w",
                                      encoding="utf-8") as df:
                                _json.dump(diag, df, ensure_ascii=False, indent=1)
                        except Exception:
                            pass
                except Exception as e:
                    sumatra_fail = "%s: %s" % (e.__class__.__name__, e)
                    _log("SumatraPDF 调用异常（第 %d 次）：%s" % (attempt + 1, sumatra_fail))
                if attempt < len(delays):
                    time.sleep(delays[attempt])

            busy_hint = "打印机可能正在打印上一份，或处于缺纸/卡纸/离线状态。"

            # 指定了页码时绝不降级：宁可不打，也不能把整份打出来浪费纸
            if page_expr:
                raise PrintError("按页码（%s）打印失败：%s。%s已中止以避免误打整份；"
                                 "请等打印队列清空后重试，或去掉页码改为整份打印。"
                                 % (describe_pages(pages), sumatra_fail, busy_hint))

            if engine_pref == "sumatra":
                raise PrintError("SumatraPDF 打印失败：%s。%s" % (sumatra_fail, busy_hint))

    # 自动模式下只有“根本没找到 SumatraPDF”才回退系统程序；
    # 找到了但打印失败一律报错，避免 WPS 弹窗和误打整份。
    if engine_pref == "shell" or (engine_pref == "auto" and not _find_sumatra(config)):
        ok, msg = shell_print(path, printer, "print")
        if ok:
            return {"engine": "shell", "pages": None, "printer": printer,
                    "warning": "系统关联程序不支持指定页码，已整份打印" if page_expr else ""}
        ok2, msg2 = shell_print(path, printer, "printto", '"%s"' % printer)
        if ok2:
            return {"engine": "shell-printto", "pages": None, "printer": printer,
                    "warning": "系统关联程序不支持指定页码，已整份打印" if page_expr else ""}
        raise PrintError("PDF 打印失败：%s / %s（SumatraPDF：%s）。"
                         "请检查 _internal\\tools\\SumatraPDF.exe 是否存在"
                         % (msg, msg2, sumatra_fail or "未尝试"))

    if engine_pref == "auto":
        raise PrintError("PDF 打印失败：%s。%s"
                         "（如需改用 WPS/Acrobat 打印，可在控制台把 PDF 引擎设为“仅系统关联程序”）"
                         % (sumatra_fail, "打印机可能正在打印上一份，或处于缺纸/卡纸/离线状态，" if not page_expr else ""))

    raise PrintError("未找到可用的 PDF 打印方式")


def print_office(path, printer, copies=1, config=None, pages=None, orient="auto"):
    """Word/Excel/PPT/TXT

    优先用 LibreOffice 无界面转 PDF，再交给 pdfium 打印 —— 这样才能支持页码/方向，
    也不受 Session 0 限制。只有找不到 LibreOffice 时才退回系统 print 动词。
    """
    config = config or {}
    printer = resolve_printer(printer)
    soffice = _find_soffice(config)

    if soffice:
        try:
            pdf_path = _office_to_pdf(soffice, path)
        except Exception as e:
            _log("LibreOffice 转换失败：%s" % e)
            pdf_path = None
        if pdf_path:
            try:
                return print_pdf_pdfium(pdf_path, printer, copies, config, pages, orient)
            finally:
                try:
                    os.remove(pdf_path)
                except Exception:
                    pass

    # 兜底：系统关联程序。Session 0（Windows 服务）下必然失败，直接给出可操作的提示。
    session = _current_session_id()
    if session == 0:
        raise PrintError(
            "Word/Excel/PPT 在 Windows 服务模式下无法打印：服务运行在 Session 0，"
            "没有桌面，WPS/Office 不能被执行。请改用以下任一方式："
            "① 把文件另存为 PDF 后再打印（推荐，可保留页码/方向）；"
            "② 停掉服务，改用【启动服务.bat】手动运行后打印；"
            "③ 安装 LibreOffice 后本服务可自动转 PDF 打印。")

    warn = "该格式不支持指定页码，已整份打印" if pages else ""
    if (orient or "auto").strip().lower() not in ("", "auto", "自动"):
        warn = (warn + "；" if warn else "") + "该格式无法控制纸张方向，已按文档原设置打印"
    ok, msg = shell_print(path, printer, "print")
    if ok:
        return {"engine": "shell", "pages": None, "printer": printer,
                "warning": (warn + "；" if warn else "") +
                           "已交给 WPS/Office，系统无法回执是否真的打印",
                "paper": "default"}
    ok, msg2 = shell_print(path, printer, "printto", '"%s"' % printer)
    if ok:
        return {"engine": "shell-printto", "pages": None, "printer": printer,
                "warning": (warn + "；" if warn else "") +
                           "已交给 WPS/Office，系统无法回执是否真的打印",
                "paper": "default"}
    raise PrintError("系统未注册该文件类型的打印动作：%s（%s / %s）"
                     % (os.path.splitext(path)[1], msg, msg2))


def prepare_office(path, config=None):
    """把 Office 文档转成 PDF 并缓存在同名的 .pdf 旁。

    返回 (页数, pdf路径)；转换不可用时返回 (None, None)。
    预检接口用它统计页数，打印时直接复用缓存，避免转两次。
    """
    soffice = _find_soffice(config or {})
    if not soffice:
        return None, None
    base = os.path.splitext(path)[0]
    cached = base + ".pdf"
    if not (os.path.isfile(cached) and os.path.getsize(cached) > 0):
        try:
            made = _office_to_pdf(soffice, path)
        except Exception as e:
            _log("Office 转 PDF 失败：%s" % e)
            return None, None
        try:
            shutil.move(made, cached)
        except Exception:
            cached = made
    try:
        from pypdf import PdfReader
        return len(PdfReader(cached).pages), cached
    except Exception:
        return None, cached


def _current_session_id():
    """当前进程所在的 Windows 会话号；服务进程为 0"""
    try:
        sid = wintypes.DWORD(0)
        if ctypes.windll.kernel32.ProcessIdToSessionId(
                ctypes.windll.kernel32.GetCurrentProcessId(), ctypes.byref(sid)):
            return sid.value
    except Exception:
        pass
    return -1


SOFFICE_CANDIDATES = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
]


def _find_soffice(config):
    p = (config or {}).get("soffice_path")
    if p and os.path.isfile(p):
        return p
    for c in SOFFICE_CANDIDATES:
        if os.path.isfile(c):
            return c
    extra = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools",
                         "LibreOffice", "program", "soffice.exe")
    return extra if os.path.isfile(extra) else None


def _office_to_pdf(soffice, path, timeout=60):
    """用 LibreOffice headless 把 Office 文档转成 PDF，返回临时 PDF 路径"""
    tmpdir = os.path.join(os.environ.get("TEMP") or os.path.dirname(path), "pb_conv")
    os.makedirs(tmpdir, exist_ok=True)
    # 指定独立的用户配置目录：服务账户(LocalSystem)下默认 profile 可能不可写或互相锁死
    profile = os.path.join(os.environ.get("TEMP") or r"C:\Windows\Temp", "pb_lo_profile")
    os.makedirs(profile, exist_ok=True)
    cmd = [soffice, "--headless", "--norestore", "--nolockcheck",
           "-env:UserInstallation=file:///" + profile.replace("\\", "/"),
           "--convert-to", "pdf", "--outdir", tmpdir, path]
    p = subprocess.run(cmd, timeout=timeout, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       creationflags=CREATE_NO_WINDOW)
    base = os.path.splitext(os.path.basename(path))[0] + ".pdf"
    out = os.path.join(tmpdir, base)
    if os.path.isfile(out) and os.path.getsize(out) > 0:
        return out
    raise PrintError("转换未产生 PDF（rc=%s）：%s"
                     % (p.returncode, (p.stderr or p.stdout).decode("utf-8", "ignore")[:200]))


def file_kind(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in PDF_EXT:
        return "pdf"
    if ext in IMAGE_EXT:
        return "image"
    return "office"


def count_pages(path):
    """探测页数：PDF 用 pypdf，图片取帧数，其他返回 None"""
    kind = file_kind(path)
    try:
        if kind == "pdf":
            try:
                from pypdf import PdfReader
                return len(PdfReader(path).pages), kind
            except Exception:
                with open(path, "rb") as f:
                    head = f.read(400000)
                c = head.count(b"/Type/Page") + head.count(b"/Type /Page")
                c -= head.count(b"/Type/Pages") + head.count(b"/Type /Pages")
                return (c if c > 0 else None), kind
        if kind == "image":
            from PIL import Image
            with Image.open(path) as im:
                return getattr(im, "n_frames", 1), kind
        return None, kind
    except Exception:
        return None, kind


def print_file(path, printer="", copies=1, config=None, pages=None, orient="auto"):
    """统一入口，按扩展名分派"""
    config = config or {}
    if not os.path.isfile(path):
        raise PrintError("文件不存在：%s" % path)
    kind = file_kind(path)
    if kind == "pdf":
        return print_pdf(path, printer, copies, config, pages=pages, orient=orient)
    if kind == "image":
        return print_image(path, printer, copies,
                           margin_mm=float(config.get("margin_mm", 5.0)),
                           fit=config.get("image_fit", "contain"), pages=pages,
                           orient=orient)
    return print_office(path, printer, copies, config, pages=pages, orient=orient)


def selftest():
    """自检：枚举打印机 + 试打一页测试图（可选）"""
    info = {"printers": list_printers(), "default": default_printer(),
            "sumatra": _find_sumatra({}), "pillow": _has_pillow()}
    return info


def _has_pillow():
    try:
        import PIL  # noqa
        return True
    except ImportError:
        return False


if __name__ == "__main__":
    import json
    print(json.dumps(selftest(), ensure_ascii=False, indent=2))
