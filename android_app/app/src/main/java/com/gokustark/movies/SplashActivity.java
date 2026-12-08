package com.gokustark.movies;

import android.animation.Animator;
import android.animation.ObjectAnimator;
import android.animation.PropertyValuesHolder;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Outline;
import android.graphics.Shader;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.ViewOutlineProvider;
import android.view.animation.AccelerateDecelerateInterpolator;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.OvershootInterpolator;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.TextView;

import androidx.appcompat.app.AppCompatActivity;

import com.bumptech.glide.Glide;
import com.bumptech.glide.load.engine.DiskCacheStrategy;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;

public class SplashActivity extends AppCompatActivity {

    /**
     * Intro logo image = put intro.png inside android_app/app/src/main/assets/
     * (also supports .webp / .jpg; falls back to app icon if missing).
     */
    private static final String[] IMAGE_FILES = {
            "intro.png", "intro.webp", "intro.jpg", "intro.jpeg"
    };

    /**
     * Intro sound effect = any ONE of these files inside android_app/app/src/main/assets/
     * (first one found is played). Replace it with your own custom sound anytime.
     */
    private static final String[] SOUND_FILES = {
            "intro_sound.wav", "intro_sound.mp3", "intro_sound.ogg", "intro_sound.m4a", "intro_sound.aac"
    };

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final List<Animator> activeAnims = new ArrayList<>();
    private MediaPlayer player;
    private float volume = 1f;
    private View splashRoot;
    private boolean navigated = false;

    private final Runnable startExitAnim = () -> {
        if (splashRoot == null || navigated) return;
        splashRoot.animate()
                .alpha(0f)
                .scaleX(1.06f)
                .scaleY(1.06f)
                .setDuration(380)
                .setInterpolator(new AccelerateDecelerateInterpolator())
                .start();
    };

    private final Runnable goMain = () -> {
        if (navigated) return;
        navigated = true;
        startActivity(new Intent(SplashActivity.this, MainActivity.class));
        overridePendingTransition(android.R.anim.fade_in, android.R.anim.fade_out);
        finish();
    };

    // Smooth fade-out of the sound just before the splash ends
    private final Runnable fadeOut = new Runnable() {
        @Override
        public void run() {
            if (player == null) return;
            volume -= 0.14f;
            if (volume <= 0f) volume = 0f;
            try { player.setVolume(volume, volume); } catch (Exception ignored) {}
            if (volume > 0f) handler.postDelayed(this, 40);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_splash);

        float d = getResources().getDisplayMetrics().density;
        splashRoot = findViewById(R.id.splashRoot);
        View aura = findViewById(R.id.splashAura);
        View ring1 = findViewById(R.id.splashRing1);
        View ring2 = findViewById(R.id.splashRing2);
        FrameLayout logoCard = findViewById(R.id.splashLogoCard);
        ImageView logoView = findViewById(R.id.splashGif);
        TextView titleView = findViewById(R.id.splashTitle);
        View accentBar = findViewById(R.id.splashBar);
        TextView tagView = findViewById(R.id.splashTag);
        java.util.Calendar xmasEnd = java.util.Calendar.getInstance(java.util.TimeZone.getTimeZone("Asia/Kolkata"));
        xmasEnd.set(2027, java.util.Calendar.JANUARY, 5, 0, 0, 0);
        boolean isXmas = System.currentTimeMillis() < xmasEnd.getTimeInMillis();

        if (isXmas && splashRoot instanceof FrameLayout) {
            ((FrameLayout) splashRoot).addView(new XmasSnowView(this), new FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        }

        // Style ambient radial aura (Christmas green accent before Jan 5, 2027 -> classic crimson after)
        GradientDrawable auraBg = new GradientDrawable();
        auraBg.setGradientType(GradientDrawable.RADIAL_GRADIENT);
        auraBg.setGradientRadius(170 * d);
        auraBg.setColors(isXmas
                ? new int[]{0x88E50914, 0x4410B981, 0x0007090E}
                : new int[]{0x88E50914, 0x44FF6A3D, 0x0007090E});
        aura.setBackground(auraBg);

        // Style expanding pulse rings
        GradientDrawable ringBg1 = new GradientDrawable();
        ringBg1.setColor(Color.TRANSPARENT);
        ringBg1.setCornerRadius(44 * d);
        ringBg1.setStroke((int) (2 * d), 0xCCE50914);
        ring1.setBackground(ringBg1);

        GradientDrawable ringBg2 = new GradientDrawable();
        ringBg2.setColor(Color.TRANSPARENT);
        ringBg2.setCornerRadius(44 * d);
        ringBg2.setStroke((int) (1.8f * d), isXmas ? 0xCC10B981 : 0xCCFF6A3D);
        ring2.setBackground(ringBg2);

        // Style logo glass-rim card and clip PNG to smooth rounded corners
        GradientDrawable cardBg = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[]{0x26FFFFFF, 0x0AFFFFFF}
        );
        cardBg.setCornerRadius(42 * d);
        cardBg.setStroke((int) (1.5f * d), 0x66FF4D4D);
        logoCard.setBackground(cardBg);

        logoView.setClipToOutline(true);
        logoView.setOutlineProvider(new ViewOutlineProvider() {
            @Override
            public void getOutline(View view, Outline outline) {
                outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), 38 * d);
            }
        });

        // Style glowing gradient accent bar
        GradientDrawable barBg = new GradientDrawable(
                GradientDrawable.Orientation.LEFT_RIGHT,
                new int[]{0x00E50914, 0xFFE50914, 0xFFFF6A3D, 0x00FF6A3D}
        );
        barBg.setCornerRadius(4 * d);
        accentBar.setBackground(barBg);

        // Gradient text shader on "GokuStark" (matches website brand gradient)
        titleView.post(() -> {
            titleView.getPaint().setShader(new LinearGradient(
                    0, 0, Math.max(1, titleView.getWidth()), 0,
                    new int[]{0xFFFFFFFF, 0xFFEF4444, 0xFFF97316, 0xFFFFFFFF},
                    null, Shader.TileMode.CLAMP
            ));
            titleView.invalidate();
        });

        // Loads custom PNG from: android_app/app/src/main/assets/intro.png
        loadIntroImage(logoView);
        if (isXmas) {
            titleView.setText("\uD83C\uDF85 " + getString(R.string.app_name) + " \u2744\uFE0F");
            tagView.setText("MERRY CHRISTMAS EDITION \u2022 4K & HD");
        } else {
            titleView.setText(getString(R.string.app_name));
            tagView.setText("4K & HD MOVIES");
        }


        // Start background tasks (unchanged)
        UpdateManager.prefetch(this);   // check for a new version while the intro plays
        AppTracker.report(this);        // install / open alert -> Telegram log channel
        playIntroSound();

        // Run cinematic multi-stage intro animation
        runIntroAnimations(aura, ring1, ring2, logoCard, titleView, accentBar, tagView, d);

        int waitMs = getResources().getInteger(R.integer.splash_duration_ms);
        handler.postDelayed(fadeOut, Math.max(0, waitMs - 420));
        handler.postDelayed(startExitAnim, Math.max(0, waitMs - 380));
        handler.postDelayed(goMain, waitMs);
    }

    /** Loads assets/intro.png (or .webp/.jpg). Falls back to app launcher icon if not found. */
    private void loadIntroImage(ImageView target) {
        String found = null;
        try {
            String[] existing = getAssets().list("");
            if (existing != null) {
                for (String wanted : IMAGE_FILES) {
                    for (String e : existing) {
                        if (e.equalsIgnoreCase(wanted)) {
                            found = e;
                            break;
                        }
                    }
                    if (found != null) break;
                }
            }
        } catch (Exception ignored) {}

        if (found != null) {
            Glide.with(this)
                    .load("file:///android_asset/" + found)
                    .diskCacheStrategy(DiskCacheStrategy.NONE)
                    .into(target);
        } else {
            target.setImageResource(R.mipmap.app_logo);
        }
    }

    private void runIntroAnimations(View aura, View ring1, View ring2, View logoCard,
                                    View titleView, View accentBar, View tagView, float d) {
        // 1) Logo spring entrance
        logoCard.setScaleX(0.72f);
        logoCard.setScaleY(0.72f);
        logoCard.setAlpha(0f);
        ObjectAnimator logoIn = ObjectAnimator.ofPropertyValuesHolder(
                logoCard,
                PropertyValuesHolder.ofFloat("scaleX", 0.72f, 1.0f),
                PropertyValuesHolder.ofFloat("scaleY", 0.72f, 1.0f),
                PropertyValuesHolder.ofFloat("alpha", 0f, 1f)
        );
        logoIn.setDuration(680);
        logoIn.setInterpolator(new OvershootInterpolator(1.18f));
        trackAnim(logoIn);

        // Subtle breathing pulse after logo settles
        ObjectAnimator logoPulse = ObjectAnimator.ofPropertyValuesHolder(
                logoCard,
                PropertyValuesHolder.ofFloat("scaleX", 1.0f, 1.035f, 1.0f),
                PropertyValuesHolder.ofFloat("scaleY", 1.0f, 1.035f, 1.0f)
        );
        logoPulse.setStartDelay(720);
        logoPulse.setDuration(1300);
        logoPulse.setInterpolator(new AccelerateDecelerateInterpolator());
        trackAnim(logoPulse);

        // 2) Ambient crimson aura bloom
        aura.setScaleX(0.6f);
        aura.setScaleY(0.6f);
        ObjectAnimator auraIn = ObjectAnimator.ofPropertyValuesHolder(
                aura,
                PropertyValuesHolder.ofFloat("scaleX", 0.6f, 1.15f),
                PropertyValuesHolder.ofFloat("scaleY", 0.6f, 1.15f),
                PropertyValuesHolder.ofFloat("alpha", 0f, 0.95f)
        );
        auraIn.setDuration(900);
        auraIn.setInterpolator(new DecelerateInterpolator());
        trackAnim(auraIn);

        // 3) Expanding shockwave pulse rings
        startPulseRing(ring1, 420);
        startPulseRing(ring2, 920);

        // 4) "GokuStark" brand title + glow bar + tagline glide up
        titleView.setTranslationY(22 * d);
        ObjectAnimator titleIn = ObjectAnimator.ofPropertyValuesHolder(
                titleView,
                PropertyValuesHolder.ofFloat("translationY", 22 * d, 0f),
                PropertyValuesHolder.ofFloat("alpha", 0f, 1f)
        );
        titleIn.setStartDelay(360);
        titleIn.setDuration(580);
        titleIn.setInterpolator(new DecelerateInterpolator(1.8f));
        trackAnim(titleIn);

        accentBar.setScaleX(0.1f);
        ObjectAnimator barIn = ObjectAnimator.ofPropertyValuesHolder(
                accentBar,
                PropertyValuesHolder.ofFloat("scaleX", 0.1f, 1f),
                PropertyValuesHolder.ofFloat("alpha", 0f, 1f)
        );
        barIn.setStartDelay(560);
        barIn.setDuration(500);
        barIn.setInterpolator(new DecelerateInterpolator());
        trackAnim(barIn);

        tagView.setTranslationY(12 * d);
        ObjectAnimator tagIn = ObjectAnimator.ofPropertyValuesHolder(
                tagView,
                PropertyValuesHolder.ofFloat("translationY", 12 * d, 0f),
                PropertyValuesHolder.ofFloat("alpha", 0f, 0.85f)
        );
        tagIn.setStartDelay(700);
        tagIn.setDuration(480);
        tagIn.setInterpolator(new DecelerateInterpolator());
        trackAnim(tagIn);
    }

    private void startPulseRing(View ring, long delayMs) {
        ObjectAnimator a = ObjectAnimator.ofPropertyValuesHolder(
                ring,
                PropertyValuesHolder.ofFloat("scaleX", 0.96f, 1.48f),
                PropertyValuesHolder.ofFloat("scaleY", 0.96f, 1.48f),
                PropertyValuesHolder.ofFloat("alpha", 0.85f, 0f)
        );
        a.setStartDelay(delayMs);
        a.setDuration(1250);
        a.setInterpolator(new DecelerateInterpolator());
        trackAnim(a);
    }

    private void trackAnim(Animator a) {
        activeAnims.add(a);
        a.start();
    }

    /** Plays assets/intro_sound.(wav|mp3|ogg|m4a|aac) together with the intro animation. Silent if no file found. */
    private void playIntroSound() {
        try {
            String found = null;
            String[] existing = getAssets().list("");
            if (existing != null) {
                for (String wanted : SOUND_FILES) {
                    for (String e : existing) {
                        if (e.equalsIgnoreCase(wanted)) { found = e; break; }
                    }
                    if (found != null) break;
                }
            }
            if (found == null) return;

            File tmp = new File(getCacheDir(), "intro_sound_tmp_" + found);
            try (InputStream in = getAssets().open(found); OutputStream out = new FileOutputStream(tmp)) {
                byte[] buf = new byte[16 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }

            player = new MediaPlayer();
            player.setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build());
            player.setDataSource(tmp.getAbsolutePath());
            player.setLooping(false);
            player.setVolume(1f, 1f);
            player.setOnPreparedListener(MediaPlayer::start);
            player.setOnErrorListener((mp, what, extra) -> { releasePlayer(); return true; });
            player.prepareAsync();
        } catch (Exception e) {
            releasePlayer();
        }
    }

    private void releasePlayer() {
        if (player != null) {
            try { player.stop(); } catch (Exception ignored) {}
            try { player.release(); } catch (Exception ignored) {}
            player = null;
        }
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacks(startExitAnim);
        handler.removeCallbacks(goMain);
        handler.removeCallbacks(fadeOut);
        for (Animator a : activeAnims) {
            try { a.cancel(); } catch (Throwable ignored) {}
        }
        activeAnims.clear();
        releasePlayer();
        super.onDestroy();
    }

    private static class XmasSnowView extends View {
        private final android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private final float[] xs = new float[42], ys = new float[42], rs = new float[42], vs = new float[42];
        private boolean init = false;
        XmasSnowView(android.content.Context c) { super(c); p.setColor(0xDDFFFFFF); }
        @Override protected void onDraw(android.graphics.Canvas c) {
            int w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;
            if (!init) {
                init = true;
                java.util.Random rnd = new java.util.Random();
                for (int i = 0; i < xs.length; i++) {
                    xs[i] = rnd.nextFloat() * w;
                    ys[i] = rnd.nextFloat() * h;
                    rs[i] = 2.5f + rnd.nextFloat() * 4.5f;
                    vs[i] = 2.2f + rnd.nextFloat() * 3.8f;
                }
            }
            for (int i = 0; i < xs.length; i++) {
                ys[i] += vs[i];
                if (ys[i] > h) { ys[i] = -6f; xs[i] = (float) (Math.random() * w); }
                c.drawCircle(xs[i], ys[i], rs[i], p);
            }
            postInvalidateOnAnimation();
        }
    }
}
