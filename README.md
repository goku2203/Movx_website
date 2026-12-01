<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=12,20,24&height=230&section=header&text=GokuStark&fontSize=72&fontColor=ffffff&animation=fadeIn&fontAlignY=38&desc=Stream%20%26%20Download%20Movies%20%E2%80%A2%20Telegram%20Powered&descSize=18&descAlignY=60" width="100%" alt="GokuStark banner"/>

<a href="https://git.io/typing-svg">
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=26&duration=3000&pause=900&color=00E5FF&center=true&vCenter=true&width=700&height=60&lines=%E2%9A%A1+Fast+Direct+4K+%26+HD+Downloads;%F0%9F%8E%AC+Latest+%26+Trending+Movies;%F0%9F%A4%96+Powered+by+Telegram+%2B+MongoDB;%F0%9F%93%B1+Mobile+%26+PC+Ready+Website;%F0%9F%94%A5+Built+for+Speed+%E2%80%A2+Made+by+Goku" alt="Typing animation"/>
</a>

<br/>

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Pyrogram](https://img.shields.io/badge/Pyrogram-2.0.106-00B4D8?style=for-the-badge&logo=telegram&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-Motor-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![aiohttp](https://img.shields.io/badge/aiohttp-Async%20Server-2C5BB4?style=for-the-badge&logo=aiohttp&logoColor=white)
![Render](https://img.shields.io/badge/Deploy-Render-46E3B7?style=for-the-badge&logo=render&logoColor=black)

![Status](https://img.shields.io/badge/Status-Active-brightgreen?style=flat-square)
![Downloads](https://img.shields.io/badge/Downloads-Resumable%20(206)-ff6b6b?style=flat-square)
![Speed](https://img.shields.io/badge/Speed-High%20Speed-ffb703?style=flat-square)
![Maintained](https://img.shields.io/badge/Maintained-Yes-blue?style=flat-square)

</div>

---

## ✨ About

**GokuStark** oru **Telegram bot + movie website** combo. Telegram channel la irukkura movies-ah bot **auto-index** pannum, **TMDB** la irundhu poster, genre, director fetch pannum, apparam website la **stream & download** panna vechidum — ellam oru server la.

<div align="center">

```text
 📢 Telegram Channel  ──►  🤖 Bot (Index + Clean)  ──►  🗄️ MongoDB  ──►  🌐 Website  ──►  ⬇️ Fast Download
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
- 🔒 Owner-only admin commands

</td>
</tr>
</table>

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
 ┣ 📱 mobile.html        →  Mobile website UI
 ┣ 💻 pc.html            →  Desktop website UI
 ┣ ⚙️ site_config.json   →  Website texts & button labels
 ┣ 📄 requirements.txt   →  Python dependencies
 ┗ 📘 SETUP_GUIDE.md     →  Setup & upgrade notes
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
  "searchPlaceholder": "Search movies..."
}
```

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

---

<div align="center">

### 💙 Made with passion by **Goku**

<a href="https://git.io/typing-svg">
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&size=16&duration=2500&pause=1000&color=A78BFA&center=true&vCenter=true&width=500&lines=Star+⭐+pannunga+if+you+like+it!;Fork+%26+customize+freely+🚀;Thanks+for+visiting+👋" alt="Footer typing"/>
</a>

<img src="https://capsule-render.vercel.app/api?type=waving&color=gradient&customColorList=12,20,24&height=120&section=footer" width="100%" alt="footer"/>

</div>
