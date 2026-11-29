# Complete Guide: Deploy on Render Cloud & Import 7,000+ Existing Telegram Files

Follow these exact steps to deploy your backend on **Render**, connect a permanent free **MongoDB** database, import your **7,000+ existing files**, clean all usernames/tags, and run your **CineVerse (`index.html`)** website.

---

### Step 1: Upload Files to GitHub
1. Create or open your repository on [GitHub](https://github.com) (e.g., `cineverse-telegram-backend`).
2. Upload all 6 extracted files from the ZIP to the root of your repository:
   - `index.html`
   - `bot_server.py`
   - `name_cleaner.py`
   - `site_config.json`
   - `requirements.txt`
   - `SETUP_GUIDE.md`

---

### Step 2: Get Your Free API Keys & Database
1. **Telegram `API_ID` & `API_HASH`:** Get them from [my.telegram.org](https://my.telegram.org) -> *API development tools*.
2. **Telegram `BOT_TOKEN`:** Create a bot via `@BotFather` and add that bot as an **Administrator** in your Telegram DB Channel.
3. **`DB_CHANNEL_ID`:** Forward any post from your DB channel to `@userinfobot` to get the ID (e.g., `-1001234567890`).
4. **`OWNER_ID`:** Send `/start` to `@userinfobot` to get your personal Telegram User ID.
5. **Free `TMDB_API_KEY`:** Sign up at [themoviedb.org](https://www.themoviedb.org/settings/api) and copy your API Key (v3 auth) or Read Access Token (v4).
6. **Free Permanent Database (`MONGO_URI`):**
   - Sign up at [MongoDB Atlas](https://www.mongodb.com/cloud/atlas/register) -> Create a **Free M0 Cluster**.
   - Under *Network Access*, allow `0.0.0.0/0` (Allow Access from Anywhere).
   - Under *Database Access*, create a user/password and copy your **Connection String** (`mongodb+srv://...`).

---

### Step 3: Generate `SESSION_STRING` (To Import Your 7,000+ Old Files)
Telegram restricts bots from reading old channel history, so generating a one-time `SESSION_STRING` lets your server scan all 7,000+ old files when you send `/index`:
1. Run this 4-line Python command once on your PC or Termux (Android):
   ```bash
   pip install pyrogram tgcrypto
   python -c "from pyrogram import Client; app = Client('gen', api_id=YOUR_API_ID, api_hash='YOUR_API_HASH'); app.start(); print('\nSESSION_STRING:\n', app.export_session_string()); app.stop()"
   ```
2. Log in with your Telegram phone number and copy the printed `SESSION_STRING`.

---

### Step 4: Deploy on Render Cloud
1. Go to [Render.com](https://render.com) -> Click **New +** -> **Web Service**.
2. Connect your GitHub repository.
3. Configure the service:
   - **Runtime:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python bot_server.py`
4. Click **Advanced -> Add Environment Variable** and add:
   - `API_ID`, `API_HASH`, `BOT_TOKEN`, `DB_CHANNEL_ID`, `OWNER_ID`, `TMDB_API_KEY`, `MONGO_URI`, `SESSION_STRING`
   - `PUBLIC_DOMAIN` -> *(Your Render URL like `https://movx-website.onrender.com`)*

---

### Step 5: Import, Clean & Auto-Sync
1. **Import 7,000+ Files:** Open Telegram -> Your Bot -> send `/index`.
2. **Clean Existing Dirty Names & Fetch Real TMDB Posters:** Send `/fix_posters` to your Bot.
3. **Offline HTML Export Cleaner:** To clean exported Telegram HTML files locally, run `python name_cleaner.py messages*.html`.
4. **Customize Website Name:** Edit `site_config.json` or use the live edit icon (`✏️`) on your website's navbar.
5. **Keep Render Awake 24/7:** Add your Render URL (`https://your-app.onrender.com/health`) to [UptimeRobot.com](https://uptimerobot.com) every 5 minutes.
