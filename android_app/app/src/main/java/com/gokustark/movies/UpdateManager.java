package com.gokustark.movies;

import android.content.Context;
import android.content.pm.PackageInfo;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.List;

/**
 * Checks GitHub Releases for a newer GokuStark APK.
 * GitHub Actions publishes  update.json  next to  GokuStark.apk  on every build:
 * {"versionCode":15,"versionName":"1.15","apkUrl":"https://...","size":12345678,"notes":"..."}
 *
 * The check starts in the intro (SplashActivity) so the result is ready when the main screen opens.
 */
public class UpdateManager {

    public static class Info {
        public long versionCode;
        public String versionName = "";
        public String apkUrl = "";
        public long size;
        public String notes = "";
    }

    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final List<Runnable> WAITERS = new ArrayList<>();
    private static volatile Info latest;      // non-null only when a NEWER version exists
    private static boolean checked = false;
    private static boolean checking = false;

    /** Start the update check in background (safe to call many times). */
    public static void prefetch(Context ctx) {
        final Context app = ctx.getApplicationContext();
        synchronized (UpdateManager.class) {
            if (checking) return;
            checking = true;
            checked = false;
            latest = null;
        }
        Thread t = new Thread(() -> {
            Info found = null;
            boolean reachable = false;
            try {
                Info remote = fetch(app);
                reachable = true;
                if (remote != null && remote.versionCode > installedCode(app)) found = remote;
            } catch (Throwable ignored) {
                // offline / GitHub blocked / bad JSON -> simply no update popup
            }
            if (reachable && found == null) cleanupDownloads(app); // already up to date -> remove old apk file
            synchronized (UpdateManager.class) {
                latest = found;
                checked = true;
                checking = false;
            }
            MAIN.post(UpdateManager::flush);
        });
        t.setDaemon(true);
        t.start();
    }

    /** Make sure a check has been started (e.g. when the app is restored straight into MainActivity). */
    public static void ensurePrefetched(Context ctx) {
        boolean need;
        synchronized (UpdateManager.class) { need = !checked && !checking; }
        if (need) prefetch(ctx);
    }

    /** Runs r on the main thread as soon as the check has finished (immediately if it already did). */
    public static void whenChecked(Runnable r) {
        synchronized (UpdateManager.class) {
            if (!checked) { WAITERS.add(r); return; }
        }
        MAIN.post(r);
    }

    private static void flush() {
        List<Runnable> copy;
        synchronized (UpdateManager.class) {
            copy = new ArrayList<>(WAITERS);
            WAITERS.clear();
        }
        for (Runnable r : copy) {
            try { r.run(); } catch (Throwable ignored) {}
        }
    }

    public static Info getLatest() { return latest; }

    public static long installedCode(Context c) {
        try {
            PackageInfo pi = c.getPackageManager().getPackageInfo(c.getPackageName(), 0);
            return Build.VERSION.SDK_INT >= 28 ? pi.getLongVersionCode() : pi.versionCode;
        } catch (Exception e) {
            return Long.MAX_VALUE; // unknown -> never nag
        }
    }

    public static File updatesDir(Context c) {
        File d = new File(c.getFilesDir(), "updates");
        if (!d.exists()) d.mkdirs();
        return d;
    }

    public static void cleanupDownloads(Context c) {
        try {
            File[] files = new File(c.getFilesDir(), "updates").listFiles();
            if (files != null) for (File f : files) f.delete();
        } catch (Exception ignored) {}
    }

    private static Info fetch(Context ctx) throws Exception {
        String repo = ctx.getString(R.string.github_repo).trim();
        if (repo.isEmpty() || !repo.contains("/")) return null; // local build without GitHub info

        String jsonUrl = "https://github.com/" + repo + "/releases/download/latest-apk/update.json";
        HttpURLConnection c = (HttpURLConnection) new URL(jsonUrl).openConnection();
        c.setConnectTimeout(7000);
        c.setReadTimeout(7000);
        c.setUseCaches(false);
        c.setInstanceFollowRedirects(true);
        c.setRequestProperty("Cache-Control", "no-cache");
        try {
            if (c.getResponseCode() != 200) return null;
            try (InputStream in = c.getInputStream()) {
                ByteArrayOutputStream bos = new ByteArrayOutputStream();
                byte[] buf = new byte[2048];
                int n, total = 0;
                while ((n = in.read(buf)) > 0) {
                    total += n;
                    if (total > 64 * 1024) return null; // sanity limit
                    bos.write(buf, 0, n);
                }
                JSONObject o = new JSONObject(bos.toString("UTF-8"));
                Info i = new Info();
                i.versionCode = o.optLong("versionCode", 0);
                i.versionName = o.optString("versionName", "");
                i.apkUrl = o.optString("apkUrl", "https://github.com/" + repo + "/releases/download/latest-apk/GokuStark.apk");
                i.size = o.optLong("size", 0);
                i.notes = o.optString("notes", "").trim();
                if (i.versionCode <= 0 || !i.apkUrl.startsWith("https://")) return null;
                if (i.versionName.isEmpty()) i.versionName = String.valueOf(i.versionCode);
                return i;
            }
        } finally {
            c.disconnect();
        }
    }
}
