package com.gokustark.movies;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.DownloadManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioAttributes;
import android.media.SoundPool;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.os.VibrationAttributes;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
import android.view.HapticFeedbackConstants;
import android.view.SoundEffectConstants;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;

import java.io.File;
import java.io.FileOutputStream;
import java.net.URLDecoder;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

public class MainActivity extends AppCompatActivity {

    private WebView webView;
    private FrameLayout glassLoaderWrap;
    private LinearLayout offlineView;
    private String siteUrl;
    private long lastBackPress = 0;

    private static final int FILE_CHOOSER_REQ = 2001;
    private ValueCallback<Uri[]> filePathCallback;

    private volatile boolean joinGate = false;
    private UpdateDialog updateDialog;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable gateSafety = () -> { if (updateDialog == null) joinGate = true; };
    private SoundPool clickSoundPool;
    private int clickSoundId = 0;
    private volatile boolean clickSoundReady = false;
    private long lastHapticMs = 0;

    private class AppBridge {
        @JavascriptInterface
        public boolean joinReady() { return joinGate; }

        @JavascriptInterface
        public boolean isNotifyEnabled() {
            return getSharedPreferences("gs_app_prefs", MODE_PRIVATE).getBoolean("notify_enabled", true);
        }

        @JavascriptInterface
        public void setNotifyEnabled(boolean enabled) {
            getSharedPreferences("gs_app_prefs", MODE_PRIVATE).edit().putBoolean("notify_enabled", enabled).apply();
        }

        @JavascriptInterface
        public boolean isHapticEnabled() {
            return getSharedPreferences("gs_app_prefs", MODE_PRIVATE).getBoolean("haptic_sound_enabled", true);
        }

        @JavascriptInterface
        public void setHapticEnabled(boolean enabled) {
            getSharedPreferences("gs_app_prefs", MODE_PRIVATE).edit().putBoolean("haptic_sound_enabled", enabled).apply();
        }

        /** Native Android vibration + instant SoundPool click sound (debounced to prevent double-fire) */
        @JavascriptInterface
        public void hapticClick() {
            if (!isHapticEnabled()) return;
            long now = SystemClock.elapsedRealtime();
            if (now - lastHapticMs < 70) return;
            lastHapticMs = now;
            triggerNativeVibrate();
            playNativeClickSound();
        }

        @JavascriptInterface
        public void downloadMovie(String url) {
            if (url == null || url.trim().isEmpty()) return;
            final String cleanUrl = url.trim();
            runOnUiThread(() -> openDownloadInBrowser(cleanUrl, null, null, null));
        }

        @JavascriptInterface
        public void shareApp(String title, String text) {
            runOnUiThread(() -> {
                try {
                    Intent i = new Intent(Intent.ACTION_SEND);
                    i.setType("text/plain");
                    i.putExtra(Intent.EXTRA_SUBJECT, title != null ? title : "GokuStark Movies App");
                    i.putExtra(Intent.EXTRA_TEXT, text != null ? text : "");
                    startActivity(Intent.createChooser(i, "Share GokuStark App via"));
                } catch (Exception e) {
                    Toast.makeText(MainActivity.this, "Unable to share right now", Toast.LENGTH_SHORT).show();
                }
            });
        }

        @JavascriptInterface
        public void notifyNewMovie(String title, String year, String genre, String quality, String lang, int movieId) {
            NewMovieNotifier.showNotification(MainActivity.this, movieId, title, year, genre, quality, lang);
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        String cachedUrl = getSharedPreferences("gs_net", MODE_PRIVATE).getString("live_render_url", "");
        siteUrl = (cachedUrl != null && cachedUrl.startsWith("http")) ? cachedUrl : getString(R.string.website_url);

        webView = findViewById(R.id.webView);
        glassLoaderWrap = findViewById(R.id.glassLoaderWrap);
        FrameLayout glassLoaderOrb = findViewById(R.id.glassLoaderOrb);
        offlineView = findViewById(R.id.offlineView);
        Button retryBtn = findViewById(R.id.retryBtn);

        float d = getResources().getDisplayMetrics().density;
        GradientDrawable orbBg = new GradientDrawable(
                GradientDrawable.Orientation.TL_BR,
                new int[]{0x38FFFFFF, 0x16FFFFFF}
        );
        orbBg.setShape(GradientDrawable.OVAL);
        orbBg.setStroke((int) (1.2f * d), 0x4DFFFFFF);
        glassLoaderOrb.setBackground(orbBg);

        webView.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        webView.setScrollBarStyle(View.SCROLLBARS_INSIDE_OVERLAY);
        webView.setOverScrollMode(View.OVER_SCROLL_NEVER);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);
        settings.setAllowFileAccess(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        settings.setSupportZoom(false);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            settings.setSafeBrowsingEnabled(false);
        }

        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, true);

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                if (newProgress >= 75) {
                    setGlassLoader(false);
                }
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                    filePathCallback = null;
                }
                filePathCallback = callback;
                try {
                    Intent intent = params.createIntent();
                    startActivityForResult(Intent.createChooser(intent, "Choose Image"), FILE_CHOOSER_REQ);
                } catch (Exception e) {
                    try {
                        Intent fallback = new Intent(Intent.ACTION_GET_CONTENT);
                        fallback.addCategory(Intent.CATEGORY_OPENABLE);
                        fallback.setType("image/*");
                        startActivityForResult(Intent.createChooser(fallback, "Choose Image"), FILE_CHOOSER_REQ);
                    } catch (Exception ex) {
                        filePathCallback = null;
                        Toast.makeText(MainActivity.this, "Unable to open file picker", Toast.LENGTH_SHORT).show();
                        return false;
                    }
                }
                return true;
            }
        });

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView view, String url, Bitmap favicon) {
                setGlassLoader(true);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String url = uri.toString();
                String host = uri.getHost() != null ? uri.getHost().toLowerCase() : "";
                String path = uri.getPath() != null ? uri.getPath().toLowerCase() : "";

                if (path.contains("/download/")) {
                    openDownloadInBrowser(url, null, null, null);
                    return true;
                }

                if (url.startsWith("upi:")) {
                    try {
                        startActivity(Intent.createChooser(new Intent(Intent.ACTION_VIEW, uri), "Pay with"));
                    } catch (Exception e) {
                        Toast.makeText(MainActivity.this, "No UPI app found on this phone", Toast.LENGTH_LONG).show();
                    }
                    return true;
                }

                if (host.equals("render.com") || host.endsWith(".render.com")) {
                    return true;
                }

                if (host.contains("youtube.com") || host.contains("youtu.be") || host.contains("t.me") || host.contains("telegram.me") || host.contains("telegram.dog") || url.startsWith("tg:")) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, uri));
                        return true;
                    } catch (Exception ignored) {}
                }
                return false;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                view.evaluateJavascript(
                        "(function(){var t=(document.body&&document.body.innerText||'').toLowerCase();" +
                        "if(t.indexOf('service has been suspended')>-1||(t.trim()==='not found'&&location.hostname.indexOf('onrender.com')>-1))return 'SUSPENDED';" +
                        "if((t.indexOf('application loading')>-1&&t.indexOf('service waking up')>-1)||t.indexOf('start building on render today')>-1)return 'WAKING';" +
                        "return 'OK';})()",
                        val -> {
                            if (val != null && val.contains("SUSPENDED")) {
                                if (webView != null) webView.setVisibility(View.INVISIBLE);
                                setGlassLoader(true);
                                refreshRenderUrlFromGitHub(true);
                            } else if (val != null && val.contains("WAKING")) {
                                if (webView != null) webView.setVisibility(View.INVISIBLE);
                                setGlassLoader(true);
                                handler.postDelayed(() -> {
                                    if (!isFinishing() && !isDestroyed() && webView != null) {
                                        webView.loadUrl(siteUrl);
                                    }
                                }, 4000);
                            } else {
                                if (webView != null) {
                                    webView.setVisibility(View.VISIBLE);
                                    injectNativeTouchAndSettings(webView);
                                }
                                setGlassLoader(false);
                            }
                        }
                );
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    setGlassLoader(false);
                    offlineView.setVisibility(View.VISIBLE);
                    refreshRenderUrlFromGitHub(false);
                }
            }
        });

        webView.setDownloadListener((url, userAgent, contentDisposition, mimetype, contentLength) ->
                openDownloadInBrowser(url, userAgent, contentDisposition, mimetype));

        retryBtn.setOnClickListener(v -> {
            offlineView.setVisibility(View.GONE);
            setGlassLoader(true);
            refreshRenderUrlFromGitHub(true);
        });

        webView.addJavascriptInterface(new AppBridge(), "GokuApp");
        initClickSoundPool("glass");

        int deepMovieId = getIntent().getIntExtra("open_movie_id", 0);
        String startUrl = deepMovieId > 0 ? (siteUrl + "/#/movie/" + deepMovieId) : siteUrl;
        setGlassLoader(true);
        webView.loadUrl(startUrl);
        refreshRenderUrlFromGitHub(false);

        requestNotificationPermissionIfNeeded();
        NewMovieNotifier.schedule(this);
        NewMovieNotifier.checkNow(this);

        UpdateManager.ensurePrefetched(this);
        UpdateManager.whenChecked(this::showUpdateIfAvailable);
        handler.postDelayed(gateSafety, 30000);
    }

    private void initClickSoundPool(String style) {
        try {
            AudioAttributes attrs = new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build();
            clickSoundPool = new SoundPool.Builder()
                    .setMaxStreams(4)
                    .setAudioAttributes(attrs)
                    .build();
            clickSoundPool.setOnLoadCompleteListener((sp, sampleId, status) -> {
                if (status == 0 && sampleId == clickSoundId) clickSoundReady = true;
            });

            int sr = 44100;
            double dur = "tap".equals(style) ? 0.038 : ("glass".equals(style) ? 0.060 : 0.048);
            int numSamples = (int) (sr * dur);
            int dataBytes = numSamples * 2;
            ByteBuffer bb = ByteBuffer.allocate(44 + dataBytes).order(ByteOrder.LITTLE_ENDIAN);
            bb.put(new byte[]{'R', 'I', 'F', 'F'});
            bb.putInt(36 + dataBytes);
            bb.put(new byte[]{'W', 'A', 'V', 'E'});
            bb.put(new byte[]{'f', 'm', 't', ' '});
            bb.putInt(16);
            bb.putShort((short) 1);
            bb.putShort((short) 1);
            bb.putInt(sr);
            bb.putInt(sr * 2);
            bb.putShort((short) 2);
            bb.putShort((short) 16);
            bb.put(new byte[]{'d', 'a', 't', 'a'});
            bb.putInt(dataBytes);

            double fStart = "glass".equals(style) ? 1180.0 : ("tap".equals(style) ? 440.0 : 760.0);
            double fEnd = "glass".equals(style) ? 540.0 : ("tap".equals(style) ? 120.0 : 260.0);
            double phase = 0.0;
            for (int i = 0; i < numSamples; i++) {
                double t = (double) i / numSamples;
                double freq = fStart * Math.pow(fEnd / fStart, t);
                phase += 2.0 * Math.PI * freq / sr;
                double env = Math.sin(Math.min(1.0, t * 8.0) * Math.PI * 0.5) * Math.pow(1.0 - t, 2.0);
                double wave = "tap".equals(style) ? (2.0 / Math.PI) * Math.asin(Math.sin(phase)) : Math.sin(phase);
                short sample = (short) Math.max(-32767, Math.min(32767, wave * env * 22000.0));
                bb.putShort(sample);
            }

            File wav = new File(getCacheDir(), "gs_tap_" + style + ".wav");
            try (FileOutputStream fos = new FileOutputStream(wav)) {
                fos.write(bb.array());
            }
            clickSoundId = clickSoundPool.load(wav.getAbsolutePath(), 1);
        } catch (Throwable ignored) {}
    }

    private void playNativeClickSound() {
        try {
            if (clickSoundPool != null && clickSoundId != 0 && clickSoundReady) {
                clickSoundPool.play(clickSoundId, 1.0f, 1.0f, 1, 0, 1.0f);
                return;
            }
        } catch (Throwable ignored) {}
        runOnUiThread(() -> {
            if (webView != null) webView.playSoundEffect(SoundEffectConstants.CLICK);
        });
    }

    private void triggerNativeVibrate() {
        runOnUiThread(() -> {
            boolean vibrated = false;
            try {
                Vibrator v = null;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    VibratorManager vm = (VibratorManager) getSystemService(VIBRATOR_MANAGER_SERVICE);
                    if (vm != null) v = vm.getDefaultVibrator();
                } else {
                    v = (Vibrator) getSystemService(VIBRATOR_SERVICE);
                }
                if (v != null && v.hasVibrator()) {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        int amp = v.hasAmplitudeControl() ? 220 : VibrationEffect.DEFAULT_AMPLITUDE;
                        VibrationAttributes va = new VibrationAttributes.Builder()
                                .setUsage(VibrationAttributes.USAGE_TOUCH)
                                .build();
                        v.vibrate(VibrationEffect.createOneShot(28, amp), va);
                    } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                        int amp = v.hasAmplitudeControl() ? 220 : VibrationEffect.DEFAULT_AMPLITUDE;
                        AudioAttributes aa = new AudioAttributes.Builder()
                                .setUsage(AudioAttributes.USAGE_ASSISTANCE_SONIFICATION)
                                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                                .build();
                        v.vibrate(VibrationEffect.createOneShot(28, amp), aa);
                    } else {
                        v.vibrate(28);
                    }
                    vibrated = true;
                }
            } catch (Throwable ignored) {}
            if (!vibrated && webView != null) {
                webView.performHapticFeedback(
                        HapticFeedbackConstants.VIRTUAL_KEY,
                        HapticFeedbackConstants.FLAG_IGNORE_VIEW_SETTING | HapticFeedbackConstants.FLAG_IGNORE_GLOBAL_SETTING
                );
            }
        });
    }

    private void injectNativeTouchAndSettings(WebView view) {
        String js = "(function(){" +
                "if(window.__gsNativeTouchWired)return;window.__gsNativeTouchWired=true;" +
                "document.addEventListener('click',function(e){" +
                "  if(!e||!e.target||typeof e.target.closest!=='function')return;" +
                "  var hit=e.target.closest('#bottomnav button,#topbar [data-act=\"searchpage\"],#topbar .gsd-btn,#topbar #gsSettingsBtn');" +
                "  if(hit&&window.GokuApp&&typeof window.GokuApp.hapticClick==='function'){try{window.GokuApp.hapticClick();}catch(err){}}" +
                "},true);" +
                "function ensureToggle(){" +
                "  var notifSw=document.getElementById('gsSwNotif');" +
                "  if(!notifSw||document.getElementById('gsSwHaptic'))return;" +
                "  var notifRow=notifSw.closest('.gs-set-row');if(!notifRow||!notifRow.parentNode)return;" +
                "  var on=true;try{if(window.GokuApp&&typeof window.GokuApp.isHapticEnabled==='function')on=!!window.GokuApp.isHapticEnabled();}catch(e){}" +
                "  var row=document.createElement('div');row.className='gs-set-row';" +
                "  row.innerHTML='<div><b>\\uD83D\\uDD0A Touch Sound &amp; Vibrate</b><small>Click sound &amp; soft vibration on tabs &amp; top icons</small></div><div class=\"gs-sw '+(on?'on':'')+'\" id=\"gsSwHaptic\"></div>';" +
                "  notifRow.parentNode.insertBefore(row,notifRow.nextSibling);" +
                "  row.querySelector('#gsSwHaptic').addEventListener('click',function(){" +
                "    var isOn=this.classList.toggle('on');" +
                "    try{localStorage.setItem('gs_haptic_sound_v1',isOn?'1':'0');}catch(e){}" +
                "    try{if(window.GokuApp&&typeof window.GokuApp.setHapticEnabled==='function')window.GokuApp.setHapticEnabled(isOn);}catch(e){}" +
                "    if(isOn&&window.GokuApp&&typeof window.GokuApp.hapticClick==='function'){try{window.GokuApp.hapticClick();}catch(e){}}" +
                "  });" +
                "}" +
                "ensureToggle();" +
                "new MutationObserver(ensureToggle).observe(document.body,{childList:true,subtree:true});" +
                "})();";
        view.evaluateJavascript(js, null);
    }

    private void refreshRenderUrlFromGitHub(boolean fromErrorOrSuspended) {
        new Thread(() -> {
            java.net.HttpURLConnection c = null;
            boolean jumped = false;
            try {
                String repo = getString(R.string.github_repo).trim();
                if (repo.isEmpty() || !repo.contains("/")) repo = "goku2203/movx_website";
                String rawUrl = "https://raw.githubusercontent.com/" + repo + "/main/site_config.json?t=" + System.currentTimeMillis();
                c = (java.net.HttpURLConnection) new java.net.URL(rawUrl).openConnection();
                c.setConnectTimeout(8000);
                c.setReadTimeout(8000);
                c.setUseCaches(false);
                if (c.getResponseCode() == 200) {
                    java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
                    try (java.io.InputStream in = c.getInputStream()) {
                        byte[] buf = new byte[4096];
                        int n;
                        while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
                    }
                    org.json.JSONObject cfg = new org.json.JSONObject(bos.toString("UTF-8"));
                    String fresh = cfg.optString("renderApiUrl", "").trim().replaceAll("/+$", "");
                    if (fresh.startsWith("http://") || fresh.startsWith("https://")) {
                        getSharedPreferences("gs_net", MODE_PRIVATE).edit().putString("live_render_url", fresh).apply();
                        boolean changed = !fresh.equals(siteUrl);
                        siteUrl = fresh;
                        if (changed) {
                            jumped = true;
                            runOnUiThread(() -> {
                                if (offlineView != null) offlineView.setVisibility(View.GONE);
                                if (webView != null) {
                                    webView.setVisibility(View.VISIBLE);
                                    webView.loadUrl(siteUrl);
                                }
                            });
                        }
                    }
                }
            } catch (Exception ignored) {
            } finally {
                if (c != null) c.disconnect();
            }
            if (fromErrorOrSuspended && !jumped) {
                runOnUiThread(() -> {
                    setGlassLoader(false);
                    if (offlineView != null) offlineView.setVisibility(View.VISIBLE);
                });
            }
        }).start();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == FILE_CHOOSER_REQ) {
            if (filePathCallback != null) {
                Uri[] results = WebChromeClient.FileChooserParams.parseResult(resultCode, data);
                if (results == null && resultCode == RESULT_OK && data != null && data.getData() != null) {
                    results = new Uri[]{data.getData()};
                }
                filePathCallback.onReceiveValue(results);
                filePathCallback = null;
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        int deepMovieId = intent.getIntExtra("open_movie_id", 0);
        if (deepMovieId > 0 && webView != null) {
            webView.loadUrl(siteUrl + "/#/movie/" + deepMovieId);
        }
    }

    private void setGlassLoader(boolean show) {
        if (glassLoaderWrap == null) return;
        glassLoaderWrap.setVisibility(show ? View.VISIBLE : View.GONE);
    }

    private void requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= 33) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS)
                    != PackageManager.PERMISSION_GRANTED) {
                ActivityCompat.requestPermissions(this,
                        new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1001);
            }
        }
    }

    private void showUpdateIfAvailable() {
        if (isFinishing() || isDestroyed() || updateDialog != null) return;
        UpdateManager.Info info = UpdateManager.getLatest();
        if (info == null) { joinGate = true; return; }
        updateDialog = new UpdateDialog(this, info, () -> {
            updateDialog = null;
            joinGate = true;
        });
        updateDialog.show();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (webView != null) webView.onResume();
        if (updateDialog != null) updateDialog.onResume();
    }

    @Override
    protected void onPause() {
        if (webView != null) webView.onPause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacks(gateSafety);
        if (clickSoundPool != null) {
            try { clickSoundPool.release(); } catch (Throwable ignored) {}
            clickSoundPool = null;
        }
        if (updateDialog != null) { updateDialog.dispose(); updateDialog = null; }
        super.onDestroy();
    }

    private void openDownloadInBrowser(String url, String userAgent, String contentDisposition, String mimetype) {
        try {
            Uri uri = Uri.parse(url);
            List<Intent> browserIntents = new ArrayList<>();
            Set<String> seen = new HashSet<>();

            Intent probe = new Intent(Intent.ACTION_VIEW, Uri.parse("https://www.example.com"));
            probe.addCategory(Intent.CATEGORY_BROWSABLE);
            List<ResolveInfo> infos = getPackageManager().queryIntentActivities(probe, PackageManager.MATCH_ALL);
            for (ResolveInfo ri : infos) {
                if (ri.activityInfo == null) continue;
                String pkg = ri.activityInfo.packageName;
                if (pkg == null || pkg.equals(getPackageName()) || !seen.add(pkg)) continue;
                Intent i = new Intent(Intent.ACTION_VIEW, uri);
                i.addCategory(Intent.CATEGORY_BROWSABLE);
                i.setPackage(pkg);
                browserIntents.add(i);
            }

            Intent chooser;
            if (browserIntents.isEmpty()) {
                chooser = Intent.createChooser(new Intent(Intent.ACTION_VIEW, uri), "Choose browser to download");
            } else {
                chooser = Intent.createChooser(browserIntents.remove(0), "Choose browser to download");
                if (!browserIntents.isEmpty()) {
                    chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, browserIntents.toArray(new Intent[0]));
                }
            }
            startActivity(chooser);
            Toast.makeText(this, "Choose a browser - download starts automatically", Toast.LENGTH_LONG).show();
        } catch (Exception e) {
            downloadInsideApp(url, userAgent, contentDisposition, mimetype);
        }
    }

    private void downloadInsideApp(String url, String userAgent, String contentDisposition, String mimetype) {
        try {
            String fileName = resolveFileName(url, contentDisposition);
            DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
            req.setTitle(fileName);
            req.setDescription("Downloading from " + getString(R.string.app_name));
            req.setMimeType(mimeFromName(fileName));
            req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName);
            String cookies = CookieManager.getInstance().getCookie(url);
            if (cookies != null) req.addRequestHeader("Cookie", cookies);
            if (userAgent != null) req.addRequestHeader("User-Agent", userAgent);

            DownloadManager dm = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
            if (dm != null) {
                dm.enqueue(req);
                Toast.makeText(this, "Downloading: " + fileName, Toast.LENGTH_LONG).show();
            }
        } catch (Exception e) {
            Toast.makeText(this, "Unable to start download", Toast.LENGTH_SHORT).show();
        }
    }

    private String resolveFileName(String url, String contentDisposition) {
        String name = null;
        try {
            if (contentDisposition != null) {
                java.util.regex.Matcher m1 = java.util.regex.Pattern
                        .compile("filename\\*\\s*=\\s*[^']*''([^;]+)", java.util.regex.Pattern.CASE_INSENSITIVE)
                        .matcher(contentDisposition);
                if (m1.find()) {
                    name = URLDecoder.decode(m1.group(1).trim().replace("\"", ""), "UTF-8");
                } else {
                    java.util.regex.Matcher m2 = java.util.regex.Pattern
                            .compile("filename\\s*=\\s*\"?([^\";]+)\"?", java.util.regex.Pattern.CASE_INSENSITIVE)
                            .matcher(contentDisposition);
                    if (m2.find()) name = m2.group(1).trim();
                }
            }
        } catch (Exception ignored) {}

        if (name == null || name.isEmpty()) {
            try {
                String last = Uri.parse(url).getLastPathSegment();
                if (last != null && last.contains(".")) name = URLDecoder.decode(last, "UTF-8");
            } catch (Exception ignored) {}
        }
        if (name == null || name.isEmpty()) name = "Movie_" + System.currentTimeMillis() + ".mkv";

        name = name.replaceAll("[\\\\/:*?\"<>|]+", "").trim();
        String lower = name.toLowerCase(Locale.ROOT);
        if (lower.endsWith(".bin")) {
            name = name.substring(0, name.length() - 4) + ".mkv";
        } else if (!lower.matches(".*\\.(mkv|mp4|avi|webm|mov|m4v|ts|zip|rar|7z|srt|apk)$")) {
            name = name + ".mkv";
        }
        return name;
    }

    private String mimeFromName(String name) {
        String n = name.toLowerCase(Locale.ROOT);
        if (n.endsWith(".mkv")) return "video/x-matroska";
        if (n.endsWith(".mp4") || n.endsWith(".m4v")) return "video/mp4";
        if (n.endsWith(".webm")) return "video/webm";
        if (n.endsWith(".avi")) return "video/x-msvideo";
        if (n.endsWith(".mov")) return "video/quicktime";
        if (n.endsWith(".zip")) return "application/zip";
        return "application/octet-stream";
    }

    @Override
    public void onBackPressed() {
        if (webView.canGoBack()) {
            webView.goBack();
        } else {
            long now = System.currentTimeMillis();
            if (now - lastBackPress < 2000) {
                super.onBackPressed();
            } else {
                lastBackPress = now;
                Toast.makeText(this, "Press back again to exit", Toast.LENGTH_SHORT).show();
            }
        }
    }
}
