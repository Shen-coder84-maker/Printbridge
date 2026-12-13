package com.printbridge.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.List;

public class MainActivity extends Activity {

    private static final int REQ_PICK = 1001;

    private Prefs prefs;
    private EditText etHost, etToken, etPages;
    private TextView tvStatus, tvCopies, tvProgress, tvJobsEmpty;
    private LinearLayout jobBox;
    private Button btnTest, btnScan, btnPick;
    private ProgressBar bar;
    private int copies = 1;
    private List<Uploader.Item> pendingItems = null;
    private UiKit.ChipGroup orientChips;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = new Prefs(this);
        copies = prefs.copies();
        getWindow().setStatusBarColor(0xFFFFFFFF);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        setContentView(buildUi());
        fillSettings();
        refreshJobs();
        if (prefs.configured()) {
            testConnection(false);
        } else {
            scanNetwork(true);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshJobs();
    }

    // ---------------- UI ----------------
    private View buildUi() {
        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(UiKit.BG);
        sv.setFillViewport(true);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int p = UiKit.dp(this, 18);
        root.setPadding(p, UiKit.dp(this, 20), p, UiKit.dp(this, 28));
        sv.addView(root, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // ---- 顶部标题 ----
        LinearLayout head = UiKit.row(this);
        GradientDrawable logoBg = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR, new int[]{0xFF2F6DF6, 0xFF5AA0FF});
        logoBg.setCornerRadius(UiKit.dp(this, 11));
        TextView logo = UiKit.text(this, "PB", 15f, Color.WHITE, true);
        logo.setGravity(Gravity.CENTER);
        logo.setBackground(logoBg);
        head.addView(logo, new LinearLayout.LayoutParams(UiKit.dp(this, 40), UiKit.dp(this, 40)));

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        titles.setPadding(UiKit.dp(this, 12), 0, 0, 0);
        titles.addView(UiKit.text(this, "PrintBridge", 19f, UiKit.TEXT, true));
        TextView sub = UiKit.text(this, "手机 → 电脑 → USB 打印机", 12f, UiKit.SUB, false);
        sub.setPadding(0, UiKit.dp(this, 3), 0, 0);
        titles.addView(sub);
        head.addView(titles, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(head, lp(0));

        // ---- 服务器卡片 ----
        LinearLayout serverCard = UiKit.card(this);
        LinearLayout sh = UiKit.row(this);
        sh.addView(UiKit.text(this, "电脑端", 14f, UiKit.TEXT, true),
                new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        tvStatus = UiKit.text(this, "未连接", 11f, UiKit.SUB, false);
        tvStatus.setPadding(UiKit.dp(this, 9), UiKit.dp(this, 3), UiKit.dp(this, 9), UiKit.dp(this, 3));
        tvStatus.setBackground(UiKit.pill(0xFFF1F3F6));
        sh.addView(tvStatus);
        serverCard.addView(sh, lp(0));

        serverCard.addView(UiKit.spacer(this, 12));
        etHost = UiKit.input(this, "电脑 IP:端口，如 192.168.3.78:18080", prefs.host());
        etHost.setText(prefs.host());
        serverCard.addView(etHost, lp(8));

        etToken = UiKit.input(this, "访问密钥（电脑端未设置则留空）", prefs.token());
        serverCard.addView(etToken, lp(8));

        LinearLayout btnRow = UiKit.row(this);
        btnTest = UiKit.button(this, "测试连接", false);
        btnScan = UiKit.button(this, "扫描局域网", false);
        btnRow.addView(btnTest, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        View gap = new View(this);
        btnRow.addView(gap, new LinearLayout.LayoutParams(UiKit.dp(this, 8), 1));
        btnRow.addView(btnScan, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        serverCard.addView(btnRow, lp(0));
        root.addView(serverCard);

        // ---- 打印卡片 ----
        LinearLayout printCard = UiKit.card(this);
        printCard.addView(UiKit.text(this, "打印", 14f, UiKit.TEXT, true), lp(0));
        printCard.addView(UiKit.spacer(this, 12));

        LinearLayout copiesRow = UiKit.row(this);
        copiesRow.addView(UiKit.text(this, "份数", 13f, UiKit.SUB, false),
                new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        Button minus = UiKit.button(this, "−", false);
        Button plus = UiKit.button(this, "＋", false);
        tvCopies = UiKit.text(this, String.valueOf(copies), 15f, UiKit.TEXT, true);
        tvCopies.setGravity(Gravity.CENTER);
        copiesRow.addView(minus, new LinearLayout.LayoutParams(UiKit.dp(this, 46), UiKit.dp(this, 40)));
        copiesRow.addView(tvCopies, new LinearLayout.LayoutParams(UiKit.dp(this, 44), UiKit.dp(this, 40)));
        copiesRow.addView(plus, new LinearLayout.LayoutParams(UiKit.dp(this, 46), UiKit.dp(this, 40)));
        printCard.addView(copiesRow, lp(12));

        printCard.addView(UiKit.label(this, "页码范围（PDF / 图片有效，留空=全部）"), lp(0));
        etPages = UiKit.input(this, "如 1-3,5 ，或填 奇数 / 偶数", "");
        printCard.addView(etPages, lp(12));

        orientChips = new UiKit.ChipGroup(this, prefs.orient());
        orientChips.setOnChange(v -> prefs.setOrient(v));
        printCard.addView(orientChips.row("纸张方向", new String[][]{
                {"auto", "自动"}, {"portrait", "纵向"}, {"landscape", "横向"}}), lp(12));

        btnPick = UiKit.button(this, "选择文件打印", true);
        printCard.addView(btnPick, lp(12));

        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        bar.setVisibility(View.GONE);
        printCard.addView(bar, lp(10));

        tvProgress = UiKit.text(this, "", 12f, UiKit.SUB, false);
        tvProgress.setVisibility(View.GONE);
        printCard.addView(tvProgress, lp(6));

        TextView hint = UiKit.hint(this,
                "支持 PDF、图片、Word、Excel、PPT。\n在微信 / QQ / WPS 中打开文件 → 分享 → PrintBridge，即可直接打印。");
        printCard.addView(hint, lp(10));
        root.addView(printCard);

        // ---- 最近任务 ----
        LinearLayout jobCard = UiKit.card(this);
        LinearLayout jh = UiKit.row(this);
        jh.addView(UiKit.text(this, "最近任务", 14f, UiKit.TEXT, true),
                new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView btnRefresh = UiKit.text(this, "刷新", 12f, UiKit.BRAND, false);
        btnRefresh.setPadding(UiKit.dp(this, 8), UiKit.dp(this, 4), 0, UiKit.dp(this, 4));
        jh.addView(btnRefresh);
        jobCard.addView(jh, lp(10));

        jobBox = new LinearLayout(this);
        jobBox.setOrientation(LinearLayout.VERTICAL);
        jobCard.addView(jobBox);
        tvJobsEmpty = UiKit.hint(this, "还没有打印记录");
        jobBox.addView(tvJobsEmpty);
        root.addView(jobCard);

        TextView footer = UiKit.text(this, "PrintBridge v1.0 · 局域网直连，不上传云端",
                11f, 0xFF9AA1AC, false);
        footer.setGravity(Gravity.CENTER);
        root.addView(footer, lp(6));

        btnTest.setOnClickListener(v -> testConnection(true));
        btnScan.setOnClickListener(v -> scanNetwork(false));
        btnPick.setOnClickListener(v -> {
            if (pendingItems != null && !pendingItems.isEmpty()) submitPending();
            else pickFile();
        });
        btnRefresh.setOnClickListener(v -> refreshJobs());
        minus.setOnClickListener(v -> changeCopies(-1));
        plus.setOnClickListener(v -> changeCopies(1));
        return sv;
    }

    private LinearLayout.LayoutParams lp(int bottomMarginDp) {
        LinearLayout.LayoutParams l = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        if (bottomMarginDp > 0) l.bottomMargin = UiKit.dp(this, bottomMarginDp);
        return l;
    }

    // ---------------- 逻辑 ----------------
    private void fillSettings() {
        String host = prefs.host();
        if (host.isEmpty()) {
            etHost.setText("");
        }
    }

    private void saveServer() {
        String h = etHost.getText().toString().trim();
        h = h.replace("http://", "").replace("https://", "").replace("/", "");
        prefs.setHost(h);
        prefs.setToken(etToken.getText().toString().trim());
    }

    private void changeCopies(int delta) {
        copies = Math.max(1, Math.min(99, copies + delta));
        tvCopies.setText(String.valueOf(copies));
        prefs.setCopies(copies);
    }

    private void setStatus(String text, int color, int bg) {
        tvStatus.setText(text);
        tvStatus.setTextColor(color);
        tvStatus.setBackground(UiKit.pill(bg));
    }

    private void testConnection(boolean verbose) {
        saveServer();
        if (prefs.host().isEmpty()) {
            if (verbose) toast("请先填写电脑 IP");
            return;
        }
        setStatus("连接中…", UiKit.WARN, 0xFFFDF8F0);
        btnTest.setEnabled(false);
        new Thread(() -> {
            final NetClient.ServerInfo info = NetClient.ping(prefs.base(), prefs.token());
            runOnUiThread(() -> {
                btnTest.setEnabled(true);
                if (info.ok) {
                    prefs.setServerName(info.name);
                    setStatus("已连接", UiKit.OK, 0xFFF1FAF6);
                    if (verbose) {
                        toast("已连接 " + info.name + "\n打印机：" + info.printer);
                    }
                } else {
                    setStatus("未连接", UiKit.ERR, 0xFFFDF3F3);
                    if (verbose) toast(info.error);
                }
            });
        }, "pb-ping").start();
    }

    private void scanNetwork(boolean silent) {
        saveServer();
        btnScan.setEnabled(false);
        setStatus("扫描中…", UiKit.BRAND, 0xFFF2F6FF);
        final String oldText = btnScan.getText().toString();
        btnScan.setText("扫描中…");
        new Thread(() -> {
            final List<NetClient.Found> found = NetClient.scan(prefs.port());
            runOnUiThread(() -> {
                btnScan.setEnabled(true);
                btnScan.setText(oldText);
                if (found.isEmpty()) {
                    setStatus("未连接", UiKit.ERR, 0xFFFDF3F3);
                    toast("没找到运行中的电脑端。请确认：\n1. 电脑已启动 PrintBridge\n2. 手机与电脑在同一 WiFi\n3. 电脑防火墙已放行端口");
                    return;
                }
                if (found.size() == 1) {
                    applyFound(found.get(0));
                    return;
                }
                String[] items = new String[found.size()];
                for (int i = 0; i < found.size(); i++) {
                    NetClient.Found f = found.get(i);
                    items[i] = f.host + "  ·  " + f.info.name;
                }
                new AlertDialog.Builder(this)
                        .setTitle("选择电脑")
                        .setItems(items, (d, which) -> applyFound(found.get(which)))
                        .setNegativeButton("取消", null)
                        .show();
            });
        }, "pb-scan").start();
    }

    private void applyFound(NetClient.Found f) {
        etHost.setText(f.host + ":" + prefs.port());
        saveServer();
        prefs.setServerName(f.info.name);
        setStatus("已连接", UiKit.OK, 0xFFF1FAF6);
        toast("已连接 " + f.info.name + "\n打印机：" + f.info.printer);
    }

    // ---------------- 选文件打印 ----------------
    private void pickFile() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        try {
            startActivityForResult(i, REQ_PICK);
        } catch (Exception e) {
            toast("无法打开文件选择器：" + e.getMessage());
        }
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != REQ_PICK || res != RESULT_OK || data == null) return;
        final List<Uri> uris = new ArrayList<>();
        if (data.getClipData() != null) {
            int n = data.getClipData().getItemCount();
            for (int i = 0; i < n; i++) uris.add(data.getClipData().getItemAt(i).getUri());
        } else if (data.getData() != null) {
            uris.add(data.getData());
        }
        if (uris.isEmpty()) return;
        if (!prefs.configured()) {
            toast("请先填写电脑 IP 并测试连接");
            return;
        }
        startUpload(uris);
    }

    private void startUpload(final List<Uri> uris) {
        bar.setVisibility(View.VISIBLE);
        bar.setProgress(0);
        tvProgress.setVisibility(View.VISIBLE);
        tvProgress.setTextColor(UiKit.SUB);
        tvProgress.setText("正在读取文件信息…");
        btnPick.setEnabled(false);
        Uploader.probeAll(this, uris, new Uploader.ProbeCallback() {
            @Override
            public void onProbed(List<Uploader.Item> result) {
                btnPick.setEnabled(true);
                bar.setVisibility(View.GONE);
                pendingItems = result;
                int pages = 0;
                boolean known = true;
                for (Uploader.Item it : result) {
                    if (it.pages > 0) pages += it.pages;
                    else known = false;
                }
                if (pages > 0) {
                    tvProgress.setTextColor(UiKit.SUB);
                    tvProgress.setText("已选择 " + result.size() + " 个文件"
                            + (known ? "，共 " + pages + " 页" : "") + "\n可修改页码与份数后点“开始打印”");
                } else {
                    tvProgress.setText("已选择 " + result.size() + " 个文件，点“开始打印”提交");
                }
                btnPick.setText("开始打印");
            }
        });
    }

    private void submitPending() {
        if (pendingItems == null || pendingItems.isEmpty()) return;
        final String pages = etPages == null ? "" : etPages.getText().toString().trim();
        bar.setVisibility(View.VISIBLE);
        bar.setProgress(0);
        tvProgress.setVisibility(View.VISIBLE);
        tvProgress.setTextColor(UiKit.SUB);
        tvProgress.setText("正在发送…");
        btnPick.setEnabled(false);
        Uploader.submit(this, pendingItems, copies, pages,
                orientChips == null ? "auto" : orientChips.value(), new Uploader.Callback() {
            @Override
            public void onProgress(int percent, String label) {
                bar.setProgress(percent);
                tvProgress.setText(label);
            }

            @Override
            public void onResult(boolean ok, String message) {
                btnPick.setEnabled(true);
                btnPick.setText("选择文件打印");
                pendingItems = null;
                bar.setVisibility(View.GONE);
                tvProgress.setTextColor(ok ? UiKit.OK : UiKit.ERR);
                tvProgress.setText(message);
                tvProgress.setVisibility(View.VISIBLE);
                refreshJobs();
            }
        });
    }

    // ---------------- 任务列表 ----------------
    private void refreshJobs() {
        List<JobStore.Job> jobs = JobStore.list(this);
        jobBox.removeAllViews();
        if (jobs.isEmpty()) {
            jobBox.addView(UiKit.hint(this, "还没有打印记录"));
            return;
        }
        for (int i = 0; i < jobs.size(); i++) {
            final JobStore.Job j = jobs.get(i);
            LinearLayout row = UiKit.row(this);
            row.setPadding(0, UiKit.dp(this, 9), 0, UiKit.dp(this, 9));

            LinearLayout col = new LinearLayout(this);
            col.setOrientation(LinearLayout.VERTICAL);
            TextView name = UiKit.text(this, j.name, 13.5f, UiKit.TEXT, false);
            name.setSingleLine(true);
            name.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
            col.addView(name);
            String extra = "";
            if (!j.pages.isEmpty()) extra += " · 页码 " + j.pages;
            if (!j.error.isEmpty()) extra += " · " + j.error;
            else if (!j.warning.isEmpty() && !"null".equals(j.warning)) extra += " · " + j.warning;
            TextView meta = UiKit.text(this, timeText(j.time) + extra,
                    11f, UiKit.SUB, false);
            meta.setSingleLine(true);
            meta.setEllipsize(android.text.TextUtils.TruncateAt.END);
            meta.setPadding(0, UiKit.dp(this, 2), 0, 0);
            col.addView(meta);
            row.addView(col, new LinearLayout.LayoutParams(0,
                    ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

            TextView st = UiKit.text(this, JobStore.statusText(j.status), 11f,
                    JobStore.statusColor(j.status), false);
            st.setPadding(UiKit.dp(this, 9), UiKit.dp(this, 3), UiKit.dp(this, 9), UiKit.dp(this, 3));
            st.setBackground(UiKit.pill(0xFFF6F7F9));
            row.addView(st);

            jobBox.addView(row);
            if (i < jobs.size() - 1) {
                View line = new View(this);
                line.setBackgroundColor(UiKit.LINE);
                LinearLayout.LayoutParams llp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, 1);
                jobBox.addView(line, llp);
            }
        }
    }

    private String timeText(long ts) {
        if (ts <= 0) return "";
        long diff = System.currentTimeMillis() - ts;
        if (diff < 60000) return "刚刚";
        if (diff < 3600000) return (diff / 60000) + " 分钟前";
        java.text.SimpleDateFormat f = new java.text.SimpleDateFormat("MM-dd HH:mm");
        return f.format(new java.util.Date(ts));
    }

    private void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_LONG).show();
    }
}
