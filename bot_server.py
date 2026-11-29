import os
import re
import json
import time
import html
import base64
import asyncio

# Fix for Python 3.14+: Ensure an active event loop exists before importing Pyrogram
try:
    loop = asyncio.get_event_loop()
except RuntimeError:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

import aiohttp
from aiohttp import web
from pyrogram import Client, filters, enums
from pyrogram.types import Message
from motor.motor_asyncio import AsyncIOMotorClient

# Import our dedicated Movie Name Cleaner module
from name_cleaner import (
    clean_movie_info,
    clean_movie_title,
    detect_quality,
    detect_languages,
    format_size,
    is_valid_movie_entry,
)

# ==============================================================================
# CONFIGURATION (Set these in Render Environment Variables)
# ==============================================================================
API_ID = int(os.environ.get("API_ID", "12345678"))
API_HASH = os.environ.get("API_HASH", "your_api_hash_here")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "your_bot_token_here")
SESSION_STRING = os.environ.get("SESSION_STRING", "")
DB_CHANNEL_ID = int(os.environ.get("DB_CHANNEL_ID", "-1001234567890"))
OWNER_ID = int(os.environ.get("OWNER_ID", "0"))
# Chat that receives the "movie added" alerts (defaults to the owner's private chat)
ALERT_CHAT_ID = int(os.environ.get("ALERT_CHAT_ID", str(OWNER_ID or 0)))
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "your_tmdb_api_key")
PUBLIC_DOMAIN = os.environ.get("PUBLIC_DOMAIN", "http://localhost:8080").rstrip("/")
MONGO_URI = os.environ.get("MONGO_URI", "")

LOCAL_DB_FILE = "movies_db.json"
SITE_CONFIG_FILE = "site_config.json"
LOCAL_OVERRIDES_FILE = "site_overrides.json"
LOCAL_LOGO_FILE = "custom_logo.bin"

ALERT_TTL_SECONDS = 6 * 60 * 60  # the same movie name is never alerted twice within 6h
START_TIME = time.time()

bot = Client(
    "cineverse_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN
)

user_client = Client(
    "cineverse_indexer",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING
) if SESSION_STRING else None

mongo_client = AsyncIOMotorClient(MONGO_URI) if MONGO_URI else None
movies_col = mongo_client["cineverse_db"]["movies"] if mongo_client is not None else None
settings_col = mongo_client["cineverse_db"]["settings"] if mongo_client is not None else None

# Runtime state used by /status and the alert de-duplication
sync_state = {"last_title": None, "last_time": None, "session_added": 0, "session_files": 0}
alerted_titles = {}
is_indexing = False
is_refreshing = False

# TMDB genre ids -> website categories (movie + tv ids)
GENRE_MAP = {
    28: "Action", 12: "Action", 10752: "Action", 37: "Action", 10759: "Action", 10768: "Action",
    16: "Animation",
    35: "Comedy", 10751: "Comedy",
    80: "Thriller", 9648: "Thriller", 53: "Thriller",
    27: "Horror",
    10749: "Romance",
    878: "Sci-Fi", 14: "Sci-Fi", 10765: "Sci-Fi",
    18: "Drama", 99: "Drama", 36: "Drama", 10402: "Drama", 10770: "Drama",
}

DEFAULT_POSTER = "https://images.unsplash.com/photo-1534447677768-be436bb09401?auto=format&fit=crop&w=600&q=80"
DEFAULT_BACKDROP = "https://images.unsplash.com/photo-1534447677768-be436bb09401?auto=format&fit=crop&w=1400&q=80"


def map_genres(genre_ids):
    out = []
    for gid in genre_ids or []:
        g = GENRE_MAP.get(gid)
        if g and g not in out:
            out.append(g)
    return out


def format_runtime(minutes):
    try:
        minutes = int(minutes)
    except (TypeError, ValueError):
        return ""
    if minutes <= 0:
        return ""
    h, m = divmod(minutes, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


async def fetch_tmdb_details(session: aiohttp.ClientSession, title: str, year: str = None):
    """Fetches poster, backdrop, rating, genres, runtime, cast, trailer & synopsis from TMDB (v3 key or v4 token)."""
    if not TMDB_API_KEY or TMDB_API_KEY == "your_tmdb_api_key":
        return None

    is_bearer = len(TMDB_API_KEY.strip()) > 40
    headers = {"Accept": "application/json"}
    auth_param = ""
    if is_bearer:
        headers["Authorization"] = f"Bearer {TMDB_API_KEY.strip()}"
    else:
        auth_param = f"api_key={TMDB_API_KEY.strip()}&"

    encoded_title = aiohttp.helpers.quote(title)
    candidates = []
    if year:
        candidates.append(("movie", f"https://api.themoviedb.org/3/search/movie?{auth_param}query={encoded_title}&year={year}"))
    candidates.append(("movie", f"https://api.themoviedb.org/3/search/movie?{auth_param}query={encoded_title}"))
    candidates.append(("tv", f"https://api.themoviedb.org/3/search/tv?{auth_param}query={encoded_title}"))

    for media_type, search_url in candidates:
        try:
            async with session.get(search_url, headers=headers, timeout=10) as resp:
                if resp.status != 200:
                    continue
                data = await resp.json()
            results = data.get("results", [])
            if not results:
                continue

            item = next((r for r in results if r.get("poster_path")), results[0])
            poster_path = item.get("poster_path")
            backdrop_path = item.get("backdrop_path")
            genres = map_genres(item.get("genre_ids", []))
            release_str = item.get("release_date") or item.get("first_air_date") or (year or "2026")

            info = {
                "title": item.get("title") or item.get("name") or title,
                "year": int(release_str[:4]) if len(release_str) >= 4 and release_str[:4].isdigit() else 2026,
                "rating": round(item.get("vote_average") or 8.2, 1),
                "genre": genres[0] if genres else "Action",
                "genres": genres,
                "synopsis": item.get("overview") or f"Stream or download {title} in HD.",
                "duration": "",
                "cast": "",
                "trailer": "",
                "poster": f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else None,
                "backdrop": f"https://image.tmdb.org/t/p/original{backdrop_path}" if backdrop_path else (
                    f"https://image.tmdb.org/t/p/original{poster_path}" if poster_path else None
                ),
            }

            # Second call: runtime + cast + trailer + full genre list in one request
            try:
                detail_url = f"https://api.themoviedb.org/3/{media_type}/{item['id']}?{auth_param}append_to_response=credits,videos"
                async with session.get(detail_url, headers=headers, timeout=10) as dresp:
                    if dresp.status == 200:
                        d = await dresp.json()
                        full_genres = map_genres([g.get("id") for g in d.get("genres", [])])
                        if full_genres:
                            info["genres"] = full_genres
                            info["genre"] = full_genres[0]
                        runtime = d.get("runtime") or (d.get("episode_run_time") or [None])[0]
                        info["duration"] = format_runtime(runtime)
                        cast_list = [c.get("name") for c in (d.get("credits", {}).get("cast") or [])[:6] if c.get("name")]
                        info["cast"] = ", ".join(cast_list)
                        vids = [v for v in (d.get("videos", {}).get("results") or []) if v.get("site") == "YouTube"]
                        vids.sort(key=lambda v: (v.get("type") != "Trailer", not v.get("official", False)))
                        if vids:
                            info["trailer"] = vids[0].get("key", "")
            except Exception as e:
                print(f"[TMDB Warning] Detail fetch failed for '{title}': {e}")

            return info
        except Exception as e:
            print(f"[TMDB Warning] Could not fetch '{title}': {e}")
    return None


# ==============================================================================
# DATABASE HELPERS
# ==============================================================================
async def get_all_movies(limit=2000):
    if movies_col is not None:
        cursor = movies_col.find({}, {"_id": 0}).sort("id", -1).limit(limit)
        return await cursor.to_list(length=limit)
    if os.path.exists(LOCAL_DB_FILE):
        with open(LOCAL_DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)[:limit]
    return []


async def get_every_movie():
    """Every movie (no limit) - used for stats / refresh."""
    if movies_col is not None:
        return await movies_col.find({}, {"_id": 0}).sort("id", -1).to_list(length=None)
    return await get_all_movies(limit=10 ** 6)


def build_movie_doc(message_id, final_title, final_year, tmdb_info, languages, file_entry):
    return {
        "id": message_id,
        "title": final_title,
        "title_lower": final_title.lower(),
        "genre": tmdb_info["genre"] if tmdb_info else "Action",
        "genres": tmdb_info["genres"] if tmdb_info and tmdb_info.get("genres") else [],
        "year": final_year,
        "rating": tmdb_info["rating"] if tmdb_info else 8.2,
        "duration": tmdb_info["duration"] if tmdb_info else "",
        "languages": languages,
        "downloadCount": 0,
        "trendingRank": 1,
        "poster": tmdb_info["poster"] if tmdb_info and tmdb_info["poster"] else DEFAULT_POSTER,
        "backdrop": tmdb_info["backdrop"] if tmdb_info and tmdb_info["backdrop"] else DEFAULT_BACKDROP,
        "director": "Goku Stark",
        "tmdb_v2": bool(tmdb_info),
        "cast": tmdb_info["cast"] if tmdb_info else "",
        "trailer": tmdb_info["trailer"] if tmdb_info else "",
        "synopsis": tmdb_info["synopsis"] if tmdb_info else f"Stream or download {final_title} in high definition.",
        "files": [file_entry],
    }


async def upsert_movie_entry(message: Message, http_session: aiohttp.ClientSession):
    """
    Processes a Telegram message with name_cleaner.py and saves/updates the DB.
    Returns None when nothing was added, otherwise {"status": "new" | "file", "title": ..., ...}
    """
    media = message.video or message.document
    if not media:
        return None

    filename = media.file_name or ""
    caption = message.caption or ""

    if message.document and not (media.mime_type or "").startswith("video/") and not filename.lower().endswith((".mkv", ".mp4", ".avi", ".mov", ".webm")):
        return None

    if not is_valid_movie_entry(filename, caption):
        return None

    clean_title, year = clean_movie_info(filename, caption)
    if not clean_title or clean_title == "Unknown Movie":
        return None

    file_size = format_size(media.file_size or 0)
    quality = detect_quality(filename, caption, media.file_size or 0)
    languages = detect_languages(filename, caption)
    download_url = f"{PUBLIC_DOMAIN}/download/{message.id}"

    file_entry = {
        "quality": quality,
        "size": file_size,
        "language": languages,
        "url": download_url,
        "message_id": message.id,
    }

    if movies_col is not None:
        if await movies_col.find_one({"files.message_id": message.id}):
            return None

        tmdb_info = await fetch_tmdb_details(http_session, clean_title, year)
        final_title = tmdb_info["title"] if tmdb_info else clean_title
        final_year = tmdb_info["year"] if tmdb_info else (int(year) if year and year.isdigit() else 2026)

        existing_movie = await movies_col.find_one({"title_lower": final_title.lower(), "year": final_year})
        if not existing_movie:
            existing_movie = await movies_col.find_one({"title_lower": final_title.lower()})

        if existing_movie:
            await movies_col.update_one(
                {"_id": existing_movie["_id"]},
                {"$push": {"files": file_entry}, "$max": {"id": message.id}},
            )
            status = "file"
        else:
            await movies_col.insert_one(build_movie_doc(message.id, final_title, final_year, tmdb_info, languages, file_entry))
            status = "new"
        genre = (tmdb_info or {}).get("genre", "Action")
        return {"status": status, "title": final_title, "year": final_year, "quality": quality, "size": file_size, "genre": genre, "language": languages}

    db = await get_all_movies(limit=10 ** 6)
    if any(f.get("message_id") == message.id for m in db for f in m.get("files", [])):
        return None

    tmdb_info = await fetch_tmdb_details(http_session, clean_title, year)
    final_title = tmdb_info["title"] if tmdb_info else clean_title
    final_year = tmdb_info["year"] if tmdb_info else (int(year) if year and year.isdigit() else 2026)
    existing = next((m for m in db if m["title"].lower() == final_title.lower()), None)

    if existing:
        existing["files"].append(file_entry)
        existing["id"] = max(existing.get("id", 0), message.id)
        status = "file"
    else:
        doc = build_movie_doc(message.id, final_title, final_year, tmdb_info, languages, file_entry)
        doc["trendingRank"] = len(db) + 1
        db.insert(0, doc)
        status = "new"

    with open(LOCAL_DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2, ensure_ascii=False)
    genre = (tmdb_info or {}).get("genre", "Action")
    return {"status": status, "title": final_title, "year": final_year, "quality": quality, "size": file_size, "genre": genre, "language": languages}


# ==============================================================================
# OWNER ALERTS (small Telegram message whenever the bot adds a movie)
# ==============================================================================
async def notify_added(info: dict):
    """Sends one small alert per movie name. The same name is never repeated within ALERT_TTL_SECONDS."""
    sync_state["last_title"] = info["title"]
    sync_state["last_time"] = time.time()
    if info["status"] == "new":
        sync_state["session_added"] += 1
    else:
        sync_state["session_files"] += 1

    if not ALERT_CHAT_ID:
        return

    key = info["title"].lower()
    now = time.time()
    for k in [k for k, ts in alerted_titles.items() if now - ts > ALERT_TTL_SECONDS]:
        alerted_titles.pop(k, None)
    if key in alerted_titles:
        return
    alerted_titles[key] = now

    title = html.escape(info["title"])
    if info["status"] == "new":
        text = f"🎬 <b>{title}</b> ({info['year']}) added to website\n{html.escape(info['genre'])} • {html.escape(info['quality'])} • {html.escape(info['size'])}"
    else:
        text = f"➕ New file for <b>{title}</b> ({html.escape(info['quality'])} • {html.escape(info['size'])})"
    try:
        await bot.send_message(ALERT_CHAT_ID, text, parse_mode=enums.ParseMode.HTML, disable_notification=True)
    except Exception as e:
        print(f"[ALERT Warning] Could not send alert: {e}")


async def handle_channel_message(message: Message, tag: str):
    async with aiohttp.ClientSession() as session:
        info = await upsert_movie_entry(message, session)
    if info:
        print(f"[{tag}] Indexed file ID {message.id} -> {info['title']}")
        await notify_added(info)


@bot.on_message(filters.chat(DB_CHANNEL_ID) & (filters.video | filters.document))
async def auto_index_new_movie(client: Client, message: Message):
    await handle_channel_message(message, "AUTO-SYNC")


@bot.on_edited_message(filters.chat(DB_CHANNEL_ID) & (filters.video | filters.document))
async def auto_index_edited_movie(client: Client, message: Message):
    """Automatically indexes if an Auto-Caption bot edits a newly uploaded file."""
    await handle_channel_message(message, "AUTO-SYNC-EDIT")


# ==============================================================================
# BOT COMMANDS
# ==============================================================================
def uptime_text():
    secs = int(time.time() - START_TIME)
    d, rem = divmod(secs, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    return f"{d}d {h}h {m}m" if d else (f"{h}h {m}m {s}s" if h else f"{m}m {s}s")


def ago_text(ts):
    if not ts:
        return "—"
    secs = int(time.time() - ts)
    if secs < 60:
        return f"{secs}s ago"
    if secs < 3600:
        return f"{secs // 60}m ago"
    if secs < 86400:
        return f"{secs // 3600}h ago"
    return f"{secs // 86400}d ago"


async def owner_only(message: Message) -> bool:
    """True when the sender is the owner. Admin commands stay locked until OWNER_ID is set."""
    uid = message.from_user.id if message.from_user else 0
    if OWNER_ID and uid == OWNER_ID:
        return True
    if not OWNER_ID:
        await message.reply_text("Set the OWNER_ID environment variable first. Admin commands are locked until then.")
    else:
        await message.reply_text("Unauthorized: owner only command.")
    return False


@bot.on_message(filters.command("start") & filters.private)
async def cmd_start(client: Client, message: Message):
    cfg = await get_site_config()
    name = f"{cfg.get('siteNameFirst', '')}{cfg.get('siteNameAccent', '')}".strip() or "CineVerse"
    await message.reply_text(
        f"🎬 <b>{html.escape(name)}</b> bot is online!\n\n🌐 Website: {PUBLIC_DOMAIN}\nSend /help to see commands.",
        parse_mode=enums.ParseMode.HTML,
        disable_web_page_preview=True,
    )


@bot.on_message(filters.command("help") & filters.private)
async def cmd_help(client: Client, message: Message):
    text = (
        "<b>Commands</b>\n"
        "/start - bot + website link\n"
        "/help - this list\n"
        "\n<b>Owner commands</b>\n"
        "/status - server, database &amp; sync status\n"
        "/stats - totals, top downloads, genres, languages\n"
        "/recent [n] - latest movies on the website\n"
        "/search &lt;name&gt; - find a movie in the database\n"
        "/delete &lt;title or id&gt; - remove a movie from the website\n"
        "/setname &lt;First Accent&gt; - change website name (use | to split: /setname Goku|Stark)\n"
        "/setlogo - reply to an image (or /setlogo &lt;url&gt;) to set the website logo\n"
        "/resetlogo - go back to the default logo\n"
        "/index - import all old channel files\n"
        "/fix_posters - clean dirty names &amp; fetch real posters\n"
        "/refresh - re-fetch genre, cast, runtime &amp; trailer for every movie\n"
        "/ping - check bot response time"
    )
    await message.reply_text(text, parse_mode=enums.ParseMode.HTML)


@bot.on_message(filters.command("ping") & filters.private)
async def cmd_ping(client: Client, message: Message):
    t0 = time.time()
    sent = await message.reply_text("Pong!")
    await sent.edit_text(f"Pong! {int((time.time() - t0) * 1000)} ms")


async def collect_stats():
    movies = await get_every_movie()
    files = sum(len(m.get("files", [])) for m in movies)
    downloads = sum(int(m.get("downloadCount", 0) or 0) for m in movies)
    genres, langs = {}, {}
    for m in movies:
        genres[m.get("genre", "?")] = genres.get(m.get("genre", "?"), 0) + 1
        for lg in re.split(r"\s*\+\s*", m.get("languages", "") or ""):
            if lg:
                langs[lg] = langs.get(lg, 0) + 1
    top = sorted(movies, key=lambda m: m.get("downloadCount", 0) or 0, reverse=True)[:5]
    return {"movies": movies, "files": files, "downloads": downloads, "genres": genres, "langs": langs, "top": top}


@bot.on_message(filters.command("status") & filters.private)
async def cmd_status(client: Client, message: Message):
    if not await owner_only(message):
        return
    st = await collect_stats()
    tmdb_ok = bool(TMDB_API_KEY and TMDB_API_KEY != "your_tmdb_api_key")
    text = (
        "📊 <b>Status</b>\n"
        f"🟢 Bot: online • uptime {uptime_text()}\n"
        f"🗄 Database: {'MongoDB' if movies_col is not None else 'Local JSON (temporary on Render!)'}\n"
        f"🎞 Movies: <b>{len(st['movies'])}</b> • Files: <b>{st['files']}</b>\n"
        f"⬇️ Total downloads: <b>{st['downloads']}</b>\n"
        f"📡 Auto-sync: ON (channel <code>{DB_CHANNEL_ID}</code>)\n"
        f"🆕 Since restart: {sync_state['session_added']} movies, {sync_state['session_files']} extra files\n"
        f"🕒 Last added: {html.escape(sync_state['last_title'] or '—')} ({ago_text(sync_state['last_time'])})\n"
        f"🔎 Bulk index: {'running' if is_indexing else 'idle'} • Refresh: {'running' if is_refreshing else 'idle'}\n"
        f"🔑 TMDB: {'connected' if tmdb_ok else 'missing'} • Session string: {'set' if user_client else 'missing'}\n"
        f"🌐 {PUBLIC_DOMAIN}"
    )
    await message.reply_text(text, parse_mode=enums.ParseMode.HTML, disable_web_page_preview=True)


@bot.on_message(filters.command("stats") & filters.private)
async def cmd_stats(client: Client, message: Message):
    if not await owner_only(message):
        return
    st = await collect_stats()
    top = "\n".join(f"{i}. {html.escape(m['title'])} — {m.get('downloadCount', 0)}" for i, m in enumerate(st["top"], 1)) or "—"
    genres = " • ".join(f"{html.escape(k)} {v}" for k, v in sorted(st["genres"].items(), key=lambda x: -x[1])) or "—"
    langs = " • ".join(f"{html.escape(k)} {v}" for k, v in sorted(st["langs"].items(), key=lambda x: -x[1])) or "—"
    text = (
        f"📈 <b>Stats</b>\nMovies: {len(st['movies'])} • Files: {st['files']} • Downloads: {st['downloads']}\n\n"
        f"<b>Top downloaded</b>\n{top}\n\n<b>Genres</b>\n{genres}\n\n<b>Languages</b>\n{langs}"
    )
    await message.reply_text(text, parse_mode=enums.ParseMode.HTML)


@bot.on_message(filters.command("recent") & filters.private)
async def cmd_recent(client: Client, message: Message):
    if not await owner_only(message):
        return
    try:
        n = max(1, min(int(message.command[1]), 20)) if len(message.command) > 1 else 10
    except ValueError:
        n = 10
    movies = await get_all_movies(limit=n)
    if not movies:
        return await message.reply_text("No movies in the database yet.")
    lines = [f"{i}. {html.escape(m['title'])} ({m.get('year', '')}) • {html.escape(m.get('languages', ''))} • {len(m.get('files', []))} files" for i, m in enumerate(movies, 1)]
    await message.reply_text("🆕 <b>Recent movies</b>\n" + "\n".join(lines), parse_mode=enums.ParseMode.HTML)


async def find_movies_by_name(query: str, limit=10):
    q = query.strip().lower()
    if movies_col is not None:
        cur = movies_col.find({"title_lower": {"$regex": re.escape(q)}}, {"_id": 0}).sort("id", -1).limit(limit)
        return await cur.to_list(length=limit)
    return [m for m in await get_all_movies(limit=10 ** 6) if q in m.get("title", "").lower()][:limit]


@bot.on_message(filters.command("search") & filters.private)
async def cmd_search(client: Client, message: Message):
    if not await owner_only(message):
        return
    query = " ".join(message.command[1:]).strip()
    if not query:
        return await message.reply_text("Usage: /search <movie name>")
    found = await find_movies_by_name(query)
    if not found:
        return await message.reply_text("No movie found with that name.")
    lines = [f"• {html.escape(m['title'])} ({m.get('year', '')}) — id <code>{m['id']}</code> • {len(m.get('files', []))} files" for m in found]
    await message.reply_text("🔎 <b>Results</b>\n" + "\n".join(lines), parse_mode=enums.ParseMode.HTML)


@bot.on_message(filters.command("delete") & filters.private)
async def cmd_delete(client: Client, message: Message):
    """Removes a movie from the WEBSITE database only. Files in the Telegram channel are untouched."""
    if not await owner_only(message):
        return
    arg = " ".join(message.command[1:]).strip()
    if not arg:
        return await message.reply_text("Usage: /delete <exact title or id>  (removes it from the website only)")

    target = None
    if arg.isdigit():
        movies = [m for m in await get_every_movie() if m.get("id") == int(arg)]
        target = movies[0] if movies else None
    else:
        matches = [m for m in await find_movies_by_name(arg, 25) if m["title"].lower() == arg.lower()]
        if len(matches) == 1:
            target = matches[0]
        elif not matches:
            return await message.reply_text("No exact match. Use /search to find the exact title or id.")
        else:
            return await message.reply_text("More than one movie has that title. Use its id from /search.")
    if not target:
        return await message.reply_text("Movie not found.")

    if movies_col is not None:
        await movies_col.delete_one({"id": target["id"]})
    else:
        db = [m for m in await get_all_movies(limit=10 ** 6) if m.get("id") != target["id"]]
        with open(LOCAL_DB_FILE, "w", encoding="utf-8") as f:
            json.dump(db, f, indent=2, ensure_ascii=False)
    await message.reply_text(f"🗑 Removed \"{target['title']}\" from the website.")


# ----------------------------- site name & logo -----------------------------
async def load_overrides() -> dict:
    if settings_col is not None:
        doc = await settings_col.find_one({"_id": "site"})
        return (doc or {}).get("config", {})
    if os.path.exists(LOCAL_OVERRIDES_FILE):
        try:
            with open(LOCAL_OVERRIDES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


async def save_overrides(cfg: dict):
    if settings_col is not None:
        await settings_col.update_one({"_id": "site"}, {"$set": {"config": cfg}}, upsert=True)
    else:
        with open(LOCAL_OVERRIDES_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)


async def save_logo(data: bytes, mime: str):
    version = str(int(time.time()))
    if settings_col is not None:
        await settings_col.update_one(
            {"_id": "logo"},
            {"$set": {"mime": mime, "data": base64.b64encode(data).decode(), "v": version}},
            upsert=True,
        )
    else:
        with open(LOCAL_LOGO_FILE, "wb") as f:
            f.write(data)
        cfg = await load_overrides()
        cfg["_logoMime"], cfg["_logoVersion"] = mime, version
        await save_overrides(cfg)
    return version


async def get_logo():
    """Returns (bytes, mime, version) or None."""
    if settings_col is not None:
        doc = await settings_col.find_one({"_id": "logo"})
        if doc and doc.get("data"):
            return base64.b64decode(doc["data"]), doc.get("mime", "image/png"), doc.get("v", "1")
        return None
    if os.path.exists(LOCAL_LOGO_FILE):
        cfg = await load_overrides()
        with open(LOCAL_LOGO_FILE, "rb") as f:
            return f.read(), cfg.get("_logoMime", "image/png"), cfg.get("_logoVersion", "1")
    return None


async def delete_logo():
    if settings_col is not None:
        await settings_col.delete_one({"_id": "logo"})
    elif os.path.exists(LOCAL_LOGO_FILE):
        os.remove(LOCAL_LOGO_FILE)


async def get_site_config() -> dict:
    cfg = {}
    if os.path.exists(SITE_CONFIG_FILE):
        with open(SITE_CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    overrides = await load_overrides()
    cfg.update({k: v for k, v in overrides.items() if not k.startswith("_")})
    logo = await get_logo()
    if logo:
        cfg["logoUrl"] = f"{PUBLIC_DOMAIN}/api/logo?v={logo[2]}"
    return cfg


@bot.on_message(filters.command("setname") & filters.private)
async def cmd_setname(client: Client, message: Message):
    if not await owner_only(message):
        return
    raw = " ".join(message.command[1:]).strip()
    if not raw:
        return await message.reply_text("Usage: /setname Goku Stark  (or /setname Goku|Stark)\nThe second word is shown in red.")
    if "|" in raw:
        first, accent = [p.strip() for p in raw.split("|", 1)]
    else:
        parts = raw.split(None, 1)
        first, accent = parts[0], (parts[1] if len(parts) > 1 else "")
    cfg = await load_overrides()
    cfg["siteNameFirst"], cfg["siteNameAccent"] = first, accent
    cfg["pageTitle"] = f"{first}{accent} — Stream & Download Movies"
    await save_overrides(cfg)
    await message.reply_text(f"✅ Website name is now: {first}{accent}\nRefresh the website to see it.")


@bot.on_message(filters.command("setlogo") & filters.private)
async def cmd_setlogo(client: Client, message: Message):
    if not await owner_only(message):
        return

    # Option 1: /setlogo https://image-url
    if len(message.command) > 1 and message.command[1].startswith("http"):
        cfg = await load_overrides()
        cfg["logoUrl"] = message.command[1]
        await save_overrides(cfg)
        await delete_logo()
        return await message.reply_text("✅ Logo URL saved. Refresh the website.")

    # Option 2: reply to a photo / image file
    src = message.reply_to_message
    img = None
    if src:
        if src.photo:
            img = src.photo
        elif src.document and (src.document.mime_type or "").startswith("image/"):
            img = src.document
    if not img:
        return await message.reply_text("Reply to an image with /setlogo, or send /setlogo <image url>.")
    if getattr(img, "file_size", 0) and img.file_size > 3 * 1024 * 1024:
        return await message.reply_text("Image is too big. Please use a logo under 3 MB.")

    buf = await client.download_media(src, in_memory=True)
    data = bytes(buf.getbuffer()) if hasattr(buf, "getbuffer") else bytes(buf)
    mime = getattr(img, "mime_type", None) or "image/jpeg"
    await save_logo(data, mime)
    cfg = await load_overrides()
    cfg.pop("logoUrl", None)
    await save_overrides(cfg)
    await message.reply_text("✅ Logo updated. Refresh the website to see it.")


@bot.on_message(filters.command("resetlogo") & filters.private)
async def cmd_resetlogo(client: Client, message: Message):
    if not await owner_only(message):
        return
    cfg = await load_overrides()
    cfg.pop("logoUrl", None)
    await save_overrides(cfg)
    await delete_logo()
    await message.reply_text("✅ Logo reset to the default icon.")


# ----------------------------- bulk jobs -----------------------------
@bot.on_message(filters.command("index") & filters.private)
async def bulk_index_history(client: Client, message: Message):
    global is_indexing
    if not await owner_only(message):
        return

    if not user_client:
        return await message.reply_text(
            "SESSION_STRING is missing! Add SESSION_STRING in Render Environment Variables to scan 7,000+ old channel messages."
        )

    if is_indexing:
        return await message.reply_text("Bulk indexing is already running in the background!")

    is_indexing = True
    status_msg = await message.reply_text("Starting bulk scan of your Telegram DB Channel... This will safely process all files without hitting rate limits.")

    scanned = 0
    imported = 0
    try:
        async with aiohttp.ClientSession() as http_session:
            async for msg in user_client.get_chat_history(DB_CHANNEL_ID):
                scanned += 1
                if msg.video or msg.document:
                    added = await upsert_movie_entry(msg, http_session)
                    if added:
                        imported += 1
                        if imported % 20 == 0:
                            await asyncio.sleep(1.5)

                if scanned % 250 == 0:
                    try:
                        await status_msg.edit_text(
                            f"Scanning Channel History...\nMessages Scanned: {scanned}\nNew Files Imported: {imported}"
                        )
                    except Exception:
                        pass

        await status_msg.edit_text(
            f"Bulk Import Completed!\nTotal Messages Scanned: {scanned}\nTotal Files Added to Website: {imported}"
        )
    except Exception as e:
        await status_msg.edit_text(f"Indexing stopped with error: {e}")
    finally:
        is_indexing = False


def tmdb_update_fields(tmdb_info: dict) -> dict:
    fields = {
        "title": tmdb_info["title"],
        "title_lower": tmdb_info["title"].lower(),
        "year": tmdb_info["year"],
        "rating": tmdb_info["rating"],
        "genre": tmdb_info["genre"],
        "genres": tmdb_info.get("genres", []),
        "synopsis": tmdb_info["synopsis"],
        "director": "Goku Stark",
        "tmdb_v2": True,
    }
    if tmdb_info.get("poster"):
        fields["poster"] = tmdb_info["poster"]
    if tmdb_info.get("backdrop"):
        fields["backdrop"] = tmdb_info["backdrop"]
    if tmdb_info.get("duration"):
        fields["duration"] = tmdb_info["duration"]
    if tmdb_info.get("cast"):
        fields["cast"] = tmdb_info["cast"]
    if tmdb_info.get("trailer"):
        fields["trailer"] = tmdb_info["trailer"]
    return fields


@bot.on_message(filters.command("fix_posters") & filters.private)
async def fix_existing_posters(client: Client, message: Message):
    """Cleans dirty usernames/tags already in MongoDB and fetches real HD posters + details."""
    if not await owner_only(message):
        return

    if movies_col is None:
        return await message.reply_text("MongoDB is not connected.")

    status_msg = await message.reply_text("Cleaning all movie names & fetching real HD posters from TMDB...")
    updated_count = 0
    total_checked = 0

    try:
        async with aiohttp.ClientSession() as http_session:
            cursor = movies_col.find({})
            async for doc in cursor:
                total_checked += 1
                old_title = doc.get("title", "")
                clean_title, year = clean_movie_title(old_title)

                needs_fix = (
                    clean_title != old_title
                    or "unsplash.com" in doc.get("poster", "")
                    or "placehold.co" in doc.get("poster", "")
                    or "(" in old_title
                    or "@" in old_title
                    or old_title.lower().startswith("stark ")
                )
                if not needs_fix:
                    continue

                tmdb_info = await fetch_tmdb_details(http_session, clean_title, year or str(doc.get("year", "")))
                if tmdb_info:
                    update_fields = tmdb_update_fields(tmdb_info)
                else:
                    update_fields = {"title": clean_title, "title_lower": clean_title.lower(), "director": "Goku Stark"}

                await movies_col.update_one({"_id": doc["_id"]}, {"$set": update_fields})
                updated_count += 1

                if updated_count % 20 == 0:
                    await asyncio.sleep(1.0)
                if total_checked % 100 == 0:
                    try:
                        await status_msg.edit_text(f"Cleaning & Fixing Posters...\nChecked: {total_checked}\nUpdated: {updated_count}")
                    except Exception:
                        pass

        await status_msg.edit_text(f"Done! Checked {total_checked} movies and updated {updated_count} clean titles & TMDB posters!")
    except Exception as e:
        await status_msg.edit_text(f"Error while fixing posters: {e}")


@bot.on_message(filters.command("refresh") & filters.private)
async def refresh_all_details(client: Client, message: Message):
    """Re-fetches genre (Comedy/Romance/Horror...), runtime, cast & trailer for every movie. Safe to re-run: it resumes."""
    global is_refreshing
    if not await owner_only(message):
        return
    if movies_col is None:
        return await message.reply_text("MongoDB is not connected.")
    if is_refreshing:
        return await message.reply_text("Refresh is already running.")

    is_refreshing = True
    status_msg = await message.reply_text("Refreshing movie details (genre, cast, runtime, trailer)... Movies already refreshed are skipped, so you can re-run this safely.")
    checked = updated = 0
    try:
        async with aiohttp.ClientSession() as http_session:
            async for doc in movies_col.find({"tmdb_v2": {"$ne": True}}):
                checked += 1
                tmdb_info = await fetch_tmdb_details(http_session, doc.get("title", ""), str(doc.get("year", "")))
                if tmdb_info:
                    fields = tmdb_update_fields(tmdb_info)
                    # keep the title the website already shows; only enrich details
                    fields.pop("title", None)
                    fields.pop("title_lower", None)
                    await movies_col.update_one({"_id": doc["_id"]}, {"$set": fields})
                    updated += 1
                else:
                    await movies_col.update_one({"_id": doc["_id"]}, {"$set": {"tmdb_v2": True, "director": "Goku Stark"}})
                await asyncio.sleep(0.25)
                if checked % 50 == 0:
                    try:
                        await status_msg.edit_text(f"Refreshing...\nChecked: {checked}\nUpdated: {updated}")
                    except Exception:
                        pass
        await status_msg.edit_text(f"Refresh done! Checked {checked} • Updated {updated}")
    except Exception as e:
        await status_msg.edit_text(f"Refresh stopped: {e}\nRun /refresh again to continue.")
    finally:
        is_refreshing = False


# ==============================================================================
# WEB SERVER
# ==============================================================================
MOBILE_UA = re.compile(r"Mobi|Android|iPhone|iPod|Windows Phone|Opera Mini", re.I)
NO_CACHE_HTML = {"Cache-Control": "no-cache", "Vary": "User-Agent"}


def pick_site_file(request) -> str:
    """mobile.html for phones, pc.html for desktops. ?view=mobile|pc forces one."""
    view = request.query.get("view", "").lower()
    if view not in ("mobile", "pc"):
        view = "mobile" if MOBILE_UA.search(request.headers.get("User-Agent", "")) else "pc"
    for name in (f"{view}.html", "pc.html", "mobile.html", "index.html"):
        if os.path.exists(name):
            return name
    return ""


async def handle_home(request):
    """Serves the mobile or PC version of the website automatically."""
    name = pick_site_file(request)
    if name:
        return web.FileResponse(name, headers=NO_CACHE_HTML)
    return web.Response(text="CineVerse Telegram Server is Online & Active! Upload mobile.html and pc.html to GitHub to view the website here.")


async def handle_site_config(request):
    """Serves website name, labels & logo (site_config.json + overrides set by /setname /setlogo)."""
    return web.json_response(await get_site_config(), headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"})


async def handle_logo(request):
    logo = await get_logo()
    if not logo:
        return web.Response(status=404, text="No custom logo set.")
    data, mime, _ = logo
    return web.Response(body=data, content_type=mime, headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=3600"})


async def handle_health_check(request):
    return web.Response(text="CineVerse Telegram Server is Online & Active!")


async def query_movies(q="", lang="", genre="", limit=2000, skip=0):
    q, lang, genre = q.strip().lower(), lang.strip(), genre.strip()
    if movies_col is not None:
        flt = {}
        if q:
            flt["title_lower"] = {"$regex": re.escape(q)}
        if lang:
            flt["languages"] = {"$regex": re.escape(lang), "$options": "i"}
        if genre:
            flt["$or"] = [{"genre": genre}, {"genres": genre}]
        cur = movies_col.find(flt, {"_id": 0}).sort("id", -1).skip(skip).limit(limit)
        return await cur.to_list(length=limit)

    movies = await get_all_movies(limit=10 ** 6)
    if q:
        movies = [m for m in movies if q in m.get("title", "").lower()]
    if lang:
        movies = [m for m in movies if lang.lower() in (m.get("languages", "") or "").lower()]
    if genre:
        movies = [m for m in movies if m.get("genre") == genre or genre in (m.get("genres") or [])]
    return movies[skip:skip + limit]


async def handle_get_movies(request):
    """JSON list of movies. Optional: ?q=search &lang=Tamil &genre=Action &limit=100 &skip=0"""
    def num(name, default, lo, hi):
        try:
            return max(lo, min(int(request.query.get(name, default)), hi))
        except ValueError:
            return default

    movies = await query_movies(
        request.query.get("q", ""),
        request.query.get("lang", ""),
        request.query.get("genre", ""),
        limit=num("limit", 2000, 1, 5000),
        skip=num("skip", 0, 0, 10 ** 6),
    )
    return web.json_response(movies, headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"})


async def handle_get_movie(request):
    """Single movie by id - used for direct links to older movies."""
    try:
        movie_id = int(request.match_info["movie_id"])
    except ValueError:
        return web.json_response({"error": "bad id"}, status=400)
    if movies_col is not None:
        doc = await movies_col.find_one({"id": movie_id}, {"_id": 0})
    else:
        doc = next((m for m in await get_all_movies(limit=10 ** 6) if m.get("id") == movie_id), None)
    if not doc:
        return web.json_response({"error": "not found"}, status=404, headers={"Access-Control-Allow-Origin": "*"})
    return web.json_response(doc, headers={"Access-Control-Allow-Origin": "*"})


async def handle_track_download(request):
    """Increments download counter for a movie and returns the updated count."""
    movie_id = int(request.match_info["movie_id"])
    new_count = 1
    if movies_col is not None:
        res = await movies_col.find_one_and_update(
            {"id": movie_id},
            {"$inc": {"downloadCount": 1}},
            return_document=True
        )
        if res:
            new_count = res.get("downloadCount", 1)
    return web.json_response({"id": movie_id, "downloadCount": new_count}, headers={
        "Access-Control-Allow-Origin": "*"
    })


async def handle_download_stream(request):
    """Streams file directly from Telegram DB Channel to user's browser download manager & increments count."""
    msg_id = int(request.match_info["msg_id"])

    if movies_col is not None:
        try:
            await movies_col.update_one(
                {"files.message_id": msg_id},
                {"$inc": {"downloadCount": 1}}
            )
        except Exception:
            pass

    message = await bot.get_messages(DB_CHANNEL_ID, msg_id)
    media = message.video or message.document
    if not media:
        return web.Response(status=404, text="File not found in Telegram channel.")

    clean_title, year = clean_movie_info(media.file_name or "", message.caption or "")
    quality = detect_quality(media.file_name or "", message.caption or "", media.file_size or 0)
    ext = os.path.splitext(media.file_name or ".mkv")[1] or ".mkv"
    safe_name = re.sub(r'[\\/*?:"<>|]+', "", f"{clean_title} ({year or 2026}) - {quality}{ext}") if clean_title != "Unknown Movie" else (media.file_name or f"Movie_{msg_id}.mkv")

    response = web.StreamResponse(
        status=200,
        headers={
            "Content-Type": "application/octet-stream",
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "Content-Length": str(media.file_size),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-cache",
            "Access-Control-Allow-Origin": "*"
        }
    )
    await response.prepare(request)

    async for chunk in bot.stream_media(message):
        await response.write(chunk)

    await response.write_eof()
    return response


async def start_services():
    await bot.start()
    print("Telegram Bot Client Started!")

    if user_client:
        await user_client.start()
        print("Telegram User Indexer Client Started (Ready for /index bulk import)!")

    web_app = web.Application()
    web_app.router.add_get("/", handle_home)
    web_app.router.add_get("/index.html", handle_home)
    web_app.router.add_get("/m", handle_home)
    web_app.router.add_get("/health", handle_health_check)
    web_app.router.add_get("/api/config", handle_site_config)
    web_app.router.add_get("/api/logo", handle_logo)
    web_app.router.add_get("/api/movies", handle_get_movies)
    web_app.router.add_get("/api/movie/{movie_id}", handle_get_movie)
    web_app.router.add_post("/api/track-download/{movie_id}", handle_track_download)
    web_app.router.add_get("/download/{msg_id}", handle_download_stream)

    runner = web.AppRunner(web_app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"CineVerse API & Stream Server running on port {port}")

    await asyncio.Event().wait()


if __name__ == "__main__":
    loop.run_until_complete(start_services())
