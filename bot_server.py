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
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "your_tmdb_api_key")
PUBLIC_DOMAIN = os.environ.get("PUBLIC_DOMAIN", "http://localhost:8080").rstrip("/")
MONGO_URI = os.environ.get("MONGO_URI", "")

LOCAL_DB_FILE = "movies_db.json"
SITE_CONFIG_FILE = "site_config.json"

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


async def fetch_tmdb_details(session: aiohttp.ClientSession, title: str, year: str = None):
    """Fetches HD Poster, Backdrop, Rating, Genre, and Synopsis from TMDB (Supports v3 API Key & v4 Bearer Token)."""
    if not TMDB_API_KEY or TMDB_API_KEY == "your_tmdb_api_key":
        return None

    is_bearer = len(TMDB_API_KEY.strip()) > 40
    headers = {"Accept": "application/json"}
    auth_param = ""
    if is_bearer:
        headers["Authorization"] = f"Bearer {TMDB_API_KEY.strip()}"
    else:
        auth_param = f"api_key={TMDB_API_KEY.strip()}&"

    genre_map = {
        28: "Action", 12: "Action", 16: "Animation", 35: "Drama",
        80: "Thriller", 18: "Drama", 14: "Sci-Fi", 27: "Thriller",
        9648: "Thriller", 878: "Sci-Fi", 53: "Thriller", 10759: "Action",
        10765: "Sci-Fi"
    }

    encoded_title = aiohttp.helpers.quote(title)
    candidate_urls = []
    if year:
        candidate_urls.append(f"https://api.themoviedb.org/3/search/movie?{auth_param}query={encoded_title}&year={year}")
    candidate_urls.append(f"https://api.themoviedb.org/3/search/movie?{auth_param}query={encoded_title}")
    candidate_urls.append(f"https://api.themoviedb.org/3/search/tv?{auth_param}query={encoded_title}")

    for search_url in candidate_urls:
        try:
            async with session.get(search_url, headers=headers, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    results = data.get("results", [])
                    if results:
                        item = next((r for r in results if r.get("poster_path")), results[0])
                        poster_path = item.get("poster_path")
                        backdrop_path = item.get("backdrop_path")
                        genre_ids = item.get("genre_ids", [])
                        primary_genre = genre_map.get(genre_ids[0], "Action") if genre_ids else "Action"
                        release_str = item.get("release_date") or item.get("first_air_date") or (year or "2026")

                        return {
                            "title": item.get("title") or item.get("name") or title,
                            "year": int(release_str[:4]) if len(release_str) >= 4 and release_str[:4].isdigit() else 2026,
                            "rating": round(item.get("vote_average") or 8.2, 1),
                            "genre": primary_genre,
                            "synopsis": item.get("overview") or f"Stream or download {title} in HD.",
                            "poster": f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else None,
                            "backdrop": f"https://image.tmdb.org/t/p/original{backdrop_path}" if backdrop_path else (
                                f"https://image.tmdb.org/t/p/original{poster_path}" if poster_path else None
                            )
                        }
        except Exception as e:
            print(f"[TMDB Warning] Could not fetch '{title}': {e}")
    return None


async def get_all_movies():
    if movies_col is not None:
        cursor = movies_col.find({}, {"_id": 0}).sort("id", -1).limit(2000)
        return await cursor.to_list(length=2000)
    if os.path.exists(LOCAL_DB_FILE):
        with open(LOCAL_DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


async def upsert_movie_entry(message: Message, http_session: aiohttp.ClientSession):
    """Processes a single Telegram message using name_cleaner.py and saves/updates MongoDB."""
    media = message.video or message.document
    if not media:
        return False

    filename = media.file_name or ""
    caption = message.caption or ""

    if message.document and not (media.mime_type or "").startswith("video/") and not filename.lower().endswith((".mkv", ".mp4", ".avi", ".mov", ".webm")):
        return False

    if not is_valid_movie_entry(filename, caption):
        return False

    clean_title, year = clean_movie_info(filename, caption)
    if not clean_title or clean_title == "Unknown Movie":
        return False

    file_size = format_size(media.file_size or 0)
    quality = detect_quality(filename, caption, media.file_size or 0)
    languages = detect_languages(filename, caption)
    download_url = f"{PUBLIC_DOMAIN}/download/{message.id}"

    file_entry = {
        "quality": quality,
        "size": file_size,
        "language": languages,
        "url": download_url,
        "message_id": message.id
    }

    if movies_col is not None:
        already_indexed = await movies_col.find_one({"files.message_id": message.id})
        if already_indexed:
            return False

        tmdb_info = await fetch_tmdb_details(http_session, clean_title, year)
        final_title = tmdb_info["title"] if tmdb_info else clean_title
        final_year = tmdb_info["year"] if tmdb_info else (int(year) if year and year.isdigit() else 2026)

        existing_movie = await movies_col.find_one({"title_lower": final_title.lower(), "year": final_year})
        if not existing_movie:
            existing_movie = await movies_col.find_one({"title_lower": final_title.lower()})

        if existing_movie:
            await movies_col.update_one(
                {"_id": existing_movie["_id"]},
                {
                    "$push": {"files": file_entry},
                    "$max": {"id": message.id}
                }
            )
        else:
            new_doc = {
                "id": message.id,
                "title": final_title,
                "title_lower": final_title.lower(),
                "genre": tmdb_info["genre"] if tmdb_info else "Action",
                "year": final_year,
                "rating": tmdb_info["rating"] if tmdb_info else 8.2,
                "duration": "2h 15m",
                "languages": languages,
                "downloadCount": 0,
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

    db = await get_all_movies()
    if any(f.get("message_id") == message.id for m in db for f in m.get("files", [])):
        return False

    tmdb_info = await fetch_tmdb_details(http_session, clean_title, year)
    final_title = tmdb_info["title"] if tmdb_info else clean_title
    final_year = tmdb_info["year"] if tmdb_info else (int(year) if year and year.isdigit() else 2026)
    existing = next((m for m in db if m["title"].lower() == final_title.lower()), None)

    if existing:
        existing["files"].append(file_entry)
    else:
        db.insert(0, {
            "id": message.id,
            "title": final_title,
            "genre": tmdb_info["genre"] if tmdb_info else "Action",
            "year": final_year,
            "rating": tmdb_info["rating"] if tmdb_info else 8.2,
            "duration": "2h 15m",
            "languages": languages,
            "downloadCount": 0,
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


@bot.on_message(filters.chat(DB_CHANNEL_ID) & (filters.video | filters.document))
async def auto_index_new_movie(client: Client, message: Message):
    async with aiohttp.ClientSession() as session:
        added = await upsert_movie_entry(message, session)
        if added:
            print(f"[AUTO-SYNC] Indexed new file ID {message.id}")


@bot.on_edited_message(filters.chat(DB_CHANNEL_ID) & (filters.video | filters.document))
async def auto_index_edited_movie(client: Client, message: Message):
    """Automatically indexes if an Auto-Caption bot edits a newly uploaded file."""
    async with aiohttp.ClientSession() as session:
        added = await upsert_movie_entry(message, session)
        if added:
            print(f"[AUTO-SYNC-EDIT] Indexed edited file ID {message.id}")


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


@bot.on_message(filters.command("fix_posters") & filters.private)
async def fix_existing_posters(client: Client, message: Message):
    """Cleans all dirty usernames/tags already in MongoDB using name_cleaner.py and fetches real HD posters."""
    if OWNER_ID and message.from_user.id != OWNER_ID:
        return await message.reply_text("Unauthorized: Owner only.")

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
                update_fields = {
                    "title": tmdb_info["title"] if tmdb_info else clean_title,
                    "title_lower": (tmdb_info["title"] if tmdb_info else clean_title).lower()
                }
                if tmdb_info:
                    if tmdb_info["poster"]:
                        update_fields["poster"] = tmdb_info["poster"]
                    if tmdb_info["backdrop"]:
                        update_fields["backdrop"] = tmdb_info["backdrop"]
                    update_fields["year"] = tmdb_info["year"]
                    update_fields["rating"] = tmdb_info["rating"]
                    update_fields["genre"] = tmdb_info["genre"]
                    update_fields["synopsis"] = tmdb_info["synopsis"]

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


async def handle_home(request):
    """Serves the CineVerse website (index.html) directly, or health status if missing."""
    if os.path.exists("index.html"):
        return web.FileResponse("index.html")
    return web.Response(text="CineVerse Telegram Server is Online & Active! Upload index.html to GitHub to view the website here.")


async def handle_site_config(request):
    """Serves customizable website name & labels from site_config.json."""
    if os.path.exists(SITE_CONFIG_FILE):
        with open(SITE_CONFIG_FILE, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        return web.json_response(cfg, headers={"Access-Control-Allow-Origin": "*"})
    return web.json_response({}, headers={"Access-Control-Allow-Origin": "*"})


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
        "Access-Control-Allow-Origin": "*",
        "Cache-Control": "no-cache"
    })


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
    web_app.router.add_get("/health", handle_health_check)
    web_app.router.add_get("/api/config", handle_site_config)
    web_app.router.add_get("/api/movies", handle_get_movies)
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
