package com.gokustark.movies;

import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.ImageView;

import androidx.appcompat.app.AppCompatActivity;

import com.bumptech.glide.Glide;
import com.bumptech.glide.load.engine.DiskCacheStrategy;

public class SplashActivity extends AppCompatActivity {

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable goMain = () -> {
        startActivity(new Intent(SplashActivity.this, MainActivity.class));
        overridePendingTransition(android.R.anim.fade_in, android.R.anim.fade_out);
        finish();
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

        int waitMs = getResources().getInteger(R.integer.splash_duration_ms);
        handler.postDelayed(goMain, waitMs);
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacks(goMain);
        super.onDestroy();
    }
}
