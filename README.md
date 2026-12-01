<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&height=250&section=header&color=0:7C3AED,50:38BDF8,100:FF5C8A&text=GokuStark&fontSize=72&fontColor=FFFFFF&fontAlignY=38&animation=fadeIn&desc=Telegram%20Bot%20%7C%20Movie%20Website%20%7C%20Android%20App&descSize=20&descAlignY=60" width="100%" alt="GokuStark banner"/>

<a href="#-about">
<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=22&duration=3200&pause=1000&color=38BDF8&center=true&vCenter=true&width=760&height=50&lines=Fast+Direct+4K+%26+HD+Downloads;Latest+%26+Trending+Movies;Powered+by+Telegram+%2B+MongoDB;Website+%7C+PC+%7C+Android+App+with+Auto+Update" alt="Fast Direct 4K & HD Downloads - Latest & Trending Movies - Powered by Telegram + MongoDB"/>
</a>

<br/>

<a href="../../releases/latest"><img src="https://img.shields.io/badge/Download-Android%20APK-3DDC84?style=for-the-badge&logo=android&logoColor=white" alt="Download APK"/></a>
<a href="https://t.me/movx_app"><img src="https://img.shields.io/badge/Telegram-Join%20Channel-26A5E4?style=for-the-badge&logo=telegram&logoColor=white" alt="Join Telegram channel"/></a>

<br/><br/>

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Pyrogram](https://img.shields.io/badge/Pyrogram-2.0.106-00B4D8?style=for-the-badge&logo=telegram&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-Motor-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![aiohttp](https://img.shields.io/badge/aiohttp-Async%20Server-2C5BB4?style=for-the-badge&logo=aiohttp&logoColor=white)
![Render](https://img.shields.io/badge/Deploy-Render-46E3B7?style=for-the-badge&logo=render&logoColor=black)
![Android](https://img.shields.io/badge/Android-APK%20%2B%20Auto%20Update-3DDC84?style=for-the-badge&logo=android&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)

![Status](https://img.shields.io/badge/Status-Active-brightgreen?style=flat-square)
![Downloads](https://img.shields.io/badge/Downloads-Resumable%20(206)-ff6b6b?style=flat-square)
![Speed](https://img.shields.io/badge/Speed-High%20Speed-ffb703?style=flat-square)
![Maintained](https://img.shields.io/badge/Maintained-Yes-blue?style=flat-square)

</div>

---

## ✨ About

**GokuStark** oru **Telegram bot + movie website + Android app** combo. Telegram channel la irukkura movies-ah bot **auto-index** pannum, **TMDB** la irundhu poster, genre, director fetch pannum, apparam website la **stream & download** panna vechidum — ellam oru server la. Android app-um irukku: **intro + sound**, **auto-update**, **install alerts** ellam built-in.

<div align="center">

```text
 📢 Telegram Channel  ──►  🤖 Bot (Index + Clean)  ──►  🗄️ MongoDB  ──►  🌐 Website / 📱 Android App  ──►  ⬇️ Fast Download
```

</div>

---

## 🚀 Features

<table>
<tr>
<td width="50%" valign="top">

### 🌐 Website
- 🎬 Latest & Trending movies grid
- 🔍 Instant search
- 🗂️ Multi-genre categories (Action, Comedy, Romance, Crime, Horror, Thriller, Sci-Fi, Animation...)
- 👁️ Live **Views** badge on posters
- 🏆 **Top Views** sort option
- 🎭 Real **Director** from TMDB credits
- ⬇️ Auto **quality selector** popup on Download
- ❤️ **My List** (saved in your browser)
- 📝 **Request / Report** tab → direct Telegram ku
- 📱 Separate **Mobile** & **PC** layouts (auto-detect)
- ✨ Animated **GokuStark** header
- 🌗 **Dark / Light** theme toggle
- 💙 Glass + glow **Join Now** popup (Telegram channel link, close button) - mobile & PC
- ❤️ **Donate** button beside the theme toggle: phone la payment app (GPay / PhonePe / Paytm) auto open, PC la **QR** - UPI ID screen la kaattaadhu

</td>
<td width="50%" valign="top">

### 🤖 Telegram Bot
- 📥 Auto index from DB channel(s)
- 🧹 Smart **filename cleaner** (removes channel tags & junk)
- ♻️ **Auto duplicate** prevention on upload
- 📊 Live **% progress bar** on `/index` & `/refresh`
- 🖼️ Poster fix, director set, full refresh
- 💾 Backup & import database
- 📣 Announcements to website
- 🔔 Request notifications to owner
- 📲 **App install alerts** → log channel (New Install / Re-installed / Updated + total count)
- 🔒 Owner-only admin commands

</td>
</tr>
</table>

---

## 📱 Android App

`android_app/` la irukkura WebView app - website-a **real app** mathiri open pannum.

| | |
|---|---|
| 🎞️ **Intro + Sound** | Open panna udane intro GIF + custom sound effect (`assets/intro_sound.mp3`) |
| 🔄 **Auto Update** | Puthu version vandha **Update popup** → size (MB), live **progress bar**, speed → install |
| 🧭 **Open order** | Intro → Update popup → Join Now popup → Website |
| ⬇️ **Smart Downloads** | Download click panna browser chooser, correct movie name (no `.bin`) |
| 💙 **Join Now popup** | Telegram channel link `site_config.json` la irundhu (APK rebuild venam) |
| ❤️ **Donate** | UPI app direct open |
| 📲 **Install alerts** | Yaaru install pannaanga nu Telegram log channel ku alert |
| 🔐 **Fixed signing key** | Update eppavum install aagum (`android_app/keystore/gokustark.jks`) |

**Release flow (nee edhuvum build panna vendaam):**

```text
 files-a GitHub ku upload  ──►  GitHub Actions APK build  ──►  Release: GokuStark.apk + update.json
                                                                   │
                       users app open  ◄──  Update popup  ◄────────┘
```

- `android_app/update_notes.txt` → popup la **What's new** text.
- Version automatic: ovvoru build = `1.<run number>`.
- ⚠️ Old APK users **oru thadava** uninstall → puthu APK install pannanum (updater + fixed key first time). Adhukku apparam ellam button la update.
- 📘 Full steps: [`android_app/APK_SETUP_GUIDE.md`](android_app/APK_SETUP_GUIDE.md)

---

## ⚡ High-Speed Downloads

```diff
+ HTTP Range / 206 Partial Content   → pause & resume support
+ 1 MB async queue buffering         → smooth streaming
+ Pyrogram multi-transmission        → parallel chunk fetch
+ Works with Chrome, 1DM, ADM, IDM   → download managers ready
```

---

## 🧩 Project Structure

```text
📦 GokuStark
 ┣ 📜 bot_server.py      →  Telegram bot + web server (main file)
 ┣ 📜 name_cleaner.py    →  Filename / title cleaner & duplicate logic
 ┣ 🌐 index.html         →  Auto redirect (mobile / pc)
 ┣ 📱 mobile.html        →  Mobile website UI (+ Join Now popup, Donate)
 ┣ 💻 pc.html            →  Desktop website UI (+ Join Now popup, Donate QR)
 ┣ ⚙️ site_config.json   →  Website texts, channel link, donate settings
 ┣ 📄 requirements.txt   →  Python dependencies
 ┣ 📘 SETUP_GUIDE.md     →  Setup & upgrade notes
 ┣ 🎨 assets/            →  (optional) old local SVG banner files - README ippo use pannala
 ┣ 🤖 .github/workflows/ →  build-apk.yml (auto APK build + release)
 ┗ 📱 android_app/       →  Android app (Java)
    ┣ 📘 APK_SETUP_GUIDE.md  →  App setup, sound, logo, update guide
    ┣ 📝 update_notes.txt    →  "What's new" text for the update popup
    ┣ 🔐 keystore/           →  Fixed signing key (backup pannunga!)
    ┗ 📂 app/src/main/       →  assets (intro.gif, intro_sound.mp3), java, res
```

---

## 🛠️ Setup

### 1️⃣ Install

```bash
git clone <your-repo-url>
cd GokuStark
pip install -r requirements.txt
```

### 2️⃣ Environment Variables

| Variable | Required | Description |
|---|:---:|---|
| `API_ID` | ✅ | Telegram API ID (my.telegram.org) |
| `API_HASH` | ✅ | Telegram API Hash |
| `BOT_TOKEN` | ✅ | Bot token from @BotFather |
| `DB_CHANNEL_ID` | ✅ | Movie channel ID (multiple IDs comma-la separate pannalam) |
| `SECOND_DB_CHANNEL_ID` | ➖ | Extra DB channel |
| `OWNER_ID` | ✅ | Unga Telegram user ID (admin access) |
| `ALERT_CHAT_ID` | ➖ | Alerts / requests pogura chat (default: owner) |
| `LOG_CHANNEL_ID` | ➖ | Android app install alerts pogura log channel/group ID (bot admin-a irukkanum). Illa-na `ALERT_CHAT_ID`-ku pogum |
| `TMDB_API_KEY` | ✅ | Poster, genre & director data ku |
| `MONGO_URI` | ✅ | MongoDB connection string |
| `PUBLIC_DOMAIN` | ✅ | Unga site URL (e.g. `https://yourapp.onrender.com`) |
| `SESSION_STRING` | ➖ | User session — full channel indexing ku |
| `PORT` | ➖ | Server port (default `8080`) |

### 3️⃣ Run

```bash
python bot_server.py
```

### ☁️ Deploy on Render

1. GitHub la repo push pannunga
2. Render → **New Web Service** → repo select
3. **Build:** `pip install -r requirements.txt`
4. **Start:** `python bot_server.py`
5. Mela irukkura **Environment Variables** add pannunga
6. Deploy aana apparam bot ku **idhu rendu** anuppunga 👇

```text
/dedupe          →  existing duplicate movies clean
/refresh all     →  real Director + full multi-genre update
```

---

## 🤖 Bot Commands

> 🔒 Ellame **private chat** la, admin (owner) use pannanum.

<details open>
<summary><b>📋 Click to expand command list</b></summary>

<br/>

| Command | What it does |
|---|---|
| `/start` `/help` | Welcome & help message |
| `/ping` `/status` `/stats` | Bot health & database stats |
| `/index` | Channel movies index pannum (live progress bar) |
| `/indexlist` | Indexing list paarkka |
| `/stop_index` | Indexing nirutha |
| `/refresh` | Movies metadata refresh (TMDB) |
| `/fix_posters` | Poster issues fix |
| `/setdirector` | Director manual-ah set |
| `/recent` | Recently added movies |
| `/search` | Database la movie search |
| `/topviews` | Most viewed movies |
| `/dedupe` | Duplicate movies / files remove |
| `/delete` | Movie delete |
| `/requests` | User requests & reports paarkka |
| `/backup` | Database backup file |
| `/importdb` | Backup restore |
| `/announce` `/clearannounce` | Website announcement set / remove |
| `/installs` | Android app installs: total, today, last 7 days, active, latest devices |

</details>

---

## 🔌 API Endpoints

| Method | Endpoint | Purpose |
|:---:|---|---|
| `GET` | `/api/config` | Website config |
| `GET` | `/api/movies` | Movies list |
| `GET` | `/api/movie/{id}` | Single movie details |
| `POST` | `/api/track-view/{id}` | Views count |
| `POST` | `/api/track-download/{id}` | Download count |
| `POST` | `/api/request` | Movie request / bug report |
| `POST` | `/api/app-install` | Android app open / install report → Telegram log alert |
| `GET` | `/download/{msg_id}` | Streaming download (Range supported) |
| `GET` | `/health` | Health check |

---

## 🎨 Customize

`site_config.json` file edit pannaale website text maathidalaam — code touch panna thevai illa.

```json
{
  "siteNameFirst": "Goku",
  "siteNameAccent": "Stark",
  "tagline": "Fast Direct 4K & HD Movie Downloads",
  "searchPlaceholder": "Search movies...",

  "telegramChannelUrl": "https://t.me/your_channel",
  "joinPopupEnabled": true,

  "donateEnabled": true,
  "donateUpiId": "yourname@okaxis",
  "donateName": "Goku Stark",
  "donateAmount": ""
}
```

- `telegramChannelUrl` → **Join Now** popup link (website + app).
- `donateUpiId` → **Donate** button. UPI ID screen la kaattaadhu; real ID podura varaikkum button theriyaadhu.

Filename la irundhu remove panna veendiya channel tags `name_cleaner.py` ulla **`KNOWN_USERNAMES_OR_PREFIXES`** list la add pannunga. 🧹

---

## 📝 Changelog Highlights

- ✅ Animated **GokuStark** title header
- ✅ Views badge + **Top Views** sort
- ✅ Quality selector popup + real **Director**
- ✅ **Range / 206** high-speed downloads
- ✅ **Crime** category + proper multi-genre filter
- ✅ **Request / Report** tab
- ✅ Auto **duplicate cleaner** + `/dedupe`
- ✅ Upgraded bot with live progress bars
- ✅ **Android app** (intro GIF + custom sound, browser-chooser downloads, no `.bin`)
- ✅ In-app **auto update** popup with MB + progress bar (GitHub Actions powered)
- ✅ Glass + glow **Join Now** popup (website, PC & app)
- ✅ **Donate** button (UPI app / QR) beside the theme toggle
- ✅ **App install alerts** to Telegram log channel + `/installs`
- ✅ README banner + **typing** header & footer (capsule-render / readme-typing-svg) - repo la file upload pannaama, ellarukkum load aagum
- ✅ README la **Download APK** + **Join Channel** buttons

---

<div align="center">

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=18&duration=3000&pause=1200&color=FF5C8A&center=true&vCenter=true&width=640&height=40&lines=Thanks+for+visiting+GokuStark;Made+with+passion+by+Goku;Star+this+repo+if+you+like+it" alt="Made with passion by Goku"/>

<img src="https://capsule-render.vercel.app/api?type=waving&height=140&section=footer&color=0:FF5C8A,50:38BDF8,100:7C3AED" width="100%" alt="footer"/>

</div>
