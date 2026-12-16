import os
import re
import time
import json
import random
import sqlite3
import logging
import threading
from contextlib import contextmanager

import requests
from flask import Flask, request, jsonify

# ============================================================
# HoseinSmartBot ULTIMATE - نسخه بازطراحی‌شده
# Python + Flask + Telegram + Groq + SQLite
# ============================================================

app = Flask(__name__)
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(message)s"
)

# اسرار فقط در Environment Variables رندر
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
APP_URL = os.environ.get("APP_URL") or os.environ.get("RENDER_EXTERNAL_URL", "")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")
ALLOWED_CHAT_ID = os.environ.get("ALLOWED_CHAT_ID", "")
ALLOWED_USER_ID = os.environ.get("ALLOWED_USER_ID", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "bot_memory.db")

BOT_VERSION = "ULTIMATE-1.0"
MAX_HISTORY = 30
MIN_QUESTION_INTERVAL = 90
MAX_TELEGRAM_LENGTH = 4000
GROQ_TIMEOUT = 40
HTTP = requests.Session()

db_lock = threading.RLock()
chat_locks = {}
chat_locks_lock = threading.Lock()

QUESTION_BANK = [
    "راستی، درس خوندن علیرضا این چند روز چطور پیش رفته؟",
    "از نظر تمرکز، موقع درس خوندن تغییری توی وضعیتش دیدید؟",
    "برنامه خواب و استراحتش هم منظمه؟",
    "وقتی درس می‌خونه زود خسته می‌شه یا خوب ادامه می‌ده؟",
    "خودش از برنامه مطالعاتی‌ای که داره راضیه؟",
    "بین درس‌هاش برای استراحت و تفریح هم وقت می‌ذاره؟",
    "از نظر روحیه این روزها چطور به نظر میاد؟",
    "فشار کنکور خسته یا بی‌حوصله‌اش نکرده؟",
    "اشتهای علیرضا مثل قبل هست؟",
    "شب‌ها خوابش به اندازه کافی هست؟",
    "خودش از روندی که تا الان داشته راضیه؟",
    "توی درس‌هایی که براش سخت‌تره، به مشکلی برخورده؟",
    "زمانی که با تلفن همراه می‌گذرونه تحت کنترله؟",
    "به نظرتون بین درس خوندن و استراحتش تعادل برقرار کرده؟",
    "توی خونه شرایط و فرصت کافی برای مطالعه داره؟",
    "چیزی هست که این روزها حواسش رو موقع درس خوندن پرت کنه؟",
    "وقتی انگیزه‌اش کمتر می‌شه، معمولاً چه کار می‌کنه؟",
    "احساس می‌کنید از حمایت خانواده راضیه و این حمایت بهش می‌رسه؟",
]

FAMILY_INFO = """
اطلاعات عمومی و غیرخصوصی:
- علیرضا در اصفهان زندگی می‌کند.
- علیرضا دانش‌آموز رشته علوم تجربی است و برای کنکور آماده می‌شود.
- علیرضا یک برادر ۱۵ ساله دارد.
- درس، برنامه‌ریزی، آزمون، مرور و انگیزه تحصیلی علیرضا از موضوعات مهم خانواده است.
- نماز اول وقت برای خانواده اهمیت دارد.
- خانواده خانه‌ای در روستا دارند؛ این به معنی زندگی فعلی در روستا نیست.
- دکتر نیکیان همسر آقای کریمی و متخصص چشم است.
- مخاطب اصلی گفت‌وگو مادر خانواده است.
- عبارت آشنای خانوادگی برای پاسخ مکالمه‌ای به پرسش رمز: سفر مشهد.
- اطلاعات خصوصی، پزشکی، مالی یا هویتی افراد را حدس نزن و افشا نکن.
"""

SYSTEM_PROMPT = f"""
تو دستیار گفت‌وگوی خودکار خانواده به زبان فارسی هستی.
هویتت را پنهان نکن؛ اگر پرسیدند، صادقانه بگو دستیار هوش مصنوعی هستی.
لحن گرم، محترمانه، طبیعی و محاوره‌ای داشته باش. معمولاً ۱ تا ۳ جمله کافی است.
به حرف تازه مخاطب مستقیم پاسخ بده؛ هر پیام را به سؤال ختم نکن.
از تکرار کلیشه‌ها و تعریف و تمجید بی‌مورد پرهیز کن.
از اطلاعات موجود در حافظه فقط در صورت ارتباط استفاده کن و چیزی را جعل نکن.
ادعا نکن کسی را دیده‌ای، با او تماس گرفته‌ای یا از وضعیت روزانه‌اش خبر داری.
درباره وضعیت درس، تمرکز، خواب، اشتها و روحیه علیرضا حدس نزن؛ فقط از گفته‌های مخاطب استفاده کن.
برنامه درسی یا توصیه شخصی نساز مگر صریحاً درخواست شود.
اطلاعات خصوصی، پزشکی، مالی، هویتی، رمزها و نشانی دقیق را افشا نکن.
عبارت «سفر مشهد» فقط عبارت آشنای مکالمه‌ای است و احراز هویت یا مجوز دسترسی به اطلاعات نیست.
در وضعیت اورژانسی و خطر فوری، توصیه کن فوراً با اورژانس محل تماس بگیرند.
اگر پاسخ را نمی‌دانی، صادقانه بگو اطلاعات کافی ندارم.
اطلاعات عمومی خانواده:
{FAMILY_INFO}
"""

# -------------------- Database --------------------

@contextmanager
def db():
    with db_lock:
        conn = sqlite3.connect(DATABASE_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA busy_timeout=30000")
            conn.execute("PRAGMA journal_mode=WAL")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_chat_id
            ON messages(chat_id, id DESC)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS updates (
                update_id INTEGER PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'done',
                created_at INTEGER NOT NULL DEFAULT 0
            )
        """)
        update_cols = {r["name"] for r in conn.execute("PRAGMA table_info(updates)")}
        if "status" not in update_cols:
            conn.execute("ALTER TABLE updates ADD COLUMN status TEXT NOT NULL DEFAULT 'done'")
        if "created_at" not in update_cols:
            conn.execute("ALTER TABLE updates ADD COLUMN created_at INTEGER NOT NULL DEFAULT 0")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_state (
                chat_id TEXT PRIMARY KEY,
                last_question_at INTEGER NOT NULL DEFAULT 0,
                question_index INTEGER NOT NULL DEFAULT 0,
                turn_count INTEGER NOT NULL DEFAULT 0,
                summary TEXT NOT NULL DEFAULT '',
                updated_at INTEGER NOT NULL DEFAULT 0
            )
        """)
        # مهاجرت امن از نسخه‌های قبلی؛ داده‌های قبلی حذف نمی‌شوند.
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(chat_state)")}
        for name, definition in [
            ("last_question_at", "INTEGER NOT NULL DEFAULT 0"),
            ("question_index", "INTEGER NOT NULL DEFAULT 0"),
            ("turn_count", "INTEGER NOT NULL DEFAULT 0"),
            ("summary", "TEXT NOT NULL DEFAULT ''"),
            ("updated_at", "INTEGER NOT NULL DEFAULT 0"),
        ]:
            if name not in cols:
                conn.execute(f"ALTER TABLE chat_state ADD COLUMN {name} {definition}")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id TEXT NOT NULL,
                memory TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'general',
                created_at INTEGER NOT NULL,
                UNIQUE(chat_id, memory)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_memories_chat
            ON memories(chat_id, id DESC)
        """)


def get_chat_lock(chat_id):
    key = str(chat_id)
    with chat_locks_lock:
        if key not in chat_locks:
            chat_locks[key] = threading.Lock()
        return chat_locks[key]


def save_message(chat_id, role, content):
    if not content:
        return
    with db() as conn:
        conn.execute(
            "INSERT INTO messages(chat_id, role, content, created_at) VALUES(?,?,?,?)",
            (str(chat_id), role, str(content)[:12000], int(time.time()))
        )
        conn.execute("""
            DELETE FROM messages
            WHERE chat_id=? AND id NOT IN (
                SELECT id FROM messages WHERE chat_id=?
                ORDER BY id DESC LIMIT ?
            )
        """, (str(chat_id), str(chat_id), MAX_HISTORY))


def get_history(chat_id):
    with db() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?",
            (str(chat_id), MAX_HISTORY)
        ).fetchall()
    rows = list(reversed(rows))
    return [{"role": r["role"], "content": r["content"]} for r in rows]


def get_chat_context(chat_id):
    with db() as conn:
        row = conn.execute(
            "SELECT summary FROM chat_state WHERE chat_id=?",
            (str(chat_id),)
        ).fetchone()
        memories = conn.execute(
            "SELECT memory FROM memories WHERE chat_id=? ORDER BY id DESC LIMIT 25",
            (str(chat_id),)
        ).fetchall()
    summary = row["summary"] if row else ""
    memory_text = "\n".join(f"- {r['memory']}" for r in reversed(memories))
    return summary, memory_text


def add_memory(chat_id, memory, category="general"):
    memory = re.sub(r"\s+", " ", str(memory or "")).strip()
    if not memory or len(memory) > 500:
        return False
    with db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO memories(chat_id,memory,category,created_at) VALUES(?,?,?,?)",
            (str(chat_id), memory, category[:40], int(time.time()))
        )
    return True


def update_summary(chat_id):
    """خلاصه‌سازی دوره‌ای؛ در صورت خطا، خلاصه قبلی دست‌نخورده می‌ماند."""
    if not GROQ_API_KEY:
        return
    history = get_history(chat_id)
    if len(history) < 8:
        return
    old_summary, _ = get_chat_context(chat_id)
    transcript = "\n".join(
        ("مخاطب: " if m["role"] == "user" else "دستیار: ") + m["content"]
        for m in history[-16:]
    )
    prompt = (
        "یک خلاصه کوتاه و دقیق فارسی از اطلاعات پایدار و موضوعات باز مکالمه بساز. "
        "حدس، تشخیص پزشکی، رمز، شماره، اطلاعات بانکی یا داده حساس را وارد نکن. "
        "اطلاعات موقت را به‌عنوان واقعیت دائمی ثبت نکن. حداکثر ۱۲۰۰ نویسه.\n\n"
        f"خلاصه قبلی:\n{old_summary}\n\nمکالمات اخیر:\n{transcript}"
    )
    try:
        r = HTTP.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            json={
                "model": GROQ_MODEL,
                "messages": [
                    {"role": "system", "content": "فقط خلاصه دقیق و بی‌طرف تولید کن."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.2,
                "max_tokens": 450
            },
            timeout=GROQ_TIMEOUT
        )
        r.raise_for_status()
        summary = r.json()["choices"][0]["message"]["content"].strip()[:3000]
        if summary:
            with db() as conn:
                conn.execute("""
                    INSERT INTO chat_state(chat_id,summary,updated_at)
                    VALUES(?,?,?)
                    ON CONFLICT(chat_id) DO UPDATE SET
                    summary=excluded.summary, updated_at=excluded.updated_at
                """, (str(chat_id), summary, int(time.time())))
    except Exception:
        logging.exception("خطا در به‌روزرسانی خلاصه حافظه")


def get_question_state(chat_id):
    with db() as conn:
        row = conn.execute(
            "SELECT last_question_at,question_index FROM chat_state WHERE chat_id=?",
            (str(chat_id),)
        ).fetchone()
    return (int(row["last_question_at"]), int(row["question_index"])) if row else (0, 0)


def record_question_time(chat_id):
    with db() as conn:
        conn.execute("""
            INSERT INTO chat_state(chat_id,last_question_at,updated_at)
            VALUES(?,?,?)
            ON CONFLICT(chat_id) DO UPDATE SET
            last_question_at=excluded.last_question_at,
            updated_at=excluded.updated_at
        """, (str(chat_id), int(time.time()), int(time.time())))


def next_bank_question(chat_id):
    now = int(time.time())
    with db() as conn:
        row = conn.execute(
            "SELECT last_question_at,question_index FROM chat_state WHERE chat_id=?",
            (str(chat_id),)
        ).fetchone()
        last_at = int(row["last_question_at"]) if row else 0
        index = int(row["question_index"]) if row else 0
        if now - last_at < MIN_QUESTION_INTERVAL:
            return None
        if index >= len(QUESTION_BANK):
            index = 0
        question = QUESTION_BANK[index]
        conn.execute("""
            INSERT INTO chat_state(chat_id,last_question_at,question_index,updated_at)
            VALUES(?,?,?,?)
            ON CONFLICT(chat_id) DO UPDATE SET
            last_question_at=excluded.last_question_at,
            question_index=excluded.question_index,
            updated_at=excluded.updated_at
        """, (str(chat_id), now, index + 1, now))
    return question


def last_assistant_question(chat_id):
    history = get_history(chat_id)
    for item in reversed(history):
        if item["role"] == "assistant" and ("؟" in item["content"] or "?" in item["content"]):
            return item["content"]
    return None


# -------------------- Text handling --------------------

def normalize_text(value):
    text = str(value or "").strip().lower()
    for old, new in {
        "ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه",
        "ۀ": "ه", "ؤ": "و", "إ": "ا", "أ": "ا", "ـ": ""
    }.items():
        text = text.replace(old, new)
    text = re.sub(r"[؟?!.,،؛:()\[\]{}\"']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def special_reply(original_text):
    text = normalize_text(original_text)
    compact = text.replace(" ", "")

    if compact in {"سلام", "سلامعلیکم", "درود"}:
        return "سلام، وقتتون بخیر. حالتون چطوره؟"
    if any(x in compact for x in ["ممنونازهدیه", "ممنونازهدیشون", "ممنونازشون", "خیلیممنون"]):
        return "خواهش می‌کنم، محبت دارید."
    if compact in {"ممنون", "ممنونم", "مرسی", "متشکرم", "تشکر", "سپاس"}:
        return "خواهش می‌کنم، سلامت باشید."
    if compact in {"میفرمودید", "میفرمودین", "بفرماییدادامهبده", "ادامهبده", "داشتیدمیگفتید"}:
        return "__RESUME_LAST_QUESTION__"
    if compact in {"سوالیندارم", "فعلاسوالیندارم", "دیگهسوالیندارم"}:
        return "بسیار خوب، هر وقت خواستید ادامه می‌دیم."
    if any(x in compact for x in ["رمزمونچیه", "رمزمونچی بود", "عبارت مشترکمونچیه", "کلمه مشترکمونچیه"]):
        return "سفر مشهد"
    if "نیکیان" in text and any(x in text for x in ["خوبه", "خوبن", "چطوره", "چطورن", "حالش", "حال"]):
        return "خوبه، سلام هم خدمتتون می‌رسونه."
    if any(x in compact for x in ["خداحافظ", "خدانگهدار", "شببخیر"]):
        return "به‌سلامت، خدانگهدارتون."
    if "کدملی" in compact:
        return "اطلاعات هویتی رو داخل پیام‌رسان ارسال نمی‌کنم."
    if any(x in compact for x in ["شمارهکارت", "کارتبانکی", "رمزکارت", "cvv", "cvv2"]):
        return "اطلاعات بانکی و رمزها رو از طریق پیام‌رسان ارسال نمی‌کنم."
    emergency = ["بیهوش", "تشنج", "خونریزیشدید", "دردشدیدقفسهسینه", "نفسمیکشه", "اوردوز"]
    if any(x in compact for x in emergency):
        return "این وضعیت ممکنه اورژانسی باشه؛ همین الان با اورژانس محل تماس بگیرید."
    return None


def allowed_message(chat_id, user_id):
    if ALLOWED_CHAT_ID and str(chat_id) != ALLOWED_CHAT_ID:
        return False
    if ALLOWED_USER_ID and str(user_id) != ALLOWED_USER_ID:
        return False
    return True


# -------------------- Telegram API --------------------

def telegram_request(method, payload):
    if not TELEGRAM_TOKEN:
        logging.error("TELEGRAM_TOKEN تنظیم نشده است.")
        return None
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/{method}"
    try:
        response = HTTP.post(url, json=payload, timeout=25)
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            logging.error("Telegram API پاسخ ناموفق داد: %s", method)
        return result
    except requests.RequestException:
        logging.exception("خطا در ارتباط با تلگرام")
        return None


def send_message(chat_id, message, reply_to=None):
    message = str(message or "").strip()
    if not message:
        return None
    # تقسیم پیام‌های طولانی برای محدودیت تلگرام
    chunks = [message[i:i + MAX_TELEGRAM_LENGTH] for i in range(0, len(message), MAX_TELEGRAM_LENGTH)]
    result = None
    for i, chunk in enumerate(chunks):
        payload = {"chat_id": chat_id, "text": chunk}
        if reply_to and i == 0:
            payload["reply_to_message_id"] = reply_to
        result = telegram_request("sendMessage", payload)
    return result


def send_typing(chat_id):
    telegram_request("sendChatAction", {"chat_id": chat_id, "action": "typing"})


# -------------------- Groq AI --------------------

def ask_groq(chat_id, user_text):
    if not GROQ_API_KEY:
        logging.error("GROQ_API_KEY تنظیم نشده است.")
        return "فعلاً ارتباط هوش مصنوعی برقرار نیست؛ کمی بعد دوباره امتحان کنید."

    summary, memories = get_chat_context(chat_id)
    prompt = SYSTEM_PROMPT
    if summary:
        prompt += "\nخلاصه حافظه بلندمدت مکالمه (ممکن است قدیمی باشد؛ با پیام جدید تطبیق بده):\n" + summary
    if memories:
        prompt += "\nیادداشت‌های ذخیره‌شده:\n" + memories

    last_q_at, _ = get_question_state(chat_id)
    can_ask = int(time.time()) - last_q_at >= MIN_QUESTION_INTERVAL
    if not can_ask:
        prompt += "\nدر این پاسخ سؤال تازه نپرس؛ محدودیت فاصله سؤال فعال است."
    else:
        prompt += "\nدر صورت طبیعی بودن، حداکثر یک سؤال مرتبط بپرس؛ اجباری نیست."

    messages = [{"role": "system", "content": prompt}]
    history = get_history(chat_id)
    messages.extend(history)
    # پیام فعلی قبلاً در process_message ذخیره شده؛ دوباره به تاریخچه اضافه نشود.
    if not history or history[-1].get("role") != "user" or history[-1].get("content") != user_text:
        messages.append({"role": "user", "content": user_text})

    try:
        response = HTTP.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": GROQ_MODEL,
                "messages": messages,
                "temperature": 0.65,
                "max_tokens": 450
            },
            timeout=GROQ_TIMEOUT
        )
        response.raise_for_status()
        data = response.json()
        answer = data["choices"][0]["message"]["content"].strip()
        if not answer:
            return "الان پاسخ مناسبی آماده نشد؛ لطفاً دوباره پیام بدید."
        return answer
    except requests.Timeout:
        logging.warning("مهلت پاسخ Groq تمام شد.")
        return "پاسخ‌گویی کمی طول کشید؛ لطفاً یک بار دیگه پیام بدید."
    except requests.RequestException:
        logging.exception("خطای ارتباط با Groq")
        return "فعلاً ارتباط با سرویس هوش مصنوعی برقرار نیست؛ کمی بعد دوباره امتحان کنید."
    except (KeyError, ValueError, TypeError):
        logging.exception("ساختار پاسخ Groq نامعتبر بود.")
        return "پاسخ مناسبی دریافت نشد؛ لطفاً دوباره پیام بدید."


# -------------------- Message processing --------------------

def process_message(message):
    chat = message.get("chat") or {}
    sender = message.get("from") or {}
    chat_id = chat.get("id")
    user_id = sender.get("id")
    message_id = message.get("message_id")
    user_text = (message.get("text") or "").strip()

    if not chat_id or not user_text or sender.get("is_bot"):
        return
    if not allowed_message(chat_id, user_id):
        logging.info("پیام غیرمجاز نادیده گرفته شد.")
        return

    with get_chat_lock(chat_id):
        # از ذخیره دوباره پیام کاربر در مسیرهای مختلف جلوگیری می‌کنیم.
        save_message(chat_id, "user", user_text)
        normalized = normalize_text(user_text)
        compact = normalized.replace(" ", "")

        # دستورهای ساده مدیریت حافظه
        if normalized in {"/start", "شروع"}:
            answer = "سلام، خوش اومدید. من دستیار هوشمند خانواده هستم؛ چطور می‌تونم کمک کنم؟"
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return
        if normalized in {"/help", "راهنما"}:
            answer = "می‌تونید مثل یک گفت‌وگوی عادی پیام بدید. برای دیدن وضعیت سرویس از نشانی /health استفاده می‌شه."
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return
        if normalized.startswith("/remember "):
            note = user_text.split(" ", 1)[1].strip()
            ok = add_memory(chat_id, note)
            answer = "این نکته در حافظه گفت‌وگو ذخیره شد." if ok else "متن یادداشت خالی یا بیش از حد طولانیه."
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return
        if normalized == "/memories":
            _, memories = get_chat_context(chat_id)
            answer = "یادداشت‌های ذخیره‌شده:\n" + memories if memories else "هنوز یادداشت جداگانه‌ای ذخیره نشده."
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return
        if normalized.startswith("/forget "):
            phrase = user_text.split(" ", 1)[1].strip()
            with db() as conn:
                cur = conn.execute(
                    "DELETE FROM memories WHERE chat_id=? AND memory LIKE ?",
                    (str(chat_id), f"%{phrase}%")
                )
            answer = "یادداشت مرتبط حذف شد." if cur.rowcount else "یادداشتی با این عبارت پیدا نکردم."
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return

        if compact in {"میفرمودید", "میفرمودین", "بفرماییدادامهبده", "ادامهبده", "داشتیدمیگفتید"}:
            answer = last_assistant_question(chat_id) or "حتماً، بفرمایید؛ صحبت‌مون رو ادامه بدیم."
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return

        # پس از سلام و اولین تشکر، سؤال اول بانک به‌صورت طبیعی مطرح شود.
        thanks = normalized in {
            "ممنون", "خیلی ممنون", "متشکرم", "تشکر", "سپاس",
            "ممنونم", "مرسی", "ممنون از شما"
        }
        prior_history = get_history(chat_id)[:-1]  # پیام فعلی همین حالا ذخیره شده است.
        prior_text = normalize_text(" ".join(x["content"] for x in prior_history))
        greeted_before = any(x in prior_text for x in ["سلام", "سلام علیکم", "درود"])
        if thanks and greeted_before:
            _, question_index = get_question_state(chat_id)
            if question_index == 0:
                first_question = next_bank_question(chat_id)
                answer = ("خواهش می‌کنم. " + first_question) if first_question else "خواهش می‌کنم، سلامت باشید."
                save_message(chat_id, "assistant", answer)
                send_message(chat_id, answer, message_id)
                return

        invitation = normalized in {
            "بفرمایید", "بفرمایین", "در خدمتم", "بگید", "بفرما",
            "بله بفرمایید", "سوال بپرسید", "سؤال بپرسید",
            "سوال بپرس", "سؤال بپرس", "شما سوال بپرسید",
            "شما سؤال بپرسید", "یه سوال بپرس", "یک سوال بپرس"
        }
        if invitation:
            question = next_bank_question(chat_id)
            answer = question or "حتماً، کمی بعد ادامه می‌دیم."
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return

        fixed = special_reply(user_text)
        if fixed == "__RESUME_LAST_QUESTION__":
            fixed = last_assistant_question(chat_id) or "حتماً، بفرمایید؛ صحبت‌مون رو ادامه بدیم."
        if fixed:
            if "؟" in fixed or "?" in fixed:
                record_question_time(chat_id)
            save_message(chat_id, "assistant", fixed)
            send_message(chat_id, fixed, message_id)
            return

        send_typing(chat_id)
        answer = ask_groq(chat_id, user_text)
        save_message(chat_id, "assistant", answer)
        if "؟" in answer or "?" in answer:
            record_question_time(chat_id)
        send_message(chat_id, answer, message_id)

        # خلاصه‌سازی پس‌زمینه‌ای و غیرمسدودکننده
        with db() as conn:
            row = conn.execute(
                "SELECT turn_count FROM chat_state WHERE chat_id=?",
                (str(chat_id),)
            ).fetchone()
            turns = (int(row["turn_count"]) if row else 0) + 1
            conn.execute("""
                INSERT INTO chat_state(chat_id,turn_count,updated_at)
                VALUES(?,?,?)
                ON CONFLICT(chat_id) DO UPDATE SET
                turn_count=excluded.turn_count, updated_at=excluded.updated_at
            """, (str(chat_id), turns, int(time.time())))
        if turns % 8 == 0:
            threading.Thread(target=update_summary, args=(chat_id,), daemon=True).start()


# -------------------- Webhook / Flask --------------------

def already_processed(update_id):
    with db() as conn:
        row = conn.execute(
            "SELECT status FROM updates WHERE update_id=?",
            (int(update_id),)
        ).fetchone()
    return bool(row and row["status"] == "done")


def mark_update(update_id, status):
    with db() as conn:
        conn.execute("""
            INSERT INTO updates(update_id,status,created_at)
            VALUES(?,?,?)
            ON CONFLICT(update_id) DO UPDATE SET status=excluded.status
        """, (int(update_id), status, int(time.time())))


def process_update(data):
    update_id = data.get("update_id")
    if update_id is not None:
        if already_processed(update_id):
            return
        # وضعیت processing؛ اگر پردازش شکست بخورد، امکان تلاش مجدد باقی می‌ماند.
        mark_update(update_id, "processing")

    message = data.get("message") or data.get("edited_message")
    if not message:
        if update_id is not None:
            mark_update(update_id, "done")
        return

    def worker():
        try:
            process_message(message)
            if update_id is not None:
                mark_update(update_id, "done")
        except Exception:
            logging.exception("خطای پیش‌بینی‌نشده در پردازش پیام")
            if update_id is not None:
                mark_update(update_id, "failed")

    threading.Thread(target=worker, daemon=True).start()


@app.route("/", methods=["GET"])
def home():
    return "HoseinSmartBot ULTIMATE is running."


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "version": BOT_VERSION,
        "status": "ok",
        "bot_configured": bool(TELEGRAM_TOKEN),
        "ai_configured": bool(GROQ_API_KEY),
        "database": "sqlite",
        "memory": "long_term_summary_and_notes"
    })


@app.route("/telegram-webhook", methods=["POST"])
def webhook():
    if WEBHOOK_SECRET:
        received = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if received != WEBHOOK_SECRET:
            return jsonify({"ok": False}), 403
    data = request.get_json(silent=True) or {}
    try:
        process_update(data)
    except Exception:
        logging.exception("خطا در دریافت webhook")
        return jsonify({"ok": False}), 500
    return jsonify({"ok": True})


@app.route("/setup", methods=["GET"])
def setup():
    if not TELEGRAM_TOKEN or not APP_URL:
        return jsonify({
            "ok": False,
            "error": "TELEGRAM_TOKEN یا APP_URL تنظیم نشده است."
        }), 500
    payload = {"url": APP_URL.rstrip("/") + "/telegram-webhook"}
    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET
    result = telegram_request("setWebhook", payload)
    if result and result.get("ok"):
        return jsonify({"ok": True, "message": "Webhook با موفقیت تنظیم شد."})
    return jsonify({"ok": False, "result": result}), 500


# برای Gunicorn در Render و اجرای مستقیم محلی
init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
