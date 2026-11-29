"""
Erebus ScrpXgrpS  -  Group Scraper / Adder
Brand Erebus | Dev @Noxmirage

.env
    BOT_TOKEN=123:abc
    API_ID=123456
    API_HASH=abcdef...
    OWNER_ID=123456789
    USE_CUSTOM_EMOJI=1
    DB_DIR=data
    SCRAPE_LIMIT=10000
    DAILY_ADD_LIMIT=200
    GAP_MIN=3.5
    GAP_MAX=7.0
    KEEP_ALIVE=1
"""
import asyncio
import html
import io
import logging
import os
import random
import re
import sqlite3
import time
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Thread
from typing import Optional
from urllib.parse import quote

from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F, BaseMiddleware
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    BotCommand, BotCommandScopeDefault, BufferedInputFile,
)

from telethon import TelegramClient, functions, types
from telethon.sessions import StringSession
from telethon.errors import (
    SessionPasswordNeededError, PhoneCodeInvalidError, PhoneCodeExpiredError,
    FloodWaitError, AuthKeyUnregisteredError, ChatAdminRequiredError,
    ChannelPrivateError, InviteHashExpiredError, InviteHashInvalidError,
    UsernameInvalidError, UsernameNotOccupiedError, UserAlreadyParticipantError,
    UserPrivacyRestrictedError, UserNotMutualContactError, UsersTooMuchError,
    UserChannelsTooMuchError, UserKickedError, UserIsBotError,
    ChatWriteForbiddenError, InputUserDeactivatedError, PeerFloodError,
)

# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
API_ID = int(os.getenv("API_ID", "0") or 0)
API_HASH = os.getenv("API_HASH", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)
USE_CUSTOM_EMOJI = os.getenv("USE_CUSTOM_EMOJI", "1") == "1"
DB_DIR = Path(os.getenv("DB_DIR", "data"))
SCRAPE_LIMIT = int(os.getenv("SCRAPE_LIMIT", "10000"))
DAILY_ADD_LIMIT = int(os.getenv("DAILY_ADD_LIMIT", "200"))
GAP_MIN = float(os.getenv("GAP_MIN", "50.0"))
GAP_MAX = float(os.getenv("GAP_MAX", "60.0"))

FREE_SCRAPE_DAY = 100
FREE_SCANS = 1
PREM_SCANS = 3
FREE_CYCLE = 3.0
PREM_CYCLE = 1.0

PREMIUM_PRICE = 99
PREMIUM_DAYS = 7
UPI_ID = "ahmadammar@fam"
UPI_NAME = "Erebus ScrpXgrpS"

DEV_HANDLE = "@Noxmirage"
IST = timezone(timedelta(hours=5, minutes=30))
STARTED_AT = time.time()

if not BOT_TOKEN:
    raise RuntimeError("Set BOT_TOKEN")
if not API_ID or not API_HASH:
    raise RuntimeError("Set API_ID and API_HASH (my.telegram.org)")

DB_DIR.mkdir(parents=True, exist_ok=True)
(DB_DIR / "users").mkdir(parents=True, exist_ok=True)
MAIN_DB = DB_DIR / "main.sqlite3"

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", force=True)
for noisy in ("telethon", "telethon.client.updates", "telethon.network.mtprotosender",
              "telethon.extensions.messagepacker", "werkzeug"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())

BOT_ID = 0
BOT_USERNAME = ""

CLIENTS: dict[int, TelegramClient] = {}
PENDING: dict[int, dict] = {}
SCANS: dict[int, list] = {}
SCAN_SEQ = 0
JOBS: dict[int, dict] = {}
PANELS: dict[int, Message] = {}
PEERS: dict[tuple, tuple] = {}
PAY_LOCK: dict[int, float] = {}


# ----------------------------------------------------------------------------
# Web: health + glass landing page
# ----------------------------------------------------------------------------
PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Erebus · ScrpXgrpS</title>
<style>
:root{
  --bg:#07070c; --ink:#f4f4f8; --dim:#9a9aae; --line:rgba(255,255,255,.09);
  --glass:rgba(255,255,255,.045); --accent:#8b7bff; --accent2:#39e6c4; --warn:#ff6b8a;
}
*{box-sizing:border-box;margin:0;padding:0}
html,body{min-height:100%}
body{
  background:var(--bg); color:var(--ink); font-family:ui-sans-serif,system-ui,"Segoe UI",Inter,sans-serif;
  -webkit-font-smoothing:antialiased; overflow-x:hidden; display:flex; flex-direction:column;
}
.mesh{position:fixed;inset:-20%;z-index:-1;filter:blur(90px);opacity:.55;pointer-events:none}
.blob{position:absolute;border-radius:50%;mix-blend-mode:screen;animation:drift 26s ease-in-out infinite}
.b1{width:46vw;height:46vw;background:#4b3cff;top:2%;left:6%}
.b2{width:38vw;height:38vw;background:#12b98f;top:38%;right:4%;animation-delay:-9s}
.b3{width:34vw;height:34vw;background:#b13bff;bottom:-6%;left:32%;animation-delay:-17s}
@keyframes drift{0%,100%{transform:translate3d(0,0,0) scale(1)}
50%{transform:translate3d(4vw,-5vh,0) scale(1.16)}}
.grid{position:fixed;inset:0;z-index:-1;opacity:.35;
  background-image:linear-gradient(var(--line) 1px,transparent 1px),linear-gradient(90deg,var(--line) 1px,transparent 1px);
  background-size:64px 64px;mask-image:radial-gradient(ellipse at 50% 0%,#000 20%,transparent 78%)}
main{width:min(1080px,92vw);margin:0 auto;padding:clamp(28px,7vh,88px) 0 64px;flex:1}
.reveal{opacity:0;transform:translateY(16px);animation:up .9s cubic-bezier(.16,.84,.3,1) forwards}
.d1{animation-delay:.05s}.d2{animation-delay:.14s}.d3{animation-delay:.23s}.d4{animation-delay:.32s}.d5{animation-delay:.41s}
@keyframes up{to{opacity:1;transform:none}}
.tag{display:inline-flex;align-items:center;gap:8px;font-size:12px;letter-spacing:.22em;text-transform:uppercase;
  color:var(--dim);border:1px solid var(--line);background:var(--glass);backdrop-filter:blur(14px);
  padding:8px 14px;border-radius:999px}
.dot{width:7px;height:7px;border-radius:50%;background:var(--accent2);box-shadow:0 0 12px var(--accent2);animation:pulse 2.4s infinite}
@keyframes pulse{50%{opacity:.35}}
h1{font-size:clamp(46px,9.4vw,104px);line-height:.92;letter-spacing:-.045em;font-weight:800;margin:22px 0 0}
h1 span{background:linear-gradient(96deg,#fff 8%,var(--accent) 48%,var(--accent2) 96%);
  -webkit-background-clip:text;background-clip:text;color:transparent}
.sub{margin-top:18px;font-size:clamp(15px,1.9vw,19px);color:var(--dim);max-width:56ch;line-height:1.65}
.cta{display:flex;flex-wrap:wrap;gap:12px;margin-top:34px}
.btn{display:inline-flex;align-items:center;gap:10px;padding:15px 26px;border-radius:14px;font-weight:650;
  font-size:15px;text-decoration:none;transition:transform .22s,box-shadow .22s,background .22s;border:1px solid transparent}
.btn:hover{transform:translateY(-2px)}
.pri{background:linear-gradient(120deg,var(--accent),#5f7bff 55%,var(--accent2));color:#080810;
  box-shadow:0 14px 44px -14px rgba(139,123,255,.75)}
.gho{background:var(--glass);border-color:var(--line);color:var(--ink);backdrop-filter:blur(14px)}
.gho:hover{background:rgba(255,255,255,.09)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(152px,1fr));gap:14px;margin-top:46px}
.tile{background:var(--glass);border:1px solid var(--line);border-radius:18px;padding:20px;
  backdrop-filter:blur(18px);position:relative;overflow:hidden}
.tile::after{content:"";position:absolute;inset:0;border-radius:inherit;
  background:linear-gradient(160deg,rgba(255,255,255,.1),transparent 46%);pointer-events:none}
.tile b{display:block;font-size:clamp(26px,4vw,34px);letter-spacing:-.03em;font-variant-numeric:tabular-nums}
.tile span{display:block;margin-top:5px;font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--dim)}
.panel{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px;margin-top:14px}
.card{background:var(--glass);border:1px solid var(--line);border-radius:20px;padding:24px;backdrop-filter:blur(18px)}
.card h3{font-size:14px;letter-spacing:.13em;text-transform:uppercase;color:var(--dim);font-weight:600}
.card p{margin-top:12px;color:#cfcfe0;line-height:1.68;font-size:14.5px}
.card em{color:var(--accent2);font-style:normal}
footer{border-top:1px solid var(--line);margin-top:52px;padding:26px 0 40px;
  display:flex;flex-wrap:wrap;gap:12px;justify-content:space-between;font-size:13px;color:var(--dim)}
footer a{color:var(--ink);text-decoration:none;border-bottom:1px solid var(--line);transition:border-color .2s,color .2s}
footer a:hover{color:var(--accent2);border-color:var(--accent2)}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}.reveal{opacity:1;transform:none}}
</style>
</head>
<body>
<div class="mesh"><i class="blob b1"></i><i class="blob b2"></i><i class="blob b3"></i></div>
<div class="grid"></div>
<main>
  <div class="tag reveal d1"><i class="dot"></i> Systems online</div>
  <h1 class="reveal d2"><span>EREBUS</span><br>SCRPXGRPS</h1>
  <p class="sub reveal d3">Pull member lists out of any group your account can see, then push them
    into a group you control. Your own session does the work, so the bot never touches Telegram's limits
    with a shared account.</p>
  <div class="cta reveal d4">
    <a class="btn pri" href="https://t.me/__BOT__">Open the bot →</a>
    <a class="btn gho" href="https://t.me/__BOT__?startgroup=true">Add to a group</a>
    <a class="btn gho" href="https://t.me/__DEV_RAW__">Developer</a>
  </div>
  <div class="tiles reveal d5">
    <div class="tile"><b id="s-users">—</b><span>Users</span></div>
    <div class="tile"><b id="s-sessions">—</b><span>Linked</span></div>
    <div class="tile"><b id="s-premium">—</b><span>Premium</span></div>
    <div class="tile"><b id="s-leads">—</b><span>Members</span></div>
    <div class="tile"><b id="s-adds">—</b><span>Adds today</span></div>
    <div class="tile"><b id="s-up">—</b><span>Uptime</span></div>
  </div>
  <div class="panel reveal d5">
    <div class="card"><h3>Scrape</h3><p>Member list first. If an admin hides it, the bot falls back to
      reading who actually posted. <em>100 members a day on free, unlimited on premium.</em></p></div>
    <div class="card"><h3>Add</h3><p>Your account invites at a human pace into a group where it holds
      Add Users. Stops on flood, resumes where it left off.</p></div>
    <div class="card"><h3>Premium</h3><p>99 Rs a week. Unlimited scrapes, three groups at once, faster
      cycles. Pay by UPI, send the screenshot, get approved.</p></div>
  </div>
  <footer>
    <span>Brand <strong>Erebus</strong> · ScrpXgrpS</span>
    <span>Built by <a href="https://t.me/__DEV_RAW__">__DEV__</a></span>
  </footer>
</main>
<script>
const ids=["users","sessions","premium","leads","adds","up"];
function hms(s){s=Math.floor(s);const h=Math.floor(s/3600),m=Math.floor(s%3600/60);
return h?`${h}h ${m}m`:`${m}m`;}
async function tick(){
  try{
    const r=await fetch("/stats",{cache:"no-store"}); const d=await r.json();
    for(const k of ids){const el=document.getElementById("s-"+k);
      if(el) el.textContent = k==="up" ? hms(d.uptime) : (d[k]??0).toLocaleString();}
  }catch(e){}
}
tick(); setInterval(tick,5000);
</script>
</body></html>"""


def keep_alive():
    if os.getenv("KEEP_ALIVE", "1") != "1":
        return
    try:
        from flask import Flask, Response, jsonify
    except ImportError:
        logging.warning("flask missing, web off")
        return
    app = Flask(__name__)
    app.logger.setLevel(logging.WARNING)

    @app.route("/")
    def index():
        body = (PAGE.replace("__BOT__", BOT_USERNAME or "veniceai")
                   .replace("__DEV_RAW__", DEV_HANDLE.lstrip("@"))
                   .replace("__DEV__", DEV_HANDLE))
        return Response(body, mimetype="text/html")

    @app.route("/health")
    def health():
        return "OK", 200

    @app.route("/stats")
    def stats():
        try:
            with mdb() as c:
                users = c.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
                sess = c.execute("SELECT COUNT(*) c FROM sessions").fetchone()["c"]
                prem = c.execute("SELECT COUNT(*) c FROM users WHERE premium_until>?",
                                 (time.time(),)).fetchone()["c"]
                today = time.strftime("%Y-%m-%d")
                adds = c.execute("SELECT COALESCE(SUM(adds_today),0) s FROM users WHERE adds_date=?",
                                 (today,)).fetchone()["s"]
            leads = 0
            for f in (DB_DIR / "users").glob("*.sqlite3"):
                try:
                    cc = sqlite3.connect(f)
                    leads += cc.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
                    cc.close()
                except Exception:
                    pass
            return jsonify(users=users, sessions=sess, premium=prem, leads=leads, adds=adds,
                           uptime=time.time() - STARTED_AT)
        except Exception as e:
            return jsonify(error=str(e)), 500

    def run():
        app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")), threaded=True,
                use_reloader=False)

    Thread(target=run, daemon=True).start()


# ----------------------------------------------------------------------------
# Type kit
# ----------------------------------------------------------------------------
_SMALL_CAPS = str.maketrans("abcdefghijklmnopqrstuvwxyz", "ᴀʙᴄᴅᴇғɢʜɪᴊᴋʟᴍɴᴏᴘǫʀsᴛᴜᴠᴡxʏᴢ")


def sc(text):
    def word(w):
        if any(c.isdigit() or c in "@/₹_<>&+-" for c in w) or (w.isupper() and len(w) > 1):
            return w
        m = re.search(r"[A-Za-z]", w)
        if not m:
            return w
        i = m.end()
        return w[:i - 1] + w[i - 1].upper() + w[i:].translate(_SMALL_CAPS)
    return "".join(p if p.isspace() else word(p) for p in re.split(r"(\s+)", text))


EMOJI = {
    "bolt": "⚡", "ok": "✅", "err": "❌", "warn": "⚠️", "time": "⏱", "group": "👥",
    "stats": "📊", "ghost": "👻", "pin": "📝", "spin": "🌀", "wait": "⏳", "dot": "🔹",
    "dot2": "🔸", "lock": "🔒", "bell": "🔔", "link": "🔗", "crown": "👑", "dev": "👨‍💻",
    "plus": "➕", "info": "ℹ️", "home": "🏠", "phone": "📱", "key": "🔑", "target": "🎯",
    "stop": "⏹", "list": "📋", "rocket": "🚀", "shield": "🛡️", "door": "🚪", "wave": "👋",
    "save": "💾", "down": "📥", "filter": "🧪", "trash": "🗑", "send": "📤", "pause": "⏸",
    "play": "▶️", "eye": "👁", "check": "☑️", "box": "📦", "user": "👤", "title": "✨",
    "star": "⭐", "logout": "↩️", "search": "🔍", "cash": "💳", "qr": "🧾", "gift": "🎁",
}
EMOJI_IDS = {}
if USE_CUSTOM_EMOJI:
    EMOJI_IDS.update({
        "bolt": "5224607267797606837", "ok": "5206607081334906820", "err": "5210952531676504517",
        "time": "5440621591387980068", "bell": "5458603043203327669", "group": "5332724926216428039",
        "stats": "5231200819986047254", "lock": "5296369303661067030", "ghost": "5431609822288033666",
        "pin": "5397782960512444700", "spin": "5375338737028841420", "warn": "4915853119839011973",
        "wait": "5039579582764680065", "user": "6237927637906364256", "dot": "5039753786638205957",
        "link": "5271604874419647061", "title": "5424972470023104089", "crown": "5438496463044752972",
        "target": "5397782960512444700", "down": "5206607081334906820", "phone": "6237927637906364256",
        "key": "5296369303661067030", "list": "5231200819986047254",
    })

MSG_EMOJI_OK = False
BTN_ICON_OK = False


def E(name):
    fb = EMOJI.get(name, "•")
    cid = EMOJI_IDS.get(name) if MSG_EMOJI_OK else None
    return f'<tg-emoji emoji-id="{cid}">{fb}</tg-emoji>' if cid else fb


_F = InlineKeyboardButton.model_fields
HAS_ICON = "icon_custom_emoji_id" in _F
HAS_STYLE = "style" in _F


def btn(text, emoji=None, style=None, **kw):
    label = sc(text)
    extra = {}
    cid = EMOJI_IDS.get(emoji) if (emoji and BTN_ICON_OK) else None
    if cid and HAS_ICON:
        extra["icon_custom_emoji_id"] = cid
    elif emoji:
        label = f"{EMOJI.get(emoji, '')} {label}"
    if style and HAS_STYLE:
        extra["style"] = style
    return InlineKeyboardButton(text=label, **extra, **kw)


RULE = "╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌"
FILL = "▰" * 9


def esc(v):
    return html.escape(str(v if v is not None else ""))


def cap(title, emoji="title"):
    return f"{E(emoji)} <b>◤ {sc(title)} ◢</b>\n{FILL}"


def kv(label, value, emoji="dot"):
    return f"{E(emoji)} <b>{sc(label)}</b>  <code>{value}</code>"


def onoff(f):
    return "🟢 ᴏɴ" if f else "🔴 ᴏғғ"


def bar(d, t, w=14):
    f = min(int(w * d / max(t, 1)), w)
    return "▰" * f + "▱" * (w - f)


def hms(s):
    s = int(max(s, 0))
    if s >= 3600:
        return f"{s // 3600}h {(s % 3600) // 60}m"
    return f"{s // 60}m {s % 60:02d}s" if s >= 60 else f"{s}s"


_T = set()


def spawn(c):
    t = asyncio.create_task(c)
    _T.add(t)
    t.add_done_callback(_T.discard)
    return t


# ----------------------------------------------------------------------------
# Message control
# ----------------------------------------------------------------------------
async def ack(cb: CallbackQuery, text: str = "", alert: bool = False):
    try:
        await cb.answer(text, show_alert=alert)
    except Exception:
        pass


async def eat(message: Message):
    try:
        await message.delete()
    except Exception:
        pass


async def drop_panel(uid):
    m = PANELS.pop(uid, None)
    if m:
        try:
            await m.delete()
        except Exception:
            pass


async def fresh(chat_id, uid, text, kb=None):
    await drop_panel(uid)
    m = await bot.send_message(chat_id, text, reply_markup=kb)
    PANELS[uid] = m
    return m


async def show(chat_id, text, kb=None, uid=None):
    uid = uid or chat_id
    m = PANELS.get(uid)
    if m:
        try:
            await m.edit_text(text, reply_markup=kb)
            return m
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 0.4)
        except TelegramBadRequest as e:
            if "not modified" in str(e).lower():
                return m
        except Exception:
            pass
    m = await bot.send_message(chat_id, text, reply_markup=kb)
    PANELS[uid] = m
    return m


async def notice(chat_id, text, ttl=6, uid=None, **kw):
    try:
        m = await bot.send_message(chat_id, text, **kw)
    except Exception:
        logging.exception("notice failed")
        return None
    if ttl:
        spawn(_later(chat_id, m.message_id, ttl))
    return m


async def _later(chat_id, mid, ttl):
    await asyncio.sleep(ttl)
    try:
        await bot.delete_message(chat_id, mid)
    except Exception:
        pass


async def safe_edit(msg, text, kb=None):
    try:
        await msg.edit_text(text, reply_markup=kb)
    except TelegramRetryAfter as e:
        await asyncio.sleep(e.retry_after + 0.4)
    except TelegramBadRequest as e:
        if "not modified" not in str(e).lower():
            logging.warning("edit failed: %s", e)
    except Exception:
        pass


async def nap(state, seconds) -> bool:
    """Sleep that returns False the moment stop is requested."""
    end = time.monotonic() + seconds
    while True:
        if state.get("stop"):
            return False
        left = end - time.monotonic()
        if left <= 0:
            return True
        await asyncio.sleep(min(0.4, left))


# ----------------------------------------------------------------------------
# Databases
# ----------------------------------------------------------------------------
@contextmanager
def conn(path: Path):
    c = sqlite3.connect(path, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def mdb():
    return conn(MAIN_DB)


def udb(uid):
    p = DB_DIR / "users" / f"{uid}.sqlite3"
    if not p.exists():
        init_user_db(uid)
    return conn(p)


def init_main():
    with mdb() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY, name TEXT, username TEXT, joined_at REAL,
            is_banned INTEGER DEFAULT 0, premium_until REAL DEFAULT 0,
            adds_today INTEGER DEFAULT 0, adds_date TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS sessions (
            user_id INTEGER PRIMARY KEY, session_string TEXT, phone TEXT,
            tg_id INTEGER, tg_name TEXT, created_at REAL);
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, name TEXT,
            status TEXT DEFAULT 'pending', created_at REAL, decided_at REAL);
        CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT);
        """)


def init_user_db(uid):
    p = DB_DIR / "users" / f"{uid}.sqlite3"
    with conn(p) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS prefs (
            user_id INTEGER PRIMARY KEY, source_id INTEGER DEFAULT 0,
            target_id INTEGER DEFAULT 0, only_username INTEGER DEFAULT 1,
            retry_failed INTEGER DEFAULT 0, limit_n INTEGER DEFAULT 10000);
        CREATE TABLE IF NOT EXISTS sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT, title TEXT, created_at REAL);
        CREATE TABLE IF NOT EXISTS targets (
            id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, title TEXT,
            access_hash INTEGER DEFAULT 0, can_invite INTEGER DEFAULT 0,
            source TEXT DEFAULT 'manual', created_at REAL);
        CREATE TABLE IF NOT EXISTS batches (
            id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, source_title TEXT,
            total INTEGER DEFAULT 0, added INTEGER DEFAULT 0, failed INTEGER DEFAULT 0,
            status TEXT DEFAULT 'open', created_at REAL);
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT, batch_id INTEGER, user_id INTEGER,
            access_hash INTEGER DEFAULT 0, name TEXT, username TEXT,
            status TEXT DEFAULT 'pending', reason TEXT DEFAULT '', target_id INTEGER DEFAULT 0,
            UNIQUE(batch_id, user_id));
        CREATE TABLE IF NOT EXISTS scrape_day (
            user_id INTEGER PRIMARY KEY, day TEXT DEFAULT '', used INTEGER DEFAULT 0);
        """)
        cols = [r["name"] for r in c.execute("PRAGMA table_info(targets)").fetchall()]
        if "access_hash" not in cols:
            c.execute("ALTER TABLE targets ADD COLUMN access_hash INTEGER DEFAULT 0")


def u_ensure(u):
    init_user_db(u.id)
    with mdb() as c:
        c.execute("INSERT INTO users(user_id,name,username,joined_at) VALUES(?,?,?,?) "
                  "ON CONFLICT(user_id) DO UPDATE SET name=excluded.name, username=excluded.username",
                  (u.id, u.first_name, u.username or "", time.time()))


def u_get(uid):
    with mdb() as c:
        return c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()


def is_banned(uid):
    r = u_get(uid)
    return bool(r and r["is_banned"])


def is_premium(uid):
    if uid == OWNER_ID:
        return True
    r = u_get(uid)
    return bool(r and r["premium_until"] and r["premium_until"] > time.time())


def prem_left(uid):
    r = u_get(uid)
    if not r or not r["premium_until"]:
        return 0
    return max(r["premium_until"] - time.time(), 0)


def grant_premium(uid, days=PREMIUM_DAYS):
    r = u_get(uid)
    base = max(time.time(), (r["premium_until"] if r else 0) or 0)
    with mdb() as c:
        c.execute("UPDATE users SET premium_until=? WHERE user_id=?", (base + days * 86400, uid))


def quota_limit(uid):
    return max(DAILY_ADD_LIMIT * 5, 1000) if is_premium(uid) else DAILY_ADD_LIMIT


def quota_left(uid):
    r = u_get(uid)
    today = time.strftime("%Y-%m-%d")
    used = r["adds_today"] if (r and r["adds_date"] == today) else 0
    return max(quota_limit(uid) - used, 0)


def quota_bump(uid, n=1):
    today = time.strftime("%Y-%m-%d")
    with mdb() as c:
        c.execute("UPDATE users SET adds_today=CASE WHEN adds_date=? THEN adds_today+? ELSE ? END, "
                  "adds_date=? WHERE user_id=?", (today, n, n, today, uid))


def quota_reset(uid):
    with mdb() as c:
        c.execute("UPDATE users SET adds_today=0, adds_date='' WHERE user_id=?", (uid,))


def ist_day() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def ist_midnight_left() -> float:
    now = datetime.now(IST)
    nxt = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return (nxt - now).total_seconds()


def scrape_used(uid) -> int:
    with udb(uid) as c:
        r = c.execute("SELECT * FROM scrape_day WHERE user_id=?", (uid,)).fetchone()
        if not r or r["day"] != ist_day():
            c.execute("INSERT INTO scrape_day(user_id,day,used) VALUES(?,?,0) "
                      "ON CONFLICT(user_id) DO UPDATE SET day=excluded.day, used=0", (uid, ist_day()))
            return 0
        return r["used"]


def scrape_bump(uid, n=1):
    scrape_used(uid)
    with udb(uid) as c:
        c.execute("UPDATE scrape_day SET used=used+? WHERE user_id=?", (n, uid))


def scrape_left(uid) -> int:
    if is_premium(uid):
        return 10 ** 9
    return max(FREE_SCRAPE_DAY - scrape_used(uid), 0)


def pref(uid):
    init_user_db(uid)
    with udb(uid) as c:
        c.execute("INSERT OR IGNORE INTO prefs(user_id) VALUES(?)", (uid,))
        return c.execute("SELECT * FROM prefs WHERE user_id=?", (uid,)).fetchone()


def set_pref(uid, **kw):
    pref(uid)
    cols = ", ".join(f"{k}=?" for k in kw)
    with udb(uid) as c:
        c.execute(f"UPDATE prefs SET {cols} WHERE user_id=?", (*kw.values(), uid))


def src_list(uid):
    with udb(uid) as c:
        return c.execute("SELECT * FROM sources ORDER BY id DESC").fetchall()


def tgt_list(uid):
    with udb(uid) as c:
        return c.execute("SELECT * FROM targets WHERE can_invite=1 ORDER BY source ASC, id DESC").fetchall()


def active_source(uid):
    p = pref(uid)
    if not p["source_id"]:
        return None
    with udb(uid) as c:
        return c.execute("SELECT * FROM sources WHERE id=?", (p["source_id"],)).fetchone()


def active_target(uid):
    p = pref(uid)
    if not p["target_id"]:
        return None
    with udb(uid) as c:
        return c.execute("SELECT * FROM targets WHERE id=?", (p["target_id"],)).fetchone()


def last_batch(uid):
    with udb(uid) as c:
        return c.execute("SELECT * FROM batches ORDER BY id DESC LIMIT 1").fetchone()


def pending_count(uid, batch_id, only_user=True):
    with udb(uid) as c:
        q = "SELECT COUNT(*) c FROM leads WHERE batch_id=? AND status='pending'"
        if only_user:
            q += " AND username!=''"
        return c.execute(q, (batch_id,)).fetchone()["c"]


# ----------------------------------------------------------------------------
# Pacing
# ----------------------------------------------------------------------------
def scan_cycle(uid) -> float:
    return PREM_CYCLE if is_premium(uid) else FREE_CYCLE


def gap() -> float:
    return random.uniform(GAP_MIN, GAP_MAX)


# ----------------------------------------------------------------------------
# Account
# ----------------------------------------------------------------------------
def norm_phone(raw):
    p = re.sub(r"[^\d+]", "", raw or "")
    if p.startswith("00"):
        p = "+" + p[2:]
    if not p.startswith("+"):
        p = "+" + p
    return p if re.fullmatch(r"\+\d{7,15}", p) else None


def sess_row(uid):
    with mdb() as c:
        return c.execute("SELECT * FROM sessions WHERE user_id=?", (uid,)).fetchone()


def save_session(uid, s, phone, tg_id, tg_name):
    with mdb() as c:
        c.execute("INSERT INTO sessions(user_id,session_string,phone,tg_id,tg_name,created_at) "
                  "VALUES(?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
                  "session_string=excluded.session_string, phone=excluded.phone, tg_id=excluded.tg_id, "
                  "tg_name=excluded.tg_name, created_at=excluded.created_at",
                  (uid, s, phone, tg_id, tg_name, time.time()))


async def drop_session(uid):
    job = JOBS.pop(uid, None)
    if job:
        job["stop"] = True
    for scan in SCANS.pop(uid, []):
        scan["ctl"]["stop"] = True
    for k in [k for k in PEERS if k[0] == uid]:
        PEERS.pop(k, None)
    cl = CLIENTS.pop(uid, None)
    if cl:
        try:
            await cl.log_out()
        except Exception:
            try:
                await cl.disconnect()
            except Exception:
                pass
    with mdb() as c:
        c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))


def new_client(session):
    return TelegramClient(session, API_ID, API_HASH, device_model="Erebus ScrpXgrpS",
                          system_version="1.0", app_version="1.0", lang_code="en",
                          receive_updates=False, sequential_updates=True)


async def get_client(uid):
    cl = CLIENTS.get(uid)
    if cl and cl.is_connected():
        return cl
    r = sess_row(uid)
    if not r:
        raise ValueError("no session")
    cl = new_client(StringSession(r["session_string"]))
    await cl.connect()
    if not await cl.is_user_authorized():
        await cl.disconnect()
        raise ValueError("session revoked")
    CLIENTS[uid] = cl
    return cl


async def resolve_peer(client, raw):
    raw = (raw or "").strip()
    link = re.sub(r"^(https?://)?(www\.)?(t\.me|telegram\.me|telegram\.dog)/", "", raw, flags=re.I)
    if link.startswith("+") or link.startswith("joinchat/"):
        h = link.lstrip("+").replace("joinchat/", "")
        try:
            info = await client(functions.messages.CheckChatInviteRequest(h))
        except InviteHashExpiredError:
            raise ValueError("invite expired")
        except InviteHashInvalidError:
            raise ValueError("invite invalid")
        chat = getattr(info, "chat", None)
        if chat is None:
            raise ValueError("that link is a channel, not a group")
        try:
            await client(functions.messages.ImportChatInviteRequest(h))
            await asyncio.sleep(1)
        except UserAlreadyParticipantError:
            pass
        return chat
    peer = link if link.startswith("@") else raw
    if re.fullmatch(r"-?\d{6,}", peer):
        peer = int(peer)
    return await client.get_entity(peer)


async def ensure_member(client, entity):
    try:
        await client(functions.channels.GetParticipantRequest(entity, "me"))
        return
    except Exception:
        pass
    try:
        if isinstance(entity, types.Chat):
            await client(functions.messages.AddChatUserRequest(entity.id, "me", 0))
        else:
            await client(functions.channels.JoinChannelRequest(entity))
        await asyncio.sleep(1)
    except Exception:
        pass


def title_of(e):
    return getattr(e, "title", None) or getattr(e, "username", None) or "chat"


def peer_of(chat_id: int):
    s = str(chat_id)
    if s.startswith("-100"):
        return types.PeerChannel(int(s[4:]))
    if chat_id < 0:
        return types.PeerChat(abs(chat_id))
    return types.PeerUser(chat_id)


async def load_target_entity(client, uid, row):
    key = (uid, row["chat_id"])
    hit = PEERS.get(key)
    if hit and time.time() - hit[1] < 300:
        return hit[0]
    entity = await client.get_entity(peer_of(row["chat_id"]))
    PEERS[key] = (entity, time.time())
    with udb(uid) as c:
        c.execute("UPDATE targets SET access_hash=? WHERE id=?", (entity.access_hash or 0, row["id"]))
    return entity


async def invite_check(client, entity):
    try:
        part = await client(functions.channels.GetParticipantRequest(entity, "me"))
    except Exception:
        return False, "account is not in that group"
    p = part.participant
    if isinstance(p, types.ChannelParticipantCreator):
        return True, "creator"
    if isinstance(p, types.ChannelParticipantAdmin):
        if p.admin_rights and p.admin_rights.invite_users:
            return True, "admin with invite"
        return False, "admin but Invite Users is OFF"
    dbr = getattr(entity, "default_banned_rights", None)
    if dbr is None:
        return False, "plain member, rights unknown"
    if getattr(dbr, "invite_users", False):
        return False, "plain member, members cannot invite here"
    return True, "member, invite allowed"


# ----------------------------------------------------------------------------
# Discovery
# ----------------------------------------------------------------------------
async def run_discover(uid, chat_id):
    try:
        client = await get_client(uid)
    except ValueError:
        return await panel_account(chat_id, uid)
    await show(chat_id, "\n".join([
        cap("reading your groups", "search"),
        f"{E('spin')} {sc('walking your dialog list')}",
    ]), back_kb(), uid)
    found, seen = [], set()
    try:
        async for d in client.iter_dialogs(limit=600):
            e = d.entity
            if not e or getattr(e, "left", False) or e.id in seen:
                continue
            rights = getattr(e, "admin_rights", None)
            creator = bool(getattr(e, "creator", False))
            if isinstance(e, types.Channel):
                if not (e.megagroup or getattr(e, "gigagroup", False)):
                    continue
                if creator or (rights and getattr(rights, "invite_users", False)):
                    seen.add(e.id)
                    found.append((e.id, e.access_hash or 0, d.name or e.title or str(e.id)))
            elif isinstance(e, types.Chat):
                if rights and getattr(rights, "invite_users", False):
                    seen.add(e.id)
                    found.append((e.id, 0, d.name or str(e.id)))
            if len(found) >= 80:
                break
    except FloodWaitError as e:
        await asyncio.sleep(e.seconds + 2)
    except Exception as e:
        logging.exception("discover failed")
        await notice(chat_id, f"{E('err')} <code>{esc(e)[:200]}</code>", uid=uid)

    if not found:
        return await show(chat_id, "\n".join([
            cap("no admin groups", "warn"),
            sc("you are not admin with Invite Users anywhere"),
            RULE,
            f"{E('info')} {sc('promote your account, then search again')}",
        ]), InlineKeyboardMarkup(inline_keyboard=[
            [btn("Search Again", "search", style="primary", callback_data="t:find")],
            [btn("Add By Link", "link", callback_data="t:add")],
            [btn("Home", "home", callback_data="p:home")]]), uid)

    with udb(uid) as c:
        existing = {r["chat_id"] for r in c.execute("SELECT chat_id FROM targets").fetchall()}
        for cid, h, name in found:
            if cid in existing:
                c.execute("UPDATE targets SET title=?, access_hash=?, can_invite=1, source='scan' WHERE chat_id=?",
                          (name, h, cid))
            else:
                c.execute("INSERT INTO targets(chat_id,title,access_hash,can_invite,source,created_at) "
                          "VALUES(?,?,?,1,'scan',?)", (cid, name, h, time.time()))
    await panel_targets(chat_id, uid)


# ----------------------------------------------------------------------------
# Scan
# ----------------------------------------------------------------------------
def scans_of(uid) -> list:
    return SCANS.get(uid, [])


def scan_by_sid(uid, sid) -> Optional[dict]:
    for s in scans_of(uid):
        if s["sid"] == sid:
            return s
    return None


def scan_cap(uid) -> int:
    return PREM_SCANS if is_premium(uid) else FREE_SCANS


async def scan_busy(chat_id, uid):
    lst = scans_of(uid)
    lines = [
        cap("scan already running", "spin"),
        kv("active", f"{len(lst)}/{scan_cap(uid)}", "box"),
    ]
    kb = []
    for s in lst:
        lines.append(f"{E('dot')} <b>{esc(s['title'][:24])}</b>")
        lines.append(kv("found", s["found"], "user"))
        kb.append([btn(f"Pause {s['sid']}", "pause", callback_data=f"s:pause:{s['sid']}"),
                   btn(f"Stop {s['sid']}", "stop", style="danger", callback_data=f"s:stop:{s['sid']}")])
    lines += [RULE, f"{E('info')} {sc(f'your tier runs {scan_cap(uid)} at a time')}"]
    if not is_premium(uid):
        lines.append(f"{E('crown')} {sc('premium runs 3 at a time')}")
        kb.append([btn(f"Premium · {PREMIUM_PRICE} Rs", "crown", style="success", callback_data="p:prem")])
    kb.append([btn("Home", "home", callback_data="p:home")])
    await show(chat_id, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb), uid)


async def run_scan(uid, chat_id, mode, batch_id=None):
    global SCAN_SEQ
    p = pref(uid)
    src = active_source(uid)
    if not src:
        return await panel_sources(chat_id, uid)
    if len(scans_of(uid)) >= scan_cap(uid):
        return await scan_busy(chat_id, uid)
    if scrape_left(uid) <= 0:
        return await show(chat_id, "\n".join([
            cap("daily scrape used", "time"),
            kv("used", f"{scrape_used(uid)}/{FREE_SCRAPE_DAY}", "stats"),
            kv("resets in", hms(ist_midnight_left()), "time"),
            RULE,
            f"{E('gift')} {sc('premium removes the daily cap')}",
        ]), InlineKeyboardMarkup(inline_keyboard=[
            [btn("Get Premium", "crown", style="success", callback_data="p:prem")],
            [btn("Home", "home", callback_data="p:home")]]), uid)

    SCAN_SEQ += 1
    sid = SCAN_SEQ
    ctl = {"pause": False, "stop": False}
    status = await bot.send_message(chat_id, scan_text(0, 0, 0.0, False, uid, src["title"]),
                                    reply_markup=scan_kb(sid))
    scan = {"sid": sid, "ctl": ctl, "msg": status, "src": src["id"], "found": 0,
            "title": src["title"] or src["ref"]}
    SCANS.setdefault(uid, []).append(scan)
    PANELS[uid] = status
    client = None
    started = time.monotonic()
    try:
        client = await get_client(uid)
        entity = await resolve_peer(client, src["ref"])
        await ensure_member(client, entity)
        with udb(uid) as c:
            c.execute("UPDATE sources SET title=? WHERE id=?", (title_of(entity), src["id"]))
        scan["title"] = title_of(entity)
        if not batch_id:
            with udb(uid) as c:
                batch_id = c.execute("INSERT INTO batches(source,source_title,created_at) VALUES(?,?,?)",
                                     (src["ref"], title_of(entity), time.time())).lastrowid

        seen, offset, hidden = set(), 0, False
        limit = min(int(p["limit_n"]), SCRAPE_LIMIT, scrape_left(uid))
        cycle = scan_cycle(uid)

        while len(seen) < limit:
            while ctl["pause"] and not ctl["stop"]:
                await asyncio.sleep(0.7)
            if ctl["stop"] or scrape_left(uid) <= 0:
                break
            if mode == "members":
                try:
                    part = await client(functions.channels.GetParticipantsRequest(
                        entity, types.ChannelParticipantsSearch(""), offset, 200, hash=0))
                except ChatAdminRequiredError:
                    hidden = True
                    break
                except FloodWaitError as e:
                    await asyncio.sleep(e.seconds + 2)
                    continue
                if not part.users:
                    break
                rows = []
                for u in part.users:
                    if u.bot or getattr(u, "deleted", False) or u.id in seen:
                        continue
                    if len(seen) >= limit or scrape_left(uid) <= 0:
                        break
                    seen.add(u.id)
                    rows.append((batch_id, u.id, u.access_hash or 0,
                                 " ".join(filter(None, [u.first_name, u.last_name]))[:40], u.username or ""))
                if rows:
                    with udb(uid) as c:
                        c.executemany("INSERT OR IGNORE INTO leads(batch_id,user_id,access_hash,name,username) "
                                      "VALUES(?,?,?,?,?)", rows)
                    scrape_bump(uid, len(rows))
                offset += len(part.participants)
                if len(part.participants) < 200:
                    break
                await asyncio.sleep(len(rows) * cycle) if rows else asyncio.sleep(cycle)
            else:
                msgs = await client.get_messages(entity, limit=100, offset_id=offset or 0)
                if not msgs:
                    break
                offset = msgs[-1].id
                rows = []
                for m in msgs:
                    s = getattr(m, "sender", None)
                    if not s or getattr(s, "bot", False) or getattr(s, "deleted", False) or s.id in seen:
                        continue
                    if len(seen) >= limit or scrape_left(uid) <= 0:
                        break
                    seen.add(s.id)
                    rows.append((batch_id, s.id, getattr(s, "access_hash", 0) or 0,
                                 " ".join(filter(None, [getattr(s, "first_name", ""),
                                                        getattr(s, "last_name", "")]))[:40],
                                 getattr(s, "username", "") or ""))
                if rows:
                    with udb(uid) as c:
                        c.executemany("INSERT OR IGNORE INTO leads(batch_id,user_id,access_hash,name,username) "
                                      "VALUES(?,?,?,?,?)", rows)
                    scrape_bump(uid, len(rows))
                await asyncio.sleep(len(rows) * cycle) if rows else asyncio.sleep(cycle)

            scan["found"] = len(seen)
            rate = len(seen) / max(time.monotonic() - started, 1)
            await safe_edit(status, scan_text(len(seen), limit, rate, ctl["pause"], uid, scan["title"]),
                            scan_kb(sid))

        with udb(uid) as c:
            total = c.execute("SELECT COUNT(*) c FROM leads WHERE batch_id=?", (batch_id,)).fetchone()["c"]
            c.execute("UPDATE batches SET total=?, status=? WHERE id=?",
                      (total, "hidden" if hidden else "ready", batch_id))
        if hidden and mode == "members":
            await safe_edit(status, "\n".join([
                cap("members hidden", "lock"),
                f"{E('warn')} {sc('an admin hid the participant list')}",
                f"{E('bolt')} {sc('history scan takes the people who talked instead')}",
            ]), InlineKeyboardMarkup(inline_keyboard=[
                [btn("History Scan", "down", style="primary", callback_data=f"s:hist:{batch_id}")],
                [btn("Home", "home", callback_data="p:home")]
            ]))
        else:
            await panel_results(chat_id, uid, batch_id)
    except ValueError as e:
        await safe_edit(status, f"{E('err')} {sc('account problem')} <code>{esc(e)}</code>")
    except ChannelPrivateError:
        await safe_edit(status, f"{E('err')} {sc('private group, join it first')}")
    except FloodWaitError as e:
        await safe_edit(status, f"{E('time')} {sc('flood wait')} {e.seconds}s")
    except Exception as e:
        logging.exception("scan failed")
        await safe_edit(status, f"{E('err')} <code>{esc(e)[:280]}</code>")
    finally:
        SCANS[uid] = [s for s in scans_of(uid) if s["sid"] != sid]


def scan_text(found, limit, rate, paused, uid, title="—"):
    return "\n".join([
        cap("scanning", "spin"),
        kv("source", esc(title)[:26], "group"),
        kv("found", found, "user"),
        kv("cap", limit if limit else "—", "target"),
        kv("cycle", f"{scan_cycle(uid):g}s", "time"),
        kv("rate", f"{rate:.2f}/s", "bolt"),
        RULE,
        f"{E('pause' if paused else 'time')} {sc('paused' if paused else 'live, keep the chat open')}",
    ])


def scan_kb(sid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn("Pause", "pause", style="primary", callback_data=f"s:pause:{sid}"),
         btn("Stop", "stop", style="danger", callback_data=f"s:stop:{sid}")],
        [btn("Home", "home", callback_data="p:home")]])


# ----------------------------------------------------------------------------
# Add
# ----------------------------------------------------------------------------
REASON = {
    "USER_ALREADY_PARTICIPANT": "already in group",
    "USER_PRIVACY_RESTRICTED": "privacy blocked",
    "USER_NOT_MUTUAL_CONTACT": "contacts only",
    "USERS_TOO_MUCH": "user in too many groups",
    "USER_CHANNELS_TOO_MUCH": "user in too many chats",
    "USER_KICKED": "banned in target",
    "USER_IS_BOT": "is a bot",
    "PEER_ID_INVALID": "invalid id",
    "USER_ID_INVALID": "stale id",
    "CHAT_ADMIN_REQUIRED": "no invite rights",
    "CHAT_WRITE_FORBIDDEN": "no invite rights",
    "USER_DEACTIVATED": "deleted account",
    "CHANNEL_PRIVATE": "target unreachable",
}


def reason_of(e):
    name = type(e).__name__.upper()
    for k, v in REASON.items():
        if k in name:
            return v
    txt = str(e).upper()
    for k, v in REASON.items():
        if k in txt:
            return v
    return type(e).__name__


def pick_leads(uid, batch_id, target_id, only_user, retry, limit):
    where = ["batch_id=?",
             "user_id NOT IN (SELECT user_id FROM leads WHERE target_id=? AND status='added')"]
    args = [batch_id, target_id]
    if only_user:
        where.append("username!=''")
    where.append("(status='pending'" + (" OR status='failed'" if retry else "") + ")")
    with udb(uid) as c:
        return c.execute(f"SELECT * FROM leads WHERE {' AND '.join(where)} LIMIT ?", (*args, limit)).fetchall()


async def input_user(client, lead):
    if lead["access_hash"]:
        return types.InputUser(lead["user_id"], lead["access_hash"])
    ent = await client.get_entity(types.PeerUser(lead["user_id"]))
    return types.InputUser(ent.id, ent.access_hash)


async def invite_one(client, entity, row, lead):
    user = await input_user(client, lead)
    if isinstance(entity, types.Chat):
        await client(functions.messages.AddChatUserRequest(entity.id, user, 0))
        return
    hash_ = entity.access_hash or row["access_hash"]
    await client(functions.channels.InviteToChannelRequest(types.InputChannel(entity.id, hash_), [user]))


async def rights_panel(chat_id, uid, why, batch_id):
    await show(chat_id, "\n".join([
        cap("invite blocked", "shield"),
        kv("reason", esc(why), "err"),
        RULE,
        f"{E('shield')} <b>{sc('fix in telegram')}</b>",
        sc("open the target, Edit, Administrators, your account"),
        sc("enable Add Users, then retry"),
    ]), InlineKeyboardMarkup(inline_keyboard=[
        [btn("Force Start Anyway", "rocket", style="danger", callback_data=f"a:force:{batch_id}")],
        [btn("Verify Target", "check", style="primary", callback_data="p:tgt")],
        [btn("Home", "home", callback_data="p:home")]]), uid)


async def paint(chat_id, uid, state, force=False):
    now = time.monotonic()
    if not force and now - state["paint"] < 1.2:
        return
    state["paint"] = now
    await show(chat_id, job_text(state), job_kb())


def job_text(state) -> str:
    done, total = state["done"], state["total"]
    left = max(total - done, 0)
    avg = state["avg"]() or (GAP_MIN + GAP_MAX) / 2
    eta = left * avg
    success = (state["added"] / done * 100) if done else 0.0
    lines = [
        cap("adding", "rocket"),
        kv("target", esc(state["title"])[:24], "target"),
        f"{E('spin')} <code>{bar(done, total)}</code>  <b>{done}/{total}</b>",
        kv("added", state["added"], "ok"),
        kv("skipped", state["failed"], "err"),
        kv("success", f"{success:.0f}%", "stats"),
        kv("pace", f"{avg:.1f}s", "time"),
        kv("eta", hms(eta), "time"),
        RULE,
        f"{E('eye')} {sc('last')} <code>{esc(state['last'])[:26]}</code>",
    ]
    if state["cooldown"]:
        lines.append(f"{E('pause')} {sc('cooldown')} {state['cooldown']}")
    if state["stop"]:
        lines.append(f"{E('stop')} {sc('stopping after this one')}")
    return "\n".join(lines)


def job_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn("Stop Job", "stop", style="danger", callback_data="a:stop")],
        [btn("Home", "home", callback_data="p:home")]])


async def stopped_panel(chat_id, uid, state, batch_id):
    await show(chat_id, "\n".join([
        cap("job stopped", "stop"),
        kv("added", state["added"], "ok"),
        kv("skipped", state["failed"], "err"),
        kv("left", max(state["total"] - state["done"], 0), "box"),
        kv("quota left", f"{quota_left(uid)}/{quota_limit(uid)}", "target"),
        RULE,
        f"{E('info')} {sc('remaining members stay pending, resume continues where it stopped')}",
    ]), InlineKeyboardMarkup(inline_keyboard=[
        [btn("Resume", "play", style="success", callback_data=f"a:go:{batch_id}")],
        [btn("Results", "list", style="primary", callback_data="p:res")],
        [btn("Home", "home", callback_data="p:home")]]), uid)


async def run_add(uid, chat_id, batch_id, force=False):
    if uid in JOBS:
        return await notice(chat_id, f"{E('warn')} {sc('job already running')}", uid=uid)
    tgt = active_target(uid)
    if not tgt:
        return await show(chat_id, f"{E('err')} {sc('no target picked')}", back_kb(), uid)
    p = pref(uid)
    try:
        client = await get_client(uid)
        entity = await load_target_entity(client, uid, tgt)
        ok, why = await invite_check(client, entity)
        if not ok and not force:
            with udb(uid) as c:
                c.execute("UPDATE targets SET can_invite=0 WHERE id=?", (tgt["id"],))
            return await rights_panel(chat_id, uid, why, batch_id)

        leads = pick_leads(uid, batch_id, tgt["id"], p["only_username"], p["retry_failed"], quota_left(uid))
        if not leads:
            return await show(chat_id, f"{E('info')} {sc('nothing left to add')}", back_kb(), uid)

        recent = deque(maxlen=15)
        state = {
            "stop": False, "done": 0, "total": len(leads), "added": 0, "failed": 0,
            "last": "starting", "paint": 0.0, "cooldown": "", "title": tgt["title"],
            "avg": lambda: (sum(recent) / len(recent)) if recent else 0.0,
        }
        JOBS[uid] = state
        await paint(chat_id, uid, state, force=True)

        reasons, errors = {}, []
        aborted = False
        for lead in leads:
            if state["stop"]:
                break
            t0 = time.monotonic()
            try:
                await invite_one(client, entity, tgt, lead)
                state["added"] += 1
                quota_bump(uid)
                state["last"] = f"+ {lead['name'] or lead['user_id']}"
                with udb(uid) as c:
                    c.execute("UPDATE leads SET status='added', target_id=? WHERE id=?", (tgt["id"], lead["id"]))
            except FloodWaitError as e:
                state["last"] = f"flood {e.seconds}s"
                state["cooldown"] = f"{e.seconds}s flood wait"
                await paint(chat_id, uid, state, force=True)
                if not await nap(state, e.seconds + 3):
                    break
                state["cooldown"] = ""
                recent.append(time.monotonic() - t0)
                continue
            except PeerFloodError:
                state["failed"] += 1
                reasons["account flood"] = reasons.get("account flood", 0) + 1
                errors.append("PeerFloodError")
                state["last"] = "account flood"
                wait = random.uniform(300, 600)
                state["cooldown"] = f"{hms(wait)} account cooldown"
                await paint(chat_id, uid, state, force=True)
                if not await nap(state, wait):
                    break
                state["cooldown"] = ""
                recent.append(time.monotonic() - t0)
                continue
            except ChatAdminRequiredError:
                state["failed"] += 1
                reasons["no invite rights"] = reasons.get("no invite rights", 0) + 1
                errors.append("ChatAdminRequiredError")
                aborted = True
                state["done"] += 1
                break
            except Exception as e:
                name = type(e).__name__
                if name in ("UserIdInvalidError", "PeerIdInvalidError", "InputUserDeactivatedError"):
                    try:
                        ent = await client.get_entity(types.PeerUser(lead["user_id"]))
                        with udb(uid) as c:
                            c.execute("UPDATE leads SET access_hash=? WHERE id=?", (ent.access_hash, lead["id"]))
                        user = types.InputUser(ent.id, ent.access_hash)
                        if isinstance(entity, types.Chat):
                            await client(functions.messages.AddChatUserRequest(entity.id, user, 0))
                        else:
                            await client(functions.channels.InviteToChannelRequest(
                                types.InputChannel(entity.id, entity.access_hash or tgt["access_hash"]), [user]))
                        state["added"] += 1
                        quota_bump(uid)
                        state["last"] = f"+ {lead['name'] or lead['user_id']}"
                        with udb(uid) as c:
                            c.execute("UPDATE leads SET status='added', target_id=? WHERE id=?",
                                      (tgt["id"], lead["id"]))
                    except Exception as e2:
                        state["failed"] += 1
                        r = reason_of(e2)
                        reasons[r] = reasons.get(r, 0) + 1
                        errors.append(type(e2).__name__)
                        state["last"] = r
                        with udb(uid) as c:
                            c.execute("UPDATE leads SET status='failed', reason=? WHERE id=?", (r, lead["id"]))
                else:
                    state["failed"] += 1
                    r = reason_of(e)
                    reasons[r] = reasons.get(r, 0) + 1
                    errors.append(name)
                    state["last"] = r
                    with udb(uid) as c:
                        c.execute("UPDATE leads SET status='failed', reason=? WHERE id=?", (r, lead["id"]))
                    logging.warning("invite failed (%s): %s", name, e)

            state["done"] += 1
            recent.append(time.monotonic() - t0)
            await paint(chat_id, uid, state, force=(state["done"] % 10 == 0))

            if not await nap(state, gap()):
                break
            if state["done"] % 20 == 0:
                wait = random.uniform(25, 50)
                state["cooldown"] = f"{int(wait)}s cooldown"
                await paint(chat_id, uid, state, force=True)
                if not await nap(state, wait):
                    break
                state["cooldown"] = ""
            if state["done"] % 100 == 0:
                if not await nap(state, random.uniform(90, 180)):
                    break

        with udb(uid) as c:
            c.execute("UPDATE batches SET added=added+?, failed=failed+? WHERE id=?",
                      (state["added"], state["failed"], batch_id))
        if state["stop"] and state["done"] < state["total"]:
            return await stopped_panel(chat_id, uid, state, batch_id)
        if aborted:
            return await rights_panel(chat_id, uid, "ChatAdminRequiredError mid-job", batch_id)

        with udb(uid) as c:
            c.execute("UPDATE batches SET status='done' WHERE id=?", (batch_id,))
        uniq = sorted(set(errors))[:6]
        await show(chat_id, "\n".join([
            cap("job finished", "ok"),
            kv("added", state["added"], "ok"),
            kv("skipped", state["failed"], "err"),
            kv("success", f"{(state['added'] / max(state['done'], 1) * 100):.0f}%", "stats"),
            kv("quota left", f"{quota_left(uid)}/{quota_limit(uid)}", "target"),
            RULE,
            "\n".join(f"{E('dot')} {sc(k)} <code>{v}</code>" for k, v in sorted(reasons.items(), key=lambda x: -x[1]))
            or sc("no skips"),
            (f"{E('warn')} <code>{esc(', '.join(uniq))}</code>" if uniq else ""),
        ]), back_kb(), uid)
    except ValueError as e:
        await show(chat_id, f"{E('err')} {sc('account problem')} <code>{esc(e)}</code>", back_kb(), uid)
    except FloodWaitError as e:
        await show(chat_id, f"{E('time')} {sc('flood wait')} {e.seconds}s", back_kb(), uid)
    except Exception as e:
        logging.exception("add job crashed")
        await show(chat_id, f"{E('err')} <code>{esc(type(e).__name__)}: {esc(str(e))[:220]}</code>",
                   back_kb(), uid)
    finally:
        JOBS.pop(uid, None)


# ----------------------------------------------------------------------------
# Panels
# ----------------------------------------------------------------------------
def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[btn("Home", "home", callback_data="p:home")]])


def tier_line(uid):
    if is_premium(uid):
        return f"{E('crown')} <b>{sc('premium')}</b> ➛ {hms(prem_left(uid))} {sc('left')}"
    return f"{E('dot')} {sc('free tier')}"


def dash_kb(uid):
    kb = [
        [btn("Sources", "group", style="primary", callback_data="p:src")],
        [btn("Targets", "target", style="primary", callback_data="p:tgt"),
         btn("Filters", "filter", style="primary", callback_data="p:filt")],
        [btn("Results", "list", style="success", callback_data="p:res"),
         btn("Account", "phone", style="success", callback_data="p:acc")],
        [btn("Premium", "crown", style="success" if not is_premium(uid) else "primary", callback_data="p:prem"),
         btn("Help", "info", callback_data="p:help")],
    ]
    if uid == OWNER_ID:
        kb.append([btn("Admin", "shield", style="danger", callback_data="p:adm")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


async def panel_home(chat_id, uid, hard=False):
    p = pref(uid)
    src, tgt, b = active_source(uid), active_target(uid), last_batch(uid)
    lines = [
        cap("erebus scraper", "bolt"),
        tier_line(uid),
        kv("account", sc("linked") if sess_row(uid) else sc("not linked"), "phone"),
        kv("source", esc(src["title"] or src["ref"])[:26] if src else "—", "group"),
        kv("target", esc(tgt["title"])[:26] if tgt else "—", "target"),
        kv("scrape left", sc("unlimited") if is_premium(uid) else f"{scrape_left(uid)}/{FREE_SCRAPE_DAY}", "down"),
        kv("queue", pending_count(uid, b["id"], bool(p["only_username"])) if b else 0, "box"),
        kv("adds left", f"{quota_left(uid)}/{quota_limit(uid)}", "rocket"),
        RULE,
    ]
    n = len(scans_of(uid))
    if n:
        lines.append(f"{E('spin')} {sc('scanning')} · {n}")
    elif uid in JOBS:
        lines.append(f"{E('rocket')} {sc('job running')}")
    else:
        lines.append(f"{E('dot')} {sc('idle')}")
    if not is_premium(uid):
        lines.append(f"{E('time')} {sc('scrape resets in')} {hms(ist_midnight_left())}")
    lines.append(f"{E('dev')} {sc('dev')} {DEV_HANDLE}")
    if hard:
        await fresh(chat_id, uid, "\n".join(lines), dash_kb(uid))
    else:
        await show(chat_id, "\n".join(lines), dash_kb(uid), uid)


async def panel_account(chat_id, uid):
    s = sess_row(uid)
    if not s:
        return await show(chat_id, "\n".join([
            cap("account", "phone"),
            f"{E('err')} {sc('no account linked')}",
            RULE,
            f"{E('info')} {sc('your account scrapes and your account invites')}",
        ]), InlineKeyboardMarkup(inline_keyboard=[
            [btn("Login", "key", style="success", callback_data="l:new")],
            [btn("Home", "home", callback_data="p:home")]]), uid)
    with udb(uid) as c:
        leads = c.execute("SELECT COUNT(*) c FROM leads").fetchone()["c"]
        added = c.execute("SELECT COUNT(*) c FROM leads WHERE status='added'").fetchone()["c"]
    await show(chat_id, "\n".join([
        cap("account", "phone"),
        tier_line(uid),
        kv("name", esc(s["tg_name"] or "—"), "user"),
        kv("number", esc(s["phone"]), "phone"),
        kv("scraped", leads, "down"),
        kv("added", added, "ok"),
    ]), InlineKeyboardMarkup(inline_keyboard=[
        [btn("Test Session", "check", style="primary", callback_data="l:test")],
        [btn("Relink", "spin", style="primary", callback_data="l:new"),
         btn("Logout", "logout", style="danger", callback_data="l:out")],
        [btn("Home", "home", callback_data="p:home")]]), uid)


async def panel_sources(chat_id, uid):
    rows = src_list(uid)
    p = pref(uid)
    lines = [cap("sources", "group"), tier_line(uid)]
    kb = []
    if not is_premium(uid):
        lines.append(kv("slots", f"{len(rows)}/1", "box"))
    if not rows:
        lines.append(sc("no sources yet, add the group you scrape"))
    for r in rows:
        mark = "▸ " if r["id"] == p["source_id"] else ""
        lines.append(f"{E('dot')} <code>{r['id']}</code> {mark}<b>{esc(r['title'] or r['ref'])[:30]}</b>")
        kb.append([
            btn(f"Pick {r['id']}", "ok", style="success" if r["id"] != p["source_id"] else "primary",
                callback_data=f"s:pick:{r['id']}"),
            btn(f"Leave {r['id']}", "door", callback_data=f"s:leave:{r['id']}"),
            btn("✕", "trash", style="danger", callback_data=f"s:rm:{r['id']}"),
        ])
    lines += [RULE, f"{E('info')} {sc('add a group, pick it, then scan')}"]
    kb.append([btn("Add Source", "plus", style="success", callback_data="s:add")])
    if p["source_id"]:
        kb.append([btn("Scan Members", "down", style="primary", callback_data="s:members"),
                   btn("Scan History", "eye", style="primary", callback_data="s:history")])
    if not is_premium(uid):
        kb.append([btn(f"Premium · {PREMIUM_PRICE} Rs", "crown", style="success", callback_data="p:prem")])
    kb.append([btn("Home", "home", callback_data="p:home")])
    await show(chat_id, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb), uid)


async def panel_targets(chat_id, uid):
    rows = tgt_list(uid)
    p = pref(uid)
    lines = [cap("targets", "target")]
    kb = []
    if not rows:
        lines.append(sc("no targets yet, search your admin groups"))
    for r in rows:
        mark = "▸ " if r["id"] == p["target_id"] else ""
        tag = f"{E('shield')} {sc('admin')}" if r["source"] == "scan" else f"{E('link')} {sc('manual')}"
        lines.append(f"{E('dot')} <code>{r['id']}</code> {mark}<b>{esc(r['title'])[:28]}</b>\n   {tag}")
        kb.append([
            btn(f"Pick {r['id']}", "ok", style="success" if r["id"] != p["target_id"] else "primary",
                callback_data=f"t:pick:{r['id']}"),
            btn(f"Verify {r['id']}", "shield", callback_data=f"t:ver:{r['id']}"),
            btn("✕", "trash", style="danger", callback_data=f"t:rm:{r['id']}"),
        ])
    lines += [RULE, f"{E('info')} {sc('search lists groups where your account can invite')}"]
    kb.append([btn("Search My Admin Groups", "search", style="success", callback_data="t:find")])
    kb.append([btn("Add By Link", "link", callback_data="t:add")])
    kb.append([btn("Home", "home", callback_data="p:home")])
    await show(chat_id, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb), uid)


async def panel_filters(chat_id, uid):
    p = pref(uid)
    await show(chat_id, "\n".join([
        cap("filters", "filter"),
        kv("username only", onoff(p["only_username"]), "link"),
        kv("retry failed", onoff(p["retry_failed"]), "spin"),
        kv("limit", p["limit_n"], "target"),
        RULE,
        f"{E('info')} {sc('username only raises the add success rate a lot')}",
    ]), InlineKeyboardMarkup(inline_keyboard=[
        [btn(f"Username Only {onoff(p['only_username'])}", "link", style="primary", callback_data="f:username")],
        [btn(f"Retry Failed {onoff(p['retry_failed'])}", "spin", style="primary", callback_data="f:retry")],
        [btn("- 1000", "dot", style="danger", callback_data="f:minus"),
         btn(f"{p['limit_n']}", "target", callback_data="noop"),
         btn("+ 1000", "dot2", style="success", callback_data="f:plus")],
        [btn("Home", "home", callback_data="p:home")]]), uid)


async def panel_results(chat_id, uid, batch_id=None):
    p = pref(uid)
    with udb(uid) as c:
        b = (c.execute("SELECT * FROM batches WHERE id=?", (batch_id,)).fetchone() if batch_id
             else c.execute("SELECT * FROM batches ORDER BY id DESC LIMIT 1").fetchone())
        if not b:
            return await show(chat_id, f"{E('info')} {sc('nothing scraped yet')}", back_kb(), uid)
        total = c.execute("SELECT COUNT(*) c FROM leads WHERE batch_id=?", (b["id"],)).fetchone()["c"]
        named = c.execute("SELECT COUNT(*) c FROM leads WHERE batch_id=? AND username!=''",
                          (b["id"],)).fetchone()["c"]
        done = c.execute("SELECT COUNT(*) c FROM leads WHERE batch_id=? AND status='added'",
                         (b["id"],)).fetchone()["c"]
    await show(chat_id, "\n".join([
        cap("results", "list"),
        kv("batch", b["id"], "box"),
        kv("source", esc(b["source_title"])[:26], "group"),
        kv("collected", total, "user"),
        kv("added", done, "ok"),
        kv("with username", named, "link"),
        kv("without", total - named, "ghost"),
        kv("addable", pending_count(uid, b["id"], bool(p["only_username"])), "target"),
        RULE,
        f"{E('info')} {sc('download the csv, or push them into one of your admin groups')}",
    ]), InlineKeyboardMarkup(inline_keyboard=[
        [btn("Download CSV", "save", style="primary", callback_data=f"x:csv:{b['id']}")],
        [btn("Add To Target", "rocket", style="success", callback_data=f"a:prep:{b['id']}")],
        [btn("Re-scan", "spin", style="primary", callback_data=f"s:hist:{b['id']}")],
        [btn("Clear Batch", "trash", style="danger", callback_data=f"x:del:{b['id']}")],
        [btn("Home", "home", callback_data="p:home")]]), uid)


async def panel_help(chat_id, uid):
    await show(chat_id, "\n".join([
        cap("how it works", "info"),
        f"{E('key')} <b>{sc('1 login')}</b>",
        sc("number with country code, code arrives in your app, 2fa supported"),
        f"{E('group')} <b>{sc('2 source')}</b>",
        sc("add the group, pick it, scan members or history"),
        f"{E('save')} <b>{sc('3 download')}</b>",
        sc("the csv holds id, username and name"),
        f"{E('target')} <b>{sc('4 target')}</b>",
        sc("search your admin groups, pick the one to fill"),
        f"{E('rocket')} <b>{sc('5 add')}</b>",
        sc(f"your account invites with {GAP_MIN:g} to {GAP_MAX:g}s random gaps"),
        RULE,
        f"{E('dot')} <b>{sc('free')}</b> ➛ {FREE_SCRAPE_DAY} {sc('scrapes per ist day')}, "
        f"{FREE_SCANS} {sc('scan')}, {FREE_CYCLE:g}s {sc('cycle')}",
        f"{E('crown')} <b>{sc('premium')}</b> ➛ {PREMIUM_PRICE} Rs {sc('for')} {PREMIUM_DAYS} {sc('days')}, "
        f"{sc('unlimited scrapes')}, {PREM_SCANS} {sc('parallel scans')}, {PREM_CYCLE:g}s {sc('cycle')}",
        RULE,
        f"{E('shield')} {sc('your account needs Add Users in the target')}",
        f"{E('time')} {sc('scrape quota resets at ist midnight')}",
        f"{E('dev')} {sc('brand erebus · dev')} {DEV_HANDLE}",
    ]), back_kb(), uid)


# ----------------------------------------------------------------------------
# Premium
# ----------------------------------------------------------------------------
def upi_link(uid):
    return (f"upi://pay?pa={UPI_ID}&pn={quote(UPI_NAME)}&am={PREMIUM_PRICE}"
            f"&cu=INR&tn={quote(f'Erebus premium {uid}')}")


def qr_bytes(data) -> Optional[bytes]:
    try:
        import qrcode
    except ImportError:
        return None
    try:
        buf = io.BytesIO()
        qrcode.make(data).save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


async def panel_premium(chat_id, uid):
    if is_premium(uid):
        return await show(chat_id, "\n".join([
            cap("premium active", "crown"),
            kv("left", hms(prem_left(uid)), "time"),
            kv("tier", sc("unlimited scrapes, 3 parallel scans, fast cycle"), "bolt"),
            RULE,
            f"{E('info')} {sc('renewing adds another week on top')}",
        ]), InlineKeyboardMarkup(inline_keyboard=[
            [btn("Extend", "cash", style="success", callback_data="pay:qr")],
            [btn("Home", "home", callback_data="p:home")]]), uid)

    await show(chat_id, "\n".join([
        cap("premium", "crown"),
        kv("price", f"{PREMIUM_PRICE} Rs", "cash"),
        kv("period", f"{PREMIUM_DAYS} {sc('days')}", "time"),
        kv("upi", esc(UPI_ID), "key"),
        RULE,
        f"{E('bolt')} <b>{sc('premium gives you')}</b>",
        f"{E('dot')} {sc('unlimited scrapes, no daily cap')}",
        f"{E('dot')} {sc('unlimited source groups')}",
        f"{E('dot')} {sc(f'{PREM_SCANS} parallel scans instead of {FREE_SCANS}')}",
        f"{E('dot')} {sc(f'{PREM_CYCLE:g}s scan cycle instead of {FREE_CYCLE:g}s')}",
        RULE,
        f"{E('qr')} {sc('tap pay now, scan the qr, then send the screenshot')}",
    ]), InlineKeyboardMarkup(inline_keyboard=[
        [btn("Pay Now · Show QR", "cash", style="success", callback_data="pay:qr")],
        [btn("Send Screenshot", "send", style="primary", callback_data="pay:proof")],
        [btn("Home", "home", callback_data="p:home")]]), uid)


async def send_qr(chat_id, uid):
    link = upi_link(uid)
    raw = qr_bytes(link)
    caption = "\n".join([
        cap("scan to pay", "qr"),
        kv("amount", f"{PREMIUM_PRICE} Rs", "cash"),
        kv("upi", esc(UPI_ID), "key"),
        kv("payee", esc(UPI_NAME), "user"),
        RULE,
        f"{E('info')} {sc('pay, then send the screenshot here as a photo')}",
        f"<code>{esc(link)}</code>",
    ])
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn("Send Screenshot Now", "send", style="success", callback_data="pay:proof")],
        [btn("Home", "home", callback_data="p:home")]])
    if raw:
        try:
            await bot.send_photo(chat_id, BufferedInputFile(raw, filename="upi.png"),
                                 caption=caption, reply_markup=kb)
            return
        except Exception:
            pass
    try:
        await bot.send_photo(chat_id, f"https://api.qrserver.com/v1/create-qr-code/?size=512x512&data={quote(link)}",
                             caption=caption, reply_markup=kb)
    except Exception as e:
        logging.exception("qr send failed")
        await notice(chat_id, f"{E('err')} {sc('qr failed')} <code>{esc(link)}</code>", ttl=0, uid=uid)


# ----------------------------------------------------------------------------
# FSM
# ----------------------------------------------------------------------------
class LG(StatesGroup):
    phone = State()
    code = State()
    password = State()


class SRC(StatesGroup):
    ref = State()


class TGT(StatesGroup):
    ref = State()


class ADM(StatesGroup):
    broadcast = State()


# ----------------------------------------------------------------------------
# Entry
# ----------------------------------------------------------------------------
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    if message.chat.type != "private":
        return await notice(message.chat.id, f"{E('bolt')} {sc('dm me to use the scraper')}", ttl=10)
    await state.clear()
    await eat(message)
    u_ensure(message.from_user)
    await panel_home(message.chat.id, message.from_user.id, hard=True)


@dp.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext):
    if message.chat.type != "private":
        return await notice(message.chat.id, f"{E('bolt')} {sc('dm me for the scraper')}", ttl=8)
    await state.clear()
    await eat(message)
    await panel_home(message.chat.id, message.from_user.id, hard=True)


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await eat(message)
    await notice(message.chat.id, f"{E('ok')} {sc('cancelled')}")


@dp.message(Command("logout"))
async def cmd_logout(message: Message):
    await drop_session(message.from_user.id)
    await eat(message)
    await drop_panel(message.from_user.id)
    await panel_account(message.chat.id, message.from_user.id)


@dp.message(Command("chatid"))
async def cmd_chatid(message: Message):
    await eat(message)
    await notice(message.chat.id, f"{E('pin')} <code>{message.chat.id}</code>", ttl=20)


# ----------------------------------------------------------------------------
# Panel routing
# ----------------------------------------------------------------------------
@dp.callback_query(F.data.startswith("p:"))
async def cb_panel(callback: CallbackQuery, state: FSMContext):
    await ack(callback)
    await state.clear()
    page = callback.data.split(":")[1]
    uid, cid = callback.from_user.id, callback.message.chat.id
    if page == "home":
        await panel_home(cid, uid)
    elif page == "acc":
        await panel_account(cid, uid)
    elif page == "src":
        await panel_sources(cid, uid)
    elif page == "tgt":
        await panel_targets(cid, uid)
    elif page == "filt":
        await panel_filters(cid, uid)
    elif page == "res":
        await panel_results(cid, uid)
    elif page == "prem":
        await panel_premium(cid, uid)
    elif page == "help":
        await panel_help(cid, uid)
    elif page == "adm":
        if uid != OWNER_ID:
            return
        await admin_panel(callback)


@dp.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery):
    await ack(callback)


@dp.callback_query(F.data.startswith("x:csv:"))
async def cb_csv(callback: CallbackQuery):
    await ack(callback)
    batch = int(callback.data.split(":")[2])
    with udb(callback.from_user.id) as c:
        rows = c.execute("SELECT user_id,username,name FROM leads WHERE batch_id=? LIMIT 5000",
                         (batch,)).fetchall()
    if not rows:
        return await notice(callback.message.chat.id, f"{E('warn')} {sc('batch is empty')}")
    body = "user_id;username;name\n" + "\n".join(f"{r['user_id']};{r['username']};{r['name']}" for r in rows)
    await bot.send_document(callback.from_user.id,
                            BufferedInputFile(body.encode(), filename=f"batch_{batch}.csv"),
                            caption=f"{E('save')} {sc('batch')} {batch} · {len(rows)}")


@dp.callback_query(F.data.startswith("x:del:"))
async def cb_del_batch(callback: CallbackQuery):
    await ack(callback, "Cleared.")
    batch = int(callback.data.split(":")[2])
    with udb(callback.from_user.id) as c:
        c.execute("DELETE FROM leads WHERE batch_id=?", (batch,))
        c.execute("DELETE FROM batches WHERE id=?", (batch,))
    await panel_home(callback.message.chat.id, callback.from_user.id)


@dp.callback_query(F.data.startswith("f:"))
async def cb_filter(callback: CallbackQuery):
    await ack(callback)
    uid, key = callback.from_user.id, callback.data.split(":")[1]
    p = pref(uid)
    if key == "username":
        set_pref(uid, only_username=0 if p["only_username"] else 1)
    elif key == "retry":
        set_pref(uid, retry_failed=0 if p["retry_failed"] else 1)
    elif key == "plus":
        set_pref(uid, limit_n=min(p["limit_n"] + 1000, SCRAPE_LIMIT))
    elif key == "minus":
        set_pref(uid, limit_n=max(p["limit_n"] - 1000, 200))
    await panel_filters(callback.message.chat.id, uid)


# ----------------------------------------------------------------------------
# Sources
# ----------------------------------------------------------------------------
@dp.callback_query(F.data == "s:add")
async def cb_add_source(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    if not is_premium(uid) and len(src_list(uid)) >= 1:
        await ack(callback, "Free slot in use, replacing it.", True)
    else:
        await ack(callback)
    await state.set_state(SRC.ref)
    await show(callback.message.chat.id, "\n".join([
        cap("add source", "group"),
        sc("send a username, t.me link or invite link"),
        f"<code>@group</code> · <code>t.me/+AbCdEf</code>",
        RULE,
        f"{E('info')} {sc('your account joins it automatically')}",
        (f"{E('warn')} {sc('free tier holds one source, this replaces it')}"
         if not is_premium(uid) else f"{E('crown')} {sc('premium, unlimited sources')}"),
    ]), back_kb(), uid)


@dp.message(StateFilter(SRC.ref))
async def save_source(message: Message, state: FSMContext):
    raw = (message.text or "").strip()
    uid = message.from_user.id
    await eat(message)
    if len(raw) < 3:
        return await notice(message.chat.id, f"{E('err')} {sc('send a link')}")
    if not sess_row(uid):
        await state.clear()
        return await panel_account(message.chat.id, uid)
    try:
        client = await get_client(uid)
        entity = await resolve_peer(client, raw)
        await ensure_member(client, entity)
    except Exception as e:
        return await notice(message.chat.id, f"{E('err')} <code>{esc(e)[:200]}</code>")
    await state.clear()
    if not is_premium(uid):
        with udb(uid) as c:
            c.execute("DELETE FROM sources")
    with udb(uid) as c:
        sid = c.execute("INSERT INTO sources(ref,title,created_at) VALUES(?,?,?)",
                        (raw, title_of(entity), time.time())).lastrowid
    set_pref(uid, source_id=sid)
    await panel_sources(message.chat.id, uid)


@dp.callback_query(F.data.startswith("s:pick:"))
async def cb_pick_source(callback: CallbackQuery):
    await ack(callback, "Picked.")
    set_pref(callback.from_user.id, source_id=int(callback.data.split(":")[2]))
    await panel_sources(callback.message.chat.id, callback.from_user.id)


@dp.callback_query(F.data.startswith("s:rm:"))
async def cb_rm_source(callback: CallbackQuery):
    await ack(callback, "Removed.")
    uid, sid = callback.from_user.id, int(callback.data.split(":")[2])
    with udb(uid) as c:
        c.execute("DELETE FROM sources WHERE id=?", (sid,))
    if pref(uid)["source_id"] == sid:
        set_pref(uid, source_id=0)
    await panel_sources(callback.message.chat.id, uid)


@dp.callback_query(F.data.startswith("s:leave:"))
async def cb_leave_source(callback: CallbackQuery):
    uid, sid = callback.from_user.id, int(callback.data.split(":")[2])
    with udb(uid) as c:
        r = c.execute("SELECT * FROM sources WHERE id=?", (sid,)).fetchone()
    try:
        client = await get_client(uid)
        entity = await resolve_peer(client, r["ref"])
        if isinstance(entity, types.Chat):
            await client(functions.messages.DeleteChatUserRequest(entity.id, "me"))
        else:
            await client(functions.channels.LeaveChannelRequest(entity))
        await ack(callback, "Left the group.")
    except Exception as e:
        await ack(callback, f"Failed: {e}", True)
    await panel_sources(callback.message.chat.id, uid)


@dp.callback_query(F.data.in_({"s:members", "s:history"}))
async def cb_start_scan(callback: CallbackQuery):
    uid = callback.from_user.id
    if not sess_row(uid):
        return await ack(callback, "Login first.", True)
    if not active_source(uid):
        return await ack(callback, "Pick a source first.", True)
    if len(scans_of(uid)) >= scan_cap(uid):
        await ack(callback, "One is already running.", True)
        return await scan_busy(callback.message.chat.id, uid)
    await ack(callback)
    mode = "members" if callback.data.endswith("members") else "history"
    spawn(run_scan(uid, callback.message.chat.id, mode))


@dp.callback_query(F.data.startswith("s:hist:"))
async def cb_hist(callback: CallbackQuery):
    uid = callback.from_user.id
    batch = int(callback.data.split(":")[2])
    if len(scans_of(uid)) >= scan_cap(uid):
        await ack(callback, "One is already running.", True)
        return await scan_busy(callback.message.chat.id, uid)
    await ack(callback)
    spawn(run_scan(uid, callback.message.chat.id, "history", batch))


@dp.callback_query(F.data.startswith("s:pause:"))
async def cb_pause(callback: CallbackQuery):
    s = scan_by_sid(callback.from_user.id, int(callback.data.split(":")[2]))
    if not s:
        return await ack(callback, "Scan ended.", True)
    s["ctl"]["pause"] = not s["ctl"]["pause"]
    await ack(callback, "Paused." if s["ctl"]["pause"] else "Resumed.")
    await safe_edit(s["msg"], scan_text(s["found"], 0, 0.0, s["ctl"]["pause"],
                                        callback.from_user.id, s["title"]), scan_kb(s["sid"]))


@dp.callback_query(F.data.startswith("s:stop:"))
async def cb_scan_stop(callback: CallbackQuery):
    s = scan_by_sid(callback.from_user.id, int(callback.data.split(":")[2]))
    if not s:
        return await ack(callback, "Scan ended.", True)
    s["ctl"]["stop"] = True
    await ack(callback, "Stopping.")


@dp.callback_query(F.data == "s:stopall")
async def cb_stopall(callback: CallbackQuery):
    lst = scans_of(callback.from_user.id)
    for s in lst:
        s["ctl"]["stop"] = True
    await ack(callback, f"Stopping {len(lst)}.")


# ----------------------------------------------------------------------------
# Targets
# ----------------------------------------------------------------------------
@dp.callback_query(F.data == "t:find")
async def cb_find_targets(callback: CallbackQuery):
    uid = callback.from_user.id
    if not sess_row(uid):
        return await ack(callback, "Login first.", True)
    await ack(callback, "Scanning...")
    spawn(run_discover(uid, callback.message.chat.id))


@dp.callback_query(F.data == "t:add")
async def cb_add_target(callback: CallbackQuery, state: FSMContext):
    await ack(callback)
    await state.set_state(TGT.ref)
    await show(callback.message.chat.id, "\n".join([
        cap("add target by link", "link"),
        sc("send @username, t.me link or numeric id"),
        f"{E('info')} {sc('/chatid inside the group gives the id')}",
        RULE,
        f"{E('shield')} {sc('your account must have Add Users there')}",
    ]), back_kb(), callback.from_user.id)


@dp.message(StateFilter(TGT.ref))
async def save_target(message: Message, state: FSMContext):
    raw = (message.text or "").strip()
    uid = message.from_user.id
    await eat(message)
    if not sess_row(uid):
        await state.clear()
        return await panel_account(message.chat.id, uid)
    try:
        client = await get_client(uid)
        entity = await resolve_peer(client, raw)
        await ensure_member(client, entity)
    except Exception as e:
        return await notice(message.chat.id, f"{E('err')} <code>{esc(e)[:200]}</code>")
    ok, why = await invite_check(client, entity)
    await state.clear()
    with udb(uid) as c:
        tid = c.execute("INSERT INTO targets(chat_id,title,access_hash,can_invite,source,created_at) "
                        "VALUES(?,?,?,?, 'manual', ?)",
                        (entity.id, title_of(entity), entity.access_hash or 0, 1 if ok else 0,
                         time.time())).lastrowid
    if ok:
        set_pref(uid, target_id=tid)
        await panel_targets(message.chat.id, uid)
    else:
        await rights_panel(message.chat.id, uid, why, 0)


@dp.callback_query(F.data.startswith("t:pick:"))
async def cb_pick_target(callback: CallbackQuery):
    uid = callback.from_user.id
    set_pref(uid, target_id=int(callback.data.split(":")[2]))
    await ack(callback, "Target picked.")
    b = last_batch(uid)
    p = pref(uid)
    if b and pending_count(uid, b["id"], bool(p["only_username"])):
        await panel_confirm(callback.message.chat.id, uid, b)
    else:
        await panel_targets(callback.message.chat.id, uid)


@dp.callback_query(F.data.startswith("t:rm:"))
async def cb_rm_target(callback: CallbackQuery):
    await ack(callback, "Removed.")
    uid, tid = callback.from_user.id, int(callback.data.split(":")[2])
    with udb(uid) as c:
        c.execute("DELETE FROM targets WHERE id=?", (tid,))
    if pref(uid)["target_id"] == tid:
        set_pref(uid, target_id=0)
    await panel_targets(callback.message.chat.id, uid)


@dp.callback_query(F.data.startswith("t:ver:"))
async def cb_ver_target(callback: CallbackQuery):
    uid, tid = callback.from_user.id, int(callback.data.split(":")[2])
    with udb(uid) as c:
        r = c.execute("SELECT * FROM targets WHERE id=?", (tid,)).fetchone()
    try:
        client = await get_client(uid)
        entity = await load_target_entity(client, uid, r)
        ok, why = await invite_check(client, entity)
    except Exception as e:
        ok, why = False, type(e).__name__
    with udb(uid) as c:
        c.execute("UPDATE targets SET can_invite=? WHERE id=?", (1 if ok else 0, tid))
    await ack(callback, ("OK: " + why) if ok else why, not ok)
    await panel_targets(callback.message.chat.id, uid)


# ----------------------------------------------------------------------------
# Add actions
# ----------------------------------------------------------------------------
async def panel_confirm(chat_id, uid, b):
    p = pref(uid)
    tgt = active_target(uid)
    addable = pending_count(uid, b["id"], bool(p["only_username"]))
    await show(chat_id, "\n".join([
        cap("confirm job", "rocket"),
        kv("batch", b["id"], "box"),
        kv("source", esc(b["source_title"])[:26], "group"),
        kv("target", esc(tgt["title"])[:26] if tgt else "—", "target"),
        kv("addable", min(addable, quota_left(uid)), "user"),
        kv("gap", sc(f"{GAP_MIN:g} - {GAP_MAX:g}s random"), "bolt"),
        RULE,
        f"{E('warn')} {sc('your account invites, keep it alive')}",
    ]), InlineKeyboardMarkup(inline_keyboard=[
        [btn("Start", "rocket", style="success", callback_data=f"a:go:{b['id']}")],
        [btn("Change Target", "target", style="primary", callback_data="p:tgt")],
        [btn("Cancel", "err", style="danger", callback_data="p:home")]]), uid)


@dp.callback_query(F.data.startswith("a:prep:"))
async def cb_prep(callback: CallbackQuery):
    uid = callback.from_user.id
    batch = int(callback.data.split(":")[2])
    p = pref(uid)
    with udb(uid) as c:
        b = c.execute("SELECT * FROM batches WHERE id=?", (batch,)).fetchone()
    if not b:
        return await ack(callback, "Batch gone.", True)
    addable = pending_count(uid, batch, bool(p["only_username"]))
    if not addable:
        return await ack(callback, "Nothing passes the filters.", True)
    if not active_target(uid):
        await ack(callback, "Pick a target first.", True)
        return await panel_targets(callback.message.chat.id, uid)
    await ack(callback)
    await panel_confirm(callback.message.chat.id, uid, b)


@dp.callback_query(F.data.startswith("a:go:"))
async def cb_go(callback: CallbackQuery):
    uid = callback.from_user.id
    batch = int(callback.data.split(":")[2])
    await ack(callback)
    spawn(run_add(uid, callback.message.chat.id, batch))


@dp.callback_query(F.data.startswith("a:force:"))
async def cb_force(callback: CallbackQuery):
    uid = callback.from_user.id
    batch = int(callback.data.split(":")[2])
    await ack(callback, "Forcing.")
    spawn(run_add(uid, callback.message.chat.id, batch, force=True))


@dp.callback_query(F.data == "a:stop")
async def cb_stop(callback: CallbackQuery):
    job = JOBS.get(callback.from_user.id)
    if not job:
        return await ack(callback, "No job.", True)
    job["stop"] = True
    await ack(callback, "Stopping now.")
    try:
        await show(callback.message.chat.id, job_text(job), job_kb(), callback.from_user.id)
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Payment
# ----------------------------------------------------------------------------
@dp.callback_query(F.data == "pay:qr")
async def cb_pay_qr(callback: CallbackQuery):
    await ack(callback)
    await send_qr(callback.message.chat.id, callback.from_user.id)


@dp.callback_query(F.data == "pay:proof")
async def cb_pay_proof(callback: CallbackQuery):
    await ack(callback, "Send the screenshot as a photo.")
    await notice(callback.message.chat.id, "\n".join([
        cap("send the screenshot", "send"),
        kv("amount", f"{PREMIUM_PRICE} Rs", "cash"),
        kv("upi", esc(UPI_ID), "key"),
        f"{E('info')} {sc('just send the photo here, no command needed')}",
    ]), ttl=25, uid=callback.from_user.id)


@dp.message(F.photo | F.document)
async def receive_proof(message: Message, state: FSMContext):
    if message.chat.type != "private" or not message.from_user:
        return
    uid = message.from_user.id
    now = time.time()
    if now - PAY_LOCK.get(uid, 0) < 5:
        return
    PAY_LOCK[uid] = now
    file_id = message.photo[-1].file_id if message.photo else message.document.file_id
    await eat(message)
    with mdb() as c:
        pid = c.execute("INSERT INTO payments(user_id,name,created_at) VALUES(?,?,?)",
                        (uid, message.from_user.full_name, now)).lastrowid
    caption = "\n".join([
        cap("new payment", "cash"),
        kv("user", esc(message.from_user.full_name), "user"),
        kv("handle", f"@{message.from_user.username}" if message.from_user.username else "—", "link"),
        kv("id", uid, "key"),
        kv("amount", f"{PREMIUM_PRICE} Rs", "cash"),
        kv("proof", pid, "box"),
        kv("premium now", sc("yes" if is_premium(uid) else "no"), "crown"),
    ])
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn("Approve 7 Days", "ok", style="success", callback_data=f"pay:ok:{pid}"),
         btn("Reject", "err", style="danger", callback_data=f"pay:no:{pid}")],
        [btn("Open User", "user", callback_data=f"adm:c:{uid}")]])
    try:
        await bot.send_photo(OWNER_ID, file_id, caption=caption, reply_markup=kb)
    except Exception as e:
        logging.exception("proof forward failed")
        await notice(OWNER_ID, f"{E('err')} {sc('proof forward failed')} <code>{esc(e)[:120]}</code>")
    await notice(message.chat.id, "\n".join([
        f"{E('ok')} {sc('proof sent for review')}",
        f"{E('time')} {sc('premium activates on approval')}"]), ttl=10, uid=uid)
    await panel_premium(message.chat.id, uid)


@dp.callback_query(F.data.startswith("pay:ok:"))
async def cb_pay_ok(callback: CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        return await ack(callback, "Owner only.", True)
    pid = int(callback.data.split(":")[2])
    with mdb() as c:
        row = c.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone()
        if not row or row["status"] != "pending":
            return await ack(callback, "Already decided.", True)
        c.execute("UPDATE payments SET status='approved', decided_at=? WHERE id=?", (time.time(), pid))
    grant_premium(row["user_id"])
    await ack(callback, "Approved.")
    try:
        await callback.message.edit_caption(
            caption=f"{callback.message.caption}\n\n{E('ok')} <b>{sc('approved')}</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[btn("Open User", "user",
                                                                   callback_data=f"adm:c:{row['user_id']}")]]))
    except Exception:
        pass
    await notice(row["user_id"], "\n".join([
        f"{E('crown')} {sc('premium activated')}",
        f"{E('time')} {sc('valid for')} {PREMIUM_DAYS} {sc('days')}",
        f"{E('bolt')} {sc('unlimited scrapes and 3 parallel scans unlocked')}"]), ttl=15)


@dp.callback_query(F.data.startswith("pay:no:"))
async def cb_pay_no(callback: CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        return await ack(callback, "Owner only.", True)
    pid = int(callback.data.split(":")[2])
    with mdb() as c:
        row = c.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone()
        if not row or row["status"] != "pending":
            return await ack(callback, "Already decided.", True)
        c.execute("UPDATE payments SET status='rejected', decided_at=? WHERE id=?", (time.time(), pid))
    await ack(callback, "Rejected.")
    try:
        await callback.message.edit_caption(
            caption=f"{callback.message.caption}\n\n{E('err')} <b>{sc('rejected')}</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[btn("Open User", "user",
                                                                   callback_data=f"adm:c:{row['user_id']}")]]))
    except Exception:
        pass
    await notice(row["user_id"], "\n".join([
        f"{E('err')} {sc('payment rejected')}",
        f"{E('info')} {sc('check the amount and resend the screenshot')}"]), ttl=15)


# ----------------------------------------------------------------------------
# Login
# ----------------------------------------------------------------------------
@dp.callback_query(F.data.startswith("l:"))
async def cb_login(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    act = callback.data.split(":")[1]
    if act == "out":
        await ack(callback, "Logged out.")
        await drop_session(uid)
        return await panel_account(callback.message.chat.id, uid)
    if act == "test":
        try:
            client = await get_client(uid)
            me = await client.get_me()
            return await ack(callback, f"Alive: {me.first_name}", True)
        except Exception as e:
            return await ack(callback, f"Dead: {type(e).__name__}", True)
    await ack(callback)
    await state.set_state(LG.phone)
    await show(callback.message.chat.id, "\n".join([
        cap("link account", "key"),
        sc("send your number with country code"),
        f"<code>+91 98xxxxxx12</code> · <code>+44 7xxx xxxxxx</code> · <code>+7 9xx xxx xx xx</code>",
        RULE,
        f"{E('lock')} {sc('code arrives in your telegram app, message deleted after reading')}",
        f"{E('warn')} {sc('2fa password asked only if you have one')}",
    ]), back_kb(), uid)


@dp.message(StateFilter(LG.phone))
async def login_phone(message: Message, state: FSMContext):
    phone = norm_phone(message.text)
    await eat(message)
    if not phone:
        return await notice(message.chat.id, f"{E('err')} {sc('invalid, example')} <code>+919876543210</code>")
    await notice(message.chat.id, f"{E('wait')} {sc('requesting code')}", ttl=5)
    client = new_client(StringSession())
    try:
        await client.connect()
        sent = await client.send_code_request(phone)
    except FloodWaitError as e:
        await client.disconnect()
        return await notice(message.chat.id, f"{E('time')} {sc('flood wait')} {e.seconds}s")
    except Exception as e:
        await client.disconnect()
        return await notice(message.chat.id, f"{E('err')} <code>{esc(type(e).__name__)}: {esc(str(e))[:160]}</code>")
    PENDING[message.from_user.id] = {"client": client, "phone": phone, "hash": sent.phone_code_hash}
    await state.set_state(LG.code)
    await show(message.chat.id, "\n".join([cap("code sent", "key"), kv("number", esc(phone), "phone"),
                                           sc("send the code, spaces fine")]), back_kb(), message.from_user.id)


@dp.message(StateFilter(LG.code))
async def login_code(message: Message, state: FSMContext):
    data = PENDING.get(message.from_user.id)
    await eat(message)
    if not data:
        await state.clear()
        return await notice(message.chat.id, f"{E('err')} {sc('expired, start again')}")
    try:
        await data["client"].sign_in(data["phone"], re.sub(r"\D", "", message.text or ""),
                                     phone_code_hash=data["hash"])
    except SessionPasswordNeededError:
        await state.set_state(LG.password)
        return await show(message.chat.id, "\n".join([cap("two step", "lock"),
                                                      sc("send your 2fa password")]),
                          back_kb(), message.from_user.id)
    except PhoneCodeInvalidError:
        return await notice(message.chat.id, f"{E('err')} {sc('wrong code')}")
    except PhoneCodeExpiredError:
        PENDING.pop(message.from_user.id, None)
        await state.clear()
        return await notice(message.chat.id, f"{E('err')} {sc('code expired')}")
    except FloodWaitError as e:
        return await notice(message.chat.id, f"{E('time')} {sc('flood wait')} {e.seconds}s")
    await finish_login(message, state)


@dp.message(StateFilter(LG.password))
async def login_password(message: Message, state: FSMContext):
    data = PENDING.get(message.from_user.id)
    pw = (message.text or "").strip()
    await eat(message)
    if not data:
        await state.clear()
        return await notice(message.chat.id, f"{E('err')} {sc('expired, start again')}")
    try:
        await data["client"].sign_in(password=pw)
    except Exception as e:
        return await notice(message.chat.id, f"{E('err')} <code>{esc(type(e).__name__)}: {esc(str(e))[:160]}</code>")
    await finish_login(message, state)


async def finish_login(message: Message, state: FSMContext):
    uid = message.from_user.id
    data = PENDING.pop(uid, None)
    await state.clear()
    if not data:
        return
    client = data["client"]
    try:
        me = await client.get_me()
        save_session(uid, StringSession.save(client.session), data["phone"], me.id,
                     " ".join(filter(None, [me.first_name, me.last_name]))[:40])
        CLIENTS[uid] = client
    except Exception as e:
        try:
            await client.disconnect()
        except Exception:
            pass
        return await notice(message.chat.id, f"{E('err')} <code>{esc(e)[:200]}</code>")
    await notice(message.chat.id, f"{E('ok')} {sc('linked')} {esc(me.first_name)}")
    await panel_account(message.chat.id, uid)


# ----------------------------------------------------------------------------
# Admin
# ----------------------------------------------------------------------------
def admin_text():
    today = time.strftime("%Y-%m-%d")
    with mdb() as c:
        users = c.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
        sess = c.execute("SELECT COUNT(*) c FROM sessions").fetchone()["c"]
        adds = c.execute("SELECT COALESCE(SUM(adds_today),0) s FROM users WHERE adds_date=?",
                         (today,)).fetchone()["s"]
        bans = c.execute("SELECT COUNT(*) c FROM users WHERE is_banned=1").fetchone()["c"]
        prem = c.execute("SELECT COUNT(*) c FROM users WHERE premium_until>?", (time.time(),)).fetchone()["c"]
        pend = c.execute("SELECT COUNT(*) c FROM payments WHERE status='pending'").fetchone()["c"]
    return "\n".join([
        cap("admin panel", "shield"),
        kv("users", users, "user"), kv("sessions", sess, "phone"),
        kv("premium", prem, "crown"), kv("pending pay", pend, "cash"),
        kv("adds today", adds, "rocket"), kv("banned", bans, "err"),
        RULE,
        kv("jobs", len(JOBS), "wait"), kv("scans", sum(len(v) for v in SCANS.values()), "spin"),
        kv("uptime", hms(time.time() - STARTED_AT), "time"),
    ])


def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn("Users", "user", style="primary", callback_data="adm:u:0"),
         btn("Payments", "cash", style="success", callback_data="adm:pay:0")],
        [btn("Broadcast", "bell", style="success", callback_data="adm:bc")],
        [btn("Stop All", "stop", style="danger", callback_data="adm:stopall")],
        [btn("Home", "home", callback_data="p:home")]])


async def admin_panel(callback: CallbackQuery):
    await show(callback.message.chat.id, admin_text(), admin_kb(), OWNER_ID)


async def admin_users(callback: CallbackQuery, page: int):
    with mdb() as c:
        rows = c.execute("SELECT * FROM users ORDER BY joined_at DESC LIMIT 8 OFFSET ?", (page * 8,)).fetchall()
    kb = [[btn((r["name"] or str(r["user_id"]))[:18], "user",
               style="danger" if r["is_banned"] else "primary", callback_data=f"adm:c:{r['user_id']}")]
          for r in rows]
    nav = []
    if page:
        nav.append(btn("Prev", "dot", callback_data=f"adm:u:{page - 1}"))
    if len(rows) == 8:
        nav.append(btn("Next", "dot2", callback_data=f"adm:u:{page + 1}"))
    if nav:
        kb.append(nav)
    kb.append([btn("Back", "home", callback_data="p:adm")])
    await show(callback.message.chat.id, f"{E('user')} {sc('users')} · {sc('page')} {page + 1}",
               InlineKeyboardMarkup(inline_keyboard=kb), OWNER_ID)


async def admin_payments(callback: CallbackQuery, page: int):
    with mdb() as c:
        rows = c.execute("SELECT * FROM payments WHERE status='pending' ORDER BY id DESC LIMIT 6 OFFSET ?",
                         (page * 6,)).fetchall()
    if not rows:
        return await show(callback.message.chat.id, f"{E('cash')} {sc('no pending payments')}",
                          InlineKeyboardMarkup(inline_keyboard=[
                              [btn("Back", "home", callback_data="p:adm")]]), OWNER_ID)
    lines = [cap("pending payments", "cash")]
    kb = []
    for r in rows:
        lines.append(f"{E('dot')} <code>{r['id']}</code> <b>{esc(r['name'] or r['user_id'])}</b>")
        kb.append([btn(f"#{r['id']} Approve", "ok", style="success", callback_data=f"pay:ok:{r['id']}"),
                   btn(f"#{r['id']} Reject", "err", style="danger", callback_data=f"pay:no:{r['id']}")])
    kb.append([btn("Back", "home", callback_data="p:adm")])
    await show(callback.message.chat.id, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=kb), OWNER_ID)


async def admin_card(callback: CallbackQuery, uid: int):
    r = u_get(uid)
    if not r:
        return await ack(callback, "User gone.", True)
    s = sess_row(uid)
    with udb(uid) as c:
        leads = c.execute("SELECT COUNT(*) c FROM leads").fetchone()["c"]
    await show(callback.message.chat.id, "\n".join([
        cap("user card", "user"),
        kv("name", esc(r["name"] or "—"), "user"),
        kv("handle", f"@{r['username']}" if r["username"] else "—", "link"),
        kv("id", uid, "key"),
        kv("session", esc(s["phone"]) if s else sc("none"), "phone"),
        kv("leads", leads, "down"),
        kv("premium", hms(prem_left(uid)) if is_premium(uid) else sc("no"), "crown"),
        kv("state", sc("banned" if r["is_banned"] else "normal"), "warn"),
    ]), InlineKeyboardMarkup(inline_keyboard=[
        [btn("Unban" if r["is_banned"] else "Ban", "lock", style="danger", callback_data=f"adm:ban:{uid}"),
         btn("Grant 7d", "crown", style="success", callback_data=f"adm:prem:{uid}")],
        [btn("Reset Quota", "spin", style="primary", callback_data=f"adm:q:{uid}"),
         btn("Kill Session", "door", style="danger", callback_data=f"adm:s:{uid}")],
        [btn("Back", "home", callback_data="adm:u:0")]]), OWNER_ID)


@dp.callback_query(F.data.startswith("adm:"))
async def cb_admin(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        return await ack(callback, "Owner only.", True)
    parts = callback.data.split(":")
    act = parts[1]
    if act == "stopall":
        for j in JOBS.values():
            j["stop"] = True
        for lst in SCANS.values():
            for s in lst:
                s["ctl"]["stop"] = True
        return await ack(callback, "Stopping everything.", True)
    if act == "bc":
        await ack(callback)
        await state.set_state(ADM.broadcast)
        return await show(callback.message.chat.id, f"{E('bell')} {sc('send the broadcast text')}",
                          back_kb(), OWNER_ID)

    await ack(callback)
    if act == "u":
        return await admin_users(callback, int(parts[2]))
    if act == "pay":
        return await admin_payments(callback, int(parts[2]))
    if act == "c":
        return await admin_card(callback, int(parts[2]))
    if act in ("ban", "prem", "q", "s"):
        uid = int(parts[2])
        r = u_get(uid)
        if not r:
            return
        if act == "ban":
            with mdb() as c:
                c.execute("UPDATE users SET is_banned=? WHERE user_id=?", (0 if r["is_banned"] else 1, uid))
        elif act == "prem":
            grant_premium(uid)
        elif act == "q":
            quota_reset(uid)
        else:
            await drop_session(uid)
        return await admin_card(callback, uid)


@dp.message(StateFilter(ADM.broadcast))
async def do_broadcast(message: Message, state: FSMContext):
    await state.clear()
    text = message.html_text
    await eat(message)
    with mdb() as c:
        ids = [r["user_id"] for r in c.execute("SELECT user_id FROM users WHERE is_banned=0").fetchall()]
    sent = 0
    st = await notice(message.chat.id, f"{E('spin')} {sc('broadcasting')} {len(ids)}", ttl=0)
    for uid in ids:
        try:
            await bot.send_message(uid, text)
            sent += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
        except Exception:
            pass
        await asyncio.sleep(0.05)
    try:
        await st.edit_text(f"{E('ok')} {sc('delivered')} {sent}/{len(ids)}")
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Boot
# ----------------------------------------------------------------------------
async def setup_emoji():
    global MSG_EMOJI_OK, BTN_ICON_OK
    MSG_EMOJI_OK = BTN_ICON_OK = False
    if not EMOJI_IDS or not OWNER_ID:
        return "emoji off"
    notes = []
    ids = sorted(set(EMOJI_IDS.values()))
    try:
        valid = set()
        for i in range(0, len(ids), 200):
            for s in await bot.get_custom_emoji_stickers(ids[i:i + 200]):
                valid.add(s.custom_emoji_id)
        for n in [k for k, v in EMOJI_IDS.items() if v not in valid]:
            EMOJI_IDS.pop(n)
            notes.append(f"invalid {n}")
    except Exception as e:
        notes.append(str(e))
    if not EMOJI_IDS:
        return "emoji none valid"
    name, cid = next(iter(EMOJI_IDS.items()))
    try:
        m = await bot.send_message(OWNER_ID, f'<tg-emoji emoji-id="{cid}">{EMOJI.get(name, "•")}</tg-emoji>')
        MSG_EMOJI_OK = any(e.type == "custom_emoji" for e in (m.entities or []))
        await m.delete()
    except Exception as e:
        notes.append(str(e))
    if HAS_ICON:
        try:
            m = await bot.send_message(OWNER_ID, "t", reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="t", icon_custom_emoji_id=cid)]]))
            BTN_ICON_OK = True
            await m.delete()
        except Exception as e:
            notes.append(str(e))
    return f"msg {MSG_EMOJI_OK} btn {BTN_ICON_OK} colour {HAS_STYLE} " + " ".join(notes)


class BanWall(BaseMiddleware):
    async def __call__(self, handler, event, data):
        u = getattr(event, "from_user", None)
        if u and u.id != OWNER_ID and is_banned(u.id):
            if isinstance(event, CallbackQuery):
                await ack(event, "Banned.", True)
            else:
                await event.answer(f"{E('lock')} {sc('banned')}")
            return
        return await handler(event, data)


dp.message.middleware(BanWall())
dp.callback_query.middleware(BanWall())


async def main():
    global BOT_ID, BOT_USERNAME
    init_main()
    me = await bot.get_me()
    BOT_ID, BOT_USERNAME = me.id, me.username or ""
    keep_alive()
    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="Dashboard"),
            BotCommand(command="menu", description="Dashboard"),
            BotCommand(command="logout", description="Unlink account"),
            BotCommand(command="chatid", description="Show this chat id"),
        ], scope=BotCommandScopeDefault())
    except Exception:
        pass
    await bot.delete_webhook(drop_pending_updates=True)
    print(await setup_emoji())
    logging.info("up as @%s", BOT_USERNAME)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
