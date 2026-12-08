package com.gokustark.movies;

import android.Manifest;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;

import androidx.core.app.NotificationCompat;
import androidx.core.content.ContextCompat;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Checks for newly added movies in the GokuStark database and posts an Android notification
 * showing: Movie Name, Year, Genre, Language & Quality. Tapping opens that movie directly.
 */
public class NewMovieNotifier extends JobService {

    private static final int JOB_ID = 4201;
    private static final String PREFS = "gs_movie_notify";
    private static final String KEY_LAST_ID = "last_movie_id";
    private static final String CHANNEL_ID = "gokustark_new_movies";

    public static void schedule(Context ctx) {
        try {
            JobScheduler js = (JobScheduler) ctx.getSystemService(Context.JOB_SCHEDULER_SERVICE);
            if (js == null) return;
            ComponentName cn = new ComponentName(ctx, NewMovieNotifier.class);
            JobInfo.Builder b = new JobInfo.Builder(JOB_ID, cn)
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .setPeriodic(30 * 60 * 1000L) // every 30 minutes
                    .setPersisted(true);
            js.schedule(b.build());
        } catch (Exception ignored) {}
    }

    public static void checkNow(Context ctx) {
        final Context app = ctx.getApplicationContext();
        Thread t = new Thread(() -> checkLatest(app));
        t.setDaemon(true);
        t.start();
    }

    @Override
    public boolean onStartJob(JobParameters params) {
        Thread t = new Thread(() -> {
            try {
                checkLatest(getApplicationContext());
            } finally {
                jobFinished(params, false);
            }
        });
        t.setDaemon(true);
        t.start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return true;
    }

    private static void checkLatest(Context ctx) {
        HttpURLConnection c = null;
        try {
            String cached = ctx.getSharedPreferences("gs_net", Context.MODE_PRIVATE).getString("live_render_url", "");
            String base = (cached != null && cached.startsWith("http")) ? cached : ctx.getString(R.string.website_url);
            c = (HttpURLConnection) new URL(base + "/api/movies?limit=5").openConnection();
            c.setConnectTimeout(15000);
            c.setReadTimeout(25000);
            if (c.getResponseCode() != 200) return;

            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            try (InputStream in = c.getInputStream()) {
                byte[] buf = new byte[4096];
                int n;
                while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
            }

            JSONArray arr = new JSONArray(bos.toString("UTF-8"));
            if (arr.length() == 0) return;

            JSONObject latest = arr.getJSONObject(0);
            int latestId = latest.optInt("id", 0);
            if (latestId <= 0) return;

            SharedPreferences sp = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            int prevId = sp.getInt(KEY_LAST_ID, -1);

            if (prevId == -1) {
                // First run: baseline current latest movie so we don't spam old movies
                sp.edit().putInt(KEY_LAST_ID, latestId).apply();
                return;
            }

            if (latestId > prevId) {
                sp.edit().putInt(KEY_LAST_ID, latestId).apply();
                String title = latest.optString("title", "New Movie");
                String year = latest.optString("year", "");
                String genre = latest.optString("genre", "Movie");
                String lang = latest.optString("languages", "HD");
                String quality = "HD";
                JSONArray files = latest.optJSONArray("files");
                if (files != null && files.length() > 0) {
                    quality = files.getJSONObject(0).optString("quality", "HD");
                }
                showNotification(ctx, latestId, title, year, genre, quality, lang);
            }
        } catch (Exception ignored) {
        } finally {
            if (c != null) c.disconnect();
        }
    }

    public static void showNotification(Context ctx, int movieId, String title, String year, String genre, String quality, String lang) {
        try {
            if (!ctx.getSharedPreferences("gs_app_prefs", Context.MODE_PRIVATE).getBoolean("notify_enabled", true)) {
                return;
            }
            if (Build.VERSION.SDK_INT >= 33 &&
                    ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS)
                            != PackageManager.PERMISSION_GRANTED) {
                return;
            }

            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm == null) return;

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                NotificationChannel ch = new NotificationChannel(
                        CHANNEL_ID, "New Movie Releases", NotificationManager.IMPORTANCE_HIGH);
                ch.setDescription("Alerts when a new movie is added to GokuStark");
                nm.createNotificationChannel(ch);
            }

            Intent intent = new Intent(ctx, MainActivity.class);
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            if (movieId > 0) intent.putExtra("open_movie_id", movieId);

            int flags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) flags |= PendingIntent.FLAG_IMMUTABLE;
            PendingIntent pi = PendingIntent.getActivity(ctx, movieId > 0 ? movieId : 1, intent, flags);

            String head = "\uD83C\uDFAC New Movie: " + title + (year != null && !year.isEmpty() ? " (" + year + ")" : "");
            String details = (genre != null && !genre.isEmpty() ? genre : "Movie")
                    + " \u2022 " + (lang != null && !lang.isEmpty() ? lang : "HD")
                    + " \u2022 " + (quality != null && !quality.isEmpty() ? quality : "HD")
                    + " \u2014 Tap to watch & download!";

            NotificationCompat.Builder nb = new NotificationCompat.Builder(ctx, CHANNEL_ID)
                    .setSmallIcon(R.mipmap.app_logo)
                    .setContentTitle(head)
                    .setContentText(details)
                    .setStyle(new NotificationCompat.BigTextStyle().bigText(details))
                    .setPriority(NotificationCompat.PRIORITY_HIGH)
                    .setAutoCancel(true)
                    .setContentIntent(pi);

            nm.notify(movieId > 0 ? movieId : (int) System.currentTimeMillis(), nb.build());
        } catch (Exception ignored) {}
    }
}
