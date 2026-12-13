package com.printbridge.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/**
 * 系统分享/打开方式的接收页：微信、QQ、WPS、浏览器等任意 App
 * 「分享」或「用其他应用打开」文件给 PrintBridge 都会进到这里，
 * 可先读到总页数，再选页码、份数后一键打印。
 */
public class ShareActivity extends Activity {

    private Prefs prefs;
    private final List<Uri> uris = new ArrayList<>();
    private List<Uploader.Item> items = new ArrayList<>();
    private boolean probing = false;
    private boolean busy = false;

    private TextView tvTarget, tvProgress, tvCopies, tvPagesInfo;
    private EditText etPages;
    private UiKit.ChipGroup orientChips;
    private LinearLayout pagesBox, fileBox;
    private ProgressBar bar;
    private Button btnPrint;
    private int copies = 1;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = new Prefs(this);
        copies = prefs.copies();
        setupWindow();
        collectUris(getIntent());
        setContentView(buildUi());
        getWindow().setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        startProbe();
    }

    private void setupWindow() {
        getWindow().setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        lp.dimAmount = 0.5f;
        lp.gravity = Gravity.CENTER;
        getWindow().setAttributes(lp);
    }

    @SuppressWarnings("unchecked")
    private void collectUris(Intent it) {
        if (it == null) return;
        String action = it.getAction() == null ? "" : it.getAction();
        if (Intent.ACTION_SEND.equals(action)) {
            Object stream = it.getParcelableExtra(Intent.EXTRA_STREAM);
            if (stream instanceof Uri) uris.add((Uri) stream);
            if (uris.isEmpty()) {
                String text = it.getStringExtra(Intent.EXTRA_TEXT);
                String subject = it.getStringExtra(Intent.EXTRA_SUBJECT);
                if (text != null && !text.trim().isEmpty()) {
                    String content = (subject != null && !subject.isEmpty() ? subject + "\n\n" : "") + text;
                    Uri u = Uploader.textToFile(this, content);
                    if (u != null) uris.add(u);
                }
            }
        } else if (Intent.ACTION_SEND_MULTIPLE.equals(action)) {
            ArrayList<Uri> list = it.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (list != null) uris.addAll(list);
        } else if (Intent.ACTION_VIEW.equals(action)) {
            if (it.getData() != null) uris.add(it.getData());
        }
        if (uris.isEmpty() && it.getData() != null) uris.add(it.getData());
    }

    // ---------------- UI ----------------
    private View buildUi() {
        LinearLayout sheet = new LinearLayout(this);
        sheet.setOrientation(LinearLayout.VERTICAL);
        sheet.setBackground(UiKit.roundStroke(0xFFFFFFFF, 18f, UiKit.LINE, this));
        int p = UiKit.dp(this, 18);
        sheet.setPadding(p, p, p, UiKit.dp(this, 14));

        ScrollView scroll = new ScrollView(this);
        scroll.addView(sheet, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout head = UiKit.row(this);
        head.addView(UiKit.text(this, "打印文件", 17f, UiKit.TEXT, true),
                new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView close = UiKit.text(this, "关闭", 13f, UiKit.SUB, false);
        close.setPadding(UiKit.dp(this, 10), UiKit.dp(this, 4), 0, UiKit.dp(this, 4));
        close.setOnClickListener(v -> finish());
        head.addView(close);
        sheet.addView(head, lp(12));

        // 文件清单
        fileBox = new LinearLayout(this);
        fileBox.setOrientation(LinearLayout.VERTICAL);
        fileBox.setBackground(UiKit.round(0xFFF8F9FB, 12f, this));
        int fp = UiKit.dp(this, 11);
        fileBox.setPadding(fp, fp, fp, fp);
        renderFiles();
        sheet.addView(fileBox, lp(12));

        // 页数信息
        tvPagesInfo = UiKit.text(this, "", 12f, UiKit.SUB, false);
        tvPagesInfo.setVisibility(View.GONE);
        sheet.addView(tvPagesInfo, lp(8));

        // 页码范围
        pagesBox = new LinearLayout(this);
        pagesBox.setOrientation(LinearLayout.VERTICAL);
        pagesBox.setVisibility(View.GONE);

        LinearLayout pr = UiKit.row(this);
        pr.addView(UiKit.text(this, "页码范围", 13f, UiKit.SUB, false),
                new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        pagesBox.addView(pr, lp(6));

        etPages = UiKit.input(this, "留空=全部，如 1-3,5", "");
        pagesBox.addView(etPages, lp(8));

        LinearLayout chips = UiKit.row(this);
        chips.addView(chip("全部", ""), chipLp());
        chips.addView(chip("奇数页", "奇数"), chipLp());
        chips.addView(chip("偶数页", "偶数"), chipLp());
        chips.addView(chip("第1页", "1"), chipLp());
        pagesBox.addView(chips, lp(4));
        sheet.addView(pagesBox);

        // 纸张方向
        orientChips = new UiKit.ChipGroup(this, prefs.orient());
        orientChips.setOnChange(v -> prefs.setOrient(v));
        LinearLayout orientBox = new LinearLayout(this);
        orientBox.setOrientation(LinearLayout.VERTICAL);
        orientBox.addView(orientChips.row("方向", new String[][]{
                {"auto", "自动"}, {"portrait", "纵向"}, {"landscape", "横向"}}));
        sheet.addView(orientBox, lp(10));

        // 份数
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
        sheet.addView(copiesRow, lp(10));

        tvTarget = UiKit.text(this, "", 12f, UiKit.SUB, false);
        tvTarget.setLineSpacing(UiKit.dp(this, 2), 1f);
        sheet.addView(tvTarget, lp(10));

        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        bar.setVisibility(View.GONE);
        sheet.addView(bar, lp(8));

        tvProgress = UiKit.text(this, "", 12f, UiKit.SUB, false);
        tvProgress.setVisibility(View.GONE);
        sheet.addView(tvProgress, lp(6));

        LinearLayout actions = UiKit.row(this);
        Button cancel = UiKit.button(this, "取消", false);
        btnPrint = UiKit.button(this, uris.size() > 1 ? "全部打印" : "打印", true);
        actions.addView(cancel, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        View gap = new View(this);
        actions.addView(gap, new LinearLayout.LayoutParams(UiKit.dp(this, 10), 1));
        actions.addView(btnPrint, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1.4f));
        sheet.addView(actions);

        minus.setOnClickListener(v -> changeCopies(-1));
        plus.setOnClickListener(v -> changeCopies(1));
        cancel.setOnClickListener(v -> finish());
        btnPrint.setOnClickListener(v -> doPrint());

        updateTargetLine();
        if (uris.isEmpty()) btnPrint.setEnabled(false);
        return root;
    }

    private LinearLayout.LayoutParams lp(int bottom) {
        LinearLayout.LayoutParams l = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        if (bottom > 0) l.bottomMargin = UiKit.dp(this, bottom);
        return l;
    }

    private LinearLayout.LayoutParams chipLp() {
        LinearLayout.LayoutParams l = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        l.rightMargin = UiKit.dp(this, 8);
        return l;
    }

    private TextView chip(String label, final String value) {
        TextView t = UiKit.text(this, label, 12f, UiKit.BRAND, false);
        GradientDrawable bg = UiKit.round(0xFFF2F6FF, 99f, this);
        bg.setStroke(Math.max(1, UiKit.dp(this, 1)), 0xFFD7E3FD);
        t.setBackground(bg);
        t.setPadding(UiKit.dp(this, 12), UiKit.dp(this, 6), UiKit.dp(this, 12), UiKit.dp(this, 6));
        t.setOnClickListener(v -> {
            etPages.setText(value);
            etPages.setSelection(etPages.getText().length());
        });
        return t;
    }

    private void renderFiles() {
        fileBox.removeAllViews();
        if (items.isEmpty()) {
            for (Uri u : uris) {
                Uploader.Item it = Uploader.meta(this, u);
                items.add(it);
            }
        }
        if (items.isEmpty()) {
            fileBox.addView(UiKit.text(this, "没有收到文件内容", 13f, UiKit.ERR, false));
            return;
        }
        int shown = 0;
        for (Uploader.Item it : items) {
            if (shown >= 4) {
                fileBox.addView(UiKit.text(this, "… 还有 " + (items.size() - 4) + " 个文件",
                        12f, UiKit.SUB, false));
                break;
            }
            LinearLayout row = UiKit.row(this);
            row.setPadding(0, UiKit.dp(this, 3), 0, UiKit.dp(this, 3));
            TextView nm = UiKit.text(this, it.name, 13f, UiKit.TEXT, false);
            nm.setSingleLine(true);
            nm.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
            row.addView(nm, new LinearLayout.LayoutParams(0,
                    ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            String tail = it.pages > 0 ? (it.pages + " 页") : fmtSize(it.size);
            TextView sz = UiKit.text(this, tail, 11.5f, UiKit.SUB, false);
            sz.setPadding(UiKit.dp(this, 8), 0, 0, 0);
            row.addView(sz);
            fileBox.addView(row);
            shown++;
        }
    }

    // ---------------- 页数预检 ----------------
    private void startProbe() {
        if (uris.isEmpty()) return;
        probing = true;
        if (tvPagesInfo != null) {
            tvPagesInfo.setVisibility(View.VISIBLE);
            tvPagesInfo.setText("正在读取文件信息…");
            tvPagesInfo.setTextColor(UiKit.SUB);
        }
        Uploader.probeAll(this, uris, new Uploader.ProbeCallback() {
            @Override
            public void onProbed(List<Uploader.Item> result) {
                probing = false;
                items = result;
                renderFiles();
                applyPageInfo();
            }
        });
    }

    private void applyPageInfo() {
        int totalPages = 0;
        boolean allKnown = true;
        String kind = "";
        for (Uploader.Item it : items) {
            if (it.pages > 0) totalPages += it.pages;
            else {
                allKnown = false;
                if (kind.isEmpty()) kind = it.kind;
            }
            if (kind.isEmpty()) kind = it.kind;
        }
        String info;
        if (items.isEmpty()) {
            info = "";
        } else if (totalPages > 0 && allKnown) {
            info = items.size() > 1
                    ? ("共 " + items.size() + " 个文件 · " + totalPages + " 页")
                    : ("共 " + totalPages + " 页，可选择打印其中几页");
            tvPagesInfo.setTextColor(UiKit.SUB);
        } else if (totalPages > 0) {
            info = "已识别 " + totalPages + " 页（部分格式无法统计页数）";
            tvPagesInfo.setTextColor(UiKit.SUB);
        } else {
            info = "该文件无法统计页数，可按页码范围尝试（部分格式会被忽略）";
            tvPagesInfo.setTextColor(UiKit.WARN);
        }
        tvPagesInfo.setText(info);
        tvPagesInfo.setVisibility(info.isEmpty() ? View.GONE : View.VISIBLE);

        boolean show = totalPages > 1 || "pdf".equals(kind) || "image".equals(kind);
        pagesBox.setVisibility(show ? View.VISIBLE : View.GONE);
        if (!show && etPages != null) etPages.setText("");
    }

    // ---------------- 逻辑 ----------------
    private void changeCopies(int d) {
        copies = Math.max(1, Math.min(99, copies + d));
        tvCopies.setText(String.valueOf(copies));
        prefs.setCopies(copies);
    }

    private void updateTargetLine() {
        if (prefs.configured()) {
            String name = prefs.serverName();
            tvTarget.setText("发送到：" + (name.isEmpty() ? prefs.base() : name + "（" + prefs.base() + "）"));
            tvTarget.setTextColor(UiKit.SUB);
        } else {
            tvTarget.setText("还没有设置电脑端地址，请先打开 PrintBridge 完成连接设置。");
            tvTarget.setTextColor(UiKit.ERR);
            btnPrint.setText("去设置");
            btnPrint.setOnClickListener(v -> {
                startActivity(new Intent(this, MainActivity.class));
                finish();
            });
        }
    }

    private void doPrint() {
        if (busy || items.isEmpty()) return;
        if (probing) {
            tvProgress.setVisibility(View.VISIBLE);
            tvProgress.setTextColor(UiKit.WARN);
            tvProgress.setText("正在读取文件信息，请稍候…");
            return;
        }
        final String pages = etPages == null ? "" : etPages.getText().toString().trim();
        busy = true;
        btnPrint.setEnabled(false);
        bar.setVisibility(View.VISIBLE);
        bar.setProgress(0);
        tvProgress.setVisibility(View.VISIBLE);
        tvProgress.setTextColor(UiKit.SUB);
        tvProgress.setText("正在发送…");

        Uploader.submit(this, items, copies, pages,
                orientChips == null ? "auto" : orientChips.value(), new Uploader.Callback() {
            @Override
            public void onProgress(int percent, String label) {
                bar.setProgress(percent);
                tvProgress.setTextColor(UiKit.SUB);
                tvProgress.setText(label);
            }

            @Override
            public void onResult(boolean ok, String message) {
                busy = false;
                bar.setVisibility(ok ? View.GONE : View.VISIBLE);
                tvProgress.setTextColor(ok ? UiKit.OK : UiKit.ERR);
                tvProgress.setText(message);
                if (ok) {
                    btnPrint.setText("完成");
                    btnPrint.setEnabled(true);
                    btnPrint.setOnClickListener(v -> finish());
                    tvProgress.postDelayed(new Runnable() {
                        @Override
                        public void run() {
                            finish();
                        }
                    }, 1500);
                } else {
                    btnPrint.setText("重试");
                    btnPrint.setEnabled(true);
                    btnPrint.setOnClickListener(v -> doPrint());
                }
            }
        });
    }

    private String fmtSize(long n) {
        if (n <= 0) return "";
        if (n > 1048576) return String.format("%.1f MB", n / 1048576.0);
        return Math.max(1, n / 1024) + " KB";
    }
}
