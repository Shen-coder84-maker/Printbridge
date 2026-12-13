package com.printbridge.app;

import android.content.Context;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.graphics.drawable.StateListDrawable;
import android.content.res.ColorStateList;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
/** 极简 UI 工具：所有界面用代码构建，避免资源依赖，体积最小 */
public final class UiKit {
    public static final int BRAND = 0xFF2F6DF6;
    public static final int BRAND_DARK = 0xFF255FD8;
    public static final int TEXT = 0xFF1B1F24;
    public static final int SUB = 0xFF6B7280;
    public static final int LINE = 0xFFE6E8EC;
    public static final int BG = 0xFFF5F6F8;
    public static final int OK = 0xFF12855B;
    public static final int ERR = 0xFFC02626;
    public static final int WARN = 0xFFB45309;

    private UiKit() {}

    public static int dp(Context c, float v) {
        return Math.round(v * c.getResources().getDisplayMetrics().density);
    }

    public static GradientDrawable round(int color, float radiusDp, Context c) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(c, radiusDp));
        return d;
    }

    public static GradientDrawable roundStroke(int color, float radiusDp, int strokeColor, Context c) {
        GradientDrawable d = round(color, radiusDp, c);
        d.setStroke(Math.max(1, dp(c, 1)), strokeColor);
        return d;
    }

    public static TextView text(Context c, String s, float sp, int color, boolean bold) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        if (bold) t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        t.setIncludeFontPadding(false);
        return t;
    }

    public static TextView label(Context c, String s) {
        TextView t = text(c, s, 12f, SUB, false);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(c, 5);
        t.setLayoutParams(lp);
        return t;
    }

    public static TextView hint(Context c, String s) {
        TextView t = text(c, s, 12f, SUB, false);
        t.setLineSpacing(dp(c, 3), 1f);
        return t;
    }

    public static LinearLayout card(Context c) {
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackground(roundStroke(0xFFFFFFFF, 14f, LINE, c));
        int p = dp(c, 16);
        box.setPadding(p, p, p, p);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(c, 12);
        box.setLayoutParams(lp);
        return box;
    }

    public static LinearLayout row(Context c) {
        LinearLayout r = new LinearLayout(c);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.setGravity(Gravity.CENTER_VERTICAL);
        return r;
    }

    public static Button button(Context c, String s, boolean primary) {
        Button b = new Button(c);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
        b.setMinHeight(dp(c, 44));
        b.setPadding(dp(c, 14), dp(c, 10), dp(c, 14), dp(c, 10));
        b.setStateListAnimator(null);
        b.setGravity(Gravity.CENTER);
        if (primary) {
            b.setTextColor(Color.WHITE);
            b.setBackground(ripple(round(BRAND, 10f, c), 0x33FFFFFF));
        } else {
            b.setTextColor(TEXT);
            b.setBackground(ripple(roundStroke(0xFFFFFFFF, 10f, LINE, c), 0x14000000));
        }
        return b;
    }

    public static RippleDrawable ripple(GradientDrawable base, int rippleColor) {
        return new RippleDrawable(ColorStateList.valueOf(rippleColor), base, null);
    }

    public static EditText input(Context c, String hint, String value) {
        EditText e = new EditText(c);
        e.setHint(hint);
        e.setText(value == null ? "" : value);
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
        e.setTextColor(TEXT);
        e.setHintTextColor(0xFF9AA1AC);
        e.setBackground(roundStroke(0xFFFBFBFC, 10f, LINE, c));
        int p = dp(c, 12);
        e.setPadding(p, dp(c, 9), p, dp(c, 9));
        e.setSingleLine(true);
        return e;
    }

    public static View spacer(Context c, int heightDp) {
        View v = new View(c);
        v.setLayoutParams(new LinearLayout.LayoutParams(1, dp(c, heightDp)));
        return v;
    }

    /** 状态胶囊：小圆点 + 文案 */
    public static GradientDrawable pill(int color) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(999);
        return d;
    }

    public static StateListDrawable selector(GradientDrawable normal, GradientDrawable pressed) {
        StateListDrawable s = new StateListDrawable();
        s.addState(new int[]{android.R.attr.state_pressed}, pressed);
        s.addState(new int[]{}, normal);
        return s;
    }

    /** 单选胶囊组：一行标签 + 若干互斥选项（用于纸张方向、页码快捷等） */
    public static class ChipGroup {
        public interface OnChange {
            void onChange(String value);
        }

        private final Context ctx;
        private final java.util.LinkedHashMap<String, TextView> chips = new java.util.LinkedHashMap<>();
        private String value;
        private OnChange listener;

        public ChipGroup(Context c, String initial) {
            this.ctx = c;
            this.value = initial == null || initial.isEmpty() ? "auto" : initial;
        }

        public void setOnChange(OnChange l) {
            this.listener = l;
        }

        public String value() {
            return value;
        }

        public void select(String v) {
            if (v == null) return;
            value = v;
            repaint();
        }

        /** label 为空则不显示左侧标题 */
        public View row(String label, String[][] options) {
            LinearLayout row = UiKit.row(ctx);
            if (label != null && !label.isEmpty()) {
                row.addView(UiKit.text(ctx, label, 13f, UiKit.SUB, false),
                        new LinearLayout.LayoutParams(0,
                                LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
            } else {
                row.setGravity(Gravity.START);
            }
            for (String[] o : options) {
                final String key = o[0];
                TextView t = UiKit.text(ctx, o[1], 12.5f, UiKit.BRAND, false);
                t.setGravity(Gravity.CENTER);
                t.setPadding(UiKit.dp(ctx, 14), UiKit.dp(ctx, 7),
                        UiKit.dp(ctx, 14), UiKit.dp(ctx, 7));
                t.setOnClickListener(v -> {
                    value = key;
                    repaint();
                    if (listener != null) listener.onChange(key);
                });
                chips.put(key, t);
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.WRAP_CONTENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT);
                lp.rightMargin = UiKit.dp(ctx, 8);
                row.addView(t, lp);
            }
            repaint();
            return row;
        }

        private void repaint() {
            for (java.util.Map.Entry<String, TextView> e : chips.entrySet()) {
                boolean on = e.getKey().equals(value);
                TextView t = e.getValue();
                GradientDrawable bg = UiKit.round(on ? BRAND : 0xFFF2F6FF, 99f, ctx);
                bg.setStroke(Math.max(1, UiKit.dp(ctx, 1)), on ? BRAND : 0xFFD7E3FD);
                t.setBackground(bg);
                t.setTextColor(on ? Color.WHITE : BRAND);
            }
        }
    }
}
