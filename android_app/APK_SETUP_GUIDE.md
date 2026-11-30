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


---

## 1) Telegram "Join Now" popup — channel link add pannura idam
The popup shows right after the app/website opens (mobile + PC, glass + glow design, with a close ✕ button).

Edit **`site_config.json`** (repo root, same level as `bot_server.py`):
```json
"telegramChannelUrl": "https://t.me/YOUR_CHANNEL_USERNAME",
```
Replace `YOUR_CHANNEL_USERNAME` with your real channel link, commit -> Render redeploys -> popup works.
Optional lines in the same file: `joinPopupEnabled` (true/false), `joinPopupTitle`, `joinPopupText`, `joinPopupButton`.
(Popup shows once per app-open. The link is NOT hard-coded in the APK, so you never need to rebuild the APK to change it.)

## 2) Intro sound effect (plays with the intro GIF, ~2-3 sec)
Put your own sound in: `android_app/app/src/main/assets/`
- File name must be **`intro_sound.mp3`** (also works: `intro_sound.ogg`, `.m4a`, `.aac`, `.wav`)
- GitHub -> open that folder -> **Add file -> Upload files** (upload with the same name to replace the default sound) -> Commit.
- GitHub Actions builds a new `GokuStark.apk` automatically.
- Sound auto fades out at the end of the intro. Keep it ~2-3 sec (same as `splash_duration_ms`).
- Don't want sound? Delete `intro_sound.mp3` from that folder.

## 3) Download button inside the app
Tapping Download in the app now shows a **"Choose browser to download"** popup. The browser you pick starts the download automatically
with the correct movie name (no more `.bin` files). If no browser is available, the app falls back to its own downloader (also saves as `.mkv`/`.mp4`, never `.bin`).
