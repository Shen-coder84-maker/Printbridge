package com.printbridge.app;

import android.content.Context;
import android.content.SharedPreferences;

/** 本地设置存储 */
public class Prefs {
    private static final String NAME = "printbridge";
    private static final String K_HOST = "host";
    private static final String K_PORT = "port";
    private static final String K_TOKEN = "token";
    private static final String K_COPIES = "copies";
    private static final String K_ORIENT = "orient";
    private static final String K_JOBS = "jobs";
    private static final String K_SERVER_NAME = "server_name";

    private final SharedPreferences sp;

    public Prefs(Context c) {
        sp = c.getApplicationContext().getSharedPreferences(NAME, Context.MODE_PRIVATE);
    }

    public String host() {
        return sp.getString(K_HOST, "");
    }

    public void setHost(String v) {
        sp.edit().putString(K_HOST, v).apply();
    }

    public int port() {
        return sp.getInt(K_PORT, 18080);
    }

    public void setPort(int v) {
        sp.edit().putInt(K_PORT, v).apply();
    }

    public String token() {
        return sp.getString(K_TOKEN, "");
    }

    public void setToken(String v) {
        sp.edit().putString(K_TOKEN, v).apply();
    }

    public int copies() {
        return sp.getInt(K_COPIES, 1);
    }

    public void setCopies(int v) {
        sp.edit().putInt(K_COPIES, Math.max(1, Math.min(99, v))).apply();
    }

    public String serverName() {
        return sp.getString(K_SERVER_NAME, "");
    }

    public void setServerName(String v) {
        sp.edit().putString(K_SERVER_NAME, v).apply();
    }

    /** 纸张方向：auto / portrait / landscape */
    public String orient() {
        return sp.getString(K_ORIENT, "auto");
    }

    public void setOrient(String v) {
        sp.edit().putString(K_ORIENT, v == null || v.isEmpty() ? "auto" : v).apply();
    }

    public String base() {
        String h = host();
        if (h == null) h = "";
        h = h.trim();
        if (h.isEmpty()) return "";
        // 允许用户直接粘贴 "192.168.3.78:18080"
        if (h.contains(":")) {
            String[] p = h.split(":");
            return "http://" + p[0] + ":" + (p.length > 1 && p[1].matches("\\d+") ? p[1] : port());
        }
        return "http://" + h + ":" + port();
    }

    public boolean configured() {
        return !base().isEmpty();
    }

    public String jobsJson() {
        return sp.getString(K_JOBS, "[]");
    }

    public void setJobsJson(String v) {
        sp.edit().putString(K_JOBS, v).apply();
    }
}
