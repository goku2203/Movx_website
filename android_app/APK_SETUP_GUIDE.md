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


---

## 4) New install alert -> Telegram log channel
Whenever someone installs / re-installs / updates the app, your Telegram log channel gets a message:
device model, Android version, app version, time (IST), **total installs**, **new today** and **status** (New Install / Re-installed / Updated).

**Setup (one time):**
1. Create a Telegram channel (or group) for logs and add your bot as **Admin** (with post-message permission).
2. Get the channel ID (looks like `-1001234567890`) — forward a channel message to @userinfobot / @RawDataBot.
3. Render -> your service -> **Environment** -> add `LOG_CHANNEL_ID` = `-1001234567890` -> Save (service restarts).
   (If you skip this, alerts go to `ALERT_CHAT_ID` / your owner chat.)

Bot command (owner only): `/installs` -> total installs, new today, last 7 days, active today, latest 5 devices.
Only anonymous info is sent (no name / phone number). Alerts work only for the new APK (v1.1+).

## 5) Donate button (next to the dark / light toggle)
Edit **`site_config.json`**:
```json
"donateEnabled": true,
"donateUpiId": "yourname@okaxis",
"donateName": "Goku Stark",
"donateNote": "Support GokuStark",
"donateAmount": "",
```
- Phone / app: tap the ❤ icon -> payment app chooser (GPay / PhonePe / Paytm / BHIM) opens automatically.
- PC: a QR popup opens, scan it with any UPI app.
- The UPI ID is never shown as text on screen. The icon stays hidden until you replace `YOUR_UPI_ID@bank` with your real UPI ID.
- `donateAmount` empty = donor types the amount. Put e.g. `"49"` to pre-fill.
Commit -> Render redeploys -> icon appears on website, PC and app (no APK rebuild needed).


---

## 6) In-app AUTO UPDATE (new!)
Every time the app opens, the order is:
**1) Intro  ->  2) Update popup (only if a newer version exists)  ->  3) Join Now popup  ->  4) Website**
- Update popup has a Close (X) button, "Maybe later" and **Update Now**.
- Update Now = shows size (MB), live progress bar + percent + speed -> then Android installer opens -> user taps Install.
- If the user closes it, it shows again on the next app open. Once updated, it never shows again.

**How you release an update (nothing else to do):**
1. (Optional) Edit `android_app/update_notes.txt` -> this text is shown as "What's new" in the popup.
2. Upload / commit any changed file inside `android_app/` to GitHub.
3. GitHub Actions builds the APK and publishes `GokuStark.apk` + `update.json` in the **latest-apk** release (about 3-5 min).
4. Users who open the app after that see the update popup automatically.
(Changing only website files like mobile.html / pc.html does NOT need an APK update.)

**IMPORTANT - one time only**
- Old APKs (before this version) have no updater and were signed with a different random key. Everyone must **uninstall the old app and install this new APK once**. After that, all future updates install over the app with the Update button.
- `android_app/keystore/gokustark.jks` is the app's signing key. **Download a backup copy and never change/delete it.** If it changes, users must uninstall + reinstall again.
- The GitHub repo must be **public** (or the update files must be reachable without login). If the repo is private the app cannot download updates.
- First time a user taps Update, Android asks "Allow install unknown apps" for GokuStark -> allow it, press back, and the install continues automatically.
- Google Play Protect may show "Scan app / Install anyway" for apps outside Play Store. This is normal; tap Install anyway.

**Version numbers** are automatic: every GitHub Actions run = new version (1.<run number>), so you never edit version numbers.
