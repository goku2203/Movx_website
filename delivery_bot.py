import os
import re
import json
import time
import html
import asyncio
import inspect
from pyrogram import Client, filters, enums
from pyrogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    BotCommand,
)

# ==============================================================================
# GOKUSTARK 2ND TELEGRAM BOT (FILE DELIVERY BOT)
# - Commands: ONLY /start, /help, /admin
# - Sends > 1 GB movies directly from DB Channel (0 MB Render bandwidth!)
# - Auto-deletes delivered files after 5 hours (customizable in /admin)
# - /admin is locked strictly to OWNER_ID from Render Environment Variables
# ==============================================================================

DELIVERY_BOT_TOKEN = os.environ.get("DELIVERY_BOT_TOKEN", "").strip()
DELIVERY_BOT_USERNAME_ENV = os.environ.get("DELIVERY_BOT_USERNAME", "").strip().lstrip("@")
LOCAL_DELIVERY_SETTINGS = "delivery_settings.json"
LOCAL_DELIVERY_DELETES = "delivery_deletes.json"

DEFAULT_SETTINGS = {
    "auto_delete_hours": 5,         # Default: 5 hours auto-delete
    "direct_limit_gb": 0.0,         # <= 1.0 GB direct download, > 1.0 GB via 2nd bot
    "protect_content": False,       # Toggle forward/save protection
    "show_join_btn": True,          # Show Telegram Channel button under file
    "custom_channel_url": "",       # Optional custom channel URL override
    "custom_caption": "",           # Optional custom footer under delivered files
    "custom_warning": "",           # Optional custom auto-delete warning text
    "welcome_text": (
        "🎬 <b>Welcome to GokuStark File Bot!</b>\n\n"
        "Tap any <b>Telegram</b> download button on our Website or Android App "
        "to receive large HD / 4K movie files here at full speed."
    ),
    "delivered_count": 0,
    "users": [],
}

_bot_client = None
_bot_username = DELIVERY_BOT_USERNAME_ENV
_owner_id = int(os.environ.get("OWNER_ID", "0") or 0)
_db_channel_ids = []
_settings_col = None
_deletes_col = None
_site_config_getter = None
_settings_cache = dict(DEFAULT_SETTINGS)
_delete_tasks = set()


def _make_delivery_client(api_id: int, api_hash: str, token: str) -> Client:
    """Creates Pyrogram client for the 2nd delivery bot."""
    kwargs = {"api_id": api_id, "api_hash": api_hash, "bot_token": token}
    sig = inspect.signature(Client.__init__)
    if "workers" in sig.parameters:
        kwargs["workers"] = 8
    return Client("gokustark_delivery_bot", **kwargs)


def _is_owner(uid: int) -> bool:
    """Checks if user matches OWNER_ID configured in Render Environment Variables."""
    env_owner = int(os.environ.get("OWNER_ID", "0") or 0)
    owner = _owner_id or env_owner
    return bool(owner and uid == owner)


async def load_delivery_settings() -> dict:
    """Loads custom settings from MongoDB or local JSON fallback."""
    global _settings_cache
    data = dict(DEFAULT_SETTINGS)
    try:
        if _settings_col is not None:
            doc = await _settings_col.find_one({"_id": "delivery_bot"})
            if doc and isinstance(doc.get("config"), dict):
                data.update(doc["config"])
        elif os.path.exists(LOCAL_DELIVERY_SETTINGS):
            with open(LOCAL_DELIVERY_SETTINGS, "r", encoding="utf-8") as f:
                data.update(json.load(f))
    except Exception as e:
        print(f"[DELIVERY-BOT Settings Load Warning] {e}")
    _settings_cache = data
    return _settings_cache


async def save_delivery_settings():
    """Persists custom settings to MongoDB or local JSON fallback."""
    try:
        if _settings_col is not None:
            await _settings_col.update_one(
                {"_id": "delivery_bot"},
                {"$set": {"config": _settings_cache}},
                upsert=True,
            )
        else:
            with open(LOCAL_DELIVERY_SETTINGS, "w", encoding="utf-8") as f:
                json.dump(_settings_cache, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[DELIVERY-BOT Settings Save Warning] {e}")


def get_public_config() -> dict:
    """Exposed in /api/config so mobile.html & pc.html auto-adapt without editing HTML."""
    return {
        "deliveryBotUsername": _bot_username or "",
        "directLimitGb": float(_settings_cache.get("direct_limit_gb", 0.0)),
        "autoDeleteHours": float(_settings_cache.get("auto_delete_hours", 5)),
    }


# ----------------------------- Persistent Auto-Delete Queue -----------------------------
async def _record_pending_delete(chat_id: int, msg_ids: list, delete_at: int):
    rec = {"chat_id": chat_id, "msg_ids": msg_ids, "delete_at": delete_at}
    try:
        if _deletes_col is not None:
            await _deletes_col.insert_one(dict(rec))
        else:
            items = []
            if os.path.exists(LOCAL_DELIVERY_DELETES):
                with open(LOCAL_DELIVERY_DELETES, "r", encoding="utf-8") as f:
                    items = json.load(f)
            items.append(rec)
            with open(LOCAL_DELIVERY_DELETES, "w", encoding="utf-8") as f:
                json.dump(items[-500:], f)
    except Exception:
        pass


async def _remove_pending_delete(chat_id: int, delete_at: int):
    try:
        if _deletes_col is not None:
            await _deletes_col.delete_many({"chat_id": chat_id, "delete_at": delete_at})
        elif os.path.exists(LOCAL_DELIVERY_DELETES):
            with open(LOCAL_DELIVERY_DELETES, "r", encoding="utf-8") as f:
                items = json.load(f)
            items = [x for x in items if not (x.get("chat_id") == chat_id and x.get("delete_at") == delete_at)]
            with open(LOCAL_DELIVERY_DELETES, "w", encoding="utf-8") as f:
                json.dump(items, f)
    except Exception:
        pass


def _schedule_delete(chat_id: int, msg_ids: list, delete_at: int):
    async def _runner():
        delay = max(1, delete_at - int(time.time()))
        await asyncio.sleep(delay)
        if _bot_client is not None:
            try:
                await _bot_client.delete_messages(chat_id, msg_ids)
            except Exception:
                pass
        await _remove_pending_delete(chat_id, delete_at)

    task = asyncio.create_task(_runner())
    _delete_tasks.add(task)
    task.add_done_callback(_delete_tasks.discard)


async def _resume_pending_deletes():
    """Resumes any pending 5-hour auto-deletes after a Render restart."""
    items = []
    try:
        if _deletes_col is not None:
            items = await _deletes_col.find({}).to_list(length=500)
        elif os.path.exists(LOCAL_DELIVERY_DELETES):
            with open(LOCAL_DELIVERY_DELETES, "r", encoding="utf-8") as f:
                items = json.load(f)
    except Exception:
        items = []
    for rec in items:
        cid = rec.get("chat_id")
        mids = rec.get("msg_ids") or []
        dat = int(rec.get("delete_at", 0))
        if cid and mids:
            _schedule_delete(cid, mids, dat)


# ----------------------------- Helper UI Builders -----------------------------
def _fmt_hours(h) -> str:
    h = float(h or 0)
    if h <= 0:
        return "OFF"
    return f"{int(h)} hour{'s' if h != 1 else ''}" if h.is_integer() else f"{h:.1f} hours"


def _admin_text() -> str:
    s = _settings_cache
    h = _fmt_hours(s.get("auto_delete_hours", 5))
    lim = float(s.get("direct_limit_gb", 1.0))
    lim_txt = f"{lim:.1f} GB" if lim > 0 else "0 GB (All Telegram)"
    prot = "ON 🔒" if s.get("protect_content") else "OFF 🔓"
    join_b = "ON ✅" if s.get("show_join_btn", True) else "OFF ❌"
    cap = html.escape((s.get("custom_caption") or "")[:60] or "Default (Original)")
    ch_url = html.escape(s.get("custom_channel_url") or "From site_config.json")
    return (
        "⚙️ <b>GokuStark 2nd Bot — Admin Custom Settings</b>\n\n"
        f"🤖 Bot: <code>@{html.escape(_bot_username or 'unknown')}</code>\n"
        f"👥 Total Users: <b>{len(s.get('users') or [])}</b>\n"
        f"📦 Files Delivered: <b>{int(s.get('delivered_count', 0))}</b>\n"
        f"⏳ Pending Auto-Deletes: <b>{len(_delete_tasks)}</b>\n\n"
        f"⏱ <b>Auto-Delete Timer:</b> {h}\n"
        f"📏 <b>Direct Download Limit:</b> {lim_txt}\n"
        f"🔒 <b>Forward Protection:</b> {prot}\n"
        f"📢 <b>Channel Join Button:</b> {join_b}\n"
        f"🔗 <b>Join URL:</b> {ch_url}\n"
        f"📝 <b>Custom Caption:</b> {cap}\n\n"
        "<b>Custom Commands (Owner Only):</b>\n"
        "• <code>/admin delete 5</code> — Set auto-delete hours (0 = OFF)\n"
        "• <code>/admin limit 1.0</code> — Set direct GB limit (0 = All TG)\n"
        "• <code>/admin caption Your text</code> — Custom file caption (or <code>off</code>)\n"
        "• <code>/admin welcome Your text</code> — Custom /start welcome (or <code>reset</code>)\n"
        "• <code>/admin warning Your text</code> — Custom delete warning (or <code>reset</code>)\n"
        "• <code>/admin channel https://t.me/...</code> — Custom join URL (or <code>reset</code>)\n"
        "• <code>/admin broadcast Your message</code> — Send notice to all bot users"
    )


def _admin_keyboard() -> InlineKeyboardMarkup:
    s = _settings_cache
    h = s.get("auto_delete_hours", 5)
    lim = float(s.get("direct_limit_gb", 1.0))
    prot = "ON" if s.get("protect_content") else "OFF"
    join_b = "ON" if s.get("show_join_btn", True) else "OFF"
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"⏱ Auto-Delete: {h}h" if h else "⏱ Auto-Delete: OFF", callback_data="dbot_cycle_del"),
            InlineKeyboardButton(f"📏 Limit: {lim:.1f} GB" if lim > 0 else "📏 All Telegram", callback_data="dbot_cycle_lim"),
        ],
        [
            InlineKeyboardButton(f"🔒 Protect: {prot}", callback_data="dbot_toggle_prot"),
            InlineKeyboardButton(f"📢 Join Btn: {join_b}", callback_data="dbot_toggle_join"),
        ],
        [
            InlineKeyboardButton("♻️ Reset Defaults", callback_data="dbot_reset"),
            InlineKeyboardButton("🔄 Refresh Stats", callback_data="dbot_refresh"),
        ],
    ])


async def _get_join_button():
    if not _settings_cache.get("show_join_btn", True):
        return None
    url = str(_settings_cache.get("custom_channel_url") or "").strip()
    if not url:
        try:
            if _site_config_getter:
                cfg = await _site_config_getter()
                url = str(cfg.get("telegramChannelUrl") or "").strip()
        except Exception:
            pass
    if url and url.startswith(("http://", "https://", "tg://")):
        return InlineKeyboardMarkup([[InlineKeyboardButton("📢 Join GokuStark Channel", url=url)]])
    return None


def _parse_dl_payload(payload: str):
    """
    Parses deep-link payloads safely:
      - dl_-1003862770726_12345  -> (-1003862770726, 12345)
      - dl_1003862770726_12345   -> (-1003862770726, 12345)
      - dl_12345                 -> (DB_CHANNEL_IDS[0], 12345)
    """
    p = (payload or "").strip()
    m = re.fullmatch(r"dl_(-?\d+)_(\d+)", p)
    if m:
        cid = int(m.group(1))
        mid = int(m.group(2))
        if cid > 0 and str(cid).startswith("100"):
            cid = -cid
        return cid, mid
    m2 = re.fullmatch(r"dl_(\d+)", p)
    if m2:
        cid = _db_channel_ids[0] if _db_channel_ids else 0
        return cid, int(m2.group(1))
    return None, None


def _register_handlers(app: Client):
    def _track_user(uid: int):
        users = _settings_cache.setdefault("users", [])
        if uid and uid not in users:
            users.append(uid)
            asyncio.create_task(save_delivery_settings())

    # 1) /start (Welcome + Deep-link movie file delivery)
    @app.on_message(filters.command("start") & filters.private)
    async def cmd_start(client: Client, message: Message):
        uid = message.from_user.id if message.from_user else 0
        _track_user(uid)

        payload = message.command[1].strip() if len(message.command) > 1 else ""
        if payload.startswith("dl_"):
            src_chat, src_msg = _parse_dl_payload(payload)
            if not src_chat or not src_msg:
                return await message.reply_text("❌ Invalid download link. Please try again from the website.")

            if _db_channel_ids and src_chat not in _db_channel_ids:
                return await message.reply_text("❌ Unauthorized file source.")

            try:
                markup = await _get_join_button()
                custom_cap = (_settings_cache.get("custom_caption") or "").strip()
                copy_kwargs = {
                    "chat_id": message.chat.id,
                    "from_chat_id": src_chat,
                    "message_id": src_msg,
                    "protect_content": bool(_settings_cache.get("protect_content", False)),
                }
                if markup:
                    copy_kwargs["reply_markup"] = markup
                if custom_cap:
                    copy_kwargs["caption"] = custom_cap
                    copy_kwargs["parse_mode"] = enums.ParseMode.HTML

                try:
                    sent_file = await client.copy_message(**copy_kwargs)
                except Exception:
                    try:
                        await client.get_chat(src_chat)
                    except Exception:
                        pass
                    sent_file = await client.copy_message(**copy_kwargs)

                _settings_cache["delivered_count"] = int(_settings_cache.get("delivered_count", 0)) + 1
                asyncio.create_task(save_delivery_settings())

                hours = float(_settings_cache.get("auto_delete_hours", 5))
                if hours > 0:
                    custom_warn = (_settings_cache.get("custom_warning") or "").strip()
                    warn_text = custom_warn.replace("{hours}", _fmt_hours(hours)) if custom_warn else (
                        f"⏳ <b>Auto-Delete Notice:</b>\n"
                        f"This movie file will be automatically deleted in <b>{_fmt_hours(hours)}</b>.\n"
                        "Please download it now or forward it to your <b>Saved Messages</b>!"
                    )
                    warn_msg = await message.reply_text(
                        warn_text,
                        parse_mode=enums.ParseMode.HTML,
                        quote=True,
                    )
                    delete_at = int(time.time() + hours * 3600)
                    msg_ids = [sent_file.id, warn_msg.id]
                    await _record_pending_delete(message.chat.id, msg_ids, delete_at)
                    _schedule_delete(message.chat.id, msg_ids, delete_at)
                return
            except Exception as e:
                print(f"[DELIVERY-BOT Send Error] chat={src_chat} msg={src_msg}: {e}")
                return await message.reply_text(
                    "⚠️ Could not fetch this file right now. Please make sure the 2nd bot is an Admin in the DB channel and try again."
                )

        # Normal /start welcome
        hours = float(_settings_cache.get("auto_delete_hours", 5))
        welcome = _settings_cache.get("welcome_text") or DEFAULT_SETTINGS["welcome_text"]
        if hours > 0:
            welcome += f"\n\n⏳ <i>Note: Delivered files auto-delete after {_fmt_hours(hours)}.</i>"
        markup = await _get_join_button()
        await message.reply_text(
            welcome,
            parse_mode=enums.ParseMode.HTML,
            reply_markup=markup,
            disable_web_page_preview=True,
        )

    # 2) /help
    @app.on_message(filters.command("help") & filters.private)
    async def cmd_help(client: Client, message: Message):
        lim = float(_settings_cache.get("direct_limit_gb", 0.0))
        hours = float(_settings_cache.get("auto_delete_hours", 5))
        lim_txt = f"{lim:.1f} GB" if lim > 0 else "all sizes"
        del_txt = _fmt_hours(hours) if hours > 0 else "disabled"
        text = (
            "❓ <b>GokuStark File Bot — Help</b>\n\n"
            f"• Movies up to <b>{lim_txt}</b> download directly in your browser.\n"
            f"• Larger movies (<b>&gt; {lim_txt}</b>) open directly in this bot for fast unlimited downloads.\n"
            f"• ⏳ Auto-Delete timer: <b>{del_txt}</b> (forward files to Saved Messages to keep them).\n\n"
            "<b>Commands:</b>\n"
            "/start — Start the bot\n"
            "/help — Show this help guide\n"
            "/admin — Owner custom settings panel"
        )
        await message.reply_text(text, parse_mode=enums.ParseMode.HTML)

    # 3) /admin (Owner-only custom settings — uses Render OWNER_ID)
    @app.on_message(filters.command("admin") & filters.private)
    async def cmd_admin(client: Client, message: Message):
        uid = message.from_user.id if message.from_user else 0
        if not _is_owner(uid):
            return await message.reply_text("🔒 Unauthorized: Admin only command.")

        if len(message.command) >= 3:
            sub = message.command[1].lower()
            val = message.text.split(None, 2)[2].strip()

            if sub == "caption":
                _settings_cache["custom_caption"] = "" if val.lower() in ("off", "reset", "none") else val
                await save_delivery_settings()
                return await message.reply_text("✅ Custom caption updated! Send /admin to view.")

            if sub == "welcome":
                _settings_cache["welcome_text"] = DEFAULT_SETTINGS["welcome_text"] if val.lower() == "reset" else val
                await save_delivery_settings()
                return await message.reply_text("✅ Welcome message updated! Send /admin to view.")

            if sub == "warning":
                _settings_cache["custom_warning"] = "" if val.lower() in ("off", "reset", "none") else val
                await save_delivery_settings()
                return await message.reply_text("✅ Auto-delete warning message updated! Send /admin to view.")

            if sub == "channel":
                if val.lower() in ("off", "reset", "none"):
                    _settings_cache["custom_channel_url"] = ""
                elif val.startswith(("http://", "https://", "tg://")):
                    _settings_cache["custom_channel_url"] = val
                else:
                    return await message.reply_text("Usage: /admin channel https://t.me/your_channel (or reset)")
                await save_delivery_settings()
                return await message.reply_text("✅ Custom channel link updated! Send /admin to view.")

            if sub == "delete":
                try:
                    hrs = max(0.0, min(float(val), 168.0))
                    _settings_cache["auto_delete_hours"] = int(hrs) if hrs.is_integer() else hrs
                    await save_delivery_settings()
                    return await message.reply_text(f"✅ Auto-delete timer set to {_fmt_hours(_settings_cache['auto_delete_hours'])}!")
                except ValueError:
                    return await message.reply_text("Usage: /admin delete <hours>  (e.g. /admin delete 5 or 0 for OFF)")

            if sub == "limit":
                try:
                    gb = max(0.0, min(float(val), 10.0))
                    _settings_cache["direct_limit_gb"] = round(gb, 2)
                    await save_delivery_settings()
                    return await message.reply_text(
                        f"✅ Direct download limit set to {gb:.1f} GB!" if gb > 0 else "✅ Mode set to All Telegram (0 GB direct)!"
                    )
                except ValueError:
                    return await message.reply_text("Usage: /admin limit <gb>  (e.g. /admin limit 1.0 or 0)")

            if sub == "broadcast":
                users = list(_settings_cache.get("users") or [])
                if not users:
                    return await message.reply_text("No bot users to broadcast yet.")
                status_msg = await message.reply_text(f"📣 Broadcasting to {len(users)} users...")
                ok = fail = 0
                for target_uid in users:
                    try:
                        await client.send_message(target_uid, val, parse_mode=enums.ParseMode.HTML)
                        ok += 1
                    except Exception:
                        fail += 1
                    await asyncio.sleep(0.06)
                return await status_msg.edit_text(f"✅ Broadcast complete!\nSent: <b>{ok}</b> • Failed: <b>{fail}</b>", parse_mode=enums.ParseMode.HTML)

        await message.reply_text(
            _admin_text(),
            parse_mode=enums.ParseMode.HTML,
            reply_markup=_admin_keyboard(),
        )

    @app.on_callback_query(filters.regex(r"^dbot_"))
    async def on_admin_callback(client: Client, cb: CallbackQuery):
        uid = cb.from_user.id if cb.from_user else 0
        if not _is_owner(uid):
            return await cb.answer("Admin only!", show_alert=True)

        action = cb.data
        if action == "dbot_cycle_del":
            opts = [1, 3, 5, 12, 24, 0]
            cur = _settings_cache.get("auto_delete_hours", 5)
            nxt = opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else 5
            _settings_cache["auto_delete_hours"] = nxt
            await save_delivery_settings()
            await cb.answer(f"Auto-Delete: {_fmt_hours(nxt)}")
        elif action == "dbot_cycle_lim":
            opts = [0.5, 1.0, 1.5, 2.0, 0.0]
            cur = float(_settings_cache.get("direct_limit_gb", 0.0))
            nxt = opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else 1.0
            _settings_cache["direct_limit_gb"] = nxt
            await save_delivery_settings()
            await cb.answer(f"Direct Limit: {nxt:.1f} GB" if nxt > 0 else "Mode: All Telegram")
        elif action == "dbot_toggle_prot":
            _settings_cache["protect_content"] = not bool(_settings_cache.get("protect_content", False))
            await save_delivery_settings()
            await cb.answer(f"Protect Content: {'ON' if _settings_cache['protect_content'] else 'OFF'}")
        elif action == "dbot_toggle_join":
            _settings_cache["show_join_btn"] = not bool(_settings_cache.get("show_join_btn", True))
            await save_delivery_settings()
            await cb.answer(f"Join Button: {'ON' if _settings_cache['show_join_btn'] else 'OFF'}")
        elif action == "dbot_reset":
            keep_users = _settings_cache.get("users", [])
            keep_count = _settings_cache.get("delivered_count", 0)
            _settings_cache.clear()
            _settings_cache.update(DEFAULT_SETTINGS)
            _settings_cache["users"] = keep_users
            _settings_cache["delivered_count"] = keep_count
            await save_delivery_settings()
            await cb.answer("Settings reset to defaults (5h delete, 1.0 GB limit)!")
        else:
            await cb.answer("Stats refreshed!")

        try:
            await cb.message.edit_text(
                _admin_text(),
                parse_mode=enums.ParseMode.HTML,
                reply_markup=_admin_keyboard(),
            )
        except Exception:
            pass


async def start_delivery_bot(
    api_id: int,
    api_hash: str,
    owner_id: int,
    db_channel_ids: list,
    settings_col=None,
    deletes_col=None,
    site_config_getter=None,
):
    """Starts the 2nd Telegram Bot alongside bot_server.py if DELIVERY_BOT_TOKEN is set."""
    global _bot_client, _bot_username, _owner_id, _db_channel_ids, _settings_col, _deletes_col, _site_config_getter

    _owner_id = owner_id or int(os.environ.get("OWNER_ID", "0") or 0)
    _db_channel_ids = list(db_channel_ids or [])
    _settings_col = settings_col
    _deletes_col = deletes_col
    _site_config_getter = site_config_getter

    await load_delivery_settings()

    if not DELIVERY_BOT_TOKEN:
        print("[DELIVERY-BOT] DELIVERY_BOT_TOKEN not set — running without 2nd file bot.")
        return None

    _bot_client = _make_delivery_client(api_id, api_hash, DELIVERY_BOT_TOKEN)
    _register_handlers(_bot_client)
    await _bot_client.start()

    try:
        me = await _bot_client.get_me()
        if me and me.username:
            _bot_username = me.username
        print(f"[DELIVERY-BOT] Started as @{_bot_username}!")
    except Exception as e:
        print(f"[DELIVERY-BOT] Started (username lookup warning: {e})")

    # Register ONLY the 3 commands in Telegram menu
    try:
        await _bot_client.set_bot_commands([
            BotCommand("start", "Start GokuStark File Bot"),
            BotCommand("help", "How to download movies"),
            BotCommand("admin", "Owner custom settings"),
        ])
    except Exception:
        pass

    # Warm up DB channels so copy_message works immediately
    for cid in _db_channel_ids:
        try:
            await _bot_client.get_chat(cid)
        except Exception as e:
            print(f"[DELIVERY-BOT Channel Warning] {cid}: {e}")

    await _resume_pending_deletes()
    return _bot_client
