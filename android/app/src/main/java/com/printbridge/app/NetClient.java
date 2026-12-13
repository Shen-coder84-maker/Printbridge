package com.printbridge.app;

import android.os.Build;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.URL;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

/** 与 Windows 端通信：探活、扫描局域网、页数预检、上传打印 */
public class NetClient {

    public static class ServerInfo {
        public boolean ok;
        public String name = "";
        public String printer = "";
        public String version = "";
        public boolean needToken;
        public String error = "";
    }

    public static class UploadResult {
        public boolean ok;
        public String jobId = "";
        public String error = "";
        public String status = "";
        public String pagesText = "";
    }

    public static class ProbeResult {
        public boolean ok;
        public String probeId = "";
        public int pages = -1;
        public String kind = "";
        public String name = "";
        public String error = "";
    }

    public interface Progress {
        void onProgress(int percent);
    }

    private static final int CONNECT_TIMEOUT = 6000;
    private static final int READ_TIMEOUT = 180000;

    // ---------------- 探活 ----------------
    public static ServerInfo ping(String base, String token) {
        ServerInfo info = new ServerInfo();
        if (base == null || base.isEmpty()) {
            info.error = "未设置服务器地址";
            return info;
        }
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(base + "/api/ping").openConnection();
            c.setConnectTimeout(3000);
            c.setReadTimeout(4000);
            c.setRequestMethod("GET");
            int code = c.getResponseCode();
            String body = readAll(code >= 400 ? c.getErrorStream() : c.getInputStream());
            if (code != 200) {
                info.error = "服务器返回 " + code;
                return info;
            }
            JSONObject j = new JSONObject(body);
            info.ok = j.optBoolean("ok", false);
            info.name = j.optString("name", "");
            info.printer = j.optString("printer", "");
            info.version = j.optString("version", "");
            info.needToken = j.optBoolean("need_token", false);
            if (info.needToken && (token == null || token.isEmpty())) {
                info.ok = false;
                info.error = "该电脑设置了访问密钥，请填写密钥";
            }
            return info;
        } catch (Exception e) {
            info.error = friendly(e);
            return info;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    // ---------------- 页数预检（拿总页数，文件暂存电脑端） ----------------
    public static ProbeResult probe(String base, String token, String filename,
                                    InputStream in, long size, Progress cb) {
        ProbeResult r = new ProbeResult();
        r.name = filename;
        try {
            Map<String, String> fields = new LinkedHashMap<>();
            fields.put("note", "probe");
            JSONObject j = postMultipart(base + "/api/probe", token, fields, filename, in, size, cb);
            if (j.optBoolean("ok", false)) {
                r.ok = true;
                r.probeId = j.optString("probe_id", "");
                r.pages = j.optInt("pages", -1);
                r.kind = j.optString("kind", "");
                r.name = j.optString("name", filename);
            } else {
                r.error = j.optString("error", "预检失败");
            }
            return r;
        } catch (Exception e) {
            r.error = friendly(e);
            return r;
        }
    }

    // ---------------- 上传打印 ----------------
    public static UploadResult upload(String base, String token, String filename,
                                      InputStream in, long size, int copies, String pages,
                                      String orient, String device, Progress cb) {
        UploadResult r = new UploadResult();
        try {
            Map<String, String> fields = baseFields(copies, pages, orient, device);
            JSONObject j = postMultipart(base + "/api/print", token, fields, filename, in, size, cb);
            fillResult(r, j);
            return r;
        } catch (Exception e) {
            r.error = friendly(e);
            return r;
        }
    }

    /** 已预检的文件：用 probe_id 直接下单，不再重复上传 */
    public static UploadResult printByProbe(String base, String token, String probeId,
                                            int copies, String pages, String orient,
                                            String device) {
        UploadResult r = new UploadResult();
        try {
            Map<String, String> fields = baseFields(copies, pages, orient, device);
            fields.put("probe_id", probeId);
            JSONObject j = postMultipart(base + "/api/print", token, fields, null, null, 0, null);
            fillResult(r, j);
            return r;
        } catch (Exception e) {
            r.error = friendly(e);
            return r;
        }
    }

    private static Map<String, String> baseFields(int copies, String pages, String orient,
                                                  String device) {
        Map<String, String> fields = new LinkedHashMap<>();
        fields.put("device", device == null ? Build.MODEL : device);
        fields.put("copies", String.valueOf(Math.max(1, copies)));
        fields.put("note", "android");
        if (pages != null && !pages.trim().isEmpty()) fields.put("pages", pages.trim());
        if (orient != null && !orient.trim().isEmpty()) fields.put("orient", orient.trim());
        return fields;
    }

    private static void fillResult(UploadResult r, JSONObject j) {
        if (j.optBoolean("ok", false)) {
            r.ok = true;
            r.jobId = j.optString("job_id", "");
            r.status = j.optString("status", "");
            r.pagesText = j.optString("pages_text", "");
        } else {
            r.error = j.optString("error", "服务器返回错误");
        }
    }

    /** filename 为 null 时只发表单字段（probe_id 复用场景） */
    private static JSONObject postMultipart(String url, String token, Map<String, String> fields,
                                            String filename, InputStream in, long size,
                                            Progress cb) throws Exception {
        String boundary = "----PrintBridge" + System.currentTimeMillis();
        StringBuilder head = new StringBuilder();
        for (Map.Entry<String, String> e : fields.entrySet()) {
            head.append("--").append(boundary).append("\r\n");
            head.append("Content-Disposition: form-data; name=\"").append(e.getKey())
                .append("\"\r\n\r\n");
            head.append(e.getValue() == null ? "" : e.getValue()).append("\r\n");
        }
        if (filename != null) {
            head.append("--").append(boundary).append("\r\n");
            head.append("Content-Disposition: form-data; name=\"file\"; filename=\"")
                .append(filename.replace("\"", "_")).append("\"\r\n");
            head.append("Content-Type: application/octet-stream\r\n\r\n");
        }
        byte[] preamble = head.toString().getBytes("UTF-8");
        byte[] epilogue = ("\r\n--" + boundary + "--\r\n").getBytes("UTF-8");

        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        try {
            c.setConnectTimeout(CONNECT_TIMEOUT);
            c.setReadTimeout(READ_TIMEOUT);
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
            c.setRequestProperty("Accept", "application/json");
            c.setRequestProperty("Connection", "close");
            if (token != null && !token.isEmpty()) c.setRequestProperty("X-Auth-Token", token);

            if (filename != null && size > 0) {
                c.setFixedLengthStreamingMode(preamble.length + size + epilogue.length);
            } else {
                c.setChunkedStreamingMode(64 * 1024);
            }

            OutputStream out = c.getOutputStream();
            out.write(preamble);
            if (filename != null && in != null) {
                byte[] buf = new byte[64 * 1024];
                long sent = 0;
                int n, lastPct = -1;
                while ((n = in.read(buf)) > 0) {
                    out.write(buf, 0, n);
                    sent += n;
                    if (cb != null && size > 0) {
                        int pct = (int) (sent * 100 / size);
                        if (pct != lastPct) {
                            lastPct = pct;
                            cb.onProgress(Math.min(100, pct));
                        }
                    }
                }
            }
            out.write(epilogue);
            out.flush();
            out.close();

            int code = c.getResponseCode();
            String body = readAll(code >= 400 ? c.getErrorStream() : c.getInputStream());
            JSONObject j = body == null || body.isEmpty() ? new JSONObject() : new JSONObject(body);
            if (code == 401) j.put("ok", false).put("error", "密钥不正确，请检查电脑端设置");
            else if (code == 410) j.put("ok", false).put("error", "文件已过期，请重新选择文件");
            else if (code >= 500 && !j.has("error")) j.put("error", "电脑端出错（HTTP " + code + "）");
            return j;
        } finally {
            c.disconnect();
            if (in != null) {
                try { in.close(); } catch (Exception ignore) {}
            }
        }
    }

    /** 查询任务状态：queued / printing / done / failed */
    public static String[] jobStatus(String base, String token, String jobId) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(base + "/api/job/" + jobId).openConnection();
            c.setConnectTimeout(4000);
            c.setReadTimeout(6000);
            c.setRequestProperty("Accept", "application/json");
            if (token != null && !token.isEmpty()) c.setRequestProperty("X-Auth-Token", token);
            int code = c.getResponseCode();
            if (code != 200) return null;
            JSONObject j = new JSONObject(readAll(c.getInputStream()));
            if (!j.optBoolean("ok")) return null;
            JSONObject job = j.optJSONObject("job");
            if (job == null) return null;
            return new String[]{job.optString("status"), job.optString("error"),
                    job.optString("filename"), job.optString("warning")};
        } catch (Exception e) {
            return null;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    // ---------------- 局域网扫描 ----------------
    public static class Found {
        public String host;
        public ServerInfo info;
    }

    public static List<Found> scan(int port) {
        final List<String> prefixes = localPrefixes();
        if (prefixes.isEmpty()) return new ArrayList<>();
        ExecutorService pool = Executors.newFixedThreadPool(48);
        List<Future<Found>> futures = new ArrayList<>();
        for (final String prefix : prefixes) {
            for (int i = 1; i <= 254; i++) {
                final String ip = prefix + i;
                futures.add(pool.submit(new Callable<Found>() {
                    @Override
                    public Found call() {
                        try {
                            if (!quickPortOpen(ip, port)) return null;
                            ServerInfo info = ping("http://" + ip + ":" + port, "");
                            if (info.ok) {
                                Found f = new Found();
                                f.host = ip;
                                f.info = info;
                                return f;
                            }
                        } catch (Exception ignore) {}
                        return null;
                    }
                }));
            }
        }
        Map<String, Found> found = new HashMap<>();
        for (Future<Found> f : futures) {
            try {
                Found r = f.get();
                if (r != null) found.put(r.host, r);
            } catch (Exception ignore) {}
        }
        pool.shutdownNow();
        List<Found> list = new ArrayList<>(found.values());
        Collections.sort(list, (a, b) -> a.host.compareTo(b.host));
        return list;
    }

    private static boolean quickPortOpen(String ip, int port) {
        java.net.Socket s = new java.net.Socket();
        try {
            s.connect(new java.net.InetSocketAddress(ip, port), 220);
            return true;
        } catch (Exception e) {
            return false;
        } finally {
            try { s.close(); } catch (Exception ignore) {}
        }
    }

    public static List<String> localPrefixes() {
        List<String> out = new ArrayList<>();
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!ni.isUp() || ni.isLoopback()) continue;
                for (InetAddress a : Collections.list(ni.getInetAddresses())) {
                    if (a instanceof Inet4Address && !a.isLoopbackAddress()) {
                        String ip = a.getHostAddress();
                        if (ip.startsWith("169.254.")) continue;
                        String p = ip.substring(0, ip.lastIndexOf('.') + 1);
                        if (!out.contains(p)) out.add(p);
                    }
                }
            }
        } catch (Exception ignore) {}
        return out;
    }

    // ---------------- 工具 ----------------
    private static String readAll(InputStream in) {
        if (in == null) return "";
        try {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] b = new byte[8192];
            int n;
            while ((n = in.read(b)) > 0) bo.write(b, 0, n);
            return new String(bo.toByteArray(), "UTF-8");
        } catch (Exception e) {
            return "";
        } finally {
            try { in.close(); } catch (Exception ignore) {}
        }
    }

    private static String friendly(Exception e) {
        String m = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
        if (m.contains("ECONNREFUSED") || m.contains("Connection refused")
                || m.contains("Failed to connect") || m.contains("Connection reset"))
            return "连不上电脑端，请确认电脑上 PrintBridge 正在运行";
        if (m.contains("timeout") || m.contains("timed out") || m.contains("Timeout"))
            return "连接超时，请确认手机和电脑在同一 WiFi";
        if (m.contains("Network unreachable") || m.contains("No route"))
            return "网络不可达，请检查 WiFi 连接";
        if (m.contains("ENOSPC")) return "手机存储空间不足";
        return m;
    }
}
