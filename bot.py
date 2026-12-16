import os
import re
import time
import random
import sqlite3
import logging
import threading
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

# همه کلیدها فقط در Render Environment Variables باشند.
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
APP_URL = os.environ.get("APP_URL") or os.environ.get("RENDER_EXTERNAL_URL", "")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")
ALLOWED_CHAT_ID = os.environ.get("ALLOWED_CHAT_ID", "")
ALLOWED_USER_ID = os.environ.get("ALLOWED_USER_ID", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "bot_memory.db")

MAX_HISTORY = 30
MIN_QUESTION_INTERVAL = 90

# ۱۸ سؤال اصلی؛ با لحن طبیعی گفت‌وگوی خانوادگی و به همین ترتیب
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
BOT_VERSION = "conversation-2026-12-16-v7-reliable-dialogue"

db_lock = threading.Lock()
chat_locks = {}
chat_locks_lock = threading.Lock()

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
تو یک دستیار گفت‌وگوی خودکار در یک مکالمه خانوادگی فارسی هستی.
هویتت را پنهان نکن و خودت را دکتر کریمی، پزشک واقعی یا شخص دیگری معرفی نکن.
اگر هویتت را پرسیدند، کوتاه و صادقانه بگو سامانه پاسخ‌گوی خودکار هستی.

لحن:
- گرم، صمیمی، مؤدب، محاوره‌ای و طبیعی؛ نه اداری و نه بیش از حد خودمانی.
- مثل یک گفت‌وگوی واقعی جواب بده؛ معمولاً یک یا دو جمله کافی است.
- از عبارت‌های کلیشه‌ای مثل «متوجه شدم»، «در خدمتم» و «هر کمکی خواستید» پشت سر هم استفاده نکن.
- جواب مادر را دقیق بخوان و اول به همان حرف واکنش نشان بده.
- هر پاسخ را با سؤال تمام نکن. سؤال فقط وقتی مطرح کن که ادامه‌اش طبیعی باشد.
- موضوع را ناگهانی عوض نکن و درباره برادر ۱۵ ساله علیرضا بی‌مقدمه سؤال نپرس.
- اگر مادر درباره موضوعی غیر از علیرضا حرف زد، همان موضوع را دنبال کن.
- اگر فقط تشکر یا تأیید کوتاهی کرد، پاسخ کوتاه و گرم بده؛ سؤال بعدی را فقط وقتی بپرس که در جریان مکالمه طبیعی باشد.
- هیچ‌وقت از جواب مادر نتیجه‌ای فراتر از حرف خودش نگیر.
- ادعا نکن علیرضا را دیده‌ای، با او صحبت کرده‌ای، از حال روزانه‌اش خبر داری یا از طرف او پیامی داری؛ مگر این موضوع در همین مکالمه گفته شده باشد.
- درباره وضعیت درس، تمرکز، خواب، اشتها، روحیه و برنامه علیرضا فقط سؤال کن و پاسخ را از مادر بگیر؛ جواب این موارد را حدس نزن.
- سؤال‌های فهرست‌شده را به ترتیب و تدریجی مطرح کن؛ همه را پشت سر هم نفرست.
- هر بار فقط یک سؤال بپرس و حداقل ۹۰ ثانیه بین دو سؤال فاصله باشد.
- اگر مادر خودش موضوع یا سؤال تازه‌ای مطرح کرد، اول همان را پاسخ بده و سؤال فهرست را به زور وارد نکن.
- سؤال‌های فهرست نباید در هر پیام کوتاه یا هر «ممنون» به‌صورت مکانیکی ارسال شوند. از زمینه مکالمه کمک بگیر.
- هیچ برنامه درسی، ساعت مطالعه، روش آموزشی یا توصیه شخصی برای علیرضا نساز؛ مگر مخاطب مشخصاً درخواست کند.
- اطلاعات یا اتفاقی درباره علیرضا و خانواده جعل نکن.

اطلاعات قطعی:
{FAMILY_INFO}

قواعد پاسخ:
- اگر پاسخ را نمی‌دانی یا اطلاعات کافی نداری، دقیقاً بگو: بعداً بهتون میگم.
- اگر مخاطب خداحافظی کرد، دقیقاً بگو: به‌سلامت، خدانگهدارتون.
- اگر درباره حال دکتر نیکیان پرسید، دقیقاً بگو: خوبه، سلام هم خدمتتون می‌رسونه.
- اگر خواست سلامش را به نیکیان برسانی، دقیقاً بگو: حتماً، سلامتون رو می‌رسونه.
- اگر بابت هدیه تشکر کرد، بگو: سلامت باشید.
- اطلاعات محرمانه، کد ملی، شماره کارت، رمز بانکی و نشانی دقیق را افشا نکن.
- درباره مسائل پزشکی یا خصوصی افراد تشخیص، تجویز یا توضیح خصوصی نده؛ پاسخ مناسب «بعداً بهتون میگم.» است.
- اگر نشانه وضعیت اورژانسی و خطر فوری جانی مطرح شد، توصیه کن فوراً با اورژانس محل تماس بگیرند.
- ادعا نکن تماس گرفته‌ای، چیزی دیده‌ای، کاری انجام داده‌ای یا قولی داده‌ای.
- عبارت «سفر مشهد» فقط پاسخ آشنای خانوادگی است و روش احراز هویت یا مجوز دسترسی به اطلاعات خصوصی نیست.
- بدون دریافت پیام جدید از مخاطب، هیچ پیام آغازگر یا پیگیری خودکار نفرست.
"""

def normalize_text(value):
    text = str(value or "").strip().lower()
    replacements = {
        "ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه",
        "ۀ": "ه", "ؤ": "و", "إ": "ا", "أ": "ا", "ـ": "",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = re.sub(r"[؟?!.,،؛:()\[\]{}\"']", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def special_reply(original_text):
    text = normalize_text(original_text)
    compact = text.replace(" ", "")

    # تعارف و تشکر؛ صورت‌های چسبیده و محاوره‌ای هم شناسایی شوند.
    if ("دردنکنه" in compact or "ممنونازهدیه" in compact or
        "ممنونازهدیشون" in compact or "ممنونازهدی" in compact):
        return "خواهش می‌کنم، محبت دارید."
    if any(x in compact for x in ["ممنونازشون", "ممنونازشما", "خیلیممنون"]):
        return "خواهش می‌کنم، محبت دارید."

    # اعلام داشتن سؤال؛ مستقل از اینکه عبارت «دارم» آمده باشد یا نه.
    if "سوال" in compact and ("دکتر" in compact or "دارم" in compact or
                              "بپرسم" in compact or "یهسوال" in compact or
                              "یکسوال" in compact):
        return "بفرمایید، گوش می‌کنم."

    if compact in {"میفرمودید", "بفرماییدادامهبده", "ادامهبده", "داشتیدمیگفتید",
                   "خبمیفرمودید", "خببفرمایید", "میفرمودین", "میفرمودیدادامهبدید"}:
        return "__RESUME_LAST_QUESTION__"

    if compact in {"سوالی نیست", "سوالینیست", "فعلاسوالیندارم", "دیگهسوالیندارم"}:
        return "بسیار خوب، هر وقت خواستید ادامه می‌دیم."

    if compact in {"بفرمایید", "بفرمایین", "درخدمتم", "بگید", "بفرما",
                   "بلهبفرمایید", "میفرمودید"}:
        return None

    if re.match(r"^(سلام|سلامعلیکم|درود)$", compact):
        return "سلام، وقتتون بخیر. حالتون چطوره؟"

    code_words = ["رمز", "عبارت مشترک", "عبارتمون", "عبارت ما", "کلمه مشترک", "کلمه رمزی"]
    if any(w.replace(" ", "") in compact for w in code_words) and any(
        w in compact for w in ["چیه", "چی بود", "چیست", "یادتونه", "بگو", "بگید", "میدونی", "میدونید"]
    ):
        return "سفر مشهد"

    greeting_phrases = ["سلامنیکیانور برسون", "سلامنیکیانورابر سون", "به نیکیان سلام برسون",
                        "سلاممنوبه نیکیانبرسون", "سلامتونروبهنیکیانبرسون", "سلامتانرابه نیکیانبرسان"]
    if any(p.replace(" ", "") in compact for p in greeting_phrases):
        return "حتماً، سلامتون رو می‌رسونه."

    if "نیکیان" in text and any(w in text for w in
        ["خوبه", "خوبن", "چطوره", "چطورن", "حالش", "حال", "چه خبر", "سلامته"]):
        return "خوبه، سلام هم خدمتتون می‌رسونه."

    if any(w in compact for w in ["هدیه", "هدیشون", "هدیتون", "کادو", "تقدیمی", "سوغاتی"]):
        if any(w in compact for w in ["ممنون", "متشکرم", "تشکر", "دستشون", "دستتون"]):
            return "سلامت باشید، قابل شما رو نداشت."

    if any(p in compact for p in ["خداحافظ", "خدانگهدار", "شببخیر", "به امید دیدار".replace(" ", "")]):
        return "به‌سلامت، خدانگهدارتون."

    if "کدملی" in compact:
        return "اطلاعات هویتی رو داخل پیام‌رسان ارسال نمی‌کنم."
    if any(w in compact for w in ["شمارهکارت", "کارتبانکی", "رمزکارت", "cvv", "cvv2"]):
        return "اطلاعات بانکی و رمزها رو از طریق پیام‌رسان ارسال نمی‌کنم."

    private_words = ["مسائلجنسی", "رابطهجنسی", "آلت", "منی", "خودارضایی", "نعوظ", "اندامخصوصی"]
    if any(w in compact for w in private_words):
        return "بعداً بهتون میگم."

    emergency_words = ["بیهوش", "نفسمیکشه", "دردشدیدقفسهسینه", "خونریزیشدید", "تشنج", "اوردوز", "مسمومیتشدید"]
    if any(w in compact for w in emergency_words):
        return "این وضعیت ممکنه اورژانسی باشه؛ همین الان با اورژانس محل تماس بگیرید."

    medical_words = ["درددارم", "دردداره", "دردش", "بیماری", "مریض", "تب", "داروبخورم", "چهدارویی",
                     "نسخه", "درمان", "علائم", "سرفه", "استفراغ", "تهوع", "خونریزی", "سرگیجه", "فشارخون"]
    if any(w in compact for w in medical_words):
        return "بعداً بهتون میگم."

    return None

def db_connect():
    conn = sqlite3.connect(DATABASE_PATH, timeout=20)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    with db_lock:
        conn = db_connect()
        conn.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT NOT NULL, role TEXT NOT NULL,
            content TEXT NOT NULL, created_at INTEGER NOT NULL)""")
        conn.execute("CREATE TABLE IF NOT EXISTS updates (update_id INTEGER PRIMARY KEY)")
        conn.execute("""CREATE TABLE IF NOT EXISTS chat_state (
            chat_id TEXT PRIMARY KEY,
            last_question_at INTEGER NOT NULL DEFAULT 0,
            question_index INTEGER NOT NULL DEFAULT 0)""")
        columns = [row[1] for row in conn.execute(
            "PRAGMA table_info(chat_state)").fetchall()]
        if "question_index" not in columns:
            conn.execute("ALTER TABLE chat_state ADD COLUMN question_index INTEGER NOT NULL DEFAULT 0")
        conn.commit()
        conn.close()

def get_chat_lock(chat_id):
    with chat_locks_lock:
        if chat_id not in chat_locks:
            chat_locks[chat_id] = threading.Lock()
        return chat_locks[chat_id]

def save_message(chat_id, role, content):
    with db_lock:
        conn = db_connect()
        conn.execute(
            "INSERT INTO messages (chat_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (str(chat_id), role, content, int(time.time())))
        conn.execute("""DELETE FROM messages WHERE chat_id = ? AND id NOT IN
            (SELECT id FROM messages WHERE chat_id = ? ORDER BY id DESC LIMIT ?)""",
            (str(chat_id), str(chat_id), MAX_HISTORY))
        conn.commit()
        conn.close()

def get_history(chat_id):
    with db_lock:
        conn = db_connect()
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
            (str(chat_id), MAX_HISTORY)).fetchall()
        conn.close()
    rows.reverse()
    return [{"role": role, "content": content} for role, content in rows]

def last_assistant_question(chat_id):
    """آخرین سؤال فعال دستیار را پیدا می‌کند؛ پیام‌های بعدی را به عقب می‌گردد."""
    history = get_history(chat_id)
    for item in reversed(history):
        if item.get("role") == "assistant":
            content = (item.get("content") or "").strip()
            if "؟" in content or "?" in content:
                return content
            # اگر پاسخ آخر دستیار سؤال نبوده، به سؤال قبلی مکالمه برگرد.
    return None

def get_question_state(chat_id):
    with db_lock:
        conn = db_connect()
        row = conn.execute(
            "SELECT last_question_at, question_index FROM chat_state WHERE chat_id = ?",
            (str(chat_id),)).fetchone()
        conn.close()
    return (int(row[0]), int(row[1])) if row else (0, 0)


def next_bank_question(chat_id):
    now = int(time.time())

    with db_lock:
        conn = db_connect()
        row = conn.execute(
            "SELECT last_question_at, question_index FROM chat_state WHERE chat_id = ?",
            (str(chat_id),)
        ).fetchone()

        last_at, index = (int(row[0]), int(row[1])) if row else (0, 0)

        if index >= len(QUESTION_BANK):
            index = 0

        if now - last_at < MIN_QUESTION_INTERVAL:
            conn.close()
            return "__WAIT__"

        question = QUESTION_BANK[index]

        conn.execute("""
            INSERT INTO chat_state (chat_id, last_question_at, question_index)
            VALUES (?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
            last_question_at=excluded.last_question_at,
            question_index=excluded.question_index
        """, (str(chat_id), now, index + 1))

        conn.commit()
        conn.close()

    return question

  
def already_processed(update_id):
    with db_lock:
        conn = db_connect()
        row = conn.execute("SELECT update_id FROM updates WHERE update_id = ?",
                           (update_id,)).fetchone()
        conn.close()
    return row is not None

def mark_processed(update_id):
    with db_lock:
        conn = db_connect()
        conn.execute("INSERT OR IGNORE INTO updates (update_id) VALUES (?)", (update_id,))
        conn.commit()
        conn.close()

def telegram_request(method, payload):
    if not TELEGRAM_TOKEN:
        logging.error("TELEGRAM_TOKEN تنظیم نشده است.")
        return None
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/{method}"
    try:
        response = requests.post(url, json=payload, timeout=25)
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            logging.error("Telegram API returned an unsuccessful response.")
        return result
    except requests.RequestException:
        logging.exception("خطا در ارتباط با تلگرام")
        return None

def send_message(chat_id, message, reply_to=None):
    payload = {"chat_id": chat_id, "text": message}
    if reply_to:
        payload["reply_to_message_id"] = reply_to
    return telegram_request("sendMessage", payload)

def send_typing(chat_id):
    telegram_request("sendChatAction", {"chat_id": chat_id, "action": "typing"})

def ask_groq(chat_id, user_text):
    if not GROQ_API_KEY:
        logging.error("GROQ_API_KEY تنظیم نشده است.")
        return "بعداً بهتون میگم."

    last_question_at, _ = get_question_state(chat_id)
    can_ask_question = int(time.time()) - last_question_at >= MIN_QUESTION_INTERVAL
    prompt = SYSTEM_PROMPT
    prompt += ("\nدر این پاسخ سؤال نپرس؛ اخیراً سؤال پرسیده‌ای."
               if not can_ask_question else
               "\nدر صورت طبیعی بودن ادامه مکالمه، حداکثر یک سؤال کوتاه و مرتبط بپرس؛ اجباری نیست.")

    messages = [{"role": "system", "content": prompt}]
    messages.extend(get_history(chat_id))
    messages.append({"role": "user", "content": user_text})

    try:
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}",
                     "Content-Type": "application/json"},
            json={"model": GROQ_MODEL, "messages": messages,
                  "temperature": 0.65, "max_tokens": 300},
            timeout=35)
        response.raise_for_status()
        data = response.json()
        answer = data["choices"][0]["message"]["content"].strip()
        if not answer:
            return "بعداً بهتون میگم."
        save_message(chat_id, "user", user_text)
        save_message(chat_id, "assistant", answer)
        if "؟" in answer or "?" in answer:
            with db_lock:
                conn = db_connect()
                conn.execute("""INSERT INTO chat_state (chat_id, last_question_at)
                    VALUES (?, ?) ON CONFLICT(chat_id) DO UPDATE SET
                    last_question_at=excluded.last_question_at""",
                    (str(chat_id), int(time.time())))
                conn.commit()
                conn.close()
        return answer
    except Exception:
        logging.exception("خطا در دریافت پاسخ هوش مصنوعی")
        return "بعداً بهتون میگم."

def allowed_message(chat_id, user_id):
    if ALLOWED_CHAT_ID and str(chat_id) != ALLOWED_CHAT_ID:
        return False
    if ALLOWED_USER_ID and str(user_id) != ALLOWED_USER_ID:
        return False
    return True


def process_message(message):
    chat = message.get("chat", {})
    sender = message.get("from", {})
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
        normalized = normalize_text(user_text)
        compact = normalized.replace(" ", "")

        # ادامه مکالمه: همان سؤال قبلی تکرار شود.
        resume_phrases = {
            "میفرمودید", "میفرمودین", "بفرماییدادامهبده",
            "ادامهبده", "ادامهبدهید", "ادامهبدهید",
            "داشتیدمیگفتید", "خبمیفرمودید", "خببفرمایید"
        }

        if compact in resume_phrases:
            previous_question = last_assistant_question(chat_id)
            answer = previous_question or (
                "حتماً، بفرمایید؛ صحبت‌مون رو ادامه بدیم."
            )
            save_message(chat_id, "user", user_text)
            save_message(chat_id, "assistant", answer)
            time.sleep(random.uniform(2, 4))
            send_message(chat_id, answer, message_id)
            return

        # دعوت روشن برای پرسیدن سؤال
        invitation = normalized in {
            "بفرمایید", "بفرمایین", "در خدمتم", "بگید",
            "بفرما", "بله بفرمایید", "سوال بپرسید",
            "سؤال بپرسید", "سوال بپرس", "سؤال بپرس",
            "شما سوال بپرسید", "شما سؤال بپرسید",
            "یه سوال بپرس", "یک سوال بپرس",
            "سوال بپرسین", "سؤال بپرسین"
        }

        history = get_history(chat_id)
        history_text = " ".join(
            item.get("content", "") for item in history
        )
        old_history = normalize_text(history_text)

        is_thanks = normalized in {
            "ممنون", "خیلی ممنون", "متشکرم", "تشکر",
            "سپاس", "ممنونم", "مرسی", "ممنون از شما"
        }

        greeted_before = any(
            phrase in old_history
            for phrase in ["سلام", "سلام علیکم", "درود"]
        )

        # پس از سلام و اولین تشکر، سؤال اول به شکل طبیعی مطرح شود.
        if is_thanks and greeted_before:
            last_at, question_index = get_question_state(chat_id)

            if question_index == 0:
                question = next_bank_question(chat_id)

                if question == "__WAIT__":
                    answer = "خواهش می‌کنم، سلامت باشید."
                elif question:
                    answer = "خواهش می‌کنم. " + question
                else:
                    answer = "خواهش می‌کنم، سلامت باشید."

                save_message(chat_id, "user", user_text)
                save_message(chat_id, "assistant", answer)
                time.sleep(random.uniform(2, 4))
                send_message(chat_id, answer, message_id)
                return

        # با دعوت مخاطب، سؤال بعدی با رعایت فاصله ۹۰ ثانیه
        if invitation:
            question = next_bank_question(chat_id)

            if question == "__WAIT__":
                answer = "حتماً، کمی بعد ادامه می‌دیم."
            elif question:
                answer = question
            else:
                answer = "بفرمایید، صحبت‌مون رو ادامه بدیم."

            save_message(chat_id, "user", user_text)
            save_message(chat_id, "assistant", answer)
            time.sleep(random.uniform(2, 4))
            send_message(chat_id, answer, message_id)
            return

        # پاسخ‌های ثابت
        fixed_answer = special_reply(user_text)

        if fixed_answer == "__RESUME_LAST_QUESTION__":
            fixed_answer = (
                last_assistant_question(chat_id)
                or "حتماً، بفرمایید؛ صحبت‌مون رو ادامه بدیم."
            )

        if fixed_answer:
            save_message(chat_id, "user", user_text)
            save_message(chat_id, "assistant", fixed_answer)

            if "؟" in fixed_answer or "?" in fixed_answer:
                with db_lock:
                    conn = db_connect()
                    conn.execute("""
                        INSERT INTO chat_state
                        (chat_id, last_question_at)
                        VALUES (?, ?)
                        ON CONFLICT(chat_id) DO UPDATE SET
                        last_question_at=excluded.last_question_at
                    """, (str(chat_id), int(time.time())))
                    conn.commit()
                    conn.close()

            time.sleep(random.uniform(2, 4))
            send_message(chat_id, fixed_answer, message_id)
            return

        # پاسخ هوش مصنوعی به پیام‌های عادی
        send_typing(chat_id)
        time.sleep(random.uniform(3, 5))
        answer = ask_groq(chat_id, user_text)
        send_message(chat_id, answer, message_id)



def process_update(data):
    update_id = data.get("update_id")
    if update_id is not None:
        if already_processed(update_id):
            return
        mark_processed(update_id)
    message = data.get("message") or data.get("edited_message")
    if not message:
        return
    threading.Thread(target=process_message, args=(message,), daemon=True).start()

@app.route("/", methods=["GET"])
def home():
    return "HoseinSmartBot is running."

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"version": BOT_VERSION, "status": "ok",
                    "bot_configured": bool(TELEGRAM_TOKEN),
                    "ai_configured": bool(GROQ_API_KEY)})

@app.route("/telegram-webhook", methods=["POST"])
def webhook():
    if WEBHOOK_SECRET:
        received_secret = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token", "")
        if received_secret != WEBHOOK_SECRET:
            return jsonify({"ok": False}), 403
    data = request.get_json(silent=True) or {}
    try:
        process_update(data)
    except Exception:
        logging.exception("خطا در پردازش پیام")
    return jsonify({"ok": True})

@app.route("/setup", methods=["GET"])
def setup():
    if not TELEGRAM_TOKEN or not APP_URL:
        return jsonify({"ok": False,
                        "error": "TELEGRAM_TOKEN یا APP_URL تنظیم نشده است."}), 500
    payload = {"url": APP_URL.rstrip("/") + "/telegram-webhook"}
    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET
    result = telegram_request("setWebhook", payload)
    if result and result.get("ok"):
        return jsonify({"ok": True, "message": "Webhook با موفقیت تنظیم شد."})
    return jsonify({"ok": False, "result": result}), 500

if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
else:
    init_db()
