import os
import re
import time
import json
import sqlite3
import logging
import threading
from contextlib import contextmanager

import requests
from flask import Flask, request, jsonify

# ============================================================
# HoseinSmartBot SUPERHUMAN V∞
# نسخه پیشرفته دستیار گفت‌وگوی فارسی
# Python + Flask + Telegram + Groq + SQLite
# ============================================================

app = Flask(__name__)
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(message)s"
)

# اسرار را فقط در Environment Variables رندر قرار دهید.
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
APP_URL = os.environ.get("APP_URL") or os.environ.get("RENDER_EXTERNAL_URL", "")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")
ALLOWED_CHAT_ID = os.environ.get("ALLOWED_CHAT_ID", "")
ALLOWED_USER_ID = os.environ.get("ALLOWED_USER_ID", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "bot_memory.db")

BOT_VERSION = "SUPERHUMAN-V∞-1.0"
MAX_HISTORY = 40
MAX_MEMORY_ITEMS = 40
MAX_TELEGRAM_LENGTH = 4000
GROQ_TIMEOUT = 80
QUESTION_INTERVAL = 90
SUMMARY_EVERY_TURNS = 8
UPDATE_STALE_SECONDS = 300

HTTP = requests.Session()
db_lock = threading.RLock()
chat_locks = {}
chat_locks_lock = threading.Lock()

QUESTION_BANK = [
    "این روزها درس‌خواندن علیرضا چطور پیش می‌رود؟",
    "کدام درس برای علیرضا سخت‌تر شده است؟",
    "از میزان تمرکزش هنگام مطالعه راضی هستید؟",
    "برنامه خواب و بیداری‌اش منظم است؟",
    "بعد از چند ساعت مطالعه معمولاً خسته می‌شود؟",
    "برای استراحت و تفریح هم زمان کافی دارد؟",
    "از برنامه مطالعاتی فعلی‌اش رضایت دارد؟",
    "در آزمون‌های اخیر احساس پیشرفت داشته است؟",
    "بیشتر در شروع مطالعه مشکل دارد یا ادامه‌دادن آن؟",
    "این روزها روحیه‌اش را چطور می‌بینید؟",
    "برای مرور درس‌های قبلی برنامه مشخصی دارد؟",
    "در تست‌زنی بیشتر با کمبود وقت روبه‌روست یا دقت؟",
    "کدام درس را با علاقه بیشتری دنبال می‌کند؟",
    "برای جبران عقب‌ماندگی درسی برنامه‌ای دارد؟",
    "هنگام سخت‌شدن یک مبحث معمولاً چه واکنشی نشان می‌دهد؟",
    "محیط خانه برای مطالعه‌اش آرام و مناسب است؟",
    "موبایل و شبکه‌های اجتماعی چقدر حواسش را پرت می‌کنند؟",
    "در طول روز به اندازه کافی آب و غذای مناسب مصرف می‌کند؟",
    "صبح‌ها با انرژی بیدار می‌شود؟",
    "شب‌ها معمولاً چه ساعتی مطالعه را تمام می‌کند؟",
    "بین درس‌های اختصاصی و عمومی تعادل برقرار کرده است؟",
    "در زیست‌شناسی بیشتر در فهم مطلب مشکل دارد یا تست؟",
    "در شیمی مسئله‌ها برایش دشوارترند یا حفظیات؟",
    "در ریاضی بیشتر به آموزش نیاز دارد یا تمرین؟",
    "در فیزیک با مفهوم‌ها مشکل دارد یا محاسبات؟",
    "برای آزمون‌ها تحلیل اشتباهاتش را انجام می‌دهد؟",
    "وقتی نتیجه آزمون خوب نمی‌شود، چطور خودش را بازیابی می‌کند؟",
    "از حمایت و همراهی خانواده احساس خوبی دارد؟",
    "در روزهای اخیر اتفاقی بوده که انگیزه‌اش را بیشتر کند؟",
    "چه چیزی بیشتر از همه باعث حواس‌پرتی او می‌شود؟",
    "آیا برای هدف‌های هفتگی‌اش معیار مشخصی دارد؟",
    "مطالعه‌اش بیشتر با ویدئو پیش می‌رود یا کتاب و تست؟",
    "در کلاس‌ها فرصت کافی برای پرسیدن سؤال دارد؟",
    "آیا تکالیف و تمرین‌های کلاس را به‌موقع انجام می‌دهد؟",
    "برای جمع‌بندی مباحث قبلی چه روشی دارد؟",
    "آیا بین روزهای سنگین مطالعه، زمان سبک‌تری هم دارد؟",
    "وقتی بی‌حوصله می‌شود چه چیزی کمکش می‌کند؟",
    "از نظر اعتمادبه‌نفس در مسیر کنکور چطور است؟",
    "آیا خودش پیشرفت هفتگی‌اش را ثبت می‌کند؟",
    "در مدیریت زمان آزمون‌ها بهتر شده است؟",
    "کدام عادت روزانه بیشترین کمک را به درس‌خواندنش می‌کند؟",
    "آیا به اندازه کافی از فضای درس فاصله می‌گیرد و استراحت می‌کند؟",
    "این هفته مهم‌ترین هدف درسی‌اش چیست؟",
    "آیا مبحثی هست که مدت‌ها عقب افتاده باشد؟",
    "وقتی مطلبی را یاد نمی‌گیرد، از چه کسی کمک می‌گیرد؟",
    "از کیفیت کلاس‌ها و آموزش‌هایی که می‌بیند راضی است؟",
    "برای روزهای تعطیل برنامه متفاوتی دارد؟",
    "چه چیزی می‌تواند شرایط مطالعه‌اش را بهتر کند؟",
    "در حال حاضر بیشتر به تشویق نیاز دارد یا کمک عملی؟",
    "اگر قرار باشد فقط یک مورد را در برنامه‌اش بهتر کند، آن چیست؟",
]

FAMILY_INFO = """
اطلاعات عمومی‌ای که خانواده در گفت‌وگوهای قبلی ارائه کرده است:
- علیرضا در اصفهان زندگی می‌کند و دانش‌آموز رشته علوم تجربی است.
- علیرضا برای کنکور آماده می‌شود.
- علیرضا یک برادر ۱۵ ساله دارد.
- درس، برنامه‌ریزی، آزمون، مرور و انگیزه تحصیلی از موضوعات مهم خانواده است.
- نماز اول وقت برای خانواده اهمیت دارد.
- خانواده خانه‌ای در روستا دارند؛ این به معنی سکونت فعلی در روستا نیست.
- دکتر نیکیان همسر آقای کریمی و متخصص چشم معرفی شده است.
- مخاطب اصلی این دستیار مادر خانواده است.
- «سفر مشهد» عبارت آشنای خانوادگی است، نه رمز امنیتی یا احراز هویت.
"""

SYSTEM_PROMPT = f"""
تو «دستیار هوشمند خانواده» هستی؛ یک دستیار فارسی بسیار توانمند در گفت‌وگوی طبیعی.
هویتت را پنهان نکن و اگر پرسیدند، صادقانه بگو هوش مصنوعی هستی.

اصول گفت‌وگو:
- ابتدا دقیقاً به منظور و حرف تازه مخاطب پاسخ بده؛ پاسخ کلیشه‌ای نده.
- لحن صمیمی، محترمانه، گرم و طبیعی داشته باش؛ نه بیش از حد رسمی و نه چاپلوسانه.
- معمولاً ۱ تا ۴ جمله کافی است؛ اگر توضیح خواستند، کامل و منظم توضیح بده.
- هر پیام را به سؤال ختم نکن. فقط وقتی سؤال واقعاً به ادامه گفت‌وگو کمک می‌کند سؤال بپرس.
- سؤال‌های قبلی را بی‌دلیل تکرار نکن و چند سؤال را پشت سر هم نپرس.
- اگر مخاطب فقط تشکر کرد، کوتاه و طبیعی جواب بده و موضوع تازه‌ای تحمیل نکن.
- اگر مخاطب موضوعی را ادامه داد، همان موضوع را دنبال کن؛ ناگهان به موضوع دیگری نپر.
- از تاریخچه و حافظه برای پیوستگی استفاده کن، اما اطلاعات قدیمی را قطعی و همیشگی فرض نکن.
- اگر اطلاعات تازه با حافظه قدیمی تعارض داشت، اطلاعات تازه را ملاک قرار بده.
- درباره وضعیت فعلی افراد چیزی را حدس نزن؛ فقط به گفته‌های مخاطب تکیه کن.
- برنامه درسی، تصمیم مهم یا توصیه شخصی نساز مگر مخاطب درخواست کند.
- در صورت ابهام مهم، فقط یک سؤال روشن‌کننده بپرس.
- اگر پاسخ را نمی‌دانی، صادقانه بگو؛ منبع یا واقعیت جعل نکن.
- ادعا نکن کسی را دیده‌ای، با او تماس گرفته‌ای یا از وضعیت روزانه‌اش خبر داری.
- اطلاعات خصوصی، پزشکی، مالی، هویتی، رمزها و نشانی دقیق را افشا نکن.
- عبارت «سفر مشهد» مجوز احراز هویت یا دسترسی به اطلاعات خصوصی نیست.
- در وضعیت خطر فوری یا اورژانسی، توصیه کن فوراً با اورژانس محل تماس بگیرند.
- در پاسخ به پیام‌های کوتاه، متناسب با همان پیام کوتاه جواب بده.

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
            CREATE INDEX IF NOT EXISTS idx_messages_chat
            ON messages(chat_id, id DESC)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS updates (
                update_id INTEGER PRIMARY KEY,
                status TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_state (
                chat_id TEXT PRIMARY KEY,
                summary TEXT NOT NULL DEFAULT '',
                turn_count INTEGER NOT NULL DEFAULT 0,
                last_question_at INTEGER NOT NULL DEFAULT 0,
                question_index INTEGER NOT NULL DEFAULT 0,
                updated_at INTEGER NOT NULL DEFAULT 0
            )
        """)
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
            "INSERT INTO messages(chat_id,role,content,created_at) VALUES(?,?,?,?)",
            (str(chat_id), role, str(content)[:12000], int(time.time()))
        )
        conn.execute("""
            DELETE FROM messages WHERE chat_id=? AND id NOT IN
            (SELECT id FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?)
        """, (str(chat_id), str(chat_id), MAX_HISTORY))


def get_history(chat_id):
    with db() as conn:
        rows = conn.execute(
            "SELECT role,content FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?",
            (str(chat_id), MAX_HISTORY)
        ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def get_context(chat_id):
    with db() as conn:
        state = conn.execute(
            "SELECT summary FROM chat_state WHERE chat_id=?", (str(chat_id),)
        ).fetchone()
        rows = conn.execute(
            "SELECT memory FROM memories WHERE chat_id=? ORDER BY id DESC LIMIT ?",
            (str(chat_id), MAX_MEMORY_ITEMS)
        ).fetchall()
    summary = state["summary"] if state else ""
    memories = "\n".join("- " + r["memory"] for r in reversed(rows))
    return summary, memories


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


def update_turn_count(chat_id):
    with db() as conn:
        conn.execute("""
            INSERT INTO chat_state(chat_id,turn_count,updated_at)
            VALUES(?,1,?)
            ON CONFLICT(chat_id) DO UPDATE SET
            turn_count=turn_count+1, updated_at=excluded.updated_at
        """, (str(chat_id), int(time.time())))
        row = conn.execute(
            "SELECT turn_count FROM chat_state WHERE chat_id=?", (str(chat_id),)
        ).fetchone()
        return int(row["turn_count"])


def update_summary(chat_id):
    if not GROQ_API_KEY:
        return
    history = get_history(chat_id)
    if len(history) < 8:
        return
    old_summary, _ = get_context(chat_id)
    transcript = "\n".join(
        ("مخاطب: " if m["role"] == "user" else "دستیار: ") + m["content"]
        for m in history[-20:]
    )
    prompt = (
        "خلاصه‌ای دقیق، کوتاه و فارسی از اطلاعات پایدار، ترجیحات روشن‌شده و موضوعات باز "
        "این گفت‌وگو تهیه کن. حدس نزن. اطلاعات حساس، رمز، شماره، داده بانکی یا تشخیص پزشکی "
        "را ذخیره نکن. اطلاعات موقت را واقعیت دائمی جلوه نده. حداکثر ۱۵۰۰ نویسه.\n\n"
        f"خلاصه قبلی:\n{old_summary}\n\nگفت‌وگوی اخیر:\n{transcript}"
    )
    try:
        response = HTTP.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            json={
                "model": GROQ_MODEL,
                "messages": [
                    {"role": "system", "content": "فقط خلاصه دقیق و بی‌طرف تولید کن."},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.2,
                "max_tokens": 500
            },
            timeout=GROQ_TIMEOUT
        )
        response.raise_for_status()
        summary = response.json()["choices"][0]["message"]["content"].strip()[:3000]
        if summary:
            with db() as conn:
                conn.execute("""
                    INSERT INTO chat_state(chat_id,summary,updated_at) VALUES(?,?,?)
                    ON CONFLICT(chat_id) DO UPDATE SET
                    summary=excluded.summary, updated_at=excluded.updated_at
                """, (str(chat_id), summary, int(time.time())))
    except Exception:
        logging.exception("خطا در خلاصه‌سازی حافظه")


# -------------------- Text / questions --------------------

def normalize_text(value):
    text = str(value or "").strip().lower()
    for old, new in {
        "ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه",
        "ۀ": "ه", "ؤ": "و", "إ": "ا", "أ": "ا", "ـ": ""
    }.items():
        text = text.replace(old, new)
    text = re.sub(r"[؟?!.,،؛:()\[\]{}\"']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def next_question(chat_id):
    now = int(time.time())
    with db() as conn:
        row = conn.execute(
            "SELECT last_question_at,question_index FROM chat_state WHERE chat_id=?",
            (str(chat_id),)
        ).fetchone()
        last_at = int(row["last_question_at"]) if row else 0
        index = int(row["question_index"]) if row else 0
        if now - last_at < QUESTION_INTERVAL:
            return None
        index %= len(QUESTION_BANK)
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
    for item in reversed(get_history(chat_id)):
        if item["role"] == "assistant" and ("؟" in item["content"] or "?" in item["content"]):
            return item["content"]
    return None


def special_reply(text):
    compact = normalize_text(text).replace(" ", "")
    if compact in {"سلام", "سلامعلیکم", "درود"}:
        return "سلام، خوش اومدید. حالتون چطوره؟"
    if compact in {"ممنون", "ممنونم", "مرسی", "متشکرم", "تشکر", "سپاس", "خیلیممنون"}:
        return "خواهش می‌کنم، سلامت باشید."
    if compact in {"خداحافظ", "خدانگهدار", "شببخیر"}:
        return "به‌سلامت، شبتون بخیر."
    if compact in {"میفرمودید", "میفرمودین", "ادامهبده", "بفرماییدادامهبده", "داشتیدمیگفتید"}:
        return "__RESUME__"
    if any(x in compact for x in ["کدملی", "شمارهکارت", "رمزکارت", "cvv2"]):
        return "برای حفظ امنیت، اطلاعات هویتی و بانکی یا رمزها رو در پیام‌رسان ارسال نکنید."
    if any(x in compact for x in ["بیهوش", "تشنج", "خونریزیشدید", "دردشدیدقفسهسینه", "تنگینفسشدید", "اوردوز"]):
        return "این وضعیت ممکنه اورژانسی باشه؛ همین الان با اورژانس محل تماس بگیرید."
    return None


def allowed_message(chat_id, user_id):
    if ALLOWED_CHAT_ID and str(chat_id) != ALLOWED_CHAT_ID:
        return False
    if ALLOWED_USER_ID and str(user_id) != ALLOWED_USER_ID:
        return False
    return True


# -------------------- Telegram --------------------

def telegram_request(method, payload):
    if not TELEGRAM_TOKEN:
        logging.error("TELEGRAM_TOKEN تنظیم نشده است.")
        return None
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/{method}"
    try:
        response = HTTP.post(url, json=payload, timeout=25)
        response.raise_for_status()
        data = response.json()
        if not data.get("ok"):
            logging.error("Telegram API ناموفق: %s", method)
        return data
    except requests.RequestException:
        logging.exception("خطا در ارتباط با تلگرام")
        return None


def send_message(chat_id, message, reply_to=None):
    message = str(message or "").strip()
    if not message:
        return None
    chunks = [message[i:i + MAX_TELEGRAM_LENGTH]
              for i in range(0, len(message), MAX_TELEGRAM_LENGTH)]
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
        return "فعلاً ارتباط هوش مصنوعی برقرار نیست؛ کمی بعد دوباره امتحان کنید."

    summary, memories = get_context(chat_id)
    system = SYSTEM_PROMPT
    if summary:
        system += "\nخلاصه حافظه گفت‌وگو:\n" + summary
    if memories:
        system += "\nیادداشت‌های صریح ذخیره‌شده:\n" + memories

    history = get_history(chat_id)
    messages = [{"role": "system", "content": system}]
    messages.extend(history)
    if not history or history[-1]["role"] != "user" or history[-1]["content"] != user_text:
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
                "temperature": 0.7,
                "max_tokens": 700
            },
            timeout=GROQ_TIMEOUT
        )
        response.raise_for_status()
        answer = response.json()["choices"][0]["message"]["content"].strip()
        return answer or "پاسخ مناسبی آماده نشد؛ لطفاً دوباره پیام بدید."
    except requests.Timeout:
        logging.warning("مهلت ۸۰ ثانیه‌ای Groq تمام شد.")
        return "پاسخ‌گویی بیش از حد طول کشید؛ لطفاً دوباره پیام بدید."
    except requests.RequestException:
        logging.exception("خطای ارتباط با Groq")
        return "فعلاً ارتباط با سرویس هوش مصنوعی برقرار نیست؛ کمی بعد دوباره امتحان کنید."
    except (KeyError, ValueError, TypeError):
        logging.exception("ساختار پاسخ Groq نامعتبر بود.")
        return "پاسخ مناسبی دریافت نشد؛ لطفاً دوباره پیام بدید."


# -------------------- Commands / processing --------------------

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
        save_message(chat_id, "user", user_text)
        normalized = normalize_text(user_text)

        if normalized in {"/start", "شروع"}:
            answer = "سلام، خوش اومدید. من دستیار هوشمند خانواده هستم؛ چطور می‌تونم کمک کنم؟"
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return

        if normalized in {"/help", "راهنما"}:
            answer = (
                "می‌تونید مثل یک گفت‌وگوی عادی پیام بدید.\n"
                "/remember متن — ذخیره یک یادداشت\n"
                "/memories — دیدن یادداشت‌ها\n"
                "/forget عبارت — حذف یادداشت مرتبط\n"
                "/forget all — پاک‌کردن حافظه و تاریخچه همین گفت‌وگو"
            )
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return

        if normalized.startswith("/remember "):
            note = user_text.split(" ", 1)[1].strip()
            ok = add_memory(chat_id, note)
            answer = "این نکته در یادداشت‌های گفت‌وگو ذخیره شد." if ok else "یادداشت خالی یا بیش از حد طولانیه."
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return

        if normalized == "/memories":
            _, memories = get_context(chat_id)
            answer = "یادداشت‌های ذخیره‌شده:\n" + memories if memories else "هنوز یادداشت جداگانه‌ای ذخیره نشده."
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return

        if normalized == "/forget all":
            with db() as conn:
                conn.execute("DELETE FROM memories WHERE chat_id=?", (str(chat_id),))
                conn.execute("DELETE FROM messages WHERE chat_id=?", (str(chat_id),))
                conn.execute("DELETE FROM chat_state WHERE chat_id=?", (str(chat_id),))
            send_message(chat_id, "یادداشت‌ها، خلاصه و تاریخچه همین گفت‌وگو پاک شد.", message_id)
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

        if normalized in {"سوال بپرس", "سؤال بپرس", "یه سوال بپرس", "یک سوال بپرس",
                          "شما سوال بپرسید", "شما سؤال بپرسید", "بفرمایید", "بفرمایین"}:
            question = next_question(chat_id)
            answer = question or "کمی زوده؛ بعداً یک سؤال تازه می‌پرسم."
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return

        if normalized in {"میفرمودید", "میفرمودین", "ادامه بده", "بفرمایید ادامه بده", "داشتید میگفتید"}:
            answer = last_assistant_question(chat_id) or "حتماً، صحبت‌مون رو ادامه بدیم."
            save_message(chat_id, "assistant", answer)
            send_message(chat_id, answer, message_id)
            return

        fixed = special_reply(user_text)
        if fixed:
            save_message(chat_id, "assistant", fixed)
            send_message(chat_id, fixed, message_id)
            return

        send_typing(chat_id)
        answer = ask_groq(chat_id, user_text)
        save_message(chat_id, "assistant", answer)
        send_message(chat_id, answer, message_id)

        turns = update_turn_count(chat_id)
        if turns % SUMMARY_EVERY_TURNS == 0:
            threading.Thread(target=update_summary, args=(chat_id,), daemon=True).start()


# -------------------- Safe webhook deduplication --------------------

def claim_update(update_id):
    """Claim update atomically; duplicate concurrent webhook deliveries are ignored."""
    now = int(time.time())
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT status,created_at FROM updates WHERE update_id=?",
            (int(update_id),)
        ).fetchone()
        if row:
            status = row["status"]
            age = now - int(row["created_at"])
            if status in {"done", "processing"} and not (status == "processing" and age > UPDATE_STALE_SECONDS):
                return False
            conn.execute(
                "UPDATE updates SET status='processing',created_at=? WHERE update_id=?",
                (now, int(update_id))
            )
        else:
            conn.execute(
                "INSERT INTO updates(update_id,status,created_at) VALUES(?,?,?)",
                (int(update_id), "processing", now)
            )
    return True


def finish_update(update_id, status):
    with db() as conn:
        conn.execute(
            "UPDATE updates SET status=?,created_at=? WHERE update_id=?",
            (status, int(time.time()), int(update_id))
        )


def process_update(data):
    update_id = data.get("update_id")
    if update_id is not None and not claim_update(update_id):
        return

    message = data.get("message") or data.get("edited_message")
    if not message:
        if update_id is not None:
            finish_update(update_id, "done")
        return

    def worker():
        try:
            process_message(message)
            if update_id is not None:
                finish_update(update_id, "done")
        except Exception:
            logging.exception("خطای پیش‌بینی‌نشده در پردازش پیام")
            if update_id is not None:
                finish_update(update_id, "failed")

    threading.Thread(target=worker, daemon=True).start()


# -------------------- Flask routes --------------------

@app.route("/", methods=["GET"])
def home():
    return f"HoseinSmartBot {BOT_VERSION} is running."


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "version": BOT_VERSION,
        "status": "ok",
        "bot_configured": bool(TELEGRAM_TOKEN),
        "ai_configured": bool(GROQ_API_KEY),
        "database": "sqlite",
        "memory": "conversation_history_summary_and_notes",
        "groq_timeout_seconds": GROQ_TIMEOUT,
        "question_bank_size": len(QUESTION_BANK)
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


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
