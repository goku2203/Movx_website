import os
import re
import io
import json
import time
import html
import base64
import inspect
import asyncio
import gzip
import hashlib

# Fix for Python 3.14+: Ensure an active event loop exists before importing Pyrogram
try:
    loop = asyncio.get_event_loop()
except RuntimeError:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

import aiohttp
from aiohttp import web
from pyrogram import Client, filters, enums
from pyrogram import utils as pyro_utils

def _fixed_get_peer_type(peer_id: int) -> str:
    s = str(peer_id)
    if not s.startswith("-"):
        return "user"
    return "channel" if s.startswith("-100") else "chat"

pyro_utils.get_peer_type = _fixed_get_peer_type
from pyrogram.types import Message
from motor.motor_asyncio import AsyncIOMotorClient

import delivery_bot
from name_cleaner import (
    clean_movie_info,
    clean_movie_title,
    detect_quality,
    detect_languages,
    format_size,
    is_valid_movie_entry,
    normalize_title_key,
    dedupe_files_list,
    dedupe_movies_list,
)

# ==============================================================================
# CONFIGURATION (Set these in Render Environment Variables)
# ==============================================================================
API_ID = int(os.environ.get("API_ID", "12345678"))
API_HASH = os.environ.get("API_HASH", "your_api_hash_here")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "your_bot_token_here")
SESSION_STRING = os.environ.get("SESSION_STRING", "")
def _parse_channel_ids():
    raw = os.environ.get("DB_CHANNEL_ID", "-1001234567890")
    extra = os.environ.get("SECOND_DB_CHANNEL_ID", "") or os.environ.get("DB_CHANNEL_ID_2", "")
    parts = re.split(r"[\s,]+", f"{raw},{extra}".strip())
    ids = []
    for p in parts:
        p = p.strip()
        if p and re.fullmatch(r"-?\d+", p):
            cid = int(p)
            if cid not in ids:
                ids.append(cid)
    return ids or [-1001234567890]

DB_CHANNEL_IDS = _parse_channel_ids()
DB_CHANNEL_ID = DB_CHANNEL_IDS[0]
OWNER_ID = int(os.environ.get("OWNER_ID", "0"))
ALERT_CHAT_ID = int(os.environ.get("ALERT_CHAT_ID", str(OWNER_ID or 0)))
# New app-install alerts go here (a log channel / group / your chat). Falls back to ALERT_CHAT_ID.
_log_raw = os.environ.get("LOG_CHANNEL_ID", "").strip()
LOG_CHANNEL_ID = int(_log_raw) if re.fullmatch(r"-?\d+", _log_raw) else ALERT_CHAT_ID
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "your_tmdb_api_key")
PUBLIC_DOMAIN = os.environ.get("PUBLIC_DOMAIN", "http://localhost:8080").rstrip("/")
MONGO_URI = os.environ.get("MONGO_URI", "")

LOCAL_DB_FILE = "movies_db.json"
LOCAL_REQUESTS_FILE = "user_requests.json"
LOCAL_INSTALLS_FILE = "app_installs.json"
SITE_CONFIG_FILE = "site_config.json"
LOCAL_OVERRIDES_FILE = "site_overrides.json"
LOCAL_LOGO_FILE = "custom_logo.bin"

ALERT_TTL_SECONDS = 6 * 60 * 60
START_TIME = time.time()
TG_CHUNK_SIZE = 1024 * 1024  # 1 MB Telegram chunk alignment

# Build Pyrogram clients with higher concurrency where supported for faster downloads
def _make_client(name, **kwargs):
    sig = inspect.signature(Client.__init__)
    if "max_concurrent_transmissions" in sig.parameters:
        kwargs["max_concurrent_transmissions"] = 10
    if "workers" in sig.parameters:
        kwargs["workers"] = 16
    return Client(name, **kwargs)


bot = _make_client(
    "cineverse_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
)

user_client = _make_client(
    "cineverse_indexer",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING,
) if SESSION_STRING else None

mongo_client = AsyncIOMotorClient(MONGO_URI) if MONGO_URI else None
movies_col = mongo_client["cineverse_db"]["movies"] if mongo_client is not None else None
settings_col = mongo_client["cineverse_db"]["settings"] if mongo_client is not None else None
requests_col = mongo_client["cineverse_db"]["requests"] if mongo_client is not None else None
installs_col = mongo_client["cineverse_db"]["installs"] if mongo_client is not None else None

sync_state = {"last_title": None, "last_time": None, "session_added": 0, "session_files": 0}
alerted_titles = {}
is_indexing = False
stop_index_flag = False
is_refreshing = False
MSG_CACHE = {}       # msg_id -> (Message, timestamp)
REQUEST_COOLDOWN = {}  # ip -> timestamp
# Prevents duplicate posters when multiple files of the same movie are uploaded at once
UPSERT_LOCK = asyncio.Lock()

# TMDB Genre IDs -> Website Categories (Includes Crime as its own category!)
GENRE_MAP = {
    28: "Action", 12: "Action", 10752: "Action", 37: "Action", 10759: "Action", 10768: "Action",
    16: "Animation",
    35: "Comedy", 10751: "Comedy",
    80: "Crime",
    9648: "Thriller", 53: "Thriller",
    27: "Horror",
    10749: "Romance",
    878: "Sci-Fi", 14: "Sci-Fi", 10765: "Sci-Fi",
    18: "Drama", 99: "Drama", 36: "Drama", 10402: "Drama", 10770: "Drama",
}

# Extra categories - added IN ADDITION to the main category above (old categories stay unchanged)
EXTRA_GENRE_MAP = {10751: "Family", 14: "Fantasy", 9648: "Mystery", 12: "Adventure",
                   10762: "Family", 10765: "Fantasy", 10759: "Adventure"}

DEFAULT_POSTER = "https://images.unsplash.com/photo-1534447677768-be436bb09401?auto=format&fit=crop&w=600&q=80"
DEFAULT_BACKDROP = "https://images.unsplash.com/photo-1534447677768-be436bb09401?auto=format&fit=crop&w=1400&q=80"


def make_progress_bar(current: int, total: int, width: int = 16) -> str:
    if total <= 0:
        return "[░░░░░░░░░░░░░░░░] 0.0%"
    ratio = min(1.0, max(0.0, current / total))
    filled = int(round(ratio * width))
    bar = "█" * filled + "░" * (width - filled)
    return f"[{bar}] {ratio * 100:.1f}%"


def map_genres(genre_ids):
    out = []
    for gid in genre_ids or []:
        g = GENRE_MAP.get(gid)
        if g and g not in out:
            out.append(g)
        x = EXTRA_GENRE_MAP.get(gid)
        if x and x not in out:
            out.append(x)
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


def merge_languages_str(existing_langs: str, new_langs: str) -> str:
    """Combines language strings like 'Tamil' + 'Tamil + Hindi' without duplicates."""
    seen = []
    for raw in (existing_langs or "", new_langs or ""):
        for part in re.split(r"\s*[+,&/]\s*", raw):
            p = part.strip()
            if p and p.lower() not in [s.lower() for s in seen]:
                seen.append(p)
    return " + ".join(seen) if seen else "Tamil"


async def fetch_tmdb_details(session: aiohttp.ClientSession, title: str, year: str = None):
    """Fetches poster, backdrop, rating, full genres, runtime, real director, cast, trailer & synopsis from TMDB."""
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
                "rating": round(item.get("vote_average") or 8.0, 1),
                "genre": genres[0] if genres else "Action",
                "genres": genres or ["Action"],
                "synopsis": item.get("overview") or f"Stream or download {title} in HD.",
                "duration": "",
                "director": "",
                "cast": "",
                "trailer": "",
                "poster": f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else None,
                "backdrop": f"https://image.tmdb.org/t/p/original{backdrop_path}" if backdrop_path else (
                    f"https://image.tmdb.org/t/p/original{poster_path}" if poster_path else None
                ),
            }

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

                        # Real Director extraction (Movie crew Director, or TV created_by)
                        crew = d.get("credits", {}).get("crew") or []
                        directors = [c.get("name") for c in crew if c.get("job") == "Director" and c.get("name")]
                        if not directors and d.get("created_by"):
                            directors = [c.get("name") for c in d.get("created_by", []) if c.get("name")]
                        info["director"] = ", ".join(list(dict.fromkeys(directors))[:2])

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
    if movies_col is not None:
        return await movies_col.find({}, {"_id": 0}).sort("id", -1).to_list(length=None)
    return await get_all_movies(limit=10 ** 6)


def build_movie_doc(message_id, final_title, final_year, tmdb_info, languages, file_entry):
    genres = (tmdb_info.get("genres") if tmdb_info else None) or [tmdb_info["genre"] if tmdb_info else "Action"]
    return {
        "id": message_id,
        "added_at": int(time.time()),
        "title": final_title,
        "title_lower": final_title.lower(),
        "title_key": normalize_title_key(final_title),
        "genre": genres[0],
        "genres": genres,
        "year": final_year,
        "rating": tmdb_info["rating"] if tmdb_info else 8.0,
        "duration": tmdb_info["duration"] if tmdb_info else "",
        "languages": languages,
        "views": 0,
        "downloadCount": 0,
        "trendingRank": 1,
        "poster": tmdb_info["poster"] if tmdb_info and tmdb_info["poster"] else DEFAULT_POSTER,
        "backdrop": tmdb_info["backdrop"] if tmdb_info and tmdb_info["backdrop"] else DEFAULT_BACKDROP,
        "director": tmdb_info.get("director", "") if tmdb_info else "",
        "tmdb_v3": bool(tmdb_info),
        "cast": tmdb_info["cast"] if tmdb_info else "",
        "trailer": tmdb_info["trailer"] if tmdb_info else "",
        "synopsis": tmdb_info["synopsis"] if tmdb_info else f"Stream or download {final_title} in high definition.",
        "files": [file_entry],
    }


async def upsert_movie_entry(message: Message, http_session: aiohttp.ClientSession):
    """Processes a Telegram message cleanly with automatic duplicate prevention."""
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
    chat_id = message.chat.id if message.chat else DB_CHANNEL_ID
    download_url = f"{PUBLIC_DOMAIN}/download/{message.id}?chat={chat_id}"

    file_entry = {
        "quality": quality,
        "size": file_size,
        "language": languages,
        "url": download_url,
        "message_id": message.id,
        "chat_id": chat_id,
    }

    if movies_col is not None:
        dup_checks = [{"files": {"$elemMatch": {"message_id": message.id, "chat_id": chat_id}}}]
        if chat_id == DB_CHANNEL_ID:
            dup_checks.append({"files": {"$elemMatch": {"message_id": message.id, "chat_id": {"$exists": False}}}})
        if await movies_col.find_one({"$or": dup_checks}):
            return {"status": "duplicate"}

        tmdb_info = await fetch_tmdb_details(http_session, clean_title, year)
        final_title = tmdb_info["title"] if tmdb_info else clean_title
        final_year = tmdb_info["year"] if tmdb_info else (int(year) if year and year.isdigit() else 2026)
        tkey = normalize_title_key(final_title)

        # Lock around DB lookup + insert/update so batch uploads of the same movie
        # always merge into ONE single poster instead of creating duplicate posters.
        async with UPSERT_LOCK:
            if await movies_col.find_one({"$or": dup_checks}):
                return {"status": "duplicate"}

            existing_movie = await movies_col.find_one({
                "$or": [
                    {"title_key": tkey, "year": final_year},
                    {"title_lower": final_title.lower(), "year": final_year},
                    {"title_key": tkey},
                    {"title_lower": final_title.lower()},
                ]
            })

            if existing_movie:
                existing_files = existing_movie.get("files", [])
                # Skip duplicate quality + size + language
                if any(
                    f.get("message_id") == message.id or (
                        (f.get("quality") or "").lower() == quality.lower()
                        and (f.get("size") or "").lower() == file_size.lower()
                        and (f.get("language") or "").lower() == languages.lower()
                    )
                    for f in existing_files
                ):
                    return {"status": "duplicate"}

                merged_langs = merge_languages_str(existing_movie.get("languages", ""), languages)
                await movies_col.update_one(
                    {"_id": existing_movie["_id"]},
                    {
                        "$push": {"files": file_entry},
                        "$max": {"id": message.id},
                        "$set": {"title_key": tkey, "languages": merged_langs},
                    },
                )
                status = "file"
            else:
                await movies_col.insert_one(build_movie_doc(message.id, final_title, final_year, tmdb_info, languages, file_entry))
                status = "new"
        genre = (tmdb_info or {}).get("genre", "Action")
        return {"status": status, "title": final_title, "year": final_year, "quality": quality, "size": file_size, "genre": genre, "language": languages}

    # Local JSON fallback
    tmdb_info = await fetch_tmdb_details(http_session, clean_title, year)
    final_title = tmdb_info["title"] if tmdb_info else clean_title
    final_year = tmdb_info["year"] if tmdb_info else (int(year) if year and year.isdigit() else 2026)
    tkey = normalize_title_key(final_title)

    async with UPSERT_LOCK:
        db = await get_all_movies(limit=10 ** 6)
        if any(f.get("message_id") == message.id and f.get("chat_id", DB_CHANNEL_ID) == chat_id for m in db for f in m.get("files", [])):
            return {"status": "duplicate"}

        existing = next((m for m in db if normalize_title_key(m.get("title", "")) == tkey), None)

        if existing:
            before = len(existing.get("files", []))
            existing["files"] = dedupe_files_list(existing.get("files", []) + [file_entry])
            if len(existing["files"]) == before:
                return {"status": "duplicate"}
            existing["id"] = max(existing.get("id", 0), message.id)
            existing["languages"] = merge_languages_str(existing.get("languages", ""), languages)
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


async def run_database_dedupe():
    """
    Merges duplicate movie records (same normalized title) into a single poster with all files combined.
    Only writes to MongoDB when duplicates or missing title_key are actually found.
    Returns (unique_count, removed_movies, removed_files).
    """
    async with UPSERT_LOCK:
        if movies_col is not None:
            docs = await movies_col.find({}).to_list(length=None)
            grouped = {}
            dirty_keys = set()
            ids_to_delete = []
            removed_files = 0

            for doc in docs:
                key = normalize_title_key(doc.get("title", ""))
                if not key:
                    continue
                if key not in grouped:
                    grouped[key] = doc
                    if doc.get("title_key") != key:
                        dirty_keys.add(key)
                else:
                    base = grouped[key]
                    ids_to_delete.append(doc["_id"])
                    dirty_keys.add(key)
                    base["id"] = max(base.get("id", 0), doc.get("id", 0))
                    base["views"] = int(base.get("views", 0) or 0) + int(doc.get("views", 0) or 0)
                    base["downloadCount"] = int(base.get("downloadCount", 0) or 0) + int(doc.get("downloadCount", 0) or 0)
                    base["languages"] = merge_languages_str(base.get("languages", ""), doc.get("languages", ""))
                    if (not base.get("director") or base.get("director") == "Goku Stark") and doc.get("director") and doc.get("director") != "Goku Stark":
                        base["director"] = doc["director"]
                    if "unsplash.com" in (base.get("poster") or "") and doc.get("poster") and "unsplash.com" not in doc["poster"]:
                        base["poster"] = doc["poster"]
                    base["files"] = (base.get("files") or []) + (doc.get("files") or [])
                    merged_genres = list(dict.fromkeys((base.get("genres") or []) + (doc.get("genres") or [])))
                    if merged_genres:
                        base["genres"] = merged_genres
                        base["genre"] = merged_genres[0]

            for key, base in grouped.items():
                orig_files = base.get("files") or []
                cleaned_files = dedupe_files_list(orig_files)
                if len(cleaned_files) != len(orig_files):
                    removed_files += len(orig_files) - len(cleaned_files)
                    dirty_keys.add(key)
                if key in dirty_keys:
                    await movies_col.update_one(
                        {"_id": base["_id"]},
                        {"$set": {
                            "id": base["id"],
                            "title_key": key,
                            "languages": base.get("languages", "Tamil"),
                            "views": int(base.get("views", 0) or 0),
                            "downloadCount": int(base.get("downloadCount", 0) or 0),
                            "director": base.get("director", ""),
                            "poster": base.get("poster", DEFAULT_POSTER),
                            "genres": base.get("genres") or [base.get("genre", "Action")],
                            "genre": (base.get("genres") or [base.get("genre", "Action")])[0],
                            "files": cleaned_files,
                        }},
                    )

            if ids_to_delete:
                await movies_col.delete_many({"_id": {"$in": ids_to_delete}})

            return len(grouped), len(ids_to_delete), removed_files

        db = await get_all_movies(limit=10 ** 6)
        cleaned, rem_movies, rem_files = dedupe_movies_list(db)
        if rem_movies or rem_files:
            with open(LOCAL_DB_FILE, "w", encoding="utf-8") as f:
                json.dump(cleaned, f, indent=2, ensure_ascii=False)
        return len(cleaned), rem_movies, rem_files


# ==============================================================================
# OWNER ALERTS
# ==============================================================================
async def notify_added(info: dict):
    if not info or info.get("status") == "duplicate":
        return
    sync_state["last_title"] = info["title"]
    sync_state["last_time"] = time.time()
    if info["status"] == "new":
        sync_state["session_added"] += 1
    else:
        sync_state["session_files"] += 1

    if not ALERT_CHAT_ID:
        return

    key = normalize_title_key(info["title"])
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
    if info and info.get("status") != "duplicate":
        print(f"[{tag}] Indexed file ID {message.id} -> {info['title']}")
        await notify_added(info)


@bot.on_message(filters.chat(DB_CHANNEL_IDS) & (filters.video | filters.document))
async def auto_index_new_movie(client: Client, message: Message):
    await handle_channel_message(message, "AUTO-SYNC")


@bot.on_edited_message(filters.chat(DB_CHANNEL_IDS) & (filters.video | filters.document))
async def auto_index_edited_movie(client: Client, message: Message):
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
    uid = message.from_user.id if message.from_user else 0
    if OWNER_ID and uid == OWNER_ID:
        return True
    if not OWNER_ID:
        await message.reply_text("Set the OWNER_ID environment variable first.")
    else:
        await message.reply_text("Unauthorized: owner only command.")
    return False


@bot.on_message(filters.command("start") & filters.private)
async def cmd_start(client: Client, message: Message):
    await message.reply_text(
        f"🎬 <b>GokuStark</b> bot is online!\n\n🌐 Website: {PUBLIC_DOMAIN}\nSend /help to see all commands.",
        parse_mode=enums.ParseMode.HTML,
        disable_web_page_preview=True,
    )


@bot.on_message(filters.command("help") & filters.private)
async def cmd_help(client: Client, message: Message):
    text = (
        "<b>Public Commands</b>\n"
        "/start - Bot &amp; website link\n"
        "/help - Show all commands\n"
        "/ping - Check response latency\n\n"
        "<b>Owner Commands</b>\n"
        "/status - Server, DB &amp; sync status\n"
        "/stats - Totals, top downloads, top views, genres\n"
        "/installs - Android app install stats (/installs test to test log channel)\n"
        "/index [channel_id] - Bulk index 1st &amp; 2nd DB channels (with progress bar)\n"
        "/stop_index - Stop an active bulk index\n"
        "/indexlist [page] - View paginated list of indexed movies\n"
        "/importdb - Reply to a .json DB file to import &amp; auto-dedupe\n"
        "/dedupe - Clean duplicate movies &amp; duplicate files from DB\n"
        "/recent [n] - Latest movies on the website\n"
        "/topviews [n] - Most viewed movies\n"
        "/requests - View recent user movie requests &amp; bug reports\n"
        "/search &lt;name&gt; - Search a movie in the database\n"
        "/delete &lt;title or id&gt; - Remove a movie from website\n"
        "/setdirector &lt;id&gt; &lt;name&gt; - Fix a movie's director manually\n"
        "/fix_posters - Clean dirty names &amp; fetch real TMDB posters\n"
        "/refresh [all] - Update genres (Crime/Comedy/Romance...), director, cast &amp; trailer\n"
        "/announce &lt;msg&gt; - Show a notice banner on website (/clearannounce to remove)\n"
        "/backup - Export full database as a JSON file"
    )
    await message.reply_text(text, parse_mode=enums.ParseMode.HTML)


@bot.on_message(filters.command("ping") & filters.private)
async def cmd_ping(client: Client, message: Message):
    t0 = time.time()
    sent = await message.reply_text("Pong!")
    await sent.edit_text(f"🏓 Pong! {int((time.time() - t0) * 1000)} ms")


async def collect_stats():
    movies = await get_every_movie()
    files = sum(len(m.get("files", [])) for m in movies)
    downloads = sum(int(m.get("downloadCount", 0) or 0) for m in movies)
    views = sum(int(m.get("views", 0) or 0) for m in movies)
    genres, langs = {}, {}
    for m in movies:
        glist = m.get("genres") or ([m.get("genre")] if m.get("genre") else [])
        for g in glist:
            genres[g] = genres.get(g, 0) + 1
        for lg in re.split(r"\s*\+\s*", m.get("languages", "") or ""):
            if lg:
                langs[lg] = langs.get(lg, 0) + 1
    top_dl = sorted(movies, key=lambda m: m.get("downloadCount", 0) or 0, reverse=True)[:5]
    top_views = sorted(movies, key=lambda m: m.get("views", 0) or 0, reverse=True)[:5]
    return {"movies": movies, "files": files, "downloads": downloads, "views": views, "genres": genres, "langs": langs, "top": top_dl, "top_views": top_views}


@bot.on_message(filters.command("status") & filters.private)
async def cmd_status(client: Client, message: Message):
    if not await owner_only(message):
        return
    st = await collect_stats()
    tmdb_ok = bool(TMDB_API_KEY and TMDB_API_KEY != "your_tmdb_api_key")
    text = (
        "📊 <b>Server Status</b>\n"
        f"🤖 Bot: online • uptime {uptime_text()}\n"
        f"🗄 Database: {'MongoDB' if movies_col is not None else 'Local JSON'}\n"
        f"🎬 Movies: <b>{len(st['movies'])}</b> • Files: <b>{st['files']}</b>\n"
        f"👁 Views: <b>{st['views']}</b> • ⬇ Downloads: <b>{st['downloads']}</b>\n"
        f"🔄 Auto-sync: ON (<code>{', '.join(str(c) for c in DB_CHANNEL_IDS)}</code>)\n"
        f"🆕 Since restart: {sync_state['session_added']} movies, {sync_state['session_files']} extra files\n"
        f"🕒 Last added: {html.escape(sync_state['last_title'] or '—')} ({ago_text(sync_state['last_time'])})\n"
        f"⚙ Bulk index: {'running' if is_indexing else 'idle'} • Refresh: {'running' if is_refreshing else 'idle'}\n"
        f"🎞 TMDB: {'connected' if tmdb_ok else 'missing'} • Session: {'set' if user_client else 'missing'}\n"
        f"🌐 {PUBLIC_DOMAIN}"
    )
    await message.reply_text(text, parse_mode=enums.ParseMode.HTML, disable_web_page_preview=True)


@bot.on_message(filters.command("stats") & filters.private)
async def cmd_stats(client: Client, message: Message):
    if not await owner_only(message):
        return
    st = await collect_stats()
    top = "\n".join(f"{i}. {html.escape(m['title'])} — ⬇ {m.get('downloadCount', 0)}" for i, m in enumerate(st["top"], 1)) or "—"
    topv = "\n".join(f"{i}. {html.escape(m['title'])} — 👁 {m.get('views', 0)}" for i, m in enumerate(st["top_views"], 1)) or "—"
    genres = " • ".join(f"{html.escape(k)} {v}" for k, v in sorted(st["genres"].items(), key=lambda x: -x[1])) or "—"
    langs = " • ".join(f"{html.escape(k)} {v}" for k, v in sorted(st["langs"].items(), key=lambda x: -x[1])) or "—"
    text = (
        f"📈 <b>Stats</b>\nMovies: {len(st['movies'])} • Files: {st['files']} • Views: {st['views']} • Downloads: {st['downloads']}\n\n"
        f"<b>Top Views</b>\n{topv}\n\n<b>Top Downloaded</b>\n{top}\n\n<b>Categories</b>\n{genres}\n\n<b>Languages</b>\n{langs}"
    )
    await message.reply_text(text, parse_mode=enums.ParseMode.HTML)


@bot.on_message(filters.command("topviews") & filters.private)
async def cmd_topviews(client: Client, message: Message):
    if not await owner_only(message):
        return
    try:
        n = max(1, min(int(message.command[1]), 25)) if len(message.command) > 1 else 10
    except ValueError:
        n = 10
    movies = sorted(await get_every_movie(), key=lambda m: int(m.get("views", 0) or 0), reverse=True)[:n]
    if not movies:
        return await message.reply_text("No movies found.")
    lines = [f"{i}. <b>{html.escape(m['title'])}</b> ({m.get('year', '')}) — 👁 {m.get('views', 0)} • ⬇ {m.get('downloadCount', 0)}" for i, m in enumerate(movies, 1)]
    await message.reply_text("🔥 <b>Top Viewed Movies</b>\n" + "\n".join(lines), parse_mode=enums.ParseMode.HTML)


@bot.on_message(filters.command("indexlist") & filters.private)
async def cmd_indexlist(client: Client, message: Message):
    """Paginated list of all indexed movies with ID, file count, views & downloads."""
    if not await owner_only(message):
        return
    try:
        page = max(1, int(message.command[1])) if len(message.command) > 1 else 1
    except ValueError:
        page = 1
    per_page = 15
    movies = await get_every_movie()
    total = len(movies)
    total_files = sum(len(m.get("files", [])) for m in movies)
    if not movies:
        return await message.reply_text("Index list is empty.")
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, total_pages)
    chunk = movies[(page - 1) * per_page : page * per_page]
    lines = [
        f"<code>{m['id']}</code> • <b>{html.escape(m['title'])}</b> ({m.get('year', '')}) — {len(m.get('files', []))}f • 👁 {m.get('views', 0)}"
        for m in chunk
    ]
    text = (
        f"📚 <b>Indexed Movies List</b> (Page {page}/{total_pages})\n"
        f"Total: <b>{total}</b> movies • <b>{total_files}</b> files\n\n"
        + "\n".join(lines)
        + (f"\n\nSend <code>/indexlist {page + 1}</code> for next page." if page < total_pages else "")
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
    await message.reply_text("🆕 <b>Recent Movies</b>\n" + "\n".join(lines), parse_mode=enums.ParseMode.HTML)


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
    lines = [f"• {html.escape(m['title'])} ({m.get('year', '')}) — id <code>{m['id']}</code> • {len(m.get('files', []))} files • 👁 {m.get('views', 0)}" for m in found]
    await message.reply_text("🔎 <b>Results</b>\n" + "\n".join(lines), parse_mode=enums.ParseMode.HTML)


@bot.on_message(filters.command("delete") & filters.private)
async def cmd_delete(client: Client, message: Message):
    if not await owner_only(message):
        return
    arg = " ".join(message.command[1:]).strip()
    if not arg:
        return await message.reply_text("Usage: /delete <exact title or id>")

    target = None
    if arg.isdigit():
        movies = [m for m in await get_every_movie() if m.get("id") == int(arg)]
        target = movies[0] if movies else None
    else:
        matches = [m for m in await find_movies_by_name(arg, 25) if m["title"].lower() == arg.lower()]
        if len(matches) == 1:
            target = matches[0]
        elif not matches:
            return await message.reply_text("No exact match. Use /search to get the id.")
        else:
            return await message.reply_text("Multiple matches found. Use the id from /search.")
    if not target:
        return await message.reply_text("Movie not found.")

    if movies_col is not None:
        await movies_col.delete_one({"id": target["id"]})
    else:
        db = [m for m in await get_all_movies(limit=10 ** 6) if m.get("id") != target["id"]]
        with open(LOCAL_DB_FILE, "w", encoding="utf-8") as f:
            json.dump(db, f, indent=2, ensure_ascii=False)
    await message.reply_text(f"🗑 Removed \"{target['title']}\" from the website.")


@bot.on_message(filters.command("setdirector") & filters.private)
async def cmd_setdirector(client: Client, message: Message):
    if not await owner_only(message):
        return
    if len(message.command) < 3 or not message.command[1].isdigit():
        return await message.reply_text("Usage: /setdirector <movie_id> <Director Name>")
    mid = int(message.command[1])
    director_name = " ".join(message.command[2:]).strip()
    if movies_col is not None:
        res = await movies_col.update_one({"id": mid}, {"$set": {"director": director_name}})
        if res.matched_count == 0:
            return await message.reply_text("Movie ID not found.")
    else:
        db = await get_all_movies(limit=10 ** 6)
        found = next((m for m in db if m.get("id") == mid), None)
        if not found:
            return await message.reply_text("Movie ID not found.")
        found["director"] = director_name
        with open(LOCAL_DB_FILE, "w", encoding="utf-8") as f:
            json.dump(db, f, indent=2, ensure_ascii=False)
    await message.reply_text(f"✅ Director for ID {mid} updated to: {director_name}")


@bot.on_message(filters.command("dedupe") & filters.private)
async def cmd_dedupe(client: Client, message: Message):
    """Cleans duplicate movies and duplicate file entries across the entire database."""
    if not await owner_only(message):
        return
    status_msg = await message.reply_text("🧹 Scanning database for duplicate movies & duplicate files...")
    unique_count, rem_movies, rem_files = await run_database_dedupe()
    await status_msg.edit_text(
        f"✅ <b>Duplicate Cleanup Complete!</b>\n"
        f"Unique Movies Kept: <b>{unique_count}</b>\n"
        f"Duplicate Movies Merged &amp; Removed: <b>{rem_movies}</b>\n"
        f"Duplicate Files Removed: <b>{rem_files}</b>",
        parse_mode=enums.ParseMode.HTML,
    )


@bot.on_message(filters.command("requests") & filters.private)
async def cmd_requests(client: Client, message: Message):
    if not await owner_only(message):
        return
    if requests_col is not None:
        items = await requests_col.find({}, {"_id": 0}).sort("ts", -1).limit(15).to_list(length=15)
    elif os.path.exists(LOCAL_REQUESTS_FILE):
        with open(LOCAL_REQUESTS_FILE, "r", encoding="utf-8") as f:
            items = json.load(f)[:15]
    else:
        items = []
    if not items:
        return await message.reply_text("No user requests or reports yet.")
    lines = []
    for i, r in enumerate(items, 1):
        icon = "🛠" if r.get("type") == "problem" else "🎬"
        lines.append(f"{i}. {icon} <b>{html.escape(r.get('title', ''))}</b> — {html.escape(r.get('details', '')[:80])}")
    await message.reply_text("📩 <b>Recent User Requests</b>\n" + "\n".join(lines), parse_mode=enums.ParseMode.HTML)


@bot.on_message(filters.command("backup") & filters.private)
async def cmd_backup(client: Client, message: Message):
    if not await owner_only(message):
        return
    movies = await get_every_movie()
    payload = json.dumps(movies, indent=2, ensure_ascii=False).encode("utf-8")
    bio = io.BytesIO(payload)
    bio.name = f"gokustark_backup_{int(time.time())}.json"
    await message.reply_document(bio, caption=f"💾 Database Backup: {len(movies)} movies")


@bot.on_message(filters.command("importdb") & filters.private)
async def cmd_importdb(client: Client, message: Message):
    """Reply to a .json movie database file with /importdb to merge & auto-dedupe into MongoDB/JSON."""
    if not await owner_only(message):
        return
    src = message.reply_to_message
    if not src or not src.document or not (src.document.file_name or "").lower().endswith(".json"):
        return await message.reply_text("Send a .json database file to the bot, then reply to it with /importdb")

    status_msg = await message.reply_text("📥 Importing JSON database & cleaning duplicates...")
    try:
        buf = await client.download_media(src, in_memory=True)
        raw_bytes = bytes(buf.getbuffer()) if hasattr(buf, "getbuffer") else bytes(buf)
        incoming = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(incoming, list):
            return await status_msg.edit_text("❌ JSON file must be a list of movie objects.")

        existing = await get_every_movie()
        merged, rem_movies, rem_files = dedupe_movies_list(existing + incoming)

        if movies_col is not None:
            await movies_col.delete_many({})
            if merged:
                await movies_col.insert_many(merged)
        else:
            with open(LOCAL_DB_FILE, "w", encoding="utf-8") as f:
                json.dump(merged, f, indent=2, ensure_ascii=False)

        await status_msg.edit_text(
            f"✅ <b>Database Imported Successfully!</b>\n"
            f"🎬 Total Unique Movies: <b>{len(merged)}</b>\n"
            f"♻ Duplicates Merged: <b>{rem_movies}</b> movies, <b>{rem_files}</b> files",
            parse_mode=enums.ParseMode.HTML,
        )
    except Exception as e:
        await status_msg.edit_text(f"❌ Import failed: {e}")


# ----------------------------- site config & announcements -----------------------------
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


async def get_site_config() -> dict:
    cfg = {}
    if os.path.exists(SITE_CONFIG_FILE):
        with open(SITE_CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    overrides = await load_overrides()
    cfg.update({k: v for k, v in overrides.items() if not k.startswith("_")})
    cfg.update(delivery_bot.get_public_config())
    # Auto-filter & remove expired promotions
    now_ts = int(time.time())
    promos = overrides.get("_promotions") or []
    active_promos = [p for p in promos if int(p.get("expires_at", 0)) > now_ts]
    if len(active_promos) != len(promos):
        overrides["_promotions"] = active_promos
        try:
            await save_overrides(overrides)
        except Exception:
            pass
    cfg["promotions"] = active_promos
    return cfg


@bot.on_message(filters.command("announce") & filters.private)
async def cmd_announce(client: Client, message: Message):
    if not await owner_only(message):
        return
    text = " ".join(message.command[1:]).strip()
    if not text:
        return await message.reply_text("Usage: /announce <message to show on website>")
    cfg = await load_overrides()
    cfg["announcement"] = text
    await save_overrides(cfg)
    await message.reply_text(f"📢 Announcement set:\n{text}")


PENDING_PROMOS = {}

@bot.on_message(filters.command("add_promotion") & filters.private)
async def cmd_add_promotion(client: Client, message: Message):
    if not await owner_only(message):
        return
    raw = message.text.split(None, 1)[1].strip() if len(message.text.split(None, 1)) > 1 else ""
    if not raw or "|" not in raw:
        return await message.reply_text(
            "📢 <b>Add Promotion (Auto-Expires Automatically)</b>\n\n"
            "Send in this format:\n"
            "<code>/add_promotion Title | Short Description | https://your-link</code>\n\n"
            "Example:\n"
            "<code>/add_promotion IPL Live Updates | Join for instant match alerts! | https://t.me/mychannel</code>\n\n"
            "Then tap <b>1 Day</b>, <b>3 Days</b>, or <b>7 Days</b> — it will automatically remove itself when time ends!",
            parse_mode=enums.ParseMode.HTML,
        )
    parts = [p.strip() for p in raw.split("|")]
    title = parts[0][:90] if len(parts) > 0 else ""
    desc = parts[1][:180] if len(parts) > 1 else ""
    url = parts[2][:300] if len(parts) > 2 else ""
    media = parts[3][:350] if len(parts) > 3 else ""
    if not title or not url.startswith(("http://", "https://", "tg://")):
        return await message.reply_text("❌ Please include a valid Title and https:// or tg:// link separated by |")
    pid = str(int(time.time()))
    PENDING_PROMOS[pid] = {"id": pid, "title": title, "desc": desc, "url": url, "media": media}
    from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⚡ 1 Day", callback_data=f"promo_set_{pid}_1"),
            InlineKeyboardButton("🔥 3 Days", callback_data=f"promo_set_{pid}_3"),
            InlineKeyboardButton("👑 7 Days", callback_data=f"promo_set_{pid}_7"),
        ],
        [InlineKeyboardButton("❌ Cancel", callback_data=f"promo_cancel_{pid}")],
    ])
    await message.reply_text(
        f"📢 <b>Choose Promotion Duration</b>\n\n<b>Title:</b> {html.escape(title)}\n<b>Info:</b> {html.escape(desc or '—')}\n<b>Link:</b> {html.escape(url)}",
        parse_mode=enums.ParseMode.HTML,
        reply_markup=kb,
        disable_web_page_preview=True,
    )


@bot.on_message(filters.command("promotions") & filters.private)
async def cmd_list_promotions(client: Client, message: Message):
    if not await owner_only(message):
        return
    cfg = await load_overrides()
    now_ts = int(time.time())
    promos = [p for p in (cfg.get("_promotions") or []) if int(p.get("expires_at", 0)) > now_ts]
    if len(promos) != len(cfg.get("_promotions") or []):
        cfg["_promotions"] = promos
        await save_overrides(cfg)
    if not promos:
        return await message.reply_text("No active promotions right now. Use /add_promotion to add one.")
    from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    lines, btns = [], []
    for i, p in enumerate(promos, 1):
        rem_h = max(1, int((int(p["expires_at"]) - now_ts) / 3600))
        lines.append(f"{i}. <b>{html.escape(p['title'])}</b> — expires in ~{rem_h}h")
        btns.append([InlineKeyboardButton(f"🗑 Remove: {p['title'][:24]}", callback_data=f"promo_del_{p['id']}")])
    await message.reply_text(
        "📢 <b>Active Promotions</b>\n\n" + "\n".join(lines),
        parse_mode=enums.ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(btns),
    )


@bot.on_message(filters.command("del_promotion") & filters.private)
async def cmd_del_promotion(client: Client, message: Message):
    if not await owner_only(message):
        return
    arg = message.command[1].strip().lower() if len(message.command) > 1 else ""
    cfg = await load_overrides()
    now_ts = int(time.time())
    promos = [p for p in (cfg.get("_promotions") or []) if int(p.get("expires_at", 0)) > now_ts]
    if not promos:
        if cfg.get("_promotions"):
            cfg["_promotions"] = []
            await save_overrides(cfg)
        return await message.reply_text("ℹ️ No active promotions to delete.")
    if arg == "all":
        cfg["_promotions"] = []
        await save_overrides(cfg)
        return await message.reply_text("🗑 All active promotions deleted!")
    from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    lines, btns = [], []
    for i, p in enumerate(promos, 1):
        rem_h = max(1, int((int(p["expires_at"]) - now_ts) / 3600))
        lines.append(f"{i}. <b>{html.escape(p['title'])}</b> — expires in ~{rem_h}h")
        btns.append([InlineKeyboardButton(f"🗑 Delete: {p['title'][:24]}", callback_data=f"promo_del_{p['id']}")])
    await message.reply_text("🗑 <b>Delete Promotion</b>\n\n" + "\n".join(lines), parse_mode=enums.ParseMode.HTML, reply_markup=InlineKeyboardMarkup(btns))


@bot.on_callback_query(filters.regex(r"^promo_"))
async def on_promo_callback(client: Client, cb):
    uid = cb.from_user.id if cb.from_user else 0
    if not OWNER_ID or uid != OWNER_ID:
        return await cb.answer("Owner only!", show_alert=True)
    data = cb.data
    if data.startswith("promo_cancel_"):
        PENDING_PROMOS.pop(data.split("_", 2)[2], None)
        await cb.answer("Cancelled")
        return await cb.message.edit_text("❌ Promotion cancelled.")
    if data.startswith("promo_del_"):
        pid = data.split("_", 2)[2]
        cfg = await load_overrides()
        cfg["_promotions"] = [p for p in (cfg.get("_promotions") or []) if str(p.get("id")) != pid]
        await save_overrides(cfg)
        await cb.answer("Removed!")
        return await cb.message.edit_text("🗑 Promotion removed from App, Mobile & PC.")
    m = re.fullmatch(r"promo_set_([^_]+)_(\d+)", data)
    if m:
        pid, days = m.group(1), int(m.group(2))
        item = PENDING_PROMOS.pop(pid, None)
        if not item:
            return await cb.answer("Expired button — run /add_promotion again.", show_alert=True)
        now_ts = int(time.time())
        item["days"] = days
        item["created_at"] = now_ts
        item["expires_at"] = now_ts + days * 86400
        cfg = await load_overrides()
        promos = [p for p in (cfg.get("_promotions") or []) if int(p.get("expires_at", 0)) > now_ts]
        promos.insert(0, item)
        cfg["_promotions"] = promos[:10]
        await save_overrides(cfg)
        await cb.answer(f"Live for {days} day(s)!")
        return await cb.message.edit_text(
            f"✅ <b>Promotion Live for {days} Day(s)!</b>\n\n"
            f"📌 <b>{html.escape(item['title'])}</b>\n"
            f"⏳ Auto-removes automatically after <b>{days * 24} hours</b>.",
            parse_mode=enums.ParseMode.HTML,
        )


@bot.on_message(filters.command("clearannounce") & filters.private)
async def cmd_clearannounce(client: Client, message: Message):
    if not await owner_only(message):
        return
    cfg = await load_overrides()
    cfg.pop("announcement", None)
    await save_overrides(cfg)
    await message.reply_text("✅ Announcement banner cleared.")


# ----------------------------- bulk jobs with progress bar -----------------------------
@bot.on_message(filters.command("stop_index") & filters.private)
async def cmd_stop_index(client: Client, message: Message):
    global stop_index_flag
    if not await owner_only(message):
        return
    if not is_indexing:
        return await message.reply_text("No bulk index is currently running.")
    stop_index_flag = True
    await message.reply_text("🛑 Stopping bulk index safely...")


@bot.on_message(filters.command("index") & filters.private)
async def bulk_index_history(client: Client, message: Message):
    global is_indexing, stop_index_flag
    if not await owner_only(message):
        return
    if not user_client:
        return await message.reply_text("SESSION_STRING is missing! Add it in Render Environment Variables to index old files.")
    if is_indexing:
        return await message.reply_text("Bulk indexing is already running! Send /stop_index to cancel.")

    is_indexing = True
    stop_index_flag = False
    t_start = time.time()

    target_channels = list(DB_CHANNEL_IDS)
    if len(message.command) > 1 and re.fullmatch(r"-?\d+", message.command[1].strip()):
        target_channels = [int(message.command[1].strip())]

    status_msg = await message.reply_text(f"⏳ Preparing scan for {len(target_channels)} DB channel(s)...")

    total_est = 0
    for cid in target_channels:
        try:
            total_est += await user_client.get_chat_history_count(cid)
        except Exception:
            pass

    scanned = 0
    new_movies = 0
    extra_files = 0
    dupes_skipped = 0
    last_edit = 0.0

    try:
        async with aiohttp.ClientSession() as http_session:
            for ch_idx, cid in enumerate(target_channels, 1):
                if stop_index_flag:
                    break
                async for msg in user_client.get_chat_history(cid):
                    if stop_index_flag:
                        break
                    scanned += 1
                    if msg.video or msg.document:
                        res = await upsert_movie_entry(msg, http_session)
                        if res:
                            if res["status"] == "new":
                                new_movies += 1
                            elif res["status"] == "file":
                                extra_files += 1
                            elif res["status"] == "duplicate":
                                dupes_skipped += 1
                            if (new_movies + extra_files) % 20 == 0 and res["status"] != "duplicate":
                                await asyncio.sleep(1.2)

                    now = time.time()
                    if now - last_edit >= 3.0:
                        last_edit = now
                        bar = make_progress_bar(scanned, total_est) if total_est else f"Scanned: {scanned}"
                        elapsed = int(now - t_start)
                        try:
                            await status_msg.edit_text(
                                f"📥 <b>Indexing Channel {ch_idx}/{len(target_channels)}</b> (<code>{cid}</code>)\n"
                                f"<code>{bar}</code>\n\n"
                                f"📨 Scanned: <b>{scanned}</b> / {total_est or '?'}\n"
                                f"🎬 New Movies: <b>{new_movies}</b>\n"
                                f"➕ Extra Files: <b>{extra_files}</b>\n"
                                f"♻ Duplicates Skipped: <b>{dupes_skipped}</b>\n"
                                f"⏱ Elapsed: {elapsed}s  •  /stop_index to stop",
                                parse_mode=enums.ParseMode.HTML,
                            )
                        except Exception:
                            pass

        done_title = "🛑 Bulk Index Stopped" if stop_index_flag else "✅ Bulk Index Completed!"
        bar = make_progress_bar(scanned, total_est or scanned)
        await status_msg.edit_text(
            f"<b>{done_title}</b>\n"
            f"<code>{bar}</code>\n\n"
            f"📨 Total Scanned: <b>{scanned}</b>\n"
            f"🎬 New Movies Added: <b>{new_movies}</b>\n"
            f"➕ Extra Files Added: <b>{extra_files}</b>\n"
            f"♻ Duplicates Skipped: <b>{dupes_skipped}</b>",
            parse_mode=enums.ParseMode.HTML,
        )
    except Exception as e:
        await status_msg.edit_text(f"❌ Indexing error: {e}")
    finally:
        is_indexing = False
        stop_index_flag = False


def tmdb_update_fields(tmdb_info: dict) -> dict:
    genres = tmdb_info.get("genres") or [tmdb_info.get("genre", "Action")]
    fields = {
        "title": tmdb_info["title"],
        "title_lower": tmdb_info["title"].lower(),
        "title_key": normalize_title_key(tmdb_info["title"]),
        "year": tmdb_info["year"],
        "rating": tmdb_info["rating"],
        "genre": genres[0],
        "genres": genres,
        "synopsis": tmdb_info["synopsis"],
        "director": tmdb_info.get("director", ""),
        "tmdb_v3": True,
    }
    for k in ("poster", "backdrop", "duration", "cast", "trailer"):
        if tmdb_info.get(k):
            fields[k] = tmdb_info[k]
    return fields


@bot.on_message(filters.command("fix_posters") & filters.private)
async def fix_existing_posters(client: Client, message: Message):
    if not await owner_only(message):
        return
    if movies_col is None:
        return await message.reply_text("MongoDB is not connected.")

    status_msg = await message.reply_text("🎨 Cleaning dirty titles & fetching HD posters + directors...")
    total = await movies_col.count_documents({})
    updated_count = 0
    total_checked = 0
    last_edit = 0.0

    try:
        async with aiohttp.ClientSession() as http_session:
            async for doc in movies_col.find({}):
                total_checked += 1
                old_title = doc.get("title", "")
                clean_title, year = clean_movie_title(old_title)
                needs_fix = (
                    clean_title != old_title
                    or "unsplash.com" in doc.get("poster", "")
                    or "placehold.co" in doc.get("poster", "")
                    or doc.get("director") == "Goku Stark"
                    or not doc.get("director")
                    or "(" in old_title
                    or "@" in old_title
                    or bool(re.match(r"^\s*\d{1,2}[\s.\-\)]+[A-Za-z]", old_title))
                )
                if needs_fix:
                    tmdb_info = await fetch_tmdb_details(http_session, clean_title, year or str(doc.get("year", "")))
                    if tmdb_info:
                        update_fields = tmdb_update_fields(tmdb_info)
                    else:
                        update_fields = {"title": clean_title, "title_lower": clean_title.lower(), "title_key": normalize_title_key(clean_title)}
                        if doc.get("director") == "Goku Stark":
                            update_fields["director"] = ""
                    await movies_col.update_one({"_id": doc["_id"]}, {"$set": update_fields})
                    updated_count += 1
                    if updated_count % 20 == 0:
                        await asyncio.sleep(0.8)

                if time.time() - last_edit >= 3.0:
                    last_edit = time.time()
                    try:
                        await status_msg.edit_text(
                            f"🎨 <b>Fixing Posters &amp; Directors...</b>\n<code>{make_progress_bar(total_checked, total)}</code>\nChecked: {total_checked}/{total} • Updated: {updated_count}",
                            parse_mode=enums.ParseMode.HTML,
                        )
                    except Exception:
                        pass

        await status_msg.edit_text(f"✅ Done! Checked {total_checked} movies • Updated {updated_count}!")
    except Exception as e:
        await status_msg.edit_text(f"Error: {e}")


@bot.on_message(filters.command("refresh") & filters.private)
async def refresh_all_details(client: Client, message: Message):
    """Updates all movies with full multi-genre categories (Comedy, Romance, Crime, Action...), real director, runtime & trailer."""
    global is_refreshing
    if not await owner_only(message):
        return
    if movies_col is None:
        return await message.reply_text("MongoDB is not connected.")
    if is_refreshing:
        return await message.reply_text("Refresh is already running.")

    force_all = len(message.command) > 1 and message.command[1].lower() == "all"
    flt = {} if force_all else {"tmdb_v3": {"$ne": True}}

    is_refreshing = True
    total = await movies_col.count_documents(flt)
    status_msg = await message.reply_text(f"🔄 Refreshing {total} movies (categories, real director, cast, trailer)...")
    checked = updated = 0
    last_edit = 0.0
    try:
        async with aiohttp.ClientSession() as http_session:
            async for doc in movies_col.find(flt):
                checked += 1
                tmdb_info = await fetch_tmdb_details(http_session, doc.get("title", ""), str(doc.get("year", "")))
                if tmdb_info:
                    fields = tmdb_update_fields(tmdb_info)
                    fields.pop("title", None)
                    fields.pop("title_lower", None)
                    await movies_col.update_one({"_id": doc["_id"]}, {"$set": fields})
                    updated += 1
                else:
                    fallback = {"tmdb_v3": True}
                    if doc.get("director") == "Goku Stark":
                        fallback["director"] = ""
                    await movies_col.update_one({"_id": doc["_id"]}, {"$set": fallback})
                await asyncio.sleep(0.22)
                if time.time() - last_edit >= 3.0:
                    last_edit = time.time()
                    try:
                        await status_msg.edit_text(
                            f"🔄 <b>Refreshing Metadata...</b>\n<code>{make_progress_bar(checked, total)}</code>\nChecked: {checked}/{total} • Updated: {updated}",
                            parse_mode=enums.ParseMode.HTML,
                        )
                    except Exception:
                        pass
        await status_msg.edit_text(f"✅ Refresh complete! Checked {checked} • Updated {updated}")
    except Exception as e:
        await status_msg.edit_text(f"Refresh stopped: {e}\nRun /refresh again to continue.")
    finally:
        is_refreshing = False


# ==============================================================================
# WEB SERVER & HIGH-SPEED STREAMING
# ==============================================================================
MOBILE_UA = re.compile(r"Mobi|Android|iPhone|iPod|Windows Phone|Opera Mini", re.I)
NO_CACHE_HTML = {"Cache-Control": "no-cache", "Vary": "User-Agent"}
CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
}

# ------------------------------------------------------------------------------
# RENDER FREE-PLAN SPEED HELPERS
# gzip + ETag/304 + short in-memory cache => Website / PC / Mobile / App ellaathukkum
# fast response, DB & CPU load romba kuraivu. (Download streaming-ku touch illa.)
# ------------------------------------------------------------------------------
_FAST_CACHE = {}
_FAST_LOCK = None
_FILE_CACHE = {}


def _make_entry(body: bytes):
    etag = '"' + hashlib.md5(body).hexdigest()[:24] + '"'
    gz = gzip.compress(body, 6) if len(body) > 800 else b""
    return body, gz, etag


def _fast_response(request, entry, content_type, headers=None):
    body, gz, etag = entry
    h = dict(headers or {})
    vary = h.get("Vary")
    h["Vary"] = (vary + ", Accept-Encoding") if vary else "Accept-Encoding"
    h["ETag"] = etag
    inm = request.headers.get("If-None-Match", "")
    if inm:
        tags = [t.strip()[2:] if t.strip().startswith("W/") else t.strip() for t in inm.split(",")]
        if etag in tags or "*" in tags:
            return web.Response(status=304, headers=h)
    if gz and "gzip" in request.headers.get("Accept-Encoding", "").lower():
        h["Content-Encoding"] = "gzip"
        return web.Response(body=gz, content_type=content_type, charset="utf-8", headers=h)
    return web.Response(body=body, content_type=content_type, charset="utf-8", headers=h)


async def _cached_payload(key, ttl, builder):
    """Return (body, gzip_body, etag) for `key`; rebuild at most once per `ttl` seconds."""
    global _FAST_LOCK
    hit = _FAST_CACHE.get(key)
    if hit and time.monotonic() - hit[0] < ttl:
        return hit[1]
    if _FAST_LOCK is None:
        _FAST_LOCK = asyncio.Lock()
    async with _FAST_LOCK:
        hit = _FAST_CACHE.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]
        try:
            body = await builder()
            entry = await asyncio.get_running_loop().run_in_executor(None, _make_entry, body)
        except Exception:
            if hit:  # DB hiccup => serve last good copy instead of failing
                return hit[1]
            raise
        if len(_FAST_CACHE) > 64:
            _FAST_CACHE.clear()
        _FAST_CACHE[key] = (time.monotonic(), entry)
        return entry


def _load_file_entry(path):
    st = os.stat(path)
    sig = (st.st_mtime_ns, st.st_size)
    hit = _FILE_CACHE.get(path)
    if hit and hit[0] == sig:
        return hit[1]
    with open(path, "rb") as f:
        entry = _make_entry(f.read())
    _FILE_CACHE[path] = (sig, entry)
    return entry


def pick_site_file(request) -> str:
    view = request.query.get("view", "").lower()
    if view not in ("mobile", "pc"):
        view = "mobile" if MOBILE_UA.search(request.headers.get("User-Agent", "")) else "pc"
    for name in (f"{view}.html", "pc.html", "mobile.html", "index.html"):
        if os.path.exists(name):
            return name
    return ""


async def handle_options(request):
    return web.Response(status=204, headers=CORS_HEADERS)


async def handle_home(request):
    name = pick_site_file(request)
    if name:
        return _fast_response(request, _load_file_entry(name), "text/html", NO_CACHE_HTML)
    return web.Response(text="GokuStark Server is Online! Upload mobile.html and pc.html.")


async def handle_site_config(request):
    async def build():
        return json.dumps(await get_site_config(), ensure_ascii=False, default=str).encode("utf-8")
    entry = await _cached_payload(("config",), 10, build)
    return _fast_response(request, entry, "application/json", {**CORS_HEADERS, "Cache-Control": "no-cache"})


async def handle_app_settings_js(request):
    if os.path.exists("app_settings.js"):
        return _fast_response(request, _load_file_entry("app_settings.js"), "application/javascript",
                              {**CORS_HEADERS, "Cache-Control": "no-cache"})
    return web.Response(status=404, text="// app_settings.js not found")


_KEEPALIVE_TASK = None


async def _keep_alive_loop():
    """Render free plan 15 min idle aana sleep aagum => 10 min-ku oru thadava self-ping."""
    if os.environ.get("KEEP_ALIVE", "1") == "0":
        return
    base = (os.environ.get("RENDER_EXTERNAL_URL") or PUBLIC_DOMAIN or "").rstrip("/")
    if not base.startswith("http") or "localhost" in base or "127.0.0.1" in base:
        return
    url = base + "/health"
    await asyncio.sleep(90)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as sess:
        while True:
            try:
                async with sess.get(url) as r:
                    await r.read()
            except Exception:
                pass
            await asyncio.sleep(600)


async def handle_health_check(request):
    return web.Response(text="GokuStark Telegram Server is Online & Active!")


async def query_movies(q="", lang="", genre="", sort="latest", limit=2000, skip=0):
    q, lang, genre = q.strip().lower(), lang.strip(), genre.strip()
    sort_field = {"views": "views", "downloads": "downloadCount", "rating": "rating"}.get(sort, "id")
    if movies_col is not None:
        flt = {}
        if q:
            flt["title_lower"] = {"$regex": re.escape(q)}
        if lang:
            flt["languages"] = {"$regex": re.escape(lang), "$options": "i"}
        if genre:
            flt["$or"] = [{"genre": genre}, {"genres": genre}]
        cur = movies_col.find(flt, {"_id": 0}).sort([(sort_field, -1), ("id", -1)]).skip(skip).limit(limit)
        movies = await cur.to_list(length=limit)
        movies, _, _ = dedupe_movies_list(movies)
        if sort_field != "id":
            movies.sort(key=lambda m: (m.get(sort_field, 0) or 0, m.get("id", 0)), reverse=True)
        return movies

    movies = await get_all_movies(limit=10 ** 6)
    movies, _, _ = dedupe_movies_list(movies)
    if q:
        movies = [m for m in movies if q in m.get("title", "").lower()]
    if lang:
        movies = [m for m in movies if lang.lower() in (m.get("languages", "") or "").lower()]
    if genre:
        movies = [m for m in movies if m.get("genre") == genre or genre in (m.get("genres") or [])]
    movies.sort(key=lambda m: (m.get(sort_field, 0) or 0, m.get("id", 0)), reverse=True)
    return movies[skip:skip + limit]


def _live_base_url(request) -> str:
    if PUBLIC_DOMAIN and "localhost" not in PUBLIC_DOMAIN:
        return PUBLIC_DOMAIN.rstrip("/")
    proto = request.headers.get("X-Forwarded-Proto", request.scheme or "https")
    return f"{proto}://{request.host}".rstrip("/")


def _normalize_download_urls(movies, base_url: str):
    for m in movies:
        for f in (m.get("files") or []):
            mid = f.get("message_id")
            if mid:
                cid = f.get("chat_id")
                f["url"] = f"{base_url}/download/{mid}" + (f"?chat={cid}" if cid else "")
            elif f.get("url") and "/download/" in str(f["url"]):
                f["url"] = re.sub(r"^https?://[^/]+(?=/download/)", base_url, str(f["url"]))
    return movies


async def handle_get_movies(request):
    def num(name, default, lo, hi):
        try:
            return max(lo, min(int(request.query.get(name, default)), hi))
        except ValueError:
            return default

    q = request.query.get("q", "")
    lang = request.query.get("lang", "")
    genre = request.query.get("genre", "")
    sort = request.query.get("sort", "latest")
    limit = num("limit", 2000, 1, 5000)
    skip = num("skip", 0, 0, 10 ** 6)
    base_url = _live_base_url(request)

    async def build():
        movies = await query_movies(q, lang, genre, sort, limit=limit, skip=skip)
        _normalize_download_urls(movies, base_url)
        return json.dumps(movies, ensure_ascii=False, default=str).encode("utf-8")

    entry = await _cached_payload(("movies", base_url, q, lang, genre, sort, limit, skip), 8, build)
    return _fast_response(request, entry, "application/json", {**CORS_HEADERS, "Cache-Control": "no-cache"})


async def handle_get_movie(request):
    try:
        movie_id = int(request.match_info["movie_id"])
    except ValueError:
        return web.json_response({"error": "bad id"}, status=400, headers=CORS_HEADERS)
    if movies_col is not None:
        doc = await movies_col.find_one({"id": movie_id}, {"_id": 0})
    else:
        doc = next((m for m in await get_all_movies(limit=10 ** 6) if m.get("id") == movie_id), None)
    if not doc:
        return web.json_response({"error": "not found"}, status=404, headers=CORS_HEADERS)
    _normalize_download_urls([doc], _live_base_url(request))
    return web.json_response(doc, headers=CORS_HEADERS)


async def handle_track_view(request):
    """Increments post views count when a user clicks a movie poster."""
    try:
        movie_id = int(request.match_info["movie_id"])
    except ValueError:
        return web.json_response({"error": "bad id"}, status=400, headers=CORS_HEADERS)

    new_views = 1
    if movies_col is not None:
        res = await movies_col.find_one_and_update(
            {"id": movie_id},
            {"$inc": {"views": 1}},
            return_document=True,
        )
        if res:
            new_views = int(res.get("views", 1) or 1)
    else:
        db = await get_all_movies(limit=10 ** 6)
        for m in db:
            if m.get("id") == movie_id:
                m["views"] = int(m.get("views", 0) or 0) + 1
                new_views = m["views"]
                break
        with open(LOCAL_DB_FILE, "w", encoding="utf-8") as f:
            json.dump(db, f, indent=2, ensure_ascii=False)
    return web.json_response({"id": movie_id, "views": new_views}, headers=CORS_HEADERS)


async def handle_track_download(request):
    movie_id = int(request.match_info["movie_id"])
    new_count = 1
    if movies_col is not None:
        res = await movies_col.find_one_and_update(
            {"id": movie_id},
            {"$inc": {"downloadCount": 1}},
            return_document=True,
        )
        if res:
            new_count = res.get("downloadCount", 1)
    return web.json_response({"id": movie_id, "downloadCount": new_count}, headers=CORS_HEADERS)


async def handle_user_request(request):
    """Receives Movie Requests or Problem Reports from website and sends them directly to Telegram bot."""
    ip = request.headers.get("X-Forwarded-For", request.remote or "unknown").split(",")[0].strip()
    now = time.time()
    if now - REQUEST_COOLDOWN.get(ip, 0) < 20:
        return web.json_response({"ok": False, "error": "Please wait 20 seconds before sending another request."}, status=429, headers=CORS_HEADERS)

    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400, headers=CORS_HEADERS)

    req_type = data.get("type") if data.get("type") in ("problem", "promotion") else "movie"
    title = str(data.get("title") or "").strip()[:140]
    details = str(data.get("details") or "").strip()[:600]
    contact = str(data.get("contact") or "").strip()[:80]

    if not title:
        return web.json_response({"ok": False, "error": "Please enter a movie name or problem title."}, status=400, headers=CORS_HEADERS)

    REQUEST_COOLDOWN[ip] = now
    record = {"type": req_type, "title": title, "details": details, "contact": contact, "ts": int(now)}

    if requests_col is not None:
        await requests_col.insert_one(dict(record))
    else:
        existing = []
        if os.path.exists(LOCAL_REQUESTS_FILE):
            try:
                with open(LOCAL_REQUESTS_FILE, "r", encoding="utf-8") as f:
                    existing = json.load(f)
            except Exception:
                existing = []
        existing.insert(0, record)
        with open(LOCAL_REQUESTS_FILE, "w", encoding="utf-8") as f:
            json.dump(existing[:100], f, indent=2, ensure_ascii=False)

    screenshot_b64 = str(data.get("screenshot") or "").strip()
    ad_img_b64 = str(data.get("ad_image") or "").strip()

    if ALERT_CHAT_ID:
        if req_type == "promotion":
            # Auto-remove Christmas Offer label & old price on Jan 5, 2027 00:00 IST (1799087400 UTC)
            is_xmas_active = time.time() < 1799087400
            p_name = str(data.get("plan_name") or "").strip()
            p_price = str(data.get("plan_price") or "").strip()
            p_old = str(data.get("plan_old_price") or "").strip() if is_xmas_active else ""
            ad_fmt = str(data.get("ad_format") or "").strip()
            ad_title = str(data.get("ad_title") or "").strip()
            ad_text = str(data.get("ad_text") or "").strip()
            ad_link = str(data.get("ad_link") or "").strip()
            ad_vid = str(data.get("ad_video") or "").strip()

            if not ad_title:
                m_t = re.match(r"^\[([^\]]+)\]\s*(.+)$", title)
                if m_t:
                    parts_p = [x.strip() for x in m_t.group(1).split("•")]
                    if not p_name and parts_p:
                        p_name = parts_p[0]
                    if not p_price and len(parts_p) > 1:
                        p_price = parts_p[1]
                    ad_title = m_t.group(2).strip()
                else:
                    ad_title = title

            if details and not (ad_fmt or ad_text or ad_link):
                for seg in details.split("|"):
                    seg = seg.strip()
                    low_seg = seg.lower()
                    if low_seg.startswith("format:"):
                        ad_fmt = seg.split(":", 1)[1].strip()
                    elif low_seg.startswith("text:"):
                        ad_text = seg.split(":", 1)[1].strip()
                    elif low_seg.startswith(("link:", "link/media:")):
                        ad_link = seg.split(":", 1)[1].strip()
                    elif low_seg.startswith("video:"):
                        ad_vid = seg.split(":", 1)[1].strip()
                    elif not ad_text:
                        ad_text = seg

            status_line = "✅ Payment Proof Attached" if screenshot_b64 else "📩 Promotion Inquiry"
            price_line = f"<b>{html.escape(p_price)}</b>" + (f"  <i>(<s>{html.escape(p_old)}</s>)</i>" if (is_xmas_active and p_old) else "")
            plan_line = html.escape(p_name or "Custom Plan") + (" (🎄 Xmas Offer)" if (is_xmas_active and p_old) else "")

            blocks = [
                "📢 <b>NEW PROMOTION BOOKING</b>",
                "━━━━━━━━━━━━━━━━━━━━",
                "",
                f"💳 <b>Status:</b> {status_line}",
                f"🗓 <b>Plan:</b> {plan_line}",
            ]
            if p_price:
                blocks.append(f"💰 <b>Amount:</b> {price_line}")
            if ad_fmt:
                blocks.append(f"🎨 <b>Format:</b> {html.escape(ad_fmt)}")
            blocks.extend([
                "",
                "━━━━━━━━━━━━━━━━━━━━",
                "",
                f"📌 <b>Ad Title:</b>\n{html.escape(ad_title)}",
            ])
            if ad_text:
                blocks.append(f"\n💬 <b>Ad Message:</b>\n{html.escape(ad_text)}")
            if ad_link:
                blocks.append(f"\n🔗 <b>Target Link:</b>\n{html.escape(ad_link)}")
            if ad_vid:
                blocks.append(f"\n🎬 <b>Video Link:</b>\n{html.escape(ad_vid)}")
            if contact:
                blocks.append(f"\n👤 <b>Contact:</b>\n<code>{html.escape(contact)}</code>")
            blocks.extend([
                "",
                "━━━━━━━━━━━━━━━━━━━━",
                f"🕒 <b>Time:</b> {_ist_str(now)}",
            ])
            msg_text = "\n".join(blocks)
        else:
            badge = "🛠 <b>Problem Report</b>" if req_type == "problem" else "🎬 <b>New Movie Request</b>"
            msg_text = (
                f"{badge}\n\n"
                f"📌 <b>Title:</b> {html.escape(title)}\n"
                + (f"📝 <b>Details:</b> {html.escape(details)}\n" if details else "")
                + (f"👤 <b>From:</b> {html.escape(contact)}\n" if contact else "")
            )
        try:
            sent_photo = False
            if screenshot_b64.startswith("data:image/") and "," in screenshot_b64:
                raw_img = base64.b64decode(screenshot_b64.split(",", 1)[1])
                bio = io.BytesIO(raw_img)
                bio.name = "payment_proof.jpg"
                await bot.send_photo(ALERT_CHAT_ID, bio, caption=msg_text[:1020], parse_mode=enums.ParseMode.HTML)
                sent_photo = True
            if ad_img_b64.startswith("data:image/") and "," in ad_img_b64:
                raw_ad = base64.b64decode(ad_img_b64.split(",", 1)[1])
                bio2 = io.BytesIO(raw_ad)
                bio2.name = "promo_banner.jpg"
                await bot.send_photo(ALERT_CHAT_ID, bio2, caption=f"🖼️ <b>Ad Banner Image</b> — {html.escape(title)}", parse_mode=enums.ParseMode.HTML)
            if not sent_photo:
                await bot.send_message(ALERT_CHAT_ID, msg_text, parse_mode=enums.ParseMode.HTML)
        except Exception as e:
            print(f"[REQUEST Alert Error] {e}")

    return web.json_response({"ok": True}, headers=CORS_HEADERS)


# ==============================================================================
# APP INSTALL TRACKING  (Android app -> POST /api/app-install -> Telegram log alert)
# ==============================================================================
IST_OFFSET = 5 * 3600 + 30 * 60


def _ist_str(ts: float) -> str:
    return time.strftime("%d %b %Y, %I:%M %p", time.gmtime(ts + IST_OFFSET)) + " IST"


def _ist_day_start(ts: float) -> int:
    t = int(ts) + IST_OFFSET
    return t - (t % 86400) - IST_OFFSET


def _load_local_installs() -> dict:
    if os.path.exists(LOCAL_INSTALLS_FILE):
        try:
            with open(LOCAL_INSTALLS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_local_installs(data: dict):
    with open(LOCAL_INSTALLS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


async def installs_get(iid: str):
    if installs_col is not None:
        return await installs_col.find_one({"_id": iid})
    return _load_local_installs().get(iid)


async def installs_save(doc: dict):
    if installs_col is not None:
        await installs_col.replace_one({"_id": doc["_id"]}, doc, upsert=True)
    else:
        data = _load_local_installs()
        data[doc["_id"]] = doc
        _save_local_installs(data)


async def installs_all() -> list:
    if installs_col is not None:
        return await installs_col.find({}).to_list(length=100000)
    return list(_load_local_installs().values())


def _clean_field(v, n=60) -> str:
    return re.sub(r"[\x00-\x1f<>]", "", str(v or "")).strip()[:n]


async def handle_app_install(request):
    """Android app calls this on every open. Sends a Telegram log alert for new installs / re-installs / updates."""
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400, headers=CORS_HEADERS)

    iid = str(data.get("id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,80}", iid):
        return web.json_response({"ok": False, "error": "Bad id"}, status=400, headers=CORS_HEADERS)

    first_launch = bool(data.get("first"))
    info = {
        "model": _clean_field(data.get("model")),
        "android": _clean_field(data.get("android"), 20),
        "sdk": _clean_field(data.get("sdk"), 6),
        "app_version": _clean_field(data.get("appVersion"), 20),
        "lang": _clean_field(data.get("lang"), 20),
    }
    now = int(time.time())
    doc = await installs_get(iid)
    status = None

    if doc is None:
        status = "new"
        doc = {"_id": iid, "first_seen": now, "last_seen": now, "opens": 1, "installs": 1}
    else:
        doc["opens"] = int(doc.get("opens", 0)) + 1
        if first_launch and now - int(doc.get("last_seen", 0)) > 300:
            status = "reinstall"
            doc["installs"] = int(doc.get("installs", 1)) + 1
        elif info["app_version"] and doc.get("app_version") and info["app_version"] != doc.get("app_version"):
            status = "update"
        doc["last_seen"] = now
    prev_version = doc.get("app_version", "")
    doc.update({k: v for k, v in info.items() if v})
    await installs_save(doc)

    if status and LOG_CHANNEL_ID:
        all_docs = await installs_all()
        total = len(all_docs)
        today_start = _ist_day_start(now)
        today_new = sum(1 for d in all_docs if int(d.get("first_seen", 0)) >= today_start)
        titles = {
            "new": ("📲 <b>New App Install!</b>", "✅ New Install"),
            "reinstall": ("♻️ <b>App Re-installed</b>", "♻️ Re-installed"),
            "update": ("⬆️ <b>App Updated</b>", "⬆️ Updated" + (f" (v{html.escape(prev_version)} → v{html.escape(info['app_version'])})" if prev_version else "")),
        }
        head, status_txt = titles[status]
        text = (
            f"{head}\n\n"
            f"📱 <b>Device:</b> {html.escape(info['model'] or 'Unknown')}\n"
            f"🤖 <b>Android:</b> {html.escape(info['android'] or '?')}" + (f" (SDK {html.escape(info['sdk'])})" if info["sdk"] else "") + "\n"
            f"📦 <b>App version:</b> {html.escape(info['app_version'] or '?')}\n"
            f"🌐 <b>Language:</b> {html.escape(info['lang'] or '?')}\n"
            f"🕒 <b>Time:</b> {_ist_str(now)}\n\n"
            f"👥 <b>Total installs:</b> {total}\n"
            f"📅 <b>New today:</b> {today_new}\n"
            f"📊 <b>Status:</b> {status_txt}"
        )
        await send_log_alert(text)

    return web.json_response({"ok": True, "status": status or "open"}, headers=CORS_HEADERS)


_LOG_PEER_READY = False


async def send_log_alert(text: str):
    """Resolves LOG_CHANNEL_ID peer on first send and posts an HTML alert."""
    global _LOG_PEER_READY
    if not LOG_CHANNEL_ID:
        return False, "LOG_CHANNEL_ID is not set"
    try:
        if not _LOG_PEER_READY:
            await bot.get_chat(LOG_CHANNEL_ID)
            _LOG_PEER_READY = True
        await bot.send_message(LOG_CHANNEL_ID, text, parse_mode=enums.ParseMode.HTML)
        return True, "ok"
    except Exception as e:
        _LOG_PEER_READY = False
        print(f"[INSTALL Alert Error] {e}")
        return False, str(e)


@bot.on_message(filters.command("installs") & filters.private)
async def cmd_installs(client: Client, message: Message):
    if not await owner_only(message):
        return
    docs = await installs_all()
    now = time.time()
    today = _ist_day_start(now)
    week = today - 6 * 86400
    total = len(docs)
    new_today = sum(1 for d in docs if int(d.get("first_seen", 0)) >= today)
    new_week = sum(1 for d in docs if int(d.get("first_seen", 0)) >= week)
    active_today = sum(1 for d in docs if int(d.get("last_seen", 0)) >= today)

    # /installs test -> sends a live test alert to LOG_CHANNEL_ID right now
    if len(message.command) > 1 and message.command[1].lower() == "test":
        sample = (
            "📲 <b>Test App Install Alert!</b>\n\n"
            "📱 <b>Device:</b> Test Device\n"
            "🤖 <b>Android:</b> 14 (SDK 34)\n"
            "📦 <b>App version:</b> 1.1\n"
            f"🕒 <b>Time:</b> {_ist_str(now)}\n\n"
            f"👥 <b>Total installs:</b> {total}\n"
            f"📅 <b>New today:</b> {new_today}\n"
            "📊 <b>Status:</b> ✅ Log Channel Connected"
        )
        ok, err = await send_log_alert(sample)
        if ok:
            return await message.reply_text(
                f"✅ Test alert sent to log channel (<code>{LOG_CHANNEL_ID}</code>)!",
                parse_mode=enums.ParseMode.HTML,
            )
        return await message.reply_text(
            f"❌ Failed to send to <code>{LOG_CHANNEL_ID}</code>:\n<code>{html.escape(err)}</code>\n\n"
            "Check: 1) LOG_CHANNEL_ID starts with -100  2) Bot is Admin with Post Messages permission.",
            parse_mode=enums.ParseMode.HTML,
        )

    latest = sorted(docs, key=lambda d: int(d.get("first_seen", 0)), reverse=True)[:5]
    lines = "\n".join(
        f"• {html.escape(d.get('model') or 'Unknown')} — {_ist_str(int(d.get('first_seen', 0)))}" for d in latest
    ) or "—"
    await message.reply_text(
        "📲 <b>App Installs</b>\n\n"
        f"👥 Total installs: <b>{total}</b>\n"
        f"📅 New today: <b>{new_today}</b>\n"
        f"🗓 Last 7 days: <b>{new_week}</b>\n"
        f"🟢 Active today: <b>{active_today}</b>\n"
        f"📢 Log channel: <code>{LOG_CHANNEL_ID or 'Not set'}</code>\n\n"
        f"<b>Latest installs</b>\n{lines}\n\n"
        "Tip: Send <code>/installs test</code> to test log channel alerts.",
        parse_mode=enums.ParseMode.HTML,
    )


async def _get_cached_message(chat_id: int, msg_id: int):
    now = time.time()
    key = (chat_id, msg_id)
    cached = MSG_CACHE.get(key)
    if cached and now - cached[1] < 600:
        return cached[0]
    try:
        msg = await bot.get_messages(chat_id, msg_id)
    except Exception:
        try:
            await bot.get_chat(chat_id)
        except Exception:
            pass
        msg = await bot.get_messages(chat_id, msg_id)
    if len(MSG_CACHE) > 200:
        MSG_CACHE.clear()
    MSG_CACHE[key] = (msg, now)
    return msg


async def handle_download_stream(request):
    """
    High-Speed Download Streamer:
    - Supports HTTP Range Requests (206 Partial Content) for multi-connection download managers (1DM, ADM, IDM, Chrome) & pause/resume
    - Supports Multiple DB Channels via ?chat=<channel_id>
    - Uses 1MB chunk-aligned offsets + async producer-consumer pre-fetch queue
    """
    msg_id = int(request.match_info["msg_id"])
    range_header = request.headers.get("Range")
    chat_param = request.query.get("chat", "").strip()
    chat_id = int(chat_param) if re.fullmatch(r"-?\d+", chat_param) else None

    if chat_id is None:
        if movies_col is not None:
            doc = await movies_col.find_one({"files.message_id": msg_id}, {"files.$": 1})
            if doc and doc.get("files"):
                chat_id = doc["files"][0].get("chat_id", DB_CHANNEL_ID)
        chat_id = chat_id or DB_CHANNEL_ID

    # Only count fresh download starts (avoid counting every parallel range chunk)
    if movies_col is not None and (not range_header or range_header.startswith("bytes=0-")):
        try:
            await movies_col.update_one({"files.message_id": msg_id}, {"$inc": {"downloadCount": 1}})
        except Exception:
            pass

    try:
        message = await _get_cached_message(chat_id, msg_id)
    except Exception as e:
        print(f"[DOWNLOAD Error] chat={chat_id} msg={msg_id}: {e}")
        return web.Response(status=502, text="Telegram file temporarily unavailable. Please retry.")
    media = (message.video or message.document) if message else None
    if not media:
        return web.Response(status=404, text="File not found in Telegram channel.")

    file_size = int(media.file_size or 0)
    clean_title, year = clean_movie_info(media.file_name or "", message.caption or "")
    quality = detect_quality(media.file_name or "", message.caption or "", file_size)
    ext = os.path.splitext(media.file_name or ".mkv")[1] or ".mkv"
    safe_name = re.sub(r'[\\/*?:"<>|]+', "", f"{clean_title} ({year or 2026}) - {quality}{ext}") if clean_title != "Unknown Movie" else (media.file_name or f"Movie_{msg_id}.mkv")

    start = 0
    end = file_size - 1
    status = 200

    if range_header and file_size > 0:
        m = re.match(r"bytes=(\d*)-(\d*)", range_header.strip())
        if m:
            if m.group(1):
                start = int(m.group(1))
            if m.group(2):
                end = min(int(m.group(2)), file_size - 1)
            if start >= file_size or start > end:
                return web.Response(status=416, headers={"Content-Range": f"bytes */{file_size}"})
            status = 206

    content_length = (end - start) + 1 if file_size > 0 else 0
    headers = {
        "Content-Type": "application/octet-stream",
        "Content-Disposition": f'attachment; filename="{safe_name.encode("ascii", "ignore").decode() or f"Movie_{msg_id}{ext}"}"; filename*=UTF-8\'\'{aiohttp.helpers.quote(safe_name)}',
        "Accept-Ranges": "bytes",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-cache",
        "Access-Control-Allow-Origin": "*",
    }
    if content_length:
        headers["Content-Length"] = str(content_length)
    if status == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"

    response = web.StreamResponse(status=status, headers=headers)
    await response.prepare(request)

    # Calculate 1MB Telegram chunk offset & intra-chunk skip
    chunk_offset = start // TG_CHUNK_SIZE
    first_chunk_skip = start % TG_CHUNK_SIZE
    remaining = content_length

    queue: asyncio.Queue = asyncio.Queue(maxsize=4)
    SENTINEL = object()

    async def producer():
        nonlocal first_chunk_skip, remaining
        try:
            async for chunk in bot.stream_media(message, offset=chunk_offset):
                if first_chunk_skip:
                    chunk = chunk[first_chunk_skip:]
                    first_chunk_skip = 0
                if file_size > 0:
                    if remaining <= 0:
                        break
                    if len(chunk) > remaining:
                        chunk = chunk[:remaining]
                    remaining -= len(chunk)
                if chunk:
                    await queue.put(chunk)
                if file_size > 0 and remaining <= 0:
                    break
        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"[STREAM Producer Error] {e}")
        finally:
            await queue.put(SENTINEL)

    prod_task = asyncio.create_task(producer())
    try:
        while True:
            item = await queue.get()
            if item is SENTINEL:
                break
            await response.write(item)
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        prod_task.cancel()
        try:
            await prod_task
        except Exception:
            pass

    try:
        await response.write_eof()
    except Exception:
        pass
    return response


async def start_services():
    global user_client, _LOG_PEER_READY
    await bot.start()
    print("GokuStark Telegram Bot Started!")

    # Warm up DB_CHANNEL_IDS peer cache so /download works immediately after deploy
    for cid in DB_CHANNEL_IDS:
        try:
            await bot.get_chat(cid)
            print(f"[DB-CHANNEL] Connected to {cid}")
        except Exception as e:
            print(f"[DB-CHANNEL Warning] Could not resolve {cid}: {e}")

    # Start 2nd Telegram Delivery Bot (separate delivery_bot.py) if DELIVERY_BOT_TOKEN is set
    try:
        deletes_col = mongo_client["cineverse_db"]["delivery_deletes"] if mongo_client is not None else None
        await delivery_bot.start_delivery_bot(
            api_id=API_ID,
            api_hash=API_HASH,
            owner_id=OWNER_ID,
            db_channel_ids=DB_CHANNEL_IDS,
            settings_col=settings_col,
            deletes_col=deletes_col,
            site_config_getter=get_site_config,
        )
    except Exception as e:
        print(f"[DELIVERY-BOT Startup Error] {e}")

    # Warm up LOG_CHANNEL_ID peer cache so install alerts send reliably
    if LOG_CHANNEL_ID:
        try:
            await bot.get_chat(LOG_CHANNEL_ID)
            _LOG_PEER_READY = True
            print(f"[LOG-CHANNEL] Connected to {LOG_CHANNEL_ID}")
        except Exception as e:
            print(f"[LOG-CHANNEL Warning] Could not resolve {LOG_CHANNEL_ID}: {e}")

    # Clean up any existing duplicate posters automatically on startup
    try:
        unique_cnt, rem_m, rem_f = await run_database_dedupe()
        if rem_m or rem_f:
            print(f"[AUTO-DEDUPE] Merged {rem_m} duplicate posters & {rem_f} duplicate files ({unique_cnt} unique movies).")
    except Exception as e:
        print(f"[AUTO-DEDUPE Warning] {e}")

    if user_client:
        try:
            await user_client.start()
            print("Telegram User Indexer Client Started!")
        except Exception as e:
            print(f"[WARNING] SESSION_STRING invalid/expired ({e}). Running website & bot without /index client.")
            user_client = None

    web_app = web.Application(client_max_size=10 * 1024 * 1024)
    web_app.router.add_route("OPTIONS", "/{tail:.*}", handle_options)
    web_app.router.add_get("/", handle_home)
    web_app.router.add_get("/index.html", handle_home)
    web_app.router.add_get("/m", handle_home)
    web_app.router.add_get("/app_settings.js", handle_app_settings_js)
    web_app.router.add_get("/health", handle_health_check)
    web_app.router.add_get("/api/config", handle_site_config)
    web_app.router.add_get("/api/movies", handle_get_movies)
    web_app.router.add_get("/api/movie/{movie_id}", handle_get_movie)
    web_app.router.add_post("/api/track-view/{movie_id}", handle_track_view)
    web_app.router.add_post("/api/track-download/{movie_id}", handle_track_download)
    web_app.router.add_post("/api/request", handle_user_request)
    web_app.router.add_post("/api/app-install", handle_app_install)
    web_app.router.add_get("/download/{msg_id}", handle_download_stream)

    runner = web.AppRunner(web_app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"GokuStark API & High-Speed Stream Server running on port {port}")

    global _KEEPALIVE_TASK
    _KEEPALIVE_TASK = asyncio.create_task(_keep_alive_loop())

    await asyncio.Event().wait()


if __name__ == "__main__":
    loop.run_until_complete(start_services())
