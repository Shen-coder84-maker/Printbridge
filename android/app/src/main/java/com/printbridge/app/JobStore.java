package com.printbridge.app;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** 本机保存最近提交的打印任务，用于在首页展示进度 */
public class JobStore {

    public static class Job {
        public String id = "";
        public String name = "";
        public String status = "queued";
        public long time = 0;
        public String error = "";
        public String warning = "";
        public String pages = "";
    }

    private static final int MAX = 20;

    public static List<Job> list(Context c) {
        List<Job> out = new ArrayList<>();
        try {
            JSONArray arr = new JSONArray(new Prefs(c).jobsJson());
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.getJSONObject(i);
                Job j = new Job();
                j.id = o.optString("id");
                j.name = o.optString("name");
                j.status = o.optString("status", "queued");
                j.time = o.optLong("time");
                j.error = o.optString("error");
                j.warning = o.optString("warning");
                j.pages = o.optString("pages");
                out.add(j);
            }
        } catch (Exception ignore) {}
        return out;
    }

    public static void add(Context c, String id, String name) {
        add(c, id, name, "");
    }

    public static void add(Context c, String id, String name, String pages) {
        List<Job> jobs = list(c);
        Job j = new Job();
        j.id = id;
        j.name = name;
        j.status = "queued";
        j.time = System.currentTimeMillis();
        j.pages = pages == null ? "" : pages;
        jobs.add(0, j);
        save(c, jobs);
    }

    public static void update(Context c, String id, String status, String error) {
        update(c, id, status, error, null);
    }

    public static void update(Context c, String id, String status, String error, String warning) {
        List<Job> jobs = list(c);
        for (Job j : jobs) {
            if (j.id.equals(id)) {
                j.status = status;
                if (error != null && !error.isEmpty()) j.error = error;
                if (warning != null && !warning.isEmpty()) j.warning = warning;
            }
        }
        save(c, jobs);
    }

    private static void save(Context c, List<Job> jobs) {
        JSONArray arr = new JSONArray();
        for (int i = 0; i < Math.min(jobs.size(), MAX); i++) {
            Job j = jobs.get(i);
            try {
                JSONObject o = new JSONObject();
                o.put("id", j.id);
                o.put("name", j.name);
                o.put("status", j.status);
                o.put("time", j.time);
                o.put("error", j.error);
                o.put("warning", j.warning);
                o.put("pages", j.pages);
                arr.put(o);
            } catch (Exception ignore) {}
        }
        new Prefs(c).setJobsJson(arr.toString());
    }

    public static String statusText(String s) {
        switch (s) {
            case "done": return "已完成";
            case "failed": return "失败";
            case "printing": return "打印中";
            case "sending": return "发送中";
            case "queued": return "排队中";
            default: return s;
        }
    }

    public static int statusColor(String s) {
        switch (s) {
            case "done": return UiKit.OK;
            case "failed": return UiKit.ERR;
            case "printing": return UiKit.BRAND;
            default: return UiKit.WARN;
        }
    }
}
