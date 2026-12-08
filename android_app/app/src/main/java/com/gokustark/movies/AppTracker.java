package com.gokustark.movies;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.os.Build;
import android.provider.Settings;

import org.json.JSONObject;

import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.UUID;

/**
 * Tells the GokuStark server "this device opened the app".
 * The server then sends a Telegram log-channel alert for NEW installs / re-installs / updates.
 * Only device model, Android version, app version and language are sent (no personal data).
 */
public class AppTracker {

    private static final String PREFS = "gs_track";

    public static void report(final Context ctx) {
        final Context app = ctx.getApplicationContext();
        Thread t = new Thread(() -> {
            try {
                SharedPreferences sp = app.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
                boolean first = !sp.getBoolean("reported", false);

                JSONObject body = new JSONObject();
                body.put("id", deviceId(app, sp));
                body.put("first", first);
                body.put("model", (Build.MANUFACTURER + " " + Build.MODEL).trim());
                body.put("android", Build.VERSION.RELEASE);
                body.put("sdk", String.valueOf(Build.VERSION.SDK_INT));
                body.put("appVersion", appVersion(app));
                body.put("lang", Locale.getDefault().toLanguageTag());

                String cached = app.getSharedPreferences("gs_net", Context.MODE_PRIVATE).getString("live_render_url", "");
                String base = (cached != null && cached.startsWith("http")) ? cached : app.getString(R.string.website_url);
                HttpURLConnection c = (HttpURLConnection) new URL(base + "/api/app-install").openConnection();
                c.setRequestMethod("POST");
                c.setConnectTimeout(20000);
                c.setReadTimeout(70000); // free Render server can take ~1 min to wake up
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                byte[] bytes = body.toString().getBytes("UTF-8");
                try (OutputStream os = c.getOutputStream()) { os.write(bytes); }
                int code = c.getResponseCode();
                c.disconnect();
                if (code >= 200 && code < 300) {
                    sp.edit().putBoolean("reported", true).apply(); // retry next launch if it failed
                }
            } catch (Exception ignored) {
                // never crash the app because of tracking
            }
        });
        t.setDaemon(true);
        t.start();
    }

    /** Stable anonymous id (hash of Android ID) so a re-install on the same phone is recognised. */
    private static String deviceId(Context ctx, SharedPreferences sp) {
        try {
            String aid = Settings.Secure.getString(ctx.getContentResolver(), Settings.Secure.ANDROID_ID);
            if (aid != null && !aid.isEmpty()) {
                MessageDigest md = MessageDigest.getInstance("SHA-256");
                byte[] h = md.digest((aid + "|" + ctx.getPackageName()).getBytes("UTF-8"));
                StringBuilder sb = new StringBuilder();
                for (int i = 0; i < 16; i++) sb.append(String.format("%02x", h[i]));
                return sb.toString();
            }
        } catch (Exception ignored) {}
        String id = sp.getString("fallback_id", null);
        if (id == null) {
            id = UUID.randomUUID().toString().replace("-", "");
            sp.edit().putString("fallback_id", id).apply();
        }
        return id;
    }

    private static String appVersion(Context ctx) {
        try {
            PackageInfo pi = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0);
            return pi.versionName != null ? pi.versionName : "?";
        } catch (Exception e) {
            return "?";
        }
    }
}
