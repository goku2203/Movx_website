package com.gokustark.movies;

import android.animation.Animator;
import android.animation.ObjectAnimator;
import android.animation.PropertyValuesHolder;
import android.animation.ValueAnimator;
import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.content.pm.SigningInfo;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.view.animation.LinearInterpolator;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.core.content.FileProvider;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.net.UnknownHostException;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * "Update Available" popup (glass + glow style) with its own download progress bar and installer launch.
 * Flow: [Update Now] -> downloading (MB + progress bar) -> verify APK -> Android installer opens.
 * Close (X / Maybe later / Back) always works; the popup comes again next time the app opens until updated.
 */
public class UpdateDialog {

    private enum UiState { IDLE, DOWNLOADING, READY, ERROR }

    private final Activity act;
    private final UpdateManager.Info info;
    private final Runnable onClosed;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final float density;
    private final List<Animator> anims = new ArrayList<>();

    private Dialog dialog;
    private UiState state = UiState.IDLE;
    private DownloadThread worker;
    private File apkFile;
    private boolean waitingForPermission = false;
    private boolean closed = false;

    private TextView statusText, percentText, mbText, hintText;
    private ProgressBarView bar;
    private View progressBox;
    private GlowButton primary;
    private TextView secondary;

    public UpdateDialog(Activity activity, UpdateManager.Info info, Runnable onClosed) {
        this.act = activity;
        this.info = info;
        this.onClosed = onClosed;
        this.density = activity.getResources().getDisplayMetrics().density;
    }

    // ------------------------------------------------------------------ helpers
    private int dp(float v) { return (int) (v * density + 0.5f); }

    private static String fmt(long bytes) {
        return String.format(Locale.US, "%.1f MB", bytes / 1048576.0);
    }

    private void keep(Animator a) { anims.add(a); a.start(); }

    private GradientDrawable shape(int fill, float radiusDp, int strokeDp, int stroke) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(fill);
        g.setCornerRadius(dp(radiusDp));
        if (strokeDp > 0) g.setStroke(dp(strokeDp), stroke);
        return g;
    }

    private GradientDrawable halo(int center, float radiusDp, float cx) {
        GradientDrawable g = new GradientDrawable();
        g.setGradientType(GradientDrawable.RADIAL_GRADIENT);
        g.setGradientRadius(dp(radiusDp));
        g.setGradientCenter(cx, 0.5f);
        g.setColors(new int[]{center, center & 0x00FFFFFF});
        return g;
    }

    // ------------------------------------------------------------------ build + show
    public void show() {
        if (act.isFinishing() || dialog != null) return;

        dialog = new Dialog(act, android.R.style.Theme_Translucent_NoTitleBar);
        dialog.setCancelable(false);
        dialog.setOnKeyListener((d, keyCode, ev) -> {
            if (keyCode == KeyEvent.KEYCODE_BACK && ev.getAction() == KeyEvent.ACTION_UP) {
                close();
                return true;
            }
            return keyCode == KeyEvent.KEYCODE_BACK;
        });

        FrameLayout root = new FrameLayout(act);
        root.setClipChildren(false);
        root.setClipToPadding(false);
        root.setPadding(dp(20), dp(20), dp(20), dp(20));
        root.setBackgroundColor(Color.TRANSPARENT);

        // ---- glowing halos (blue + pink, one slowly orbiting) ----
        View halo1 = new View(act);
        halo1.setBackground(halo(0x88229ED9, 190, 0.5f));
        root.addView(halo1, new FrameLayout.LayoutParams(dp(380), dp(380), Gravity.CENTER));
        View halo2 = new View(act);
        halo2.setBackground(halo(0x77FF5C8A, 190, 0.85f));
        root.addView(halo2, new FrameLayout.LayoutParams(dp(380), dp(380), Gravity.CENTER));
        keep(pulse(halo1, 0.45f, 1f, 1900));
        keep(pulse(halo2, 1f, 0.4f, 1900));
        ObjectAnimator orbit = ObjectAnimator.ofFloat(halo2, "rotation", 0f, 360f);
        orbit.setDuration(9000);
        orbit.setInterpolator(new LinearInterpolator());
        orbit.setRepeatCount(ValueAnimator.INFINITE);
        keep(orbit);

        // ---- card ----
        int screenW = act.getResources().getDisplayMetrics().widthPixels;
        int cardW = Math.min(screenW - dp(40), dp(380));
        FrameLayout cardWrap = new FrameLayout(act);
        cardWrap.setClipChildren(false);

        LinearLayout card = new LinearLayout(act);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        card.setPadding(dp(24), dp(34), dp(24), dp(16));
        GradientDrawable cardBg = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[]{0x4DFFFFFF, 0x14FFFFFF, 0x2EFFFFFF});
        cardBg.setCornerRadius(dp(30));
        cardBg.setStroke(dp(1), 0x59FFFFFF);
        card.setBackground(cardBg);
        cardWrap.addView(card, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // icon badge with pulsing rings
        FrameLayout badge = new FrameLayout(act);
        badge.setClipChildren(false);
        for (int i = 0; i < 2; i++) {
            View ring = new View(act);
            GradientDrawable rg = new GradientDrawable();
            rg.setShape(GradientDrawable.OVAL);
            rg.setColor(Color.TRANSPARENT);
            rg.setStroke(dp(2), 0xB338BDF8);
            ring.setBackground(rg);
            badge.addView(ring, new FrameLayout.LayoutParams(dp(82), dp(82), Gravity.CENTER));
            ObjectAnimator ra = ObjectAnimator.ofPropertyValuesHolder(ring,
                    PropertyValuesHolder.ofFloat("scaleX", 1f, 1.8f),
                    PropertyValuesHolder.ofFloat("scaleY", 1f, 1.8f),
                    PropertyValuesHolder.ofFloat("alpha", 0.9f, 0f));
            ra.setDuration(2300);
            ra.setStartDelay(i * 1150L);
            ra.setRepeatCount(ValueAnimator.INFINITE);
            keep(ra);
        }
        FrameLayout disc = new FrameLayout(act);
        GradientDrawable discBg = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[]{0xFF38BDF8, 0xFF229ED9, 0xFF2563EB});
        discBg.setShape(GradientDrawable.OVAL);
        discBg.setStroke(dp(1), 0x66FFFFFF);
        disc.setBackground(discBg);
        ImageView arrow = new ImageView(act);
        arrow.setImageResource(R.drawable.ic_update_arrow);
        arrow.setColorFilter(Color.WHITE);
        disc.addView(arrow, new FrameLayout.LayoutParams(dp(40), dp(40), Gravity.CENTER));
        badge.addView(disc, new FrameLayout.LayoutParams(dp(82), dp(82), Gravity.CENTER));
        ObjectAnimator bob = ObjectAnimator.ofFloat(arrow, "translationY", 0f, dp(3), 0f);
        bob.setDuration(1100);
        bob.setRepeatCount(ValueAnimator.INFINITE);
        keep(bob);
        card.addView(badge, new LinearLayout.LayoutParams(dp(82), dp(82)));

        // title
        final TextView title = text("Update Available", 24, Color.WHITE, true);
        title.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams tlp = lp(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 16, 0, 0);
        card.addView(title, tlp);
        title.post(() -> {
            title.getPaint().setShader(new LinearGradient(0, 0, Math.max(1, title.getWidth()), 0,
                    new int[]{0xFFFFFFFF, 0xFF7DD3FC, 0xFFFFFFFF, 0xFFFDA4AF}, null, Shader.TileMode.CLAMP));
            title.invalidate();
        });

        // version chip
        String chipText = "Version " + info.versionName + (info.size > 0 ? "   \u2022   " + fmt(info.size) : "");
        TextView chip = text(chipText, 12.5f, 0xFFE0F2FE, true);
        chip.setGravity(Gravity.CENTER);
        chip.setPadding(dp(14), dp(6), dp(14), dp(6));
        chip.setBackground(shape(0x2638BDF8, 20, 1, 0x6638BDF8));
        card.addView(chip, lp(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 12, 0, 0));

        // what's new
        if (!info.notes.isEmpty()) {
            TextView nTitle = text("WHAT'S NEW", 11, 0x99FFFFFF, true);
            nTitle.setLetterSpacing(0.12f);
            card.addView(nTitle, lp(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 16, 0, 0));
            TextView notes = text(info.notes, 14, 0xDDFFFFFF, false);
            notes.setGravity(Gravity.CENTER);
            notes.setMaxLines(6);
            notes.setEllipsize(android.text.TextUtils.TruncateAt.END);
            card.addView(notes, lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 4, 0, 0));
        }

        // progress box (hidden until download starts)
        LinearLayout pb = new LinearLayout(act);
        pb.setOrientation(LinearLayout.VERTICAL);
        pb.setVisibility(View.GONE);
        progressBox = pb;
        LinearLayout row = new LinearLayout(act);
        row.setOrientation(LinearLayout.HORIZONTAL);
        statusText = text("Downloading\u2026", 14, Color.WHITE, true);
        percentText = text("0%", 14, 0xFF7DD3FC, true);
        percentText.setGravity(Gravity.END);
        row.addView(statusText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        row.addView(percentText, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        pb.addView(row, lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 0, 0, 8));
        bar = new ProgressBarView(act, density);
        pb.addView(bar, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(14)));
        mbText = text("0.0 MB / " + (info.size > 0 ? fmt(info.size) : "?"), 12.5f, 0xB3FFFFFF, false);
        mbText.setGravity(Gravity.CENTER);
        pb.addView(mbText, lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 8, 0, 0));
        card.addView(pb, lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 20, 0, 4));

        // hint / error text
        hintText = text("", 13, 0xFFFCA5A5, false);
        hintText.setGravity(Gravity.CENTER);
        hintText.setVisibility(View.GONE);
        card.addView(hintText, lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 10, 0, 0));

        // buttons
        primary = new GlowButton(act, density);
        primary.setText("Update Now");
        primary.setOnClickListener(v -> onPrimary());
        card.addView(primary, lp(ViewGroup.LayoutParams.MATCH_PARENT, dp(92), -14, 6, -14, -8));

        secondary = text("Maybe later", 14, 0x99FFFFFF, true);
        secondary.setGravity(Gravity.CENTER);
        secondary.setPadding(dp(16), dp(10), dp(16), dp(10));
        secondary.setOnClickListener(v -> onSecondary());
        card.addView(secondary, lp(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 0, 0, 0));

        // close (X) button
        TextView x = text("\u2715", 16, Color.WHITE, true);
        x.setGravity(Gravity.CENTER);
        x.setBackground(shape(0x24FFFFFF, 20, 1, 0x4DFFFFFF));
        x.setContentDescription("Close");
        x.setOnClickListener(v -> close());
        FrameLayout.LayoutParams xlp = new FrameLayout.LayoutParams(dp(40), dp(40), Gravity.TOP | Gravity.END);
        xlp.setMargins(0, dp(12), dp(12), 0);
        cardWrap.addView(x, xlp);

        FrameLayout.LayoutParams wlp = new FrameLayout.LayoutParams(cardW, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        root.addView(cardWrap, wlp);

        dialog.setContentView(root);

        Window w = dialog.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            w.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            w.setDimAmount(0.74f);
            if (Build.VERSION.SDK_INT >= 31) {          // real glass blur on Android 12+
                try {
                    w.addFlags(WindowManager.LayoutParams.FLAG_BLUR_BEHIND);
                    WindowManager.LayoutParams wp = w.getAttributes();
                    wp.setBlurBehindRadius(28);
                    w.setAttributes(wp);
                } catch (Throwable ignored) {}
            }
        }
        try {
            dialog.show();
        } catch (Throwable t) {
            // activity not in a state to show windows -> behave like "closed"
            dialog = null;
            stopAnims();
            finishClosed();
            return;
        }

        // pop-in animation
        cardWrap.setAlpha(0f);
        cardWrap.setScaleX(0.92f);
        cardWrap.setScaleY(0.92f);
        cardWrap.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(380).start();
    }

    private ObjectAnimator pulse(View v, float from, float to, long ms) {
        v.setAlpha(from);
        ObjectAnimator a = ObjectAnimator.ofFloat(v, "alpha", from, to);
        a.setDuration(ms);
        a.setRepeatMode(ValueAnimator.REVERSE);
        a.setRepeatCount(ValueAnimator.INFINITE);
        return a;
    }

    private TextView text(String s, float sp, int color, boolean bold) {
        TextView t = new TextView(act);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    private LinearLayout.LayoutParams lp(int w, int h, int l, int t, int r, int b) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(w, h);
        p.setMargins(dp(l), dp(t), dp(r), dp(b));
        p.gravity = Gravity.CENTER_HORIZONTAL;
        return p;
    }

    // ------------------------------------------------------------------ actions
    private void onPrimary() {
        if (state == UiState.IDLE || state == UiState.ERROR) startDownload();
        else if (state == UiState.READY) launchInstall();
    }

    private void onSecondary() {
        if (state == UiState.DOWNLOADING) {          // "Cancel" -> stop download, back to first screen
            cancelWorker();
            setState(UiState.IDLE, null);
        } else {
            close();                               // "Maybe later"
        }
    }

    private void setState(UiState s, String message) {
        state = s;
        if (dialog == null) return;
        switch (s) {
            case IDLE:
                progressBox.setVisibility(View.GONE);
                hintText.setVisibility(View.GONE);
                primary.setVisibility(View.VISIBLE);
                primary.setText("Update Now");
                secondary.setText("Maybe later");
                break;
            case DOWNLOADING:
                progressBox.setVisibility(View.VISIBLE);
                hintText.setVisibility(View.GONE);
                primary.setVisibility(View.GONE);
                statusText.setText("Downloading update\u2026");
                secondary.setText("Cancel");
                break;
            case READY:
                progressBox.setVisibility(View.VISIBLE);
                primary.setVisibility(View.VISIBLE);
                primary.setText("Install Now");
                secondary.setText("Maybe later");
                if (message != null) { hintText.setTextColor(0xFFA7F3D0); hintText.setText(message); hintText.setVisibility(View.VISIBLE); }
                break;
            case ERROR:
                progressBox.setVisibility(View.GONE);
                primary.setVisibility(View.VISIBLE);
                primary.setText("Try Again");
                secondary.setText("Maybe later");
                hintText.setTextColor(0xFFFCA5A5);
                hintText.setText(message == null ? "Something went wrong. Please try again." : message);
                hintText.setVisibility(View.VISIBLE);
                break;
        }
    }

    private void startDownload() {
        cancelWorker();
        // Already downloaded earlier (installer cancelled / app restarted)? Skip the download.
        File existing = new File(UpdateManager.updatesDir(act), "GokuStark-update.apk");
        if (existing.exists() && existing.length() > 0 && archiveCode(existing) >= info.versionCode && verifyApk(existing) == null) {
            apkFile = existing;
            bar.setProgressImmediate(1f);
            percentText.setText("100%");
            mbText.setText(fmt(existing.length()) + " / " + fmt(existing.length()));
            setState(UiState.READY, null);
            statusText.setText("Download complete \u2713");
            launchInstall();
            return;
        }
        bar.setProgressImmediate(0f);
        percentText.setText("0%");
        mbText.setText("0.0 MB / " + (info.size > 0 ? fmt(info.size) : "?"));
        setState(UiState.DOWNLOADING, null);
        worker = new DownloadThread();
        worker.start();
    }

    private void cancelWorker() {
        if (worker != null) { worker.cancel = true; worker = null; }
    }

    /** Called from MainActivity.onResume - continues the install after the user allowed "Install unknown apps". */
    public void onResume() {
        if (dialog == null || closed) return;
        if (waitingForPermission && state == UiState.READY && canInstall()) {
            waitingForPermission = false;
            launchInstall();
        }
    }

    private boolean canInstall() {
        return Build.VERSION.SDK_INT < 26 || act.getPackageManager().canRequestPackageInstalls();
    }

    private void launchInstall() {
        if (apkFile == null || !apkFile.exists()) { startDownload(); return; }
        if (!canInstall()) {
            waitingForPermission = true;
            hintText.setTextColor(0xFFFDE68A);
            hintText.setText("Allow \u201cInstall unknown apps\u201d for GokuStark, then come back here. The update will continue automatically.");
            hintText.setVisibility(View.VISIBLE);
            try {
                act.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + act.getPackageName())));
            } catch (Exception e) {
                setState(UiState.ERROR, "Open Settings > Apps > GokuStark > Install unknown apps, allow it, then tap Try Again.");
            }
            return;
        }
        try {
            Uri uri = FileProvider.getUriForFile(act, act.getPackageName() + ".fileprovider", apkFile);
            Intent i = new Intent(Intent.ACTION_VIEW);
            i.setDataAndType(uri, "application/vnd.android.package-archive");
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            act.startActivity(i);
        } catch (Exception e) {
            setState(UiState.ERROR, "Couldn't open the installer. Please try again.");
        }
    }

    // ------------------------------------------------------------------ close / cleanup
    private void close() {
        if (closed) return;
        cancelWorker();
        stopAnims();
        try { if (dialog != null && dialog.isShowing()) dialog.dismiss(); } catch (Throwable ignored) {}
        dialog = null;
        finishClosed();
    }

    /** Called when the activity is destroyed: no callbacks, just clean up. */
    public void dispose() {
        closed = true;
        cancelWorker();
        stopAnims();
        try { if (dialog != null && dialog.isShowing()) dialog.dismiss(); } catch (Throwable ignored) {}
        dialog = null;
    }

    private void finishClosed() {
        if (closed) return;
        closed = true;
        if (onClosed != null) onClosed.run();
    }

    private void stopAnims() {
        for (Animator a : anims) { try { a.cancel(); } catch (Throwable ignored) {} }
        anims.clear();
    }

    // ------------------------------------------------------------------ APK checks
    private long archiveCode(File f) {
        try {
            PackageInfo arc = act.getPackageManager().getPackageArchiveInfo(f.getAbsolutePath(), 0);
            if (arc == null) return -1;
            return Build.VERSION.SDK_INT >= 28 ? arc.getLongVersionCode() : arc.versionCode;
        } catch (Throwable t) {
            return -1;
        }
    }

    /** @return null when the file is OK, otherwise a message for the user. */
    private String verifyApk(File f) {
        try {
            PackageManager pm = act.getPackageManager();
            int flags = Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
            PackageInfo arc = pm.getPackageArchiveInfo(f.getAbsolutePath(), flags);
            if (arc == null) return "Downloaded file is damaged. Please try again.";
            if (!act.getPackageName().equals(arc.packageName)) return "Wrong file downloaded. Please try again later.";
            long arcCode = Build.VERSION.SDK_INT >= 28 ? arc.getLongVersionCode() : arc.versionCode;
            if (arcCode <= UpdateManager.installedCode(act)) {
                return "The new version is still being prepared on the server. Please try again in a minute.";
            }
            Set<String> a = signers(arc);
            PackageInfo cur = pm.getPackageInfo(act.getPackageName(), flags);
            Set<String> b = signers(cur);
            if (a != null && b != null && !a.isEmpty() && !b.isEmpty() && !a.equals(b)) {
                return "This update uses a different signature. Please uninstall the old app once and install the latest APK.";
            }
        } catch (Throwable ignored) {
            // system could not read the archive info -> let Android's installer decide
        }
        return null;
    }

    private Set<String> signers(PackageInfo p) {
        try {
            Signature[] sigs = null;
            if (Build.VERSION.SDK_INT >= 28) {
                SigningInfo si = p.signingInfo;
                if (si != null) sigs = si.hasMultipleSigners() ? si.getApkContentsSigners() : si.getSigningCertificateHistory();
            } else {
                sigs = p.signatures;
            }
            if (sigs == null) return null;
            Set<String> out = new HashSet<>();
            for (Signature s : sigs) {
                byte[] h = MessageDigest.getInstance("SHA-256").digest(s.toByteArray());
                StringBuilder sb = new StringBuilder();
                for (byte x : h) sb.append(String.format("%02x", x));
                out.add(sb.toString());
            }
            return out;
        } catch (Throwable t) {
            return null;
        }
    }

    // ------------------------------------------------------------------ download thread
    private class DownloadThread extends Thread {
        volatile boolean cancel = false;

        private void post(Runnable r) { ui.post(() -> { if (!cancel && dialog != null && !closed) r.run(); }); }

        @Override
        public void run() {
            HttpURLConnection c = null;
            InputStream in = null;
            FileOutputStream out = null;
            File dir = UpdateManager.updatesDir(act);
            File part = new File(dir, "GokuStark-update-" + System.nanoTime() + ".part");
            File dest = new File(dir, "GokuStark-update.apk");
            try {
                // remove leftovers of earlier / cancelled downloads
                File[] old = dir.listFiles();
                if (old != null) for (File o : old) if (o.getName().endsWith(".part") || o.equals(dest)) o.delete();

                c = (HttpURLConnection) new URL(info.apkUrl).openConnection();
                c.setConnectTimeout(15000);
                c.setReadTimeout(30000);
                c.setInstanceFollowRedirects(true);
                c.setRequestProperty("Accept-Encoding", "identity");
                int code = c.getResponseCode();
                if (code != 200) throw new IOException("HTTP " + code);

                long total = 0;
                try { total = Long.parseLong(c.getHeaderField("Content-Length")); } catch (Exception ignored) {}
                if (total <= 0) total = info.size;
                if (total > 0 && dir.getUsableSpace() < total + 8L * 1048576) {
                    final String msg = "Not enough storage space. Free up about " + fmt(total) + " and try again.";
                    post(() -> setState(UiState.ERROR, msg));
                    return;
                }

                in = c.getInputStream();
                out = new FileOutputStream(part);
                byte[] buf = new byte[32 * 1024];
                long done = 0, lastUi = 0, lastT = System.currentTimeMillis(), lastBytes = 0;
                double speed = 0;
                int n;
                while ((n = in.read(buf)) > 0) {
                    if (cancel) throw new InterruptedException("cancelled");
                    out.write(buf, 0, n);
                    done += n;
                    long now = System.currentTimeMillis();
                    if (now - lastUi >= 150) {
                        double dt = (now - lastT) / 1000.0;
                        if (dt >= 0.5) {
                            double inst = (done - lastBytes) / dt;
                            speed = speed == 0 ? inst : speed * 0.6 + inst * 0.4;
                            lastT = now;
                            lastBytes = done;
                        }
                        final long d = done, t = total;
                        final double sp = speed;
                        lastUi = now;
                        post(() -> onProgress(d, t, sp));
                    }
                }
                out.flush();
                try { out.getFD().sync(); } catch (Exception ignored) {}
                out.close();
                out = null;
                if (total > 0 && done != total) throw new IOException("incomplete");
                if (!part.renameTo(dest)) throw new IOException("rename failed");

                final File finished = dest;
                post(() -> onDownloaded(finished));
            } catch (InterruptedException ie) {
                part.delete();
            } catch (final Exception e) {
                part.delete();
                final String msg = friendly(e);
                post(() -> setState(UiState.ERROR, msg));
            } finally {
                try { if (out != null) out.close(); } catch (Exception ignored) {}
                try { if (in != null) in.close(); } catch (Exception ignored) {}
                if (c != null) c.disconnect();
            }
        }
    }

    private String friendly(Exception e) {
        if (e instanceof UnknownHostException) return "No internet connection. Please check your network and try again.";
        if (e instanceof SocketTimeoutException) return "Network is too slow. Please try again.";
        String m = String.valueOf(e.getMessage());
        if (m.contains("ENOSPC") || m.toLowerCase(Locale.ROOT).contains("no space")) return "Not enough storage space. Free up some space and try again.";
        if (m.startsWith("HTTP 404")) return "Update file not found on the server yet. Please try again in a minute.";
        return "Download failed. Please check your internet and try again.";
    }

    private void onProgress(long done, long total, double speedBps) {
        if (state != UiState.DOWNLOADING) return;
        float p = total > 0 ? Math.min(1f, done / (float) total) : 0f;
        bar.setProgress(p);
        percentText.setText(total > 0 ? ((int) (p * 100)) + "%" : "\u2026");
        String s = fmt(done) + " / " + (total > 0 ? fmt(total) : "?");
        if (speedBps > 1024) s += "   \u2022   " + String.format(Locale.US, "%.1f MB/s", speedBps / 1048576.0);
        mbText.setText(s);
    }

    private void onDownloaded(File f) {
        String problem = verifyApk(f);
        if (problem != null) {
            f.delete();
            setState(UiState.ERROR, problem);
            return;
        }
        apkFile = f;
        bar.setProgress(1f);
        percentText.setText("100%");
        mbText.setText(fmt(f.length()) + " / " + fmt(f.length()));
        statusText.setText("Download complete \u2713");
        setState(UiState.READY, "Tap Install on the next screen to finish the update.");
        statusText.setText("Download complete \u2713");
        launchInstall();
    }

    // ------------------------------------------------------------------ custom views
    /** Rounded gradient progress bar with a moving shine. */
    static class ProgressBarView extends View {
        private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint shine = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();
        private final Path clip = new Path();
        private float shown = 0f, shinePos = 0f;
        private ValueAnimator smooth, shineAnim;

        ProgressBarView(Context c, float density) {
            super(c);
            track.setColor(0x2EFFFFFF);
        }

        void setProgressImmediate(float p) {
            if (smooth != null) smooth.cancel();
            shown = p;
            invalidate();
        }

        void setProgress(float p) {
            if (smooth != null) smooth.cancel();
            smooth = ValueAnimator.ofFloat(shown, Math.max(0f, Math.min(1f, p)));
            smooth.setDuration(260);
            smooth.addUpdateListener(a -> { shown = (float) a.getAnimatedValue(); invalidate(); });
            smooth.start();
        }

        @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
            fill.setShader(new LinearGradient(0, 0, w, 0,
                    new int[]{0xFF38BDF8, 0xFF7C3AED, 0xFFFF5C8A}, null, Shader.TileMode.CLAMP));
            float bw = Math.max(1f, w * 0.22f);
            shine.setShader(new LinearGradient(0, 0, bw, 0,
                    new int[]{0x00FFFFFF, 0x77FFFFFF, 0x00FFFFFF}, null, Shader.TileMode.CLAMP));
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            shineAnim = ValueAnimator.ofFloat(0f, 1f);
            shineAnim.setDuration(1500);
            shineAnim.setRepeatCount(ValueAnimator.INFINITE);
            shineAnim.setInterpolator(new LinearInterpolator());
            shineAnim.addUpdateListener(a -> { shinePos = (float) a.getAnimatedValue(); invalidate(); });
            shineAnim.start();
        }

        @Override protected void onDetachedFromWindow() {
            if (shineAnim != null) shineAnim.cancel();
            if (smooth != null) smooth.cancel();
            super.onDetachedFromWindow();
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight();
            float r = h / 2f;
            rect.set(0, 0, w, h);
            c.drawRoundRect(rect, r, r, track);
            if (shown <= 0f) return;
            float fw = Math.max(h, w * shown);
            c.save();
            clip.reset();
            clip.addRoundRect(0, 0, fw, h, r, r, Path.Direction.CW);
            c.clipPath(clip);
            c.drawRect(0, 0, fw, h, fill);
            float bw = w * 0.22f;
            float x = -bw + (fw + bw) * shinePos;
            c.save();
            c.translate(x, 0);
            c.drawRect(0, 0, bw, h, shine);
            c.restore();
            c.restore();
        }
    }

    /** Pill button with a pulsing glow and a moving shine. */
    static class GlowButton extends TextView {
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint shine = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();
        private final Path clip = new Path();
        private final float density;
        private final float inset;
        private float pulse = 0f, shinePos = 0f;
        private ValueAnimator pulseAnim, shineAnim;

        GlowButton(Context c, float density) {
            super(c);
            this.density = density;
            this.inset = 20 * density;
            setGravity(Gravity.CENTER);
            setTextColor(Color.WHITE);
            setTypeface(Typeface.DEFAULT_BOLD);
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16.5f);
            setClickable(true);
            setLayerType(LAYER_TYPE_SOFTWARE, null);
            stroke.setStyle(Paint.Style.STROKE);
            stroke.setStrokeWidth(1.5f * density);
            stroke.setColor(0x73FFFFFF);
        }

        @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
            rect.set(inset, inset, w - inset, h - inset);
            fill.setShader(new LinearGradient(rect.left, 0, rect.right, 0,
                    new int[]{0xFF38BDF8, 0xFF229ED9, 0xFF7C3AED}, null, Shader.TileMode.CLAMP));
            float bw = Math.max(1f, rect.width() * 0.28f);
            shine.setShader(new LinearGradient(0, 0, bw, 0,
                    new int[]{0x00FFFFFF, 0x80FFFFFF, 0x00FFFFFF}, null, Shader.TileMode.CLAMP));
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            pulseAnim = ValueAnimator.ofFloat(0f, 1f);
            pulseAnim.setDuration(1100);
            pulseAnim.setRepeatMode(ValueAnimator.REVERSE);
            pulseAnim.setRepeatCount(ValueAnimator.INFINITE);
            pulseAnim.addUpdateListener(a -> { pulse = (float) a.getAnimatedValue(); invalidate(); });
            pulseAnim.start();
            shineAnim = ValueAnimator.ofFloat(0f, 1f);
            shineAnim.setDuration(2400);
            shineAnim.setRepeatCount(ValueAnimator.INFINITE);
            shineAnim.setInterpolator(new LinearInterpolator());
            shineAnim.addUpdateListener(a -> shinePos = (float) a.getAnimatedValue());
            shineAnim.start();
        }

        @Override protected void onDetachedFromWindow() {
            if (pulseAnim != null) pulseAnim.cancel();
            if (shineAnim != null) shineAnim.cancel();
            super.onDetachedFromWindow();
        }

        @Override public boolean performClick() { return super.performClick(); }

        @Override protected void onDraw(Canvas c) {
            float r = rect.height() * 0.34f;
            fill.setShadowLayer((8 + 8 * pulse) * density, 0, 3 * density,
                    Color.argb((int) (140 + 100 * pulse), 56, 189, 248));
            c.drawRoundRect(rect, r, r, fill);

            c.save();
            clip.reset();
            clip.addRoundRect(rect, r, r, Path.Direction.CW);
            c.clipPath(clip);
            float bw = rect.width() * 0.28f;
            float x = rect.left - bw + (rect.width() + bw * 2) * shinePos;
            c.save();
            c.translate(x, 0);
            c.drawRect(0, rect.top, bw, rect.bottom, shine);
            c.restore();
            c.restore();

            c.drawRoundRect(rect, r, r, stroke);
            super.onDraw(c);
        }
    }
}
