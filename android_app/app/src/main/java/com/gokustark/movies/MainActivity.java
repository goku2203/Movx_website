package com.gokustark.movies;

import android.annotation.SuppressLint;
import android.app.DownloadManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Environment;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.Toast;

import java.net.URLDecoder;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

import androidx.appcompat.app.AppCompatActivity;
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout;

public class MainActivity extends AppCompatActivity {

    private WebView webView;
    private SwipeRefreshLayout swipeRefresh;
    private LinearLayout offlineView;
    private String siteUrl;
    private long lastBackPress = 0;

    // Order on every app open:  intro -> Update popup (if new version) -> Join Now popup -> website
    private volatile boolean joinGate = false;          // web "Join Now" popup waits until this is true
    private UpdateDialog updateDialog;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable gateSafety = () -> { if (updateDialog == null) joinGate = true; };

    /** Small bridge so the website can ask "is it my turn to show the Join Now popup?" */
    private class AppBridge {
        @JavascriptInterface
        public boolean joinReady() { return joinGate; }
    }

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        siteUrl = getString(R.string.website_url);
        webView = findViewById(R.id.webView);
        swipeRefresh = findViewById(R.id.swipeRefresh);
        offlineView = findViewById(R.id.offlineView);
        Button retryBtn = findViewById(R.id.retryBtn);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setAllowFileAccess(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        settings.setSupportZoom(false);

        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, true);

        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String url = uri.toString();
                String host = uri.getHost() != null ? uri.getHost().toLowerCase() : "";

                // Donate button -> upi://pay?... opens the user's payment app (GPay / PhonePe / Paytm / BHIM ...)
                if (url.startsWith("upi:")) {
                    try {
                        startActivity(Intent.createChooser(new Intent(Intent.ACTION_VIEW, uri), "Pay with"));
                    } catch (Exception e) {
                        Toast.makeText(MainActivity.this, "No UPI app found on this phone", Toast.LENGTH_LONG).show();
                    }
                    return true;
                }

                // Open YouTube trailers, Telegram, or external apps natively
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
                swipeRefresh.setRefreshing(false);
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    swipeRefresh.setRefreshing(false);
                    offlineView.setVisibility(View.VISIBLE);
                }
            }
        });

        // DOWNLOAD CLICK -> browser chooser opens, chosen browser downloads automatically.
        // (Server sends the real file name, so the browser saves it correctly - no ".bin")
        webView.setDownloadListener((url, userAgent, contentDisposition, mimetype, contentLength) ->
                openDownloadInBrowser(url, userAgent, contentDisposition, mimetype));

        swipeRefresh.setOnRefreshListener(() -> {
            offlineView.setVisibility(View.GONE);
            webView.reload();
        });

        retryBtn.setOnClickListener(v -> {
            offlineView.setVisibility(View.GONE);
            webView.loadUrl(siteUrl);
        });

        webView.addJavascriptInterface(new AppBridge(), "GokuApp");
        webView.loadUrl(siteUrl);

        // --- Update popup (shown right after the intro, before the Join Now popup) ---
        UpdateManager.ensurePrefetched(this);
        UpdateManager.whenChecked(this::showUpdateIfAvailable);
        handler.postDelayed(gateSafety, 30000);   // safety: never block the Join Now popup forever
    }

    private void showUpdateIfAvailable() {
        if (isFinishing() || isDestroyed() || updateDialog != null) return;
        UpdateManager.Info info = UpdateManager.getLatest();
        if (info == null) { joinGate = true; return; }       // up to date / offline -> go straight to Join Now
        updateDialog = new UpdateDialog(this, info, () -> {
            updateDialog = null;
            joinGate = true;                                  // update popup closed -> Join Now popup can show
        });
        updateDialog.show();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (updateDialog != null) updateDialog.onResume();    // continue install after "Install unknown apps" allowed
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacks(gateSafety);
        if (updateDialog != null) { updateDialog.dispose(); updateDialog = null; }
        super.onDestroy();
    }

    // ------------------------------------------------------------------
    // Download handling
    // ------------------------------------------------------------------

    /** Shows a "choose browser" popup; the browser you pick starts the download automatically. */
    private void openDownloadInBrowser(String url, String userAgent, String contentDisposition, String mimetype) {
        try {
            Uri uri = Uri.parse(url);
            List<Intent> browserIntents = new ArrayList<>();
            Set<String> seen = new HashSet<>();

            // Find every installed browser (Chrome, Firefox, Brave, Edge, Opera, ...)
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

    /** Fallback only (if no browser can be opened): download inside the app with a correct file name. */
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

    /**
     * Real file name from the server's Content-Disposition header.
     * (URLUtil.guessFileName() turns every .mkv/.mp4 into ".bin" when the server sends
     * application/octet-stream, so we read the name ourselves.)
     */
    private String resolveFileName(String url, String contentDisposition) {
        String name = null;
        try {
            if (contentDisposition != null) {
                // filename*=UTF-8''My%20Movie.mkv
                java.util.regex.Matcher m1 = java.util.regex.Pattern
                        .compile("filename\\*\\s*=\\s*[^']*''([^;]+)", java.util.regex.Pattern.CASE_INSENSITIVE)
                        .matcher(contentDisposition);
                if (m1.find()) {
                    name = URLDecoder.decode(m1.group(1).trim().replace("\"", ""), "UTF-8");
                } else {
                    // filename="My Movie.mkv"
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
