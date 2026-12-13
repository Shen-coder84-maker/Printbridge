# -*- coding: utf-8 -*-
"""
PrintBridge for Windows —— 局域网打印接收服务
安卓手机把文件 POST 过来，本机立刻用 USB 打印机打印。

启动：python server.py  （或运行 启动打印服务.vbs 无窗口启动）
控制台：http://127.0.0.1:18080/
"""
import json
import os
import platform
import queue
import re
import socket
import sys
import threading
import time
import traceback
import urllib.parse
import uuid
import ctypes
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_NAME = "PrintBridge"
VERSION = "1.2.0"
# 守护进程/开机自启用 --service 启动：完全静默，不弹任何窗口
# --svc：由 Windows 服务控制管理器(SCM)启动，需要响应 start/stop 控制
SERVICE_MODE = ("--service" in sys.argv) or ("--svc" in sys.argv)
_IN_SERVICE_WORKER = False   # 防止 _svc_worker 调 main() 时再次进入服务分发
_HTTPD = None                # 服务模式下由 STOP 控制关闭
_SERVICE_READY = False       # HTTP 是否已就绪（用于服务模式及时上报 RUNNING）
FROZEN = getattr(sys, "frozen", False)
# 打包成 exe 后：配置与数据放在 exe 同级目录，静态资源在临时解包目录
APP_DIR = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))
RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)
BASE_DIR = APP_DIR
DATA_DIR = os.path.join(APP_DIR, "data")
INBOX_DIR = os.path.join(DATA_DIR, "inbox")
DONE_DIR = os.path.join(DATA_DIR, "done")
FAIL_DIR = os.path.join(DATA_DIR, "failed")
PROBE_DIR = os.path.join(DATA_DIR, "probe")
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
JOBS_PATH = os.path.join(DATA_DIR, "jobs.json")
LOG_PATH = os.path.join(DATA_DIR, "service.log")
WEB_DIR = os.path.join(RES_DIR, "web")

import printer_engine as pe
DEFAULT_CONFIG = {
    "port": 18080,
    "printer": "",              # 空 = 系统默认打印机
    "copies": 1,
    "pdf_engine": "auto",       # auto | pdfium | sumatra | shell
    "pdf_dpi": 200,             # PDF 渲染精度，打印更清晰可调到 300
    "image_fit": "contain",     # contain | fill
    "margin_mm": 5,
    "token": "",                # 非空则安卓端必须携带同一密钥
    "sumatra_path": "",
    "max_mb": 100,
    "keep_days": 30,
}

for d in (DATA_DIR, INBOX_DIR, DONE_DIR, FAIL_DIR, PROBE_DIR):
    os.makedirs(d, exist_ok=True)

_lock = threading.Lock()
_log_lock = threading.Lock()
_jobs = []
_job_q = queue.Queue()
_config = {}
_started_at = time.time()


# ---------------- 配置 ----------------
def load_config():
    global _config
    cfg = dict(DEFAULT_CONFIG)
    if os.path.isfile(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
                cfg.update(json.load(f) or {})
        except Exception as e:
            log("配置读取失败，使用默认值：%s" % e)
    _config = cfg
    return cfg


def save_config(new_cfg):
    global _config
    cfg = dict(_config)
    for k, v in (new_cfg or {}).items():
        if k in DEFAULT_CONFIG:
            cfg[k] = v
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    _config = cfg
    return cfg


# ---------------- 任务持久化 ----------------
def load_jobs():
    global _jobs
    if os.path.isfile(JOBS_PATH):
        try:
            with open(JOBS_PATH, "r", encoding="utf-8-sig") as f:
                _jobs = json.load(f) or []
        except Exception:
            _jobs = []
    return _jobs


def persist_jobs():
    tmp = JOBS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_jobs[-500:], f, ensure_ascii=False, indent=1)
    os.replace(tmp, JOBS_PATH)


def log(msg):
    """日志：同时写文件（2MB 轮转）与标准输出，打包成无窗口程序后仍可追溯"""
    line = "[%s] %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    with _log_lock:
        try:
            if os.path.isfile(LOG_PATH) and os.path.getsize(LOG_PATH) > 2 * 1024 * 1024:
                old = LOG_PATH + ".1"
                if os.path.isfile(old):
                    os.remove(old)
                os.replace(LOG_PATH, old)
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass
    if sys.stdout is not None:
        try:
            print(line, flush=True)
        except Exception:
            pass


pe.LOG = log  # 打印引擎的日志也落到同一个文件


def lan_ips():
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.append(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    return [i for i in ips if not i.startswith("169.254.")] or ["127.0.0.1"]


def safe_name(name):
    name = os.path.basename((name or "file").replace("\\", "/").split("/")[-1])
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return name[:120] or "file"


# ---------------- 打印工作线程 ----------------
def worker():
    while True:
        job_id = _job_q.get()
        try:
            run_job(job_id)
        except Exception:
            log("worker 异常：\n" + traceback.format_exc())
        finally:
            _job_q.task_done()


def run_job(job_id):
    with _lock:
        job = next((j for j in _jobs if j["id"] == job_id), None)
        if not job:
            return
        job["status"] = "printing"
        job["started_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        persist_jobs()

    path = job.get("path")
    printer = job.get("printer") or _config.get("printer", "")
    copies = int(job.get("copies") or _config.get("copies", 1))
    pages = job.get("pages") or None
    orient = job.get("orient") or "auto"
    t0 = time.time()
    try:
        result = pe.print_file(path, printer, copies, _config, pages=pages, orient=orient)
        cost = round(time.time() - t0, 2)
        with _lock:
            job.update(status="done", finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       cost=cost, engine=result.get("engine"), printer=result.get("printer"),
                       warning=result.get("warning", ""), error="")
            persist_jobs()
        log("✅ 打印成功 %s（%s，%s份，页码 %s，方向 %s，%.2fs，%s）"
            % (job["filename"], job["printer"], copies, pe.describe_pages(pages),
               pe.orient_text(orient), cost, job["engine"]))
        _archive(path, DONE_DIR)
    except Exception as e:
        cost = round(time.time() - t0, 2)
        msg = str(e) or e.__class__.__name__
        with _lock:
            job.update(status="failed", finished_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       cost=cost, error=msg)
            persist_jobs()
        log("❌ 打印失败 %s：%s" % (job.get("filename"), msg))
        _archive(path, FAIL_DIR)


def _archive(path, target_dir):
    try:
        if path and os.path.isfile(path):
            dest = os.path.join(target_dir, os.path.basename(path))
            if os.path.exists(dest):
                base, ext = os.path.splitext(os.path.basename(path))
                dest = os.path.join(target_dir, "%s_%d%s" % (base, int(time.time()), ext))
            os.replace(path, dest)
    except Exception as e:
        log("归档失败：%s" % e)


def create_job(filename, tmp_path, device="", copies=None, printer=None, note="", pages="",
               orient="auto"):
    job = {
        "id": uuid.uuid4().hex[:12],
        "filename": filename,
        "path": tmp_path,
        "size": os.path.getsize(tmp_path) if os.path.isfile(tmp_path) else 0,
        "device": device or "未知设备",
        "copies": int(copies or _config.get("copies", 1)),
        "printer": printer or "",
        "pages": pages or "",
        "pages_text": pe.describe_pages(pages),
        "orient": orient or "auto",
        "orient_text": pe.orient_text(orient),
        "note": note,
        "status": "queued",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "started_at": "", "finished_at": "", "cost": 0, "engine": "", "error": "", "warning": "",
    }
    with _lock:
        _jobs.append(job)
        persist_jobs()
    _job_q.put(job["id"])
    log("📥 收到 %s（来自 %s，%d 份，页码 %s，方向 %s，队列 %d）"
        % (filename, job["device"], job["copies"], pe.describe_pages(pages),
           pe.orient_text(orient), _job_q.qsize()))
    return job


# ---------------- 预检（拿页数，避免重复上传） ----------------
def save_probe(filename, data):
    pid = uuid.uuid4().hex[:12]
    path = os.path.join(PROBE_DIR, "%s_%s" % (pid, filename))
    with open(path, "wb") as f:
        f.write(data)
    pages, kind = pe.count_pages(path)
    if kind == "office" and pages is None:
        # Word/Excel/PPT 数不出页数：先转成 PDF（顺带缓存，打印时直接复用）
        try:
            n, _pdf = pe.prepare_office(path, load_config())
            if n:
                pages = n
        except Exception as e:
            log("预检时统计 Office 页数失败：%s" % e)
    return {"probe_id": pid, "name": filename, "size": len(data),
            "pages": pages, "kind": kind, "path": path}


def find_probe(pid):
    if not pid or len(pid) < 6:
        return None
    try:
        for n in os.listdir(PROBE_DIR):
            if n.startswith(pid + "_"):
                return os.path.join(PROBE_DIR, n)
    except Exception:
        pass
    return None


def probe_name(path):
    base = os.path.basename(path)
    return base.split("_", 1)[1] if "_" in base else base


# ---------------- 极简 multipart 解析 ----------------
def parse_multipart(body, content_type):
    m = re.search(r'boundary="?([^";]+)"?', content_type or "")
    if not m:
        return {}, {}
    boundary = ("--" + m.group(1)).encode()
    fields, files = {}, {}
    parts = body.split(boundary)
    for part in parts[1:]:
        if part.startswith(b"--"):
            break
        part = part.lstrip(b"\r\n")
        if b"\r\n\r\n" not in part:
            continue
        head, data = part.split(b"\r\n\r\n", 1)
        data = data[:-2] if data.endswith(b"\r\n") else data
        head_txt = head.decode("utf-8", "ignore")
        name_m = re.search(r'name="([^"]*)"', head_txt)
        if not name_m:
            continue
        name = name_m.group(1)
        fn_m = re.search(r'filename\*?=(?:"([^"]*)"|UTF-8\'\'([^\r\n;]+))', head_txt, re.I)
        if fn_m:
            fname = fn_m.group(1) or urllib.parse.unquote(fn_m.group(2) or "")
            files[name] = (safe_name(fname), data)
        else:
            fields[name] = data.decode("utf-8", "ignore")
    return fields, files


# ---------------- HTTP ----------------
class Handler(BaseHTTPRequestHandler):
    server_version = "%s/%s" % (APP_NAME, VERSION)
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    # ---- 工具 ----
    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path, ctype, download_name=None):
        if not os.path.isfile(path):
            self._json({"ok": False, "error": "文件不存在"}, 404)
            return
        size = os.path.getsize(path)
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        if download_name:
            self.send_header("Content-Disposition",
                             "attachment; filename*=UTF-8''%s" % urllib.parse.quote(download_name))
        self.end_headers()
        with open(path, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _authed(self, query):
        token = (_config.get("token") or "").strip()
        if not token:
            return True
        given = self.headers.get("X-Auth-Token") or query.get("token", [""])[0]
        return given == token

    def _body(self):
        # 安卓端可能用分块传输（chunked），需自行解码
        te = (self.headers.get("Transfer-Encoding") or "").lower()
        if "chunked" in te:
            return self._read_chunked()
        length = int(self.headers.get("Content-Length") or 0)
        max_bytes = int(_config.get("max_mb", 100)) * 1024 * 1024 + 1024 * 1024
        if length > max_bytes:
            raise ValueError("文件超过上限 %s MB" % _config.get("max_mb", 100))
        chunks, left = [], length
        while left > 0:
            chunk = self.rfile.read(min(262144, left))
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
        return b"".join(chunks)

    def _read_chunked(self):
        max_bytes = int(_config.get("max_mb", 100)) * 1024 * 1024 + 1024 * 1024
        data = bytearray()
        while True:
            line = self.rfile.readline(65536).strip()
            if not line:
                break
            try:
                size = int(line.split(b";")[0], 16)
            except ValueError:
                break
            if size == 0:
                while True:  # 丢弃 trailer
                    tail = self.rfile.readline(65536)
                    if tail in (b"\r\n", b"\n", b""):
                        break
                break
            remain = size
            while remain > 0:
                buf = self.rfile.read(min(262144, remain))
                if not buf:
                    return bytes(data)
                data += buf
                remain -= len(buf)
                if len(data) > max_bytes:
                    raise ValueError("文件超过上限 %s MB" % _config.get("max_mb", 100))
            self.rfile.read(2)  # CRLF
        return bytes(data)

    def _status_payload(self):
        with _lock:
            jobs = [dict(j) for j in _jobs[-60:]][::-1]
        jobs_ok = sum(1 for j in _jobs if j["status"] == "done")
        jobs_fail = sum(1 for j in _jobs if j["status"] == "failed")
        return {
            "app": APP_NAME, "version": VERSION,
            "host": socket.gethostname(),
            "ips": lan_ips(),
            "port": _config.get("port"),
            "printer": _config.get("printer") or pe.default_printer() or "",
            "printers": pe.list_printers(),
            "queue": _job_q.qsize(),
            "pending": sum(1 for j in _jobs if j["status"] in ("queued", "printing")),
            "done": jobs_ok, "failed": jobs_fail,
            "uptime": int(time.time() - _started_at),
            "config": {k: _config.get(k) for k in
                       ("printer", "copies", "pdf_engine", "image_fit", "margin_mm", "token", "max_mb")},
            "sumatra": pe._find_sumatra(_config) or "",
            "pillow": pe._has_pillow(),
            "jobs": jobs,
        }

    # ---- 路由 ----
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            idx = os.path.join(WEB_DIR, "index.html")
            if os.path.isfile(idx):
                with open(idx, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            else:
                self._json({"ok": False, "error": "web/index.html 缺失"}, 500)
            return

        if path == "/api/ping":
            self._json({"ok": True, "app": APP_NAME, "version": VERSION,
                        "name": socket.gethostname(), "need_token": bool(_config.get("token")),
                        "printer": _config.get("printer") or pe.default_printer() or ""})
            return

        if path in ("/favicon.ico",):
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if not self._authed(query) and not path.startswith("/api/ping"):
            self._json({"ok": False, "error": "密钥错误"}, 401)
            return

        if path == "/api/status":
            self._json(self._status_payload())
        elif path == "/api/printers":
            self._json({"ok": True, "printers": pe.list_printers(), "default": pe.default_printer()})
        elif path.startswith("/api/job/"):
            jid = path.rsplit("/", 1)[-1]
            with _lock:
                job = next((dict(j) for j in _jobs if j["id"] == jid), None)
            self._json({"ok": bool(job), "job": job} if job else {"ok": False, "error": "任务不存在"})
        elif path.startswith("/file/"):
            jid = path.rsplit("/", 1)[-1]
            with _lock:
                job = next((j for j in _jobs if j["id"] == jid), None)
            if not job:
                self._json({"ok": False, "error": "任务不存在"}, 404)
                return
            p = job.get("path")
            if not os.path.isfile(p):
                for d in (DONE_DIR, FAIL_DIR):
                    cand = os.path.join(d, os.path.basename(p or ""))
                    if os.path.isfile(cand):
                        p = cand
                        break
            self._file(p, "application/octet-stream", job["filename"])
        else:
            self._json({"ok": False, "error": "not found"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        if not self._authed(query):
            self._json({"ok": False, "error": "密钥错误"}, 401)
            return
        try:
            if path in ("/api/print", "/api/upload"):
                self._handle_print()
            elif path == "/api/probe":
                self._handle_probe()
            elif path == "/api/settings":
                body = self._body()
                cfg = json.loads(body.decode("utf-8") or "{}")
                if "port" in cfg and int(cfg["port"]) != _config.get("port"):
                    cfg.pop("port")  # 端口改动需重启，忽略
                save_config(cfg)
                self._json({"ok": True, "config": _config})
            elif path == "/api/retry":
                body = self._body()
                jid = (json.loads(body.decode("utf-8") or "{}").get("id") or "")
                self._retry(jid)
                self._json({"ok": True})
            elif path == "/api/clear":
                with _lock:
                    _jobs[:] = [j for j in _jobs if j["status"] in ("queued", "printing")]
                    persist_jobs()
                self._json({"ok": True})
            else:
                self._json({"ok": False, "error": "not found"}, 404)
        except ValueError as e:
            self._json({"ok": False, "error": str(e)}, 413)
        except Exception as e:
            log("请求异常 %s：\n%s" % (path, traceback.format_exc()))
            self._json({"ok": False, "error": str(e)}, 500)

    def _retry(self, jid):
        with _lock:
            job = next((j for j in _jobs if j["id"] == jid), None)
            if not job:
                return False
            src = None
            for d in (FAIL_DIR, DONE_DIR):
                cand = os.path.join(d, os.path.basename(job.get("path") or ""))
                if os.path.isfile(cand):
                    src = cand
                    break
            if not src and os.path.isfile(job.get("path") or ""):
                src = job["path"]
            if not src:
                return False
            dst = os.path.join(INBOX_DIR, os.path.basename(src))
            if os.path.abspath(src) != os.path.abspath(dst):
                os.replace(src, dst)
            job.update(status="queued", error="", path=dst,
                       created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            persist_jobs()
        _job_q.put(jid)
        log("🔁 重试任务 %s" % job["filename"])
        return True

    def _multipart(self):
        ctype = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in ctype:
            raise ValueError("需要 multipart/form-data")
        body = self._body()
        return parse_multipart(body, ctype)

    def _handle_probe(self):
        """只取文件信息（页数），用于手机端显示“共 N 页”并按页选择"""
        fields, files = self._multipart()
        if "file" not in files:
            self._json({"ok": False, "error": "缺少 file 字段"}, 400)
            return
        fname, data = files["file"]
        if not data:
            self._json({"ok": False, "error": "空文件"}, 400)
            return
        info = save_probe(fname, data)
        log("🔍 预检 %s：%s 页（%s）" % (fname, info["pages"], info["kind"]))
        self._json({"ok": True, "probe_id": info["probe_id"], "pages": info["pages"],
                    "kind": info["kind"], "name": info["name"], "size": info["size"]})

    def _handle_print(self):
        fields, files = self._multipart()
        pages = (fields.get("pages") or "").strip()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        probe_id = (fields.get("probe_id") or "").strip()
        if probe_id:
            src = find_probe(probe_id)
            if not src:
                self._json({"ok": False, "error": "文件已过期，请重新选择文件"}, 410)
                return
            fname = probe_name(src)
            # 预检阶段已把 Office 文档转成 PDF：直接打印该 PDF，省掉二次转换，
            # 也让页码/方向对 Office 文件生效
            cached_pdf = os.path.splitext(src)[0] + ".pdf"
            if os.path.isfile(cached_pdf) and pe.file_kind(src) == "office":
                tmp = os.path.join(INBOX_DIR, "%s_%s_%s.pdf"
                                   % (stamp, uuid.uuid4().hex[:6],
                                      os.path.splitext(fname)[0]))
                os.replace(cached_pdf, tmp)
                try:
                    os.remove(src)
                except Exception:
                    pass
            else:
                tmp = os.path.join(INBOX_DIR, "%s_%s_%s" % (stamp, uuid.uuid4().hex[:6], fname))
                os.replace(src, tmp)
        else:
            if "file" not in files:
                self._json({"ok": False, "error": "缺少 file 字段"}, 400)
                return
            fname, data = files["file"]
            if not data:
                self._json({"ok": False, "error": "空文件"}, 400)
                return
            tmp = os.path.join(INBOX_DIR, "%s_%s_%s" % (stamp, uuid.uuid4().hex[:6], fname))
            with open(tmp, "wb") as f:
                f.write(data)

        copies = fields.get("copies") or _config.get("copies", 1)
        try:
            copies = max(1, min(99, int(copies)))
        except Exception:
            copies = 1
        orient = (fields.get("orient") or "auto").strip().lower()
        if orient not in ("auto", "portrait", "landscape", "纵向", "横向"):
            orient = "auto"
        job = create_job(fname, tmp, device=fields.get("device", ""), copies=copies,
                         printer=(fields.get("printer") or "").strip(),
                         note=fields.get("note", ""), pages=pages, orient=orient)
        self._json({"ok": True, "job_id": job["id"], "filename": job["filename"],
                    "status": job["status"], "queue": _job_q.qsize(),
                    "pages_text": job["pages_text"], "orient_text": job["orient_text"],
                    "copies": copies,
                    "printer": _config.get("printer") or pe.default_printer() or ""})


def cleanup_old(days):
    """清理过期归档文件与未使用的预检文件"""
    cutoff = time.time() - days * 86400
    for d in (DONE_DIR, FAIL_DIR):
        for name in os.listdir(d):
            p = os.path.join(d, name)
            try:
                if os.path.isfile(p) and os.path.getmtime(p) < cutoff:
                    os.remove(p)
            except Exception:
                pass
    # 预检文件 2 小时未使用即清理
    probe_cutoff = time.time() - 7200
    try:
        for name in os.listdir(PROBE_DIR):
            p = os.path.join(PROBE_DIR, name)
            if os.path.isfile(p) and os.path.getmtime(p) < probe_cutoff:
                os.remove(p)
    except Exception:
        pass


def acquire_single_instance():
    """独占锁文件保证单实例：进程退出时由系统自动释放，不会留下死锁"""
    lock_path = os.path.join(DATA_DIR, "service.lock")
    try:
        import msvcrt
        fh = open(lock_path, "a+")
        try:
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            fh.close()
            return None
        return fh  # 必须一直持有引用
    except Exception:
        return True


def notify(msg, title="PrintBridge"):
    try:
        ctypes.windll.user32.MessageBoxW(None, msg, title, 0x40)
    except Exception:
        pass


def open_console(port):
    """打开本机控制台页面，作为“程序确实动了”的可见反馈。返回是否成功唤起浏览器"""
    try:
        import webbrowser
        return bool(webbrowser.open("http://127.0.0.1:%d/" % int(port)))
    except Exception:
        return False


# ---------------- Windows 服务（SCM）支持 ----------------
def _svc_worker(stop_event):
    """在服务模式下跑主逻辑（会阻塞在 serve_forever）"""
    global _IN_SERVICE_WORKER
    _IN_SERVICE_WORKER = True
    try:
        main()
    except SystemExit as e:
        log("服务模式：主逻辑退出 code=%s" % e.code)
    except BaseException as e:
        log("服务模式异常：%r" % e)
    finally:
        stop_event.set()


def _run_as_windows_service():
    """由服务控制管理器(SCM)启动时注册控制接口。

    SCM 要求 30 秒内报告 SERVICE_RUNNING；服务默认工作目录是 System32，
    必须自行切到程序目录，否则 config.json / data 会落到错误位置。
    """
    import ctypes
    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    SERVICE_WIN32_OWN_PROCESS = 0x00000010
    SERVICE_ACCEPT_STOP = 0x00000001
    SERVICE_START_PENDING = 0x00000002
    SERVICE_STOP_PENDING = 0x00000003
    SERVICE_RUNNING = 0x00000004
    SERVICE_STOPPED = 0x00000001
    SERVICE_CONTROL_STOP = 0x00000001

    class SERVICE_STATUS(ctypes.Structure):
        _fields_ = [("dwServiceType", wintypes.DWORD),
                    ("dwCurrentState", wintypes.DWORD),
                    ("dwControlsAccepted", wintypes.DWORD),
                    ("dwWin32ExitCode", wintypes.DWORD),
                    ("dwServiceSpecificExitCode", wintypes.DWORD),
                    ("dwCheckPoint", wintypes.DWORD),
                    ("dwWaitHint", wintypes.DWORD)]

    status = SERVICE_STATUS(SERVICE_WIN32_OWN_PROCESS, SERVICE_START_PENDING,
                            0, 0, 0, 1, 15000)
    handle = {"h": wintypes.HANDLE(0)}
    stop_event = threading.Event()

    def report(cur, accepted=0, hint=0, exit_code=0):
        status.dwCurrentState = cur
        status.dwControlsAccepted = accepted
        status.dwWin32ExitCode = exit_code
        status.dwWaitHint = hint
        if handle["h"]:
            advapi32.SetServiceStatus(handle["h"], ctypes.byref(status))

    HANDLER_FN = ctypes.WINFUNCTYPE(wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                    wintypes.LPVOID, wintypes.LPVOID)

    def _handler(control, event_type, event_data, context):
        if control == SERVICE_CONTROL_STOP:
            report(SERVICE_STOP_PENDING, hint=10000)
            stop_event.set()
        return 0

    handler_ref = HANDLER_FN(_handler)   # 必须持引用，否则被 GC 回收

    def _service_main(argc, argv):
        handle["h"] = advapi32.RegisterServiceCtrlHandlerExW(APP_NAME, handler_ref, None)
        report(SERVICE_START_PENDING, hint=15000)
        try:
            os.chdir(APP_DIR)
        except Exception:
            pass
        threading.Thread(target=_svc_worker, args=(stop_event,), daemon=True).start()
        for _ in range(250):                     # 最多等 25 秒就绪
            if _SERVICE_READY or stop_event.is_set():
                break
            time.sleep(0.1)
        report(SERVICE_RUNNING, SERVICE_ACCEPT_STOP)
        log("服务模式：已上报 RUNNING")
        stop_event.wait()
        if _HTTPD is not None:
            try:
                _HTTPD.shutdown()
            except Exception:
                pass
        time.sleep(0.3)
        report(SERVICE_STOPPED)
        log("服务模式：已上报 STOPPED")

    SERVICE_MAIN_FN = ctypes.WINFUNCTYPE(None, wintypes.DWORD,
                                         ctypes.POINTER(wintypes.LPWSTR))

    class SERVICE_TABLE_ENTRY(ctypes.Structure):
        _fields_ = [("lpServiceName", wintypes.LPWSTR),
                    ("lpServiceProc", SERVICE_MAIN_FN)]

    service_main_ref = SERVICE_MAIN_FN(_service_main)
    table = (SERVICE_TABLE_ENTRY * 2)()
    table[0].lpServiceName = APP_NAME
    table[0].lpServiceProc = service_main_ref
    table[1].lpServiceName = None
    table[1].lpServiceProc = SERVICE_MAIN_FN()

    ok = advapi32.StartServiceCtrlDispatcherW(ctypes.byref(table))
    if not ok:
        err = ctypes.get_last_error()
        log("StartServiceCtrlDispatcherW 失败：%s（1063/10309 表示不是由 SCM 启动，"
            "请用 sc start 或服务管理器启动）" % err)
        return 1
    return 0


def main():
    if "--svc" in sys.argv and not _IN_SERVICE_WORKER:
        return _run_as_windows_service()
    load_config()
    if "--printers" in sys.argv:
        print("打印机列表：")
        for n in pe.list_printers():
            print("  -", n)
        print("默认打印机：", pe.default_printer() or "无")
        return
    if "--selftest" in sys.argv:
        info = pe.selftest()
        info.update(port=_config.get("port"), web=os.path.isfile(os.path.join(WEB_DIR, "index.html")))
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return

    if "--printtest" in sys.argv:
        i = sys.argv.index("--printtest")
        target = sys.argv[i + 1] if len(sys.argv) > i + 1 else ""
        pages = sys.argv[i + 2] if len(sys.argv) > i + 2 else ""
        try:
            result = pe.print_file(target, "", 1, _config, pages=pages or None)
            out = {"ok": True, "result": result, "sumatra": pe._find_sumatra(_config)}
        except Exception as e:
            out = {"ok": False, "error": str(e), "sumatra": pe._find_sumatra(_config),
                   "trace": traceback.format_exc()}
        with open(os.path.join(APP_DIR, "_printtest.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        return

    guard = acquire_single_instance()
    if not guard:
        log("已检测到运行中的实例，本进程退出")
        if not SERVICE_MODE:
            # 用户手动双击：必须给出可见反馈，否则会被误认为“没反应/没装上”
            port = _config.get("port", 18080)
            if not open_console(port):
                notify("PrintBridge 已经在后台运行了。\n\n"
                       "请在浏览器打开：http://127.0.0.1:%d/" % port,
                       "PrintBridge 正在运行")
        sys.exit(99)

    if not os.path.isfile(CONFIG_PATH):
        save_config({})  # 首次运行生成可编辑的 config.json
    load_jobs()
    port = int(os.environ.get("PRINTBRIDGE_PORT") or _config.get("port") or 18080)
    _config["port"] = port
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=lambda: cleanup_old(int(_config.get("keep_days", 30))), daemon=True).start()

    httpd = None
    for attempt_port in (port, port + 1, port + 2):
        try:
            httpd = ThreadingHTTPServer(("0.0.0.0", attempt_port), Handler)
            _config["port"] = attempt_port
            break
        except OSError as e:
            log("端口 %d 占用：%s" % (attempt_port, e))
    if httpd is None:
        log("无法监听端口，退出")
        sys.exit(1)
    global _HTTPD, _SERVICE_READY
    _HTTPD = httpd
    _SERVICE_READY = True

    ips = lan_ips()
    log("=" * 56)
    log("  PrintBridge 已启动  v%s" % VERSION)
    log("  本机：%s   打印机：%s" % (socket.gethostname(),
                                 _config.get("printer") or pe.default_printer() or "未检测到"))
    log("  安卓端地址：%s:%d" % (ips[0], httpd.server_port))
    for ip in ips[1:]:
        log("              %s:%d" % (ip, httpd.server_port))
    log("  本机控制台：http://127.0.0.1:%d/" % httpd.server_port)
    log("=" * 56)
    log("等待手机发送文件……")
    if not SERVICE_MODE:
        # 手动双击启动：自动打开控制台，让用户看到“已经跑起来了”
        def _feedback():
            if not open_console(httpd.server_port):
                notify("PrintBridge 已启动。\n\n请在浏览器打开：http://127.0.0.1:%d/\n"
                       "（之后每次开机可自动运行，详见 使用说明.txt）" % httpd.server_port,
                       "PrintBridge 已启动")
        threading.Timer(0.6, _feedback).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log("已停止")


if __name__ == "__main__":
    main()
