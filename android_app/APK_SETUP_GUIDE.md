# GokuStark Android APK — GitHub Setup Guide

## How to Get Your APK (Automatic on GitHub)
1. Upload the `.github/` folder and `android_app/` folder to the root of your GitHub repository (your existing website files stay untouched!).
2. Open your GitHub repository -> click the **Actions** tab.
3. Click **Build GokuStark Android APK** -> click **Run workflow** (or it runs automatically on push).
4. Wait ~2 minutes for the green checkmark -> scroll down to **Artifacts** -> click **GokuStark-APK** to download `GokuStark.apk`!

## How to Change Your Custom Animated GIF Anytime
1. On GitHub, open: `android_app/app/src/main/assets/intro.gif`
2. Replace it with your own animated GIF (keep the exact filename `intro.gif`) and commit.
3. GitHub Actions automatically builds a brand-new `GokuStark.apk` with your new GIF!

## How to Change Intro Wait Time (2–3 sec) or Website URL
Edit `android_app/app/src/main/res/values/app_config.xml`:
- `splash_duration_ms`: `2000` = 2 sec, `2800` = 2.8 sec, `3000` = 3 sec.
- `website_url`: Your Render website URL.
