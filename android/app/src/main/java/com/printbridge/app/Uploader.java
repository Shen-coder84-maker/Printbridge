package com.printbridge.app;

import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;

/**
 * 上传流程：
 *   1) probeAll —— 把文件先交给电脑端做“预检”，拿到总页数（文件已存在电脑上，不再重复上传）
 *   2) submit   —— 带页码/份数下单打印，电脑端直接取预检文件
 * 预检失败时自动退回“边传边打”的单步模式。
 */
public class Uploader {

    public interface Callback {
        void onProgress(int percent, String label);

        void onResult(boolean ok, String message);
    }

    public interface ProbeCallback {
        void onProbed(List<Item> items);
    }

    public static class Item {
        public Uri uri;
        public String name = "";
        public long size = -1;
        public int pages = -1;
        public String kind = "";
        public String probeId = "";
        public String error = "";
    }

    private static final Handler UI = new Handler(Looper.getMainLooper());

    // ---------------- 文件元信息 ----------------
    public static Item meta(Context c, Uri uri) {
        Item m = new Item();
        m.uri = uri;
        Cursor cur = null;
        try {
            cur = c.getContentResolver().query(uri, null, null, null, null);
            if (cur != null && cur.moveToFirst()) {
                int ni = cur.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                int si = cur.getColumnIndex(OpenableColumns.SIZE);
                if (ni >= 0) m.name = cur.getString(ni);
                if (si >= 0 && !cur.isNull(si)) m.size = cur.getLong(si);
            }
        } catch (Exception ignore) {
        } finally {
            if (cur != null) cur.close();
        }
        if (m.name == null || m.name.trim().isEmpty()) {
            String p = uri.getLastPathSegment();
            m.name = p == null ? ("打印文件_" + System.currentTimeMillis()) : p;
            if (m.name.contains("/")) m.name = m.name.substring(m.name.lastIndexOf('/') + 1);
        }
        return m;
    }

    /** 把其他 App 分享的纯文本落成 txt */
    public static Uri textToFile(Context c, String text) {
        try {
            File f = new File(c.getCacheDir(), "分享文本_" + System.currentTimeMillis() + ".txt");
            FileOutputStream fo = new FileOutputStream(f);
            fo.write(text.getBytes("UTF-8"));
            fo.close();
            return Uri.fromFile(f);
        } catch (Exception e) {
            return null;
        }
    }

    // ---------------- 预检：拿到页数 ----------------
    public static void probeAll(final Context ctx, final List<Uri> uris, final ProbeCallback cb) {
        final Prefs prefs = new Prefs(ctx);
        final String base = prefs.base();
        new Thread(new Runnable() {
            @Override
            public void run() {
                final List<Item> items = new ArrayList<>();
                for (Uri uri : uris) {
                    Item it = meta(ctx, uri);
                    items.add(it);
                    if (base.isEmpty()) {
                        it.error = "未设置服务器";
                        continue;
                    }
                    InputStream in = null;
                    try {
                        in = ctx.getContentResolver().openInputStream(uri);
                        if (in == null) {
                            it.error = "无法读取文件";
                            continue;
                        }
                        NetClient.ProbeResult pr = NetClient.probe(base, prefs.token(),
                                it.name, in, it.size, null);
                        if (pr.ok) {
                            it.pages = pr.pages;
                            it.kind = pr.kind;
                            it.probeId = pr.probeId;
                            if (pr.name != null && !pr.name.isEmpty()) it.name = pr.name;
                        } else {
                            it.error = pr.error;
                        }
                    } catch (Exception e) {
                        it.error = e.getMessage() == null ? e.toString() : e.getMessage();
                    } finally {
                        try { if (in != null) in.close(); } catch (Exception ignore) {}
                    }
                }
                UI.post(new Runnable() {
                    @Override
                    public void run() {
                        cb.onProbed(items);
                    }
                });
            }
        }, "pb-probe").start();
    }

    // ---------------- 提交打印 ----------------
    public static void submit(final Context ctx, final List<Item> items, final int copies,
                              final String pages, final String orient, final Callback cb) {
        final Prefs prefs = new Prefs(ctx);
        final String base = prefs.base();
        new Thread(new Runnable() {
            @Override
            public void run() {
                if (base.isEmpty()) {
                    done(cb, false, "请先在首页填写电脑地址");
                    return;
                }
                int total = items.size();
                int okCount = 0;
                String lastError = "";
                String lastWarning = "";
                for (int i = 0; i < total; i++) {
                    Item it = items.get(i);
                    final String label = total > 1
                            ? "正在发送 " + (i + 1) + "/" + total + "：" + it.name
                            : "正在发送：" + it.name;
                    post(cb, 0, label);
                    NetClient.UploadResult r;
                    if (!it.probeId.isEmpty()) {
                        // 预检过：文件已在电脑上，只提交参数
                        r = NetClient.printByProbe(base, prefs.token(), it.probeId, copies, pages,
                                orient, Build.MANUFACTURER + " " + Build.MODEL);
                    } else {
                        // 退回单步上传
                        InputStream in = null;
                        try {
                            in = ctx.getContentResolver().openInputStream(it.uri);
                            if (in == null) {
                                lastError = "无法读取文件：" + it.name;
                                continue;
                            }
                        } catch (Exception e) {
                            lastError = "无法读取文件：" + it.name;
                            continue;
                        }
                        final int idx = i;
                        r = NetClient.upload(base, prefs.token(), it.name, in, it.size, copies,
                                pages, orient, Build.MANUFACTURER + " " + Build.MODEL,
                                new NetClient.Progress() {
                                    @Override
                                    public void onProgress(int percent) {
                                        int overall = (int) ((idx * 100L + percent) / items.size());
                                        post(cb, overall, label);
                                    }
                                });
                    }
                    if (r.ok) {
                        okCount++;
                        JobStore.add(ctx, r.jobId, it.name, pages);
                        pollJob(ctx, base, prefs.token(), r.jobId);
                        if (lastWarning.isEmpty()) lastWarning = "";
                    } else {
                        lastError = r.error;
                    }
                }
                if (okCount == total) {
                    String msg = total > 1
                            ? ("已发送 " + total + " 个文件，电脑正在打印")
                            : ("已发送" + (pages == null || pages.trim().isEmpty()
                                    ? "，电脑正在打印" : "（页码 " + pages.trim() + "）"));
                    done(cb, true, msg);
                } else if (okCount == 0) {
                    done(cb, false, lastError.isEmpty() ? "发送失败" : lastError);
                } else {
                    done(cb, true, "已发送 " + okCount + "/" + total + " 个，其余失败：" + lastError);
                }
            }
        }, "pb-submit").start();
    }

    /** 后台轮询任务状态，更新 JobStore */
    private static void pollJob(final Context ctx, final String base, final String token,
                                final String jobId) {
        new Thread(new Runnable() {
            @Override
            public void run() {
                for (int i = 0; i < 60; i++) {
                    try {
                        Thread.sleep(1500);
                    } catch (InterruptedException e) {
                        return;
                    }
                    String[] st = NetClient.jobStatus(base, token, jobId);
                    if (st == null) continue;
                    String warn = st.length > 3 && st[3] != null && !"null".equals(st[3]) ? st[3] : null;
                    JobStore.update(ctx, jobId, st[0], st[1], warn);
                    if ("done".equals(st[0]) || "failed".equals(st[0])) return;
                }
            }
        }, "pb-poll").start();
    }

    private static void post(final Callback cb, final int pct, final String label) {
        UI.post(new Runnable() {
            @Override
            public void run() {
                cb.onProgress(pct, label);
            }
        });
    }

    private static void done(final Callback cb, final boolean ok, final String msg) {
        UI.post(new Runnable() {
            @Override
            public void run() {
                cb.onResult(ok, msg);
            }
        });
    }
}
