# Keep WebView and Glide classes safe
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}
