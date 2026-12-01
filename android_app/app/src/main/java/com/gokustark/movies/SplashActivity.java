package com.gokustark.movies;

import android.content.Intent;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.ImageView;

import androidx.appcompat.app.AppCompatActivity;

import com.bumptech.glide.Glide;
import com.bumptech.glide.load.engine.DiskCacheStrategy;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

public class SplashActivity extends AppCompatActivity {

    /**
     * Intro sound effect = any ONE of these files inside android_app/app/src/main/assets/
     * (first one found is played). Replace it with your own custom sound anytime.
     */
    private static final String[] SOUND_FILES = {
            "intro_sound.mp3", "intro_sound.ogg", "intro_sound.m4a", "intro_sound.aac", "intro_sound.wav"
    };

    private final Handler handler = new Handler(Looper.getMainLooper());
    private MediaPlayer player;
    private float volume = 1f;

    private final Runnable goMain = () -> {
        startActivity(new Intent(SplashActivity.this, MainActivity.class));
        overridePendingTransition(android.R.anim.fade_in, android.R.anim.fade_out);
        finish();
    };

    // Smooth fade-out of the sound just before the splash ends
    private final Runnable fadeOut = new Runnable() {
        @Override
        public void run() {
            if (player == null) return;
            volume -= 0.15f;
            if (volume <= 0f) volume = 0f;
            try { player.setVolume(volume, volume); } catch (Exception ignored) {}
            if (volume > 0f) handler.postDelayed(this, 40);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_splash);

        ImageView gifView = findViewById(R.id.splashGif);
        // Loads custom animated GIF from: android_app/app/src/main/assets/intro.gif
        Glide.with(this)
                .load("file:///android_asset/intro.gif")
                .diskCacheStrategy(DiskCacheStrategy.NONE)
                .into(gifView);

        UpdateManager.prefetch(this);   // check for a new version while the intro plays
        AppTracker.report(this);   // install / open alert -> Telegram log channel
        playIntroSound();

        int waitMs = getResources().getInteger(R.integer.splash_duration_ms);
        handler.postDelayed(fadeOut, Math.max(0, waitMs - 350));
        handler.postDelayed(goMain, waitMs);
    }

    /** Plays assets/intro_sound.(mp3|ogg|m4a|aac|wav) together with the intro GIF. Silent if no file found. */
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

            // copy to cache first (works for every audio format / compression)
            File tmp = new File(getCacheDir(), "intro_sound_tmp");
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
        handler.removeCallbacks(goMain);
        handler.removeCallbacks(fadeOut);
        releasePlayer();
        super.onDestroy();
    }
}
