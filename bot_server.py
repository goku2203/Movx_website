import os
import re
import json
import asyncio

# Fix for Python 3.14+: Ensure an active event loop exists before importing Pyrogram
try:
    loop = asyncio.get_event_loop()
except RuntimeError:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

import aiohttp
from aiohttp import web
from pyrogram import Client, filters
from pyrogram.types import Message
from motor.motor_asyncio import AsyncIOMotorClient

# ==============================================================================
# CONFIGURATION (Set these in Render Environment Variables)
# ==============================================================================
API_ID = int(os.environ.get("API_ID", "12345678"))
API_HASH = os.environ.get("API_HASH", "your_api_hash_here")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "your_bot_token_here")
SESSION_STRING = os.environ.get("SESSION_STRING", "")  # Optional: Needed ONLY to import 7k+ old files
DB_CHANNEL_ID = int(os.environ.get("DB_CHANNEL_ID", "-1001234567890"))
OWNER_ID = int(os.environ.get("OWNER_ID", "0"))  # Your personal Telegram User ID (for /index command)
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "your_tmdb_api_key")
PUBLIC_DOMAIN = os.environ.get("PUBLIC_DOMAIN", "http://localhost:8080").rstrip("/")
MONGO_URI = os.environ.get("MONGO_URI", "")  # Free MongoDB Atlas URI for permanent storage on Render

LOCAL_DB_FILE = "movies_db.json"

# Initialize Pyrogram Bot Client
bot = Client(
    "cineverse_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN
)

# Optional User Client for scanning 7,000+ historical channel messages
user_client = Client(
    "cineverse_indexer",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING
) if SESSION_STRING else None

# Initialize Database (MongoDB Atlas if provided, otherwise local JSON fallback)
mongo_client = AsyncIOMotorClient(MONGO_URI) if MONGO_URI else None
movies_col = mongo_client["cineverse_db"]["movies"] if mongo_client is not None else None


# ==============================================================================
# HELPER FUNCTIONS: PARSE FILENAME & FETCH TMDB METADATA
# ==============================================================================
def clean_movie_title(filename: str):
    """Extracts clean movie title and release year from Telegram file name."""
    name = os.path.splitext(filename)[0]
    name = re.sub(r'[._\-]+', ' ', name)
    year_match = re.search(r'\b(19\d{2}|20\d{2})\b', name)
    year = year_match.group(1) if year_match else None
    if year:
        name = name[:year_match.start()].strip()
    name = re.sub(
        r'\b(4k|2160p|1080p|720p|480p|webrip|web dl|webdl|bluray|hdrip|dvdrip|x264|x265|hevc|10bit|aac|ddp5|tamil|telugu|malayalam|hindi|english|dual audio|multi audio|esub)\b.*',
        '',
        name,
        flags=re.IGNORECASE
    ).strip()
    return name or "Unknown Movie", year


def detect_quality(filename: str):
    """Detects video resolution from filename."""
    fn = filename.lower()
    if "2160p" in fn or "4k" in fn:
        return "4K Ultra HD"
    elif "1080p" in fn:
        return "1080p Full HD"
    elif "720p" in fn:
        return "720p HD"
    elif "480p" in fn:
        return "480p SD"
    return "HD Rip"


def format_size(size_bytes: int):
    """Converts bytes to human-readable MB/GB."""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


async def fetch_tmdb_details(session: aiohttp.ClientSession, title: str, year: str = None):
    """Fetches HD Poster, Backdrop, Rating, Genre, and Synopsis from TMDB."""
    if not TMDB_API_KEY or TMDB_API_KEY == "your_tmdb_api_key":
        return None

    search_url = f"https://api.themoviedb.org/3/search/movie?api_key={TMDB_API_KEY}&query={aiohttp.helpers.quote(title)}"
    if year:
        search_url += f"&year={year}"

    genre_map = {
        28: "Action", 12: "Action", 16: "Animation", 35: "Drama",
        80: "Thriller", 18: "Drama", 14: "Sci-Fi", 27: "Thriller",
        9648: "Thriller", 878: "Sci-Fi", 53: "Thriller"
    }

    try:
        async with session.get(search_url, timeout=10) as resp:
            if resp.status == 200:
                data = await resp.json()
                results = data.get("results", [])
                if results:
                    movie = results[0]
                    poster_path = movie.get("poster_path")
                    backdrop_path = movie.get("backdrop_path")
                    genre_ids = movie.get("genre_ids", [])
                    primary_genre = genre_map.get(genre_ids[0], "Action") if genre_ids else "Action"

                    return {
                        "title": movie.get("title", title),
                        "year": int(movie.get("release_date", "2026")[:4]) if movie.get("release_date") else 2026,
                        "rating": round(movie.get("vote_average", 8.5), 1),
                        "genre": primary_genre,
                        "synopsis": movie.get("overview", "Available now on CineVerse."),
                        "poster": f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else None,
                        "backdrop": f"https://image.tmdb.org/t/p/original{backdrop_path}" if backdrop_path else None
                    }
    except Exception as e:
        print(f"[TMDB Warning] Could not fetch '{title}': {e}")
    return None


# ==============================================================================
# DATABASE STORAGE LAYER (MONGODB ATLAS + LOCAL JSON FALLBACK)
# ==============================================================================
async def get_all_movies():
    if movies_col is not None:
        cursor = movies_col.find({}, {"_id": 0}).sort("id", -1).limit(500)
        return await cursor.to_list(length=500)
    if os.path.exists(LOCAL_DB_FILE):
        with open(LOCAL_DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


async def upsert_movie_entry(message: Message, http_session: aiohttp.ClientSession):
    """Processes a single Telegram message and saves/updates it in the database."""
    media = message.video or message.document
    if not media:
        return False

    filename = media.file_name or f"Movie_{message.id}.mp4"
    # Skip non-video documents (like subtitles or images)
    if message.document and not (media.mime_type or "").startswith("video/") and not filename.lower().endswith((".mkv", ".mp4", ".avi", ".mov", ".webm")):
        return False

    file_size = format_size(media.file_size or 0)
    quality = detect_quality(filename)
    clean_title, year = clean_movie_title(filename)
    download_url = f"{PUBLIC_DOMAIN}/download/{message.id}"

    file_entry = {
        "quality": quality,
        "size": file_size,
        "url": download_url,
        "message_id": message.id
    }

    if movies_col is not None:
        # Check if this exact message_id was already indexed
        already_indexed = await movies_col.find_one({"files.message_id": message.id})
        if already_indexed:
            return False

        tmdb_info = await fetch_tmdb_details(http_session, clean_title, year)
        final_title = tmdb_info["title"] if tmdb_info else clean_title

        existing_movie = await movies_col.find_one({"title_lower": final_title.lower()})
        if existing_movie:
            await movies_col.update_one(
                {"_id": existing_movie["_id"]},
                {"$push": {"files": file_entry}}
            )
        else:
            new_doc = {
                "id": message.id,
                "title": final_title,
                "title_lower": final_title.lower(),
                "genre": tmdb_info["genre"] if tmdb_info else "Action",
                "year": tmdb_info["year"] if tmdb_info else 2026,
                "rating": tmdb_info["rating"] if tmdb_info else 8.5,
                "duration": "2h 15m",
                "trendingRank": 1,
                "poster": (tmdb_info["poster"] if tmdb_info and tmdb_info["poster"] else "https://images.unsplash.com/photo-1534447677768-be436bb09401?auto=format&fit=crop&w=600&q=80"),
                "backdrop": (tmdb_info["backdrop"] if tmdb_info and tmdb_info["backdrop"] else "https://images.unsplash.com/photo-1534447677768-be436bb09401?auto=format&fit=crop&w=1400&q=80"),
                "director": "CineVerse Cloud",
                "cast": "Featured Cast",
                "synopsis": tmdb_info["synopsis"] if tmdb_info else f"Stream or download {final_title} in high definition.",
                "files": [file_entry]
            }
            await movies_col.insert_one(new_doc)
        return True

    # Fallback local JSON storage
    db = await get_all_movies()
    if any(f.get("message_id") == message.id for m in db for f in m.get("files", [])):
        return False

    tmdb_info = await fetch_tmdb_details(http_session, clean_title, year)
    final_title = tmdb_info["title"] if tmdb_info else clean_title
    existing = next((m for m in db if m["title"].lower() == final_title.lower()), None)

    if existing:
        existing["files"].append(file_entry)
    else:
        db.insert(0, {
            "id": message.id,
            "title": final_title,
            "genre": tmdb_info["genre"] if tmdb_info else "Action",
            "year": tmdb_info["year"] if tmdb_info else 2026,
            "rating": tmdb_info["rating"] if tmdb_info else 8.5,
            "duration": "2h 15m",
            "trendingRank": len(db) + 1,
            "poster": (tmdb_info["poster"] if tmdb_info and tmdb_info["poster"] else "https://images.unsplash.com/photo-1534447677768-be436bb09401?auto=format&fit=crop&w=600&q=80"),
            "backdrop": (tmdb_info["backdrop"] if tmdb_info and tmdb_info["backdrop"] else "https://images.unsplash.com/photo-1534447677768-be436bb09401?auto=format&fit=crop&w=1400&q=80"),
            "director": "CineVerse Cloud",
            "cast": "Featured Cast",
            "synopsis": tmdb_info["synopsis"] if tmdb_info else f"Stream or download {final_title} in high definition.",
            "files": [file_entry]
        })

    with open(LOCAL_DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2, ensure_ascii=False)
    return True


# ==============================================================================
# 1. REAL-TIME LISTENER FOR NEW UPLOADS IN DB CHANNEL
# ==============================================================================
@bot.on_message(filters.chat(DB_CHANNEL_ID) & (filters.video | filters.document))
async def auto_index_new_movie(client: Client, message: Message):
    async with aiohttp.ClientSession() as session:
        added = await upsert_movie_entry(message, session)
        if added:
            print(f"[AUTO-SYNC] Indexed new file ID {message.id}")


# ==============================================================================
# 2. BULK IMPORTER COMMAND (/index) FOR 7,000+ EXISTING FILES
# ==============================================================================
is_indexing = False

@bot.on_message(filters.command("index") & filters.private)
async def bulk_index_history(client: Client, message: Message):
    global is_indexing
    if OWNER_ID and message.from_user.id != OWNER_ID:
        return await message.reply_text("Unauthorized: Only the channel owner can run /index.")

    if not user_client:
        return await message.reply_text(
            "SESSION_STRING is missing! Add SESSION_STRING in Render Environment Variables to scan 7,000+ old channel messages."
        )

    if is_indexing:
        return await message.reply_text("Bulk indexing is already running in the background!")

    is_indexing = True
    status_msg = await message.reply_text("Starting bulk scan of your Telegram DB Channel... This will safely process all 7,000+ files without hitting rate limits.")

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
                    # Gentle delay every 20 files to respect TMDB & Telegram rate limits
                    if imported % 20 == 0 and added:
                        await asyncio.sleep(1.5)

                if scanned % 250 == 0:
                    try:
                        await status_msg.edit_text(
                            f"Scanning Channel History...\nMessages Scanned: {scanned}\nNew Movies Imported: {imported}"
                        )
                    except Exception:
                        pass

        await status_msg.edit_text(
            f"Bulk Import Completed!\nTotal Messages Scanned: {scanned}\nTotal Movies Added to Website: {imported}"
        )
    except Exception as e:
        await status_msg.edit_text(f"Indexing stopped with error: {e}")
    finally:
        is_indexing = False


# ==============================================================================
# 3. WEB API, HEALTH CHECK (RENDER KEEP-ALIVE) & DIRECT STREAMING ENDPOINTS
# ==============================================================================
async def handle_health_check(request):
    """Health check endpoint for Render & UptimeRobot 24/7 monitoring."""
    return web.Response(text="CineVerse Telegram Server is Online & Active!")


async def handle_get_movies(request):
    """Returns JSON list of indexed movies (supports ?q=search query)."""
    movies = await get_all_movies()
    query = request.query.get("q", "").strip().lower()
    if query:
        movies = [m for m in movies if query in m.get("title", "").lower()]
    return web.json_response(movies, headers={
        "Access-Control-Allow-Origin": "*"
    })


async def handle_download_stream(request):
    """Streams file directly from Telegram DB Channel to user's browser."""
    msg_id = int(request.match_info["msg_id"])
    message = await bot.get_messages(DB_CHANNEL_ID, msg_id)
    media = message.video or message.document
    if not media:
        return web.Response(status=404, text="File not found in Telegram channel.")

    filename = media.file_name or f"CineVerse_{msg_id}.mp4"
    response = web.StreamResponse(
        status=200,
        headers={
            "Content-Type": media.mime_type or "video/mp4",
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(media.file_size)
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
    web_app.router.add_get("/", handle_health_check)
    web_app.router.add_get("/api/movies", handle_get_movies)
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
