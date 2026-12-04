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
import android.graphics.RadialGradient;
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
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.view.animation.DecelerateInterpolator;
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
 * GokuStark Crimson Edition — Pure Frosted Glass Update Popup.
 * Features:
 * - Dark frosted glass card with subtle crimson top spotlight (no rainbow halos)
 * - Squircle crimson-orange emblem with twin expanding pulse rings
 * - Recessed dark-glass "What's New" box
 * - Liquid-glass animated downloading bar (moving diagonal stripes + shimmer + glowing tip orb + live MB/s)
 * - Smart morphing states (Idle -> Downloading -> Ready [Emerald] -> Error)
 */
public class UpdateDialog {

    private enum UiState { IDLE, DOWNLOADING, READY, ERROR }

    // GokuStark Crimson Glass Palette
    private static final int CRIMSON_1     = 0xFFE50914;
    private static final int CRIMSON_2     = 0xFFFF6A3D;
    private static final int CRIMSON_GOLD  = 0xFFFBBF24;
    private static final int CRIMSON_TEXT  = 0xFFFF9A7B;
    private static final int EMERALD_1     = 0xFF059669;
    private static final int EMERALD_2     = 0xFF10B981;
    private static final int EMERALD_3     = 0xFF34D399;
    private static final int ERR_RED_1     = 0xFFB91C1C;
    private static final int ERR_RED_2     = 0xFFEF4444;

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

    private TextView titleView, statusText, percentText, mbText, speedText, hintText;
    private FrameLayout emblemDisc;
    private ImageView emblemArrow;
    private View liveDot;
    private ProgressBarView bar;
    private View progressBox;
    private GlowButton primary;
    private TextView secondary;
    private ObjectAnimator arrowBobAnim, dotPulseAnim;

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

    private GradientDrawable shape(int fill, float radiusDp, float strokeDp, int stroke) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(fill);
        g.setCornerRadius(dp(radiusDp));
        if (strokeDp > 0) g.setStroke(Math.max(1, dp(strokeDp)), stroke);
        return g;
    }

    private GradientDrawable gradientShape(int c1, int c2, float radiusDp, float strokeDp, int stroke) {
        GradientDrawable g = new GradientDrawable(GradientDrawable.Orientation.TL_BR, new int[]{c1, c2});
        g.setCornerRadius(dp(radiusDp));
        if (strokeDp > 0) g.setStroke(Math.max(1, dp(strokeDp)), stroke);
        return g;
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
        root.setPadding(dp(18), dp(20), dp(18), dp(20));
        root.setBackgroundColor(Color.TRANSPARENT);

        int screenW = act.getResources().getDisplayMetrics().widthPixels;
        int cardW = Math.min(screenW - dp(36), dp(376));

        // Pure Frosted Glass Card Container (draws glass gradient + crimson top spotlight + sheen)
        GlassCardContainer cardWrap = new GlassCardContainer(act, density);
        cardWrap.setClipChildren(false);

        LinearLayout card = new LinearLayout(act);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        card.setPadding(dp(20), dp(28), dp(20), dp(16));
        cardWrap.addView(card, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // ---- Squircle Crimson Emblem Badge with Twin Expanding Pulse Rings ----
        FrameLayout badge = new FrameLayout(act);
        badge.setClipChildren(false);
        for (int i = 0; i < 2; i++) {
            View ring = new View(act);
            ring.setBackground(shape(Color.TRANSPARENT, 24, 1.5f, 0x99FF6A3D));
            badge.addView(ring, new FrameLayout.LayoutParams(dp(70), dp(70), Gravity.CENTER));
            ObjectAnimator ra = ObjectAnimator.ofPropertyValuesHolder(ring,
                    PropertyValuesHolder.ofFloat("scaleX", 0.96f, 1.46f),
                    PropertyValuesHolder.ofFloat("scaleY", 0.96f, 1.46f),
                    PropertyValuesHolder.ofFloat("alpha", 0.85f, 0f));
            ra.setDuration(2400);
            ra.setStartDelay(i * 1200L);
            ra.setInterpolator(new DecelerateInterpolator());
            ra.setRepeatCount(ValueAnimator.INFINITE);
            keep(ra);
        }

        emblemDisc = new FrameLayout(act);
        emblemDisc.setBackground(gradientShape(CRIMSON_1, CRIMSON_2, 22, 1f, 0x66FFFFFF));
        emblemArrow = new ImageView(act);
        emblemArrow.setImageResource(R.drawable.ic_update_arrow);
        emblemArrow.setColorFilter(Color.WHITE);
        emblemDisc.addView(emblemArrow, new FrameLayout.LayoutParams(dp(34), dp(34), Gravity.CENTER));
        badge.addView(emblemDisc, new FrameLayout.LayoutParams(dp(68), dp(68), Gravity.CENTER));

        arrowBobAnim = ObjectAnimator.ofFloat(emblemArrow, "translationY", -dp(2), dp(3), -dp(2));
        arrowBobAnim.setDuration(1300);
        arrowBobAnim.setRepeatCount(ValueAnimator.INFINITE);
        keep(arrowBobAnim);

        card.addView(badge, new LinearLayout.LayoutParams(dp(78), dp(78)));

        // ---- Title ----
        titleView = text("Update Available", 21.5f, Color.WHITE, true);
        titleView.setGravity(Gravity.CENTER);
        card.addView(titleView, lp(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 12, 0, 0));

        // ---- Version & Size Glass Pill ----
        String chipText = "\u2728 Version " + info.versionName + (info.size > 0 ? "   \u2022   " + fmt(info.size) : "");
        TextView chip = text(chipText, 12f, CRIMSON_TEXT, true);
        chip.setGravity(Gravity.CENTER);
        chip.setPadding(dp(13), dp(5), dp(13), dp(5));
        chip.setBackground(shape(0x1AFFFFFF, 20, 1f, 0x2EFFFFFF));
        card.addView(chip, lp(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 8, 0, 0));

        // ---- Recessed Dark-Glass "What's New" Card ----
        if (!info.notes.isEmpty()) {
            LinearLayout notesBox = new LinearLayout(act);
            notesBox.setOrientation(LinearLayout.VERTICAL);
            notesBox.setPadding(dp(14), dp(11), dp(14), dp(12));
            notesBox.setBackground(shape(0x6B050810, 18, 1f, 0x1FFFFFFF));

            TextView nTitle = text("\u26A1 WHAT'S NEW", 10.5f, 0xCC94A3B8, true);
            nTitle.setLetterSpacing(0.10f);
            notesBox.addView(nTitle, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

            TextView notes = text(info.notes, 12.8f, 0xEEF1F5F9, false);
            notes.setGravity(Gravity.START);
            notes.setLineSpacing(dp(3), 1.08f);
            notes.setMaxLines(7);
            notes.setEllipsize(TextUtils.TruncateAt.END);
            LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            nlp.topMargin = dp(6);
            notesBox.addView(notes, nlp);

            card.addView(notesBox, lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 14, 0, 0));
        }

        // ---- Liquid-Glass Animated Downloading Panel (Hidden until download starts) ----
        LinearLayout pb = new LinearLayout(act);
        pb.setOrientation(LinearLayout.VERTICAL);
        pb.setPadding(dp(14), dp(12), dp(14), dp(12));
        pb.setBackground(shape(0x78060A14, 18, 1f, 0x24FFFFFF));
        pb.setVisibility(View.GONE);
        progressBox = pb;

        LinearLayout topRow = new LinearLayout(act);
        topRow.setOrientation(LinearLayout.HORIZONTAL);
        topRow.setGravity(Gravity.CENTER_VERTICAL);

        liveDot = new View(act);
        liveDot.setBackground(shape(CRIMSON_2, 99, 0, 0));
        LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(dp(7), dp(7));
        dlp.rightMargin = dp(7);
        topRow.addView(liveDot, dlp);

        dotPulseAnim = ObjectAnimator.ofFloat(liveDot, "alpha", 1f, 0.35f);
        dotPulseAnim.setDuration(750);
        dotPulseAnim.setRepeatMode(ValueAnimator.REVERSE);
        dotPulseAnim.setRepeatCount(ValueAnimator.INFINITE);
        keep(dotPulseAnim);

        statusText = text("Downloading update\u2026", 12.8f, Color.WHITE, true);
        percentText = text("0%", 13.5f, CRIMSON_TEXT, true);
        percentText.setGravity(Gravity.END);
        topRow.addView(statusText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        topRow.addView(percentText, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        pb.addView(topRow, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        bar = new ProgressBarView(act, density);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(13));
        blp.topMargin = dp(10);
        blp.bottomMargin = dp(9);
        pb.addView(bar, blp);

        LinearLayout botRow = new LinearLayout(act);
        botRow.setOrientation(LinearLayout.HORIZONTAL);
        botRow.setGravity(Gravity.CENTER_VERTICAL);

        mbText = text("0.0 MB / " + (info.size > 0 ? fmt(info.size) : "?"), 11.5f, 0xCCCBD5E1, false);
        speedText = text("\u26A1 0.0 MB/s", 11f, Color.WHITE, true);
        speedText.setPadding(dp(8), dp(2.5f), dp(8), dp(2.5f));
        speedText.setBackground(shape(0x1CFFFFFF, 20, 1f, 0x24FFFFFF));

        botRow.addView(mbText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        botRow.addView(speedText, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        pb.addView(botRow, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        card.addView(pb, lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 14, 0, 0));

        // ---- Hint / Error Banner ----
        hintText = text("", 12f, 0xFFFCA5A5, false);
        hintText.setGravity(Gravity.CENTER);
        hintText.setPadding(dp(12), dp(8), dp(12), dp(8));
        hintText.setVisibility(View.GONE);
        card.addView(hintText, lp(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 11, 0, 0));

        // ---- Primary Animated Reveal Button ----
        primary = new GlowButton(act, density);
        primary.setText("Update Now");
        primary.setOnClickListener(v -> onPrimary());
        card.addView(primary, lp(ViewGroup.LayoutParams.MATCH_PARENT, dp(88), -16, 4, -16, -10));

        // ---- Secondary Action ----
        secondary = text("Maybe later", 13f, 0xB8CBD5E1, true);
        secondary.setGravity(Gravity.CENTER);
        secondary.setPadding(dp(16), dp(9), dp(16), dp(6));
        secondary.setOnClickListener(v -> onSecondary());
        card.addView(secondary, lp(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0, 2, 0, 0));

        // ---- Close (X) Glass Circle Button ----
        TextView x = text("\u2715", 14.5f, 0xFFE2E8F0, true);
        x.setGravity(Gravity.CENTER);
        x.setBackground(shape(0x1CFFFFFF, 20, 1f, 0x38FFFFFF));
        x.setContentDescription("Close");
        x.setOnClickListener(v -> close());
        FrameLayout.LayoutParams xlp = new FrameLayout.LayoutParams(dp(36), dp(36), Gravity.TOP | Gravity.END);
        xlp.setMargins(0, dp(13), dp(13), 0);
        cardWrap.addView(x, xlp);

        FrameLayout.LayoutParams wlp = new FrameLayout.LayoutParams(cardW, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        root.addView(cardWrap, wlp);

        dialog.setContentView(root);

        Window w = dialog.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            w.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
            w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
            w.setDimAmount(0.76f);
            if (Build.VERSION.SDK_INT >= 31) {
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
            dialog = null;
            stopAnims();
            finishClosed();
            return;
        }

        // Smooth pop-in entrance
        cardWrap.setAlpha(0f);
        cardWrap.setScaleX(0.93f);
        cardWrap.setScaleY(0.93f);
        cardWrap.setTranslationY(dp(18));
        cardWrap.animate()
                .alpha(1f)
                .scaleX(1f)
                .scaleY(1f)
                .translationY(0f)
                .setDuration(380)
                .setInterpolator(new DecelerateInterpolator(1.6f))
                .start();
    }

    // ------------------------------------------------------------------ actions & states
    private void onPrimary() {
        if (state == UiState.IDLE || state == UiState.ERROR) startDownload();
        else if (state == UiState.READY) launchInstall();
    }

    private void onSecondary() {
        if (state == UiState.DOWNLOADING) {
            cancelWorker();
            setState(UiState.IDLE, null);
        } else {
            close();
        }
    }

    private void setState(UiState s, String message) {
        state = s;
        if (dialog == null) return;
        switch (s) {
            case IDLE:
                titleView.setText("Update Available");
                emblemDisc.setBackground(gradientShape(CRIMSON_1, CRIMSON_2, 22, 1f, 0x66FFFFFF));
                bar.setComplete(false);
                primary.setReadyStyle(false);
                progressBox.setVisibility(View.GONE);
                hintText.setVisibility(View.GONE);
                primary.setVisibility(View.VISIBLE);
                primary.setText("Update Now");
                secondary.setText("Maybe later");
                break;

            case DOWNLOADING:
                titleView.setText("Downloading Update");
                emblemDisc.setBackground(gradientShape(CRIMSON_1, CRIMSON_2, 22, 1f, 0x66FFFFFF));
                liveDot.setBackground(shape(CRIMSON_2, 99, 0, 0));
                percentText.setTextColor(CRIMSON_TEXT);
                bar.setComplete(false);
                progressBox.setVisibility(View.VISIBLE);
                hintText.setVisibility(View.GONE);
                primary.setVisibility(View.GONE);
                statusText.setText("Downloading update\u2026");
                secondary.setText("Cancel download");
                break;

            case READY:
                titleView.setText("Ready to Install");
                emblemDisc.setBackground(gradientShape(EMERALD_1, EMERALD_2, 22, 1f, 0x66FFFFFF));
                liveDot.setBackground(shape(EMERALD_2, 99, 0, 0));
                percentText.setTextColor(EMERALD_3);
                bar.setComplete(true);
                primary.setReadyStyle(true);
                progressBox.setVisibility(View.VISIBLE);
                primary.setVisibility(View.VISIBLE);
                primary.setText("Install Now");
                secondary.setText("Maybe later");
                if (message != null) {
                    hintText.setTextColor(0xFFA7F3D0);
                    hintText.setBackground(shape(0x2610B981, 13, 1f, 0x4D34D399));
                    hintText.setText(message);
                    hintText.setVisibility(View.VISIBLE);
                }
                break;

            case ERROR:
                titleView.setText("Download Interrupted");
                emblemDisc.setBackground(gradientShape(ERR_RED_1, ERR_RED_2, 22, 1f, 0x66FFFFFF));
                primary.setReadyStyle(false);
                progressBox.setVisibility(View.GONE);
                primary.setVisibility(View.VISIBLE);
                primary.setText("Try Again");
                secondary.setText("Maybe later");
                hintText.setTextColor(0xFFFECDD3);
                hintText.setBackground(shape(0x26EF4444, 13, 1f, 0x4DF87171));
                hintText.setText(message == null ? "Something went wrong. Please try again." : message);
                hintText.setVisibility(View.VISIBLE);
                break;
        }
    }

    private void startDownload() {
        cancelWorker();
        File existing = new File(UpdateManager.updatesDir(act), "GokuStark-update.apk");
        if (existing.exists() && existing.length() > 0 && archiveCode(existing) >= info.versionCode && verifyApk(existing) == null) {
            apkFile = existing;
            bar.setProgressImmediate(1f);
            percentText.setText("100%");
            mbText.setText(fmt(existing.length()) + " / " + fmt(existing.length()));
            speedText.setText("\u2713 Verified APK");
            setState(UiState.READY, "Tap Install on the next screen to finish updating.");
            statusText.setText("Download complete \u2713");
            launchInstall();
            return;
        }
        bar.setProgressImmediate(0f);
        percentText.setText("0%");
        mbText.setText("0.0 MB / " + (info.size > 0 ? fmt(info.size) : "?"));
        speedText.setText("\u26A1 Starting\u2026");
        setState(UiState.DOWNLOADING, null);
        worker = new DownloadThread();
        worker.start();
    }

    private void cancelWorker() {
        if (worker != null) { worker.cancel = true; worker = null; }
    }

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
            hintText.setBackground(shape(0x26F59E0B, 13, 1f, 0x4DFBBF24));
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
        } catch (Throwable ignored) {}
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
                    if (now - lastUi >= 140) {
                        double dt = (now - lastT) / 1000.0;
                        if (dt >= 0.45) {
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
        mbText.setText(fmt(done) + " / " + (total > 0 ? fmt(total) : "?"));
        if (speedBps > 1024) {
            speedText.setText(String.format(Locale.US, "\u26A1 %.1f MB/s", speedBps / 1048576.0));
        }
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
        speedText.setText("\u2713 Verified APK");
        statusText.setText("Download complete \u2713");
        setState(UiState.READY, "Tap Install on the next screen to finish updating.");
        statusText.setText("Download complete \u2713");
        launchInstall();
    }

    // ------------------------------------------------------------------ custom views

    /**
     * Pure Dark Frosted Glass Card with subtle Crimson top spotlight & slow diagonal sheen.
     * Zero rainbow halos — matches GokuStark website dark-glass theme cleanly.
     */
    static class GlassCardContainer extends FrameLayout {
        private final Paint bgPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint spotPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint sheenPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint borderPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint topHiPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();
        private final Path clip = new Path();
        private final float radius;
        private float sheenPos = 0f;
        private ValueAnimator sheenAnim;

        GlassCardContainer(Context c, float density) {
            super(c);
            this.radius = 28 * density;
            setWillNotDraw(false);
            borderPaint.setStyle(Paint.Style.STROKE);
            borderPaint.setStrokeWidth(1.1f * density);
            borderPaint.setColor(0x36FFFFFF);
            topHiPaint.setStyle(Paint.Style.STROKE);
            topHiPaint.setStrokeWidth(1.2f * density);
        }

        @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
            rect.set(1, 1, w - 1, h - 1);
            bgPaint.setShader(new LinearGradient(0, 0, w, h,
                    new int[]{0xEC161C2C, 0xEA0D121F, 0xEE131929}, null, Shader.TileMode.CLAMP));
            spotPaint.setShader(new RadialGradient(w * 0.5f, 0, Math.max(1f, w * 0.62f),
                    new int[]{0x52E50914, 0x22FF6A3D, 0x00000000}, null, Shader.TileMode.CLAMP));
            topHiPaint.setShader(new LinearGradient(0, 0, w, 0,
                    new int[]{0x00FFFFFF, 0x66FFFFFF, 0x00FFFFFF}, null, Shader.TileMode.CLAMP));
            float sw = Math.max(1f, w * 0.45f);
            sheenPaint.setShader(new LinearGradient(0, 0, sw, 0,
                    new int[]{0x00FFFFFF, 0x16FFFFFF, 0x00FFFFFF}, null, Shader.TileMode.CLAMP));
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            sheenAnim = ValueAnimator.ofFloat(0f, 1f);
            sheenAnim.setDuration(4600);
            sheenAnim.setRepeatCount(ValueAnimator.INFINITE);
            sheenAnim.setInterpolator(new LinearInterpolator());
            sheenAnim.addUpdateListener(a -> { sheenPos = (float) a.getAnimatedValue(); invalidate(); });
            sheenAnim.start();
        }

        @Override protected void onDetachedFromWindow() {
            if (sheenAnim != null) sheenAnim.cancel();
            super.onDetachedFromWindow();
        }

        @Override protected void onDraw(Canvas c) {
            c.save();
            clip.reset();
            clip.addRoundRect(rect, radius, radius, Path.Direction.CW);
            c.clipPath(clip);
            c.drawRect(rect, bgPaint);
            c.drawRect(rect, spotPaint);
            // Subtle glass sheen sweep
            if (sheenPos < 0.55f) {
                float p = sheenPos / 0.55f;
                float sw = rect.width() * 0.45f;
                float x = -sw + (rect.width() + sw * 2f) * p;
                c.save();
                c.translate(x, 0);
                c.skew(-0.32f, 0f);
                c.drawRect(0, 0, sw, rect.height(), sheenPaint);
                c.restore();
            }
            c.restore();
            c.drawRoundRect(rect, radius, radius, borderPaint);
            c.drawLine(radius, 1.5f, rect.width() - radius, 1.5f, topHiPaint);
            super.onDraw(c);
        }
    }

    /**
     * Liquid-Glass Animated Progress Bar:
     * Crimson -> Orange -> Gold gradient + moving diagonal liquid stripes + glossy shimmer + glowing leading tip orb.
     */
    static class ProgressBarView extends View {
        private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint stripe = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint shine = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint tipGlow = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint tipCore = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();
        private final Path clip = new Path();
        private final float density;
        private float shown = 0f, animPhase = 0f;
        private boolean isComplete = false;
        private ValueAnimator smooth, flowAnim;

        ProgressBarView(Context c, float density) {
            super(c);
            this.density = density;
            track.setColor(0x20FFFFFF);
            stripe.setColor(0x28FFFFFF);
            stripe.setStrokeWidth(7f * density);
            tipCore.setColor(Color.WHITE);
            tipGlow.setColor(0xAAFF6A3D);
        }

        void setComplete(boolean complete) {
            if (this.isComplete == complete) return;
            this.isComplete = complete;
            updateFillShader(getWidth());
            invalidate();
        }

        private void updateFillShader(int w) {
            if (w <= 0) return;
            if (isComplete) {
                fill.setShader(new LinearGradient(0, 0, w, 0,
                        new int[]{EMERALD_1, EMERALD_2, EMERALD_3}, null, Shader.TileMode.CLAMP));
            } else {
                fill.setShader(new LinearGradient(0, 0, w, 0,
                        new int[]{CRIMSON_1, CRIMSON_2, CRIMSON_GOLD}, null, Shader.TileMode.CLAMP));
            }
        }

        void setProgressImmediate(float p) {
            if (smooth != null) smooth.cancel();
            shown = p;
            invalidate();
        }

        void setProgress(float p) {
            if (smooth != null) smooth.cancel();
            smooth = ValueAnimator.ofFloat(shown, Math.max(0f, Math.min(1f, p)));
            smooth.setDuration(240);
            smooth.addUpdateListener(a -> { shown = (float) a.getAnimatedValue(); invalidate(); });
            smooth.start();
        }

        @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
            updateFillShader(w);
            float bw = Math.max(1f, w * 0.28f);
            shine.setShader(new LinearGradient(0, 0, bw, 0,
                    new int[]{0x00FFFFFF, 0x99FFFFFF, 0x00FFFFFF}, null, Shader.TileMode.CLAMP));
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            flowAnim = ValueAnimator.ofFloat(0f, 1f);
            flowAnim.setDuration(1400);
            flowAnim.setRepeatCount(ValueAnimator.INFINITE);
            flowAnim.setInterpolator(new LinearInterpolator());
            flowAnim.addUpdateListener(a -> { animPhase = (float) a.getAnimatedValue(); invalidate(); });
            flowAnim.start();
        }

        @Override protected void onDetachedFromWindow() {
            if (flowAnim != null) flowAnim.cancel();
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

            // 1) Animated diagonal liquid stripes
            float step = 18f * density;
            float offset = (animPhase * 2f % 1f) * step;
            for (float x = -h + offset; x < fw + h; x += step) {
                c.drawLine(x, h, x + h, 0, stripe);
            }

            // 2) Fast glossy light-sweep shimmer
            float bw = w * 0.28f;
            float sx = -bw + (fw + bw * 1.4f) * animPhase;
            c.save();
            c.translate(sx, 0);
            c.skew(-0.30f, 0f);
            c.drawRect(0, 0, bw, h, shine);
            c.restore();

            // 3) Glowing leading-edge tip orb while actively downloading
            if (!isComplete && shown < 0.99f) {
                float tipX = fw - r;
                c.drawCircle(tipX, r, r * 0.92f, tipGlow);
                c.drawCircle(tipX, r, r * 0.46f, tipCore);
            }
            c.restore();
        }
    }

    /** Crimson-Orange Pill Button with pulsing glow & diagonal reveal sweep (morphs to Emerald on Ready). */
    static class GlowButton extends TextView {
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint shine = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();
        private final Path clip = new Path();
        private final float density;
        private final float inset;
        private float pulse = 0f, shinePos = 0f;
        private boolean readyStyle = false;
        private ValueAnimator pulseAnim, shineAnim;

        GlowButton(Context c, float density) {
            super(c);
            this.density = density;
            this.inset = 18 * density;
            setGravity(Gravity.CENTER);
            setTextColor(Color.WHITE);
            setTypeface(Typeface.DEFAULT_BOLD);
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 15.5f);
            setClickable(true);
            setLayerType(LAYER_TYPE_SOFTWARE, null);
            stroke.setStyle(Paint.Style.STROKE);
            stroke.setStrokeWidth(1.2f * density);
            stroke.setColor(0x5CFFFFFF);
        }

        void setReadyStyle(boolean ready) {
            if (this.readyStyle == ready) return;
            this.readyStyle = ready;
            updateFillShader();
            invalidate();
        }

        private void updateFillShader() {
            if (rect.width() <= 0) return;
            if (readyStyle) {
                fill.setShader(new LinearGradient(rect.left, 0, rect.right, 0,
                        new int[]{EMERALD_1, EMERALD_2}, null, Shader.TileMode.CLAMP));
            } else {
                fill.setShader(new LinearGradient(rect.left, 0, rect.right, 0,
                        new int[]{CRIMSON_1, CRIMSON_2}, null, Shader.TileMode.CLAMP));
            }
        }

        @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
            rect.set(inset, inset, w - inset, h - inset);
            updateFillShader();
            float bw = Math.max(1f, rect.width() * 0.30f);
            shine.setShader(new LinearGradient(0, 0, bw, 0,
                    new int[]{0x00FFFFFF, 0x80FFFFFF, 0x00FFFFFF}, null, Shader.TileMode.CLAMP));
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            pulseAnim = ValueAnimator.ofFloat(0f, 1f);
            pulseAnim.setDuration(1200);
            pulseAnim.setRepeatMode(ValueAnimator.REVERSE);
            pulseAnim.setRepeatCount(ValueAnimator.INFINITE);
            pulseAnim.addUpdateListener(a -> { pulse = (float) a.getAnimatedValue(); invalidate(); });
            pulseAnim.start();

            shineAnim = ValueAnimator.ofFloat(0f, 1f);
            shineAnim.setDuration(2600);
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
            float r = rect.height() * 0.32f;
            int shadowColor = readyStyle
                    ? Color.argb((int) (130 + 85 * pulse), 16, 185, 129)
                    : Color.argb((int) (135 + 90 * pulse), 229, 9, 20);
            fill.setShadowLayer((8 + 7 * pulse) * density, 0, 3 * density, shadowColor);
            c.drawRoundRect(rect, r, r, fill);

            c.save();
            clip.reset();
            clip.addRoundRect(rect, r, r, Path.Direction.CW);
            c.clipPath(clip);
            if (shinePos < 0.55f) {
                float p = shinePos / 0.55f;
                float bw = rect.width() * 0.30f;
                float x = rect.left - bw + (rect.width() + bw * 2f) * p;
                c.save();
                c.translate(x, 0);
                c.skew(-0.34f, 0f);
                c.drawRect(0, rect.top, bw, rect.bottom, shine);
                c.restore();
            }
            c.restore();

            c.drawRoundRect(rect, r, r, stroke);
            super.onDraw(c);
        }
    }
}
