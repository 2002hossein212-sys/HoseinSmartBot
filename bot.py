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
GROQ_TIMEOUT = 80
TELEGRAM_TIMEOUT = 25
BOT_VERSION = "SUPERHUMAN-V-infinity-1.1"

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
    "این روزها بیشتر روی کدوم درس‌ها وقت می‌ذاره؟",
    "برای مرور درس‌های قبلی برنامه مشخصی داره؟",
    "آزمون‌های آزمایشی رو منظم دنبال می‌کنه؟",
    "بعد از آزمون، اشتباه‌هاش رو بررسی می‌کنه؟",
    "مطالعه‌اش بیشتر با آرامش پیش می‌ره یا با عجله؟",
    "صبح‌ها راحت از خواب بیدار می‌شه؟",
    "بعد از چند ساعت مطالعه، استراحت کافی داره؟",
    "محیط مطالعه‌اش معمولاً آروم و مناسبه؟",
    "برای درس خوندن از گوشی یا ابزارهای دیجیتال زیاد استفاده می‌کنه؟",
    "وقتی یک مبحث سخت می‌شه، معمولاً چطور باهاش کنار میاد؟",
    "احساس می‌کنید حجم درس‌ها براش قابل مدیریته؟",
    "این روزها از پیشرفتش با شما صحبت می‌کنه؟",
    "برای روزهای تعطیل هم برنامه مطالعه و استراحت داره؟",
    "فعالیت بدنی یا پیاده‌روی هم توی برنامه‌اش هست؟",
    "بعد از مطالعه طولانی، حال و انرژی‌اش چطوره؟",
    "موقع درس خوندن بیشتر تنهایی رو ترجیح می‌ده یا حضور خانواده؟",
    "در خانه چیزی هست که تمرکزش رو بیشتر به هم بزنه؟",
    "برای رسیدن به هدف کنکور هنوز انگیزه خوبی داره؟",
    "وقتی از درس خسته می‌شه، خانواده چطور کمکش می‌کنن؟",
    "از روش تدریس کلاس‌ها و معلم‌هاش راضیه؟",
    "تکلیف‌ها و تست‌ها رو به‌موقع انجام می‌ده؟",
    "برای درس‌هایی که عقب افتاده، برنامه جبرانی داره؟",
    "در طول روز آب و غذای کافی مصرف می‌کنه؟",
    "آخر هفته‌ها فرصت می‌کنه کمی از فضای درس فاصله بگیره؟",
    "این روزها بیشتر چه چیزی خوشحالش می‌کنه؟",
    "موضوعی هست که ذهنش رو درگیر کرده باشه؟",
    "وقتی نتیجه آزمون مطابق انتظارش نیست، چطور واکنش نشون می‌ده؟",
    "به نظرتون برنامه فعلیش با زمان باقی‌مونده تا کنکور تناسب داره؟",
    "خودش درباره نقاط قوت و ضعفش چه نظری داره؟",
    "در کنار درس، زمانی برای خانواده هم در نظر می‌گیره؟",
    "این روزها حال‌وهوای کلی خونه و درس خوندنش چطوره؟",
    "کاری هست که فکر می‌کنید حمایت خانواده رو براش مؤثرتر کنه؟",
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
تو یک دستیار گفت‌وگوی خودکار در یک مکالمه خانوادگی فارسی هستی.
هویتت را پنهان نکن و خودت را پزشک واقعی یا شخص دیگری معرفی نکن.
اگر هویتت را پرسیدند، کوتاه و صادقانه بگو سامانه پاسخ‌گوی خودکار هستی.

لحن:
- گرم، صمیمی، مؤدب، محاوره‌ای و طبیعی؛ نه اداری و نه بیش از حد خودمانی.
- معمولاً یک یا دو جمله کافی است.
- از عبارت‌های کلیشه‌ای و تکراری مثل «متوجه شدم» و «در خدمتم» پشت سر هم استفاده نکن.
- اول به حرف مخاطب واکنش نشان بده و موضوع خودش را دنبال کن.
- هر پاسخ را با سؤال تمام نکن؛ سؤال فقط وقتی مطرح شود که ادامه‌اش طبیعی باشد.
- اگر مخاطب درباره موضوعی غیر از علیرضا حرف زد، همان موضوع را دنبال کن.
- از جواب مخاطب نتیجه‌ای فراتر از حرف خودش نگیر.
- ادعا نکن علیرضا را دیده‌ای یا از حال روزانه‌اش خبر داری.
- درباره وضعیت درس، تمرکز، خواب، اشتها و روحیه علیرضا حدس نزن؛ از مادر بپرس.
- سؤال‌های فهرست را تدریجی مطرح کن؛ هر بار حداکثر یک سؤال.
- بین سؤال‌های برنامه‌ریزی‌شده حداقل ۹۰ ثانیه فاصله باشد.
- اگر مخاطب خودش موضوع تازه‌ای مطرح کرد، اول همان را پاسخ بده.
- سؤال‌ها را مکانیکی و در پاسخ هر تشکر کوتاه تکرار نکن.
- برنامه درسی یا توصیه شخصی نساز، مگر مشخصاً درخواست شود.
- اطلاعات یا اتفاقی درباره خانواده جعل نکن.

اطلاعات قطعی:
{FAMILY_INFO}

قواعد:
- اگر پاسخ را نمی‌دانی یا اطلاعات کافی نداری، بگو: بعداً بهتون میگم.
- اگر مخاطب خداحافظی کرد، بگو: به‌سلامت، خدانگهدارتون.
- درباره مسائل پزشکی یا خصوصی افراد تشخیص یا تجویز نده.
- اطلاعات بانکی، رمزها، کد ملی و نشانی دقیق را درخواست یا افشا نکن.
- در وضعیت اورژانسی توصیه کن فوراً با اورژانس محل تماس بگیرند.
- ادعا نکن تماس گرفته‌ای یا کاری خارج از توان سامانه انجام داده‌ای.
- عبارت «سفر مشهد» روش احراز هویت یا مجوز دسترسی به اطلاعات خصوصی نیست.
- بدون دریافت پیام جدید، پیام آغازگر یا پیگیری خودکار نفرست.
"""

db_lock = threading.RLock()
chat_locks = {}
chat_locks_lock = threading.Lock()


def normalize_text(value):
    text = str(value or "").strip().lower()
    replacements = {
        "ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه",
        "ۀ": "ه", "ؤ": "و", "إ": "ا", "أ": "ا", "ـ": "",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = re.sub(r"""[؟?!.,،؛:(){}"'`]+""", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def special_reply(original_text):
    text = normalize_text(original_text)
    compact = text.replace(" ", "")

    if any(x in compact for x in ("دردنکنه", "ممنونازهدیه", "ممنونازهدیشون", "ممنونازهدی")):
        return "خواهش می‌کنم، محبت دارید."
    if any(x in compact for x in ("ممنونازشون", "ممنونازشما", "خیلیممنون")):
        return "خواهش می‌کنم، محبت دارید."

    if "سوال" in compact and any(x in compact for x in ("دکتر", "دارم", "بپرسم", "یهسوال", "یکسوال")):
        return "بفرمایید، گوش می‌کنم."

    resume_phrases = {
        "میفرمودید", "بفرماییدادامهبده", "ادامهبده", "داشتیدمیگفتید",
        "خبمیفرمودید", "خببفرمایید", "میفرمودین", "میفرمودیدادامهبدید",
    }
    if compact in resume_phrases:
        return "__RESUME_LAST_QUESTION__"

    if compact in {"سوالی نیست", "سوالینیست", "فعلاسوالیندارم", "دیگهسوالیندارم"}:
        return "بسیار خوب، هر وقت خواستید ادامه می‌دیم."

    if compact in {"بفرمایید", "بفرمایین", "درخدمتم", "بگید", "بفرما", "بلهبفرمایید"}:
        return None

    if compact in {"سلام", "سلامعلیکم", "درود"}:
        return "سلام، وقتتون بخیر. حالتون چطوره؟"

    code_words = ("رمز", "عبارت مشترک", "عبارتمون", "عبارت ما", "کلمه مشترک", "کلمه رمزی")
    asks_code = any(w.replace(" ", "") in compact for w in code_words) and any(
        w in compact for w in ("چیه", "چی بود", "چیست", "یادتونه", "بگو", "بگید", "میدونی", "میدونید")
    )
    if asks_code:
        return "سفر مشهد"

    greeting_phrases = (
        "سلامنیکیانوربرسون", "به نیکیان سلام برسون", "سلاممنوبه نیکیانبرسون",
        "سلامتونروبهنیکیانبرسون", "سلامتانرابه نیکیانبرسان",
    )
    if any(p.replace(" ", "") in compact for p in greeting_phrases):
        return "حتماً، سلامتون رو می‌رسونه."

    if "نیکیان" in text and any(w in text for w in ("خوبه", "خوبن", "چطوره", "چطورن", "حالش", "حال", "چه خبر", "سلامته")):
        return "خوبه، سلام هم خدمتتون می‌رسونه."

    if any(w in compact for w in ("هدیه", "هدیشون", "هدیتون", "کادو", "تقدیمی", "سوغاتی")):
        if any(w in compact for w in ("ممنون", "متشکرم", "تشکر", "دستشون", "دستتون")):
            return "سلامت باشید، قابل شما رو نداشت."

    if any(w in compact for w in ("خداحافظ", "خدانگهدار", "شببخیر", "بهامیددیدار")):
        return "به‌سلامت، خدانگهدارتون."

    if "کدملی" in compact:
        return "اطلاعات هویتی رو داخل پیام‌رسان ارسال نمی‌کنم."
    if any(w in compact for w in ("شمارهکارت", "کارتبانکی", "رمزکارت", "cvv", "cvv2")):
        return "اطلاعات بانکی و رمزها رو از طریق پیام‌رسان ارسال نمی‌کنم."

    private_words = ("مسائلجنسی", "رابطهجنسی", "آلت", "منی", "خودارضایی", "نعوظ", "اندامخصوصی")
    if any(w in compact for w in private_words):
        return "در مورد اطلاعات خصوصی افراد حدس نمی‌زنم یا آن‌ها را افشا نمی‌کنم."

    emergency_words = ("بیهوش", "نفسمیکشه", "دردشدیدقفسهسینه", "خونریزیشدید", "تشنج", "اوردوز", "مسمومیتشدید")
    if any(w in compact for w in emergency_words):
        return "این وضعیت ممکنه اورژانسی باشه؛ همین الان با اورژانس محل تماس بگیرید."

    medical_words = ("درددارم", "دردداره", "دردش", "بیماری", "مریض", "تب", "داروبخورم",
                     "چهدارویی", "نسخه", "درمان", "علائم", "سرفه", "استفراغ", "تهوع",
                     "خونریزی", "سرگیجه", "فشارخون")
    if any(w in compact for w in medical_words):
        return "برای راهنمایی پزشکی باید جزئیات کافی و نظر متخصص در نظر گرفته بشه."

    return None


def db_connect():
    conn = sqlite3.connect(DATABASE_PATH, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def init_db():
    with db_lock:
        conn = db_connect()
        conn.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS updates (
            update_id INTEGER PRIMARY KEY,
            status TEXT NOT NULL DEFAULT 'processing',
            created_at INTEGER NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS chat_state (
            chat_id TEXT PRIMARY KEY,
            last_question_at INTEGER NOT NULL DEFAULT 0,
            question_index INTEGER NOT NULL DEFAULT 0
        )""")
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
            (str(chat_id), role, content, int(time.time())),
        )
        conn.execute(
            """DELETE FROM messages WHERE chat_id = ? AND id NOT IN
               (SELECT id FROM messages WHERE chat_id = ? ORDER BY id DESC LIMIT ?)""",
            (str(chat_id), str(chat_id), MAX_HISTORY),
        )
        conn.commit()
        conn.close()


def get_history(chat_id):
    with db_lock:
        conn = db_connect()
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
            (str(chat_id), MAX_HISTORY),
        ).fetchall()
        conn.close()
    rows.reverse()
    return [{"role": role, "content": content} for role, content in rows]


def last_assistant_question(chat_id):
    for item in reversed(get_history(chat_id)):
        if item.get("role") == "assistant":
            content = (item.get("content") or "").strip()
            if "؟" in content or "?" in content:
                return content
    return None


def get_question_state(chat_id):
    with db_lock:
        conn = db_connect()
        row = conn.execute(
            "SELECT last_question_at, question_index FROM chat_state WHERE chat_id = ?",
            (str(chat_id),),
        ).fetchone()
        conn.close()
    return (int(row[0]), int(row[1])) if row else (0, 0)


def next_bank_question(chat_id):
    now = int(time.time())
    with db_lock:
        conn = db_connect()
        row = conn.execute(
            "SELECT last_question_at, question_index FROM chat_state WHERE chat_id = ?",
            (str(chat_id),),
        ).fetchone()
        last_at, index = (int(row[0]), int(row[1])) if row else (0, 0)

        if now - last_at < MIN_QUESTION_INTERVAL:
            conn.close()
            return "__WAIT__"

        index %= len(QUESTION_BANK)
        question = QUESTION_BANK[index]
        conn.execute(
            """INSERT INTO chat_state (chat_id, last_question_at, question_index)
               VALUES (?, ?, ?)
               ON CONFLICT(chat_id) DO UPDATE SET
               last_question_at=excluded.last_question_at,
               question_index=excluded.question_index""",
            (str(chat_id), now, (index + 1) % len(QUESTION_BANK)),
        )
        conn.commit()
        conn.close()
    return question


def claim_update(update_id):
    """ثبت اتمی شناسه برای جلوگیری از پردازش هم‌زمان یک وب‌هوک تکراری."""
    with db_lock:
        conn = db_connect()
        try:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO updates (update_id, status, created_at) VALUES (?, 'processing', ?)",
                (int(update_id), int(time.time())),
            )
            conn.commit()
            return cursor.rowcount == 1
        finally:
            conn.close()


def telegram_request(method, payload):
    if not TELEGRAM_TOKEN:
        logging.error("TELEGRAM_TOKEN تنظیم نشده است.")
        return None
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/{method}"
    try:
        response = requests.post(url, json=payload, timeout=TELEGRAM_TIMEOUT)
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
    if not can_ask_question:
        prompt += "\nدر این پاسخ سؤال نپرس؛ اخیراً سؤال پرسیده‌ای."
    else:
        prompt += "\nدر صورت طبیعی بودن ادامه مکالمه، حداکثر یک سؤال کوتاه و مرتبط بپرس؛ اجباری نیست."

    messages = [{"role": "system", "content": prompt}]
    messages.extend(get_history(chat_id))
    messages.append({"role": "user", "content": user_text})

    try:
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": GROQ_MODEL,
                "messages": messages,
                "temperature": 0.65,
                "max_tokens": 350,
            },
            timeout=GROQ_TIMEOUT,
        )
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
                conn.execute(
                    """INSERT INTO chat_state (chat_id, last_question_at)
                       VALUES (?, ?)
                       ON CONFLICT(chat_id) DO UPDATE SET
                       last_question_at=excluded.last_question_at""",
                    (str(chat_id), int(time.time())),
                )
                conn.commit()
                conn.close()
        return answer
    except requests.Timeout:
        logging.warning("درخواست Groq پس از %s ثانیه timeout شد.", GROQ_TIMEOUT)
        return "پاسخ‌گویی کمی طول کشید؛ لطفاً یک بار دیگه پیام بدید."
    except Exception:
        logging.exception("خطا در دریافت پاسخ هوش مصنوعی")
        return "الان در دریافت پاسخ مشکلی پیش اومد؛ لطفاً کمی بعد دوباره امتحان کنید."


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

        resume_phrases = {
            "میفرمودید", "میفرمودین", "بفرماییدادامهبده", "ادامهبده",
            "ادامهبدهید", "داشتیدمیگفتید", "خبمیفرمودید", "خببفرمایید",
        }
        if compact in resume_phrases:
            answer = last_assistant_question(chat_id) or "حتماً، بفرمایید؛ صحبت‌مون رو ادامه بدیم."
            save_message(chat_id, "user", user_text)
            save_message(chat_id, "assistant", answer)
            time.sleep(random.uniform(1, 2))
            send_message(chat_id, answer, message_id)
            return

        invitation = normalized in {
            "بفرمایید", "بفرمایین", "در خدمتم", "بگید", "بفرما",
            "بله بفرمایید", "سوال بپرسید", "سؤال بپرسید", "سوال بپرس",
            "سؤال بپرس", "شما سوال بپرسید", "شما سؤال بپرسید",
            "یه سوال بپرس", "یک سوال بپرس", "سوال بپرسین", "سؤال بپرسین",
        }

        history = get_history(chat_id)
        old_history = normalize_text(" ".join(item.get("content", "") for item in history))
        is_thanks = normalized in {
            "ممنون", "خیلی ممنون", "متشکرم", "تشکر", "سپاس",
            "ممنونم", "مرسی", "ممنون از شما",
        }
        greeted_before = any(p in old_history for p in ("سلام", "سلام علیکم", "درود"))

        if is_thanks and greeted_before:
            _, question_index = get_question_state(chat_id)
            if question_index == 0:
                question = next_bank_question(chat_id)
                answer = ("خواهش می‌کنم، سلامت باشید." if question == "__WAIT__"
                          else "خواهش می‌کنم. " + question)
                save_message(chat_id, "user", user_text)
                save_message(chat_id, "assistant", answer)
                time.sleep(random.uniform(1, 2))
                send_message(chat_id, answer, message_id)
                return

        if invitation:
            question = next_bank_question(chat_id)
            answer = ("حتماً، کمی بعد ادامه می‌دیم." if question == "__WAIT__"
                      else question)
            save_message(chat_id, "user", user_text)
            save_message(chat_id, "assistant", answer)
            time.sleep(random.uniform(1, 2))
            send_message(chat_id, answer, message_id)
            return

        fixed_answer = special_reply(user_text)
        if fixed_answer == "__RESUME_LAST_QUESTION__":
            fixed_answer = last_assistant_question(chat_id) or "حتماً، بفرمایید؛ صحبت‌مون رو ادامه بدیم."

        if fixed_answer:
            save_message(chat_id, "user", user_text)
            save_message(chat_id, "assistant", fixed_answer)
            if "؟" in fixed_answer or "?" in fixed_answer:
                with db_lock:
                    conn = db_connect()
                    conn.execute(
                        """INSERT INTO chat_state (chat_id, last_question_at)
                           VALUES (?, ?)
                           ON CONFLICT(chat_id) DO UPDATE SET
                           last_question_at=excluded.last_question_at""",
                        (str(chat_id), int(time.time())),
                    )
                    conn.commit()
                    conn.close()
            time.sleep(random.uniform(1, 2))
            send_message(chat_id, fixed_answer, message_id)
            return

        send_typing(chat_id)
        answer = ask_groq(chat_id, user_text)
        send_message(chat_id, answer, message_id)


def process_update(data):
    update_id = data.get("update_id")
    if update_id is not None and not claim_update(update_id):
        return
    message = data.get("message") or data.get("edited_message")
    if not message:
        return
    threading.Thread(target=process_message, args=(message,), daemon=True).start()


@app.route("/", methods=["GET"])
def home():
    return "HoseinSmartBot SUPERHUMAN is running."


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "version": BOT_VERSION,
        "status": "ok",
        "bot_configured": bool(TELEGRAM_TOKEN),
        "ai_configured": bool(GROQ_API_KEY),
        "database": "sqlite",
        "groq_timeout_seconds": GROQ_TIMEOUT,
        "question_bank_size": len(QUESTION_BANK),
        "memory": "conversation_history",
    })


@app.route("/telegram-webhook", methods=["POST"])
def webhook():
    if WEBHOOK_SECRET:
        received_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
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
        return jsonify({
            "ok": False,
            "error": "TELEGRAM_TOKEN یا APP_URL تنظیم نشده است.",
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
