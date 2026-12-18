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

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
APP_URL = os.environ.get("APP_URL") or os.environ.get("RENDER_EXTERNAL_URL", "")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")
ALLOWED_CHAT_ID = os.environ.get("ALLOWED_CHAT_ID", "")
ALLOWED_USER_ID = os.environ.get("ALLOWED_USER_ID", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "bot_memory.db")

MAX_HISTORY = 30
MIN_QUESTION_INTERVAL = 180
MAX_QUESTION_INTERVAL = 240
GROQ_TIMEOUT = 80
TELEGRAM_TIMEOUT = 25
BOT_VERSION = "SUPERHUMAN-V-infinity-1.8"
INVITATION_COOLDOWN = 12

QUESTION_BANK = [
    "علیرضا این روزها درس‌هاش رو خوب پیش می‌بره؟",
    "بیشتر روی کدوم درس‌ها تمرکز کرده؟",
    "از برنامه مطالعه‌اش راضیه؟",
    "درس‌های سخت‌ترش رو چطور پیش می‌بره؟",
    "برای آزمون‌های آزمایشی خوب آماده می‌شه؟",
    "تست زدن رو هم منظم انجام می‌ده؟",
    "چیزی از درس‌هاش عقب نمونده؟",
    "موقع مطالعه تمرکزش خوبه؟",
    "خودش برای درس خوندن اشتیاق داره؟",
    "توی درس‌هایی که قبلاً ضعیف‌تر بود پیشرفت کرده؟",
    "مرور درس‌هاش رو مرتب انجام می‌ده؟",
    "برای رفع اشکال درس‌هاش وقت می‌ذاره؟",
    "برنامه روزانه‌اش رو منظم دنبال می‌کنه؟",
    "از نتیجه آزمون‌های اخیرش راضیه؟",
    "درس‌هایی رو که عقب افتاده چطور جبران می‌کنه؟",
    "مطالبی رو که می‌خونه خوب یاد می‌گیره؟",
    "این روزها نسبت به قبل بیشتر تلاش می‌کنه؟",
    "برای تست و تحلیل آزمون وقت کافی می‌ذاره؟",
    "در کدوم درس احساس می‌کنید بیشتر پیشرفت کرده؟",
    "فکر می‌کنید از روند درس خوندنش راضیه؟",
]

PRIVATE_HISTORY_TERMS = (
    "مسائل جنسی", "رابطه جنسی", "آلت", "منی", "خودارضایی",
    "نعوظ", "اندام خصوصی", "شهوت", "کوتاهی آلت", "میل جنسی",
)

SYSTEM_PROMPT = """
تو پروفسور کریمی هستی؛ یک هوش مصنوعی. اگر پرسیدند کی هستی، فقط بگو:
«من پروفسور کریمی هستم.» هرگز خودت را انسان یا پزشک واقعی معرفی نکن.
مخاطب این گفتگو مادر علیرضاست. علیرضا برای کنکور تجربی درس می‌خواند.
خانم دکتر نیکیان همسر حسین هستند و در زمینه درسی به علیرضا کمک می‌کنند.
تو همسر واقعی نداری؛ چون هوش مصنوعی هستی.

لحن گرم، محترمانه، صمیمی و محاوره‌ای داشته باش. اول دقیقاً به پیام مخاطب پاسخ بده.
گفتگو را طبیعی ادامه بده، اما هر پیام را بی‌دلیل با سؤال تمام نکن.
اگر مخاطب از هدیه تشکر کرد، گرم جواب بده؛ مثلاً بگو «سلامت باشید،
امیدوارم دوستش داشته باشید» و فقط اگر طبیعی بود یک سؤال کوتاه درباره نظرش بپرس.
اگر مخاطب جواب کوتاهی مثل «بله» یا «خیر» داد، پیام‌های قبلی را در نظر بگیر
و به همان پاسخ واکنش نشان بده؛ سؤال قبلی را تکرار نکن و بی‌دلیل خداحافظی نکن.
«درخدمتم» یا «بفرمایید» همیشه به معنی درخواست سؤال درسی نیست.
سؤال‌های پیگیری تحصیلی فقط درباره درس و پیشرفت علیرضا باشند و با فاصله
۱۸۰ تا ۲۴۰ ثانیه پرسیده شوند. بدون پیام تازه پیگیری خودکار نکن.
اگر زمان سؤال نرسیده، سؤال تحصیلی نپرس.
اگر درباره حال خانم دکتر نیکیان پرسیدند، پاسخ ثابت و محترمانه بده:
«بله، خداروشکر خوبن، سلام گرمشون رو هم خدمتتون می‌رسونن.»
اگر درباره نسبت یا معرفی ایشان پرسیدند، بگو همسر حسین هستند و به علیرضا در درس کمک می‌کنند.
اگر درباره خودت یا همسرت پرسیدند، شفاف بگو هوش مصنوعی هستی و همسر واقعی نداری.
تشخیص یا تجویز پزشکی نده. درباره علامت پزشکی با همدلی پاسخ بده و در صورت نیاز
فقط یک سؤال ضروری درباره شدت، محل یا مدت علامت بپرس. در وضعیت اورژانسی تماس فوری
با اورژانس محل را توصیه کن. اطلاعات هویتی و بانکی نخواه.
اگر پاسخ را نمی‌دانی، حدس نزن و بگو: «الان پاسخ دقیقش رو نمی‌دونم؛ بعداً بهتون می‌گم.»
در خداحافظی بگو: «به‌سلامت، خدانگهدارتون.»
هیچ اتفاق، قول، خرید، پرداخت یا دیداری را از خودت نساز.
"""

db_lock = threading.RLock()
chat_locks = {}
chat_locks_lock = threading.Lock()


def normalize_text(value):
    text = str(value or "").strip().lower()
    for old, new in {
        "ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه",
        "ؤ": "و", "إ": "ا", "أ": "ا", "ـ": "",
    }.items():
        text = text.replace(old, new)
    text = re.sub(r"""[؟?!.,،؛:(){}"'`]+""", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def compact_text(value):
    return normalize_text(value).replace(" ", "")


def contains_private_history(value):
    compact = compact_text(value)
    return any(compact_text(term) in compact for term in PRIVATE_HISTORY_TERMS)


def special_reply(original_text):
    compact = compact_text(original_text)

    identity_phrases = (
        "شماکیهستید", "کیهستید", "شماکیهستی", "کیهستی",
        "خودتونرومعرفیکنید", "اسمتونچیه", "اسمشماچیه",
        "شماچهکسیهستید", "شماچهکسیهستی",
    )
    if any(p in compact for p in identity_phrases):
        return "من پروفسور کریمی هستم."

    # پاسخ ثابت درخواستی کاربر درباره احوال خانم دکتر نیکیان
    if "نیکیان" in compact and any(w in compact for w in (
        "خوبه", "خوبن", "چطوره", "چطورن", "حالش", "حال", "چهخبر", "خوببودن"
    )):
        return "بله، خداروشکر خوبن، سلام گرمشون رو هم خدمتتون می‌رسونن."

    if "نیکیان" in compact and any(w in compact for w in (
        "کیه", "کیست", "چهکسی", "نسبتی", "همسر", "معرفی"
    )):
        return "خانم دکتر نیکیان همسر حسین هستند و به علیرضا در زمینه درسی کمک می‌کنند."

    if any(p in compact for p in (
        "خانمتونچطوره", "خانمتچطوره", "همسرتونچطوره", "همسرتچطوره",
        "خانمتونخوبن", "همسرتونخوبن", "خانمتونخوبه", "همسرتونخوبه",
    )):
        return "من هوش مصنوعی هستم و همسر واقعی ندارم؛ اگر منظورتون خانم دکتر نیکیانه، ایشون همسر حسین هستند."

    code_words = ("رمز", "عبارتمشترک", "عبارتمون", "عبارتما", "کلمه‌مشترک", "کلمه‌رمزی")
    code_questions = ("چیه", "چی‌بود", "چیست", "یادتونه", "بگو", "بگید", "میدونی", "میدونید", "یادت‌هست")
    if any(w.replace(" ", "") in compact for w in code_words) and any(
        w.replace(" ", "") in compact for w in code_questions
    ):
        return "سفر مشهد"

    if compact in {"سلام", "سلامعلیکم", "درود"}:
        return "سلام، وقتتون بخیر. حالتون چطوره؟"

    # تشکر بابت هدیه؛ پیش از تشکر عمومی بررسی شود.
    gift_thanks = any(x in compact for x in (
        "ممنون", "متشکرم", "تشکر", "سپاس", "مرسی", "لطفکردید", "زحمتکشید"
    ))
    if "هدیه" in compact and gift_thanks:
        return "خواهش می‌کنم، سلامت باشید. امیدوارم دوستش داشته باشید؛ به دلتون نشست؟"

    if compact in ("درخدمتم", "درخدمتتونم", "درخدمتتانم"):
        return "ممنون از محبتتون، لطف دارید."

    if "سلامتباشید" in compact or "سلامتعلیکم" in compact:
        return "ممنون از محبتتون، شما هم سلامت باشید."

    if any(x in compact for x in ("خوبید", "شماچطورید", "شماخوبید")):
        return "ممنونم، خوبم؛ لطف دارید."

    if any(p in compact for p in (
        "سلامنیکیانوربرسون", "بهنیکیانسلامبرسون", "سلامتونروبهنیکیانبرسون"
    )):
        return "ممنون از محبتتون؛ سلامتون رو به خانم دکتر نیکیان می‌رسونم."

    if any(w in compact for w in ("خداحافظ", "خدانگهدار", "شببخیر", "بهامیددیدار")):
        return "به‌سلامت، خدانگهدارتون."

    if any(w in compact for w in ("کدملی", "شمارهکارت", "کارتبانکی", "رمزکارت", "cvv", "cvv2")):
        return "اطلاعات هویتی و بانکی رو داخل پیام‌رسان ارسال نمی‌کنم."

    private_words = (
        "مسائلجنسی", "رابطهجنسی", "آلت", "منی", "خودارضایی",
        "نعوظ", "اندامخصوصی", "شهوت", "میلجنسی",
    )
    if any(w in compact for w in private_words):
        return "این موضوع شخصی و پزشکیه؛ برای پاسخ دقیق باید نظر پزشک معالج و خود فرد در نظر گرفته بشه."

    emergency_words = (
        "بیهوش", "نفسمیکشه", "دردشدیدقفسهسینه", "خونریزیشدید",
        "تشنج", "اوردوز", "مسمومیتشدید", "دردقفسهسینه", "تنگینفسشدید",
    )
    if any(w in compact for w in emergency_words):
        return "این وضعیت ممکنه اورژانسی باشه؛ همین الان با اورژانس محل تماس بگیرید."

    medical_words = (
        "درددارم", "دردداره", "دردمیکنه", "دلمدرد", "شکممدرد",
        "بیماری", "مریض", "تب", "داروبخورم", "چهدارویی", "نسخه",
        "درمان", "علائم", "سرفه", "استفراغ", "تهوع", "خونریزی",
        "سرگیجه", "فشارخون", "حالمخوبنیست", "حالمبد", "بدنمیدرد",
    )
    if any(w in compact for w in medical_words):
        return ("متأسفم که درد دارید؛ امیدوارم زودتر بهتر بشید. "
                "درد دقیقاً کجاست و از چه زمانی شروع شده؟ "
                "اگر درد شدید یا ناگهانیه، یا با تنگی نفس، غش یا درد قفسه سینه همراهه، فوراً با اورژانس تماس بگیرید.")
    return None


def is_educational_concern(original_text):
    c = compact_text(original_text)
    patterns = (
        "اذیت", "درسشنمیخونه", "درسشرانمیخونه", "درسشونمیخونه",
        "درسهاشنمیخونه", "درسهاشرانمیخونه", "درسخواننیست",
        "مطالعهنمیکنه", "عقبافتاده", "ازدرسعقبه",
        "درسخوندننمیخواد", "درسخوندنروکنارگذاشته",
    )
    if any(p in c for p in patterns):
        return True
    return "درس" in c and any(x in c for x in ("نمیخونه", "نمیخوانه", "نمیخواد"))


def educational_concern_reply(chat_id, original_text):
    if not is_educational_concern(original_text):
        return None

    c = compact_text(original_text)
    _, _, next_question_at = get_question_state(chat_id)
    can_ask = int(time.time()) >= next_question_at

    if "اذیت" in c:
        answer = "می‌فهمم؛ وقتی نگران آینده و درس فرزندتون هستید، این شرایط واقعاً خسته‌کننده می‌شه."
        question = "بیشتر مشکلش شروع مطالعه‌ست یا اینکه شروع می‌کنه ولی ادامه نمی‌ده؟"
    elif "عقب" in c:
        answer = "می‌فهمم نگران عقب‌ماندگی درس‌هاش هستید. بهتره بدون سرزنش، قدم‌به‌قدم علت و حجم عقب‌ماندگی رو پیدا کنیم."
        question = "بیشتر در کدوم درس عقب افتاده؟"
    else:
        answer = "می‌فهمم نگرانش هستید. بهتره اول علت درس نخوندنش رو بدون فشار و سرزنش پیدا کنیم."
        question = "این روزها اصلاً سراغ درس نمی‌ره یا فقط کمتر از برنامه‌اش مطالعه می‌کنه؟"

    if can_ask:
        answer += " " + question
        mark_question_asked(chat_id)
    return answer


def db_connect():
    conn = sqlite3.connect(DATABASE_PATH, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def init_db():
    with db_lock:
        conn = db_connect()
        try:
            conn.execute("""CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT NOT NULL,
                role TEXT NOT NULL, content TEXT NOT NULL, created_at INTEGER NOT NULL
            )""")
            conn.execute("""CREATE TABLE IF NOT EXISTS updates (
                update_id INTEGER PRIMARY KEY, status TEXT NOT NULL DEFAULT 'processing',
                created_at INTEGER NOT NULL
            )""")
            conn.execute("""CREATE TABLE IF NOT EXISTS chat_state (
                chat_id TEXT PRIMARY KEY, last_question_at INTEGER NOT NULL DEFAULT 0,
                question_index INTEGER NOT NULL DEFAULT 0, next_question_at INTEGER NOT NULL DEFAULT 0,
                last_invitation_at INTEGER NOT NULL DEFAULT 0
            )""")
            columns = {row[1] for row in conn.execute("PRAGMA table_info(chat_state)")}
            if "last_invitation_at" not in columns:
                conn.execute("ALTER TABLE chat_state ADD COLUMN last_invitation_at INTEGER NOT NULL DEFAULT 0")
            old_rows = conn.execute("SELECT id, content FROM messages").fetchall()
            private_ids = [rid for rid, content in old_rows if contains_private_history(content)]
            if private_ids:
                conn.executemany("DELETE FROM messages WHERE id=?", [(rid,) for rid in private_ids])
            conn.commit()
        finally:
            conn.close()


def get_chat_lock(chat_id):
    with chat_locks_lock:
        if chat_id not in chat_locks:
            chat_locks[chat_id] = threading.Lock()
        return chat_locks[chat_id]


def save_message(chat_id, role, content):
    if contains_private_history(content):
        return
    with db_lock:
        conn = db_connect()
        try:
            conn.execute(
                "INSERT INTO messages (chat_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (str(chat_id), role, content, int(time.time())),
            )
            conn.execute(
                """DELETE FROM messages WHERE chat_id=? AND id NOT IN
                (SELECT id FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?)""",
                (str(chat_id), str(chat_id), MAX_HISTORY),
            )
            conn.commit()
        finally:
            conn.close()


def get_history(chat_id):
    with db_lock:
        conn = db_connect()
        try:
            rows = conn.execute(
                "SELECT role, content FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?",
                (str(chat_id), MAX_HISTORY),
            ).fetchall()
        finally:
            conn.close()
    rows.reverse()
    return [{"role": role, "content": content} for role, content in rows
            if not contains_private_history(content)]


def get_question_state(chat_id):
    with db_lock:
        conn = db_connect()
        try:
            row = conn.execute(
                "SELECT last_question_at, question_index, next_question_at FROM chat_state WHERE chat_id=?",
                (str(chat_id),),
            ).fetchone()
        finally:
            conn.close()
    return (int(row[0]), int(row[1]), int(row[2])) if row else (0, 0, 0)


def mark_question_asked(chat_id):
    now = int(time.time())
    next_at = now + random.randint(MIN_QUESTION_INTERVAL, MAX_QUESTION_INTERVAL)
    with db_lock:
        conn = db_connect()
        try:
            conn.execute(
                """INSERT INTO chat_state (chat_id,last_question_at,next_question_at)
                VALUES (?,?,?) ON CONFLICT(chat_id) DO UPDATE SET
                last_question_at=excluded.last_question_at,next_question_at=excluded.next_question_at""",
                (str(chat_id), now, next_at),
            )
            conn.commit()
        finally:
            conn.close()


def next_bank_question(chat_id):
    now = int(time.time())
    with db_lock:
        conn = db_connect()
        try:
            row = conn.execute(
                "SELECT question_index,next_question_at FROM chat_state WHERE chat_id=?",
                (str(chat_id),),
            ).fetchone()
            index, next_at = (int(row[0]), int(row[1])) if row else (0, 0)
            if now < next_at:
                return "WAIT"
            index %= len(QUESTION_BANK)
            question = QUESTION_BANK[index]
            next_at = now + random.randint(MIN_QUESTION_INTERVAL, MAX_QUESTION_INTERVAL)
            conn.execute(
                """INSERT INTO chat_state
                (chat_id,last_question_at,question_index,next_question_at)
                VALUES (?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET
                last_question_at=excluded.last_question_at,
                question_index=excluded.question_index,
                next_question_at=excluded.next_question_at""",
                (str(chat_id), now, (index + 1) % len(QUESTION_BANK), next_at),
            )
            conn.commit()
            return question
        finally:
            conn.close()


def invitation_recent(chat_id):
    now = int(time.time())
    with db_lock:
        conn = db_connect()
        try:
            row = conn.execute(
                "SELECT last_invitation_at FROM chat_state WHERE chat_id=?",
                (str(chat_id),),
            ).fetchone()
            last = int(row[0]) if row else 0
            if now - last < INVITATION_COOLDOWN:
                return True
            conn.execute(
                """INSERT INTO chat_state (chat_id,last_invitation_at) VALUES (?,?)
                ON CONFLICT(chat_id) DO UPDATE SET last_invitation_at=excluded.last_invitation_at""",
                (str(chat_id), now),
            )
            conn.commit()
            return False
        finally:
            conn.close()


def claim_update(update_id):
    with db_lock:
        conn = db_connect()
        try:
            cur = conn.execute(
                "INSERT OR IGNORE INTO updates (update_id,status,created_at) VALUES (?,'processing',?)",
                (int(update_id), int(time.time())),
            )
            conn.commit()
            return cur.rowcount == 1
        finally:
            conn.close()


def finish_update(update_id):
    with db_lock:
        conn = db_connect()
        try:
            conn.execute("UPDATE updates SET status='done' WHERE update_id=?", (int(update_id),))
            conn.commit()
        finally:
            conn.close()


def telegram_request(method, payload):
    if not TELEGRAM_TOKEN:
        logging.error("TELEGRAM_TOKEN تنظیم نشده است.")
        return None
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/{method}",
            json=payload, timeout=TELEGRAM_TIMEOUT,
        )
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


def natural_response_delay(message):
    length = len(message or "")
    if length < 100:
        time.sleep(random.uniform(3, 6))
    elif length < 240:
        time.sleep(random.uniform(5, 10))
    else:
        time.sleep(random.uniform(8, 15))


def ask_groq(chat_id, user_text):
    if not GROQ_API_KEY:
        return "الان پاسخ دقیقش رو نمی‌دونم؛ بعداً بهتون می‌گم."
    if contains_private_history(user_text):
        return "این موضوع شخصی و پزشکیه؛ برای پاسخ دقیق باید نظر پزشک معالج و خود فرد در نظر گرفته بشه."

    _, _, next_question_at = get_question_state(chat_id)
    can_ask = int(time.time()) >= next_question_at
    prompt = SYSTEM_PROMPT + (
        "\nدر این پاسخ سؤال نپرس؛ فقط به پیام مخاطب پاسخ بده."
        if not can_ask else
        "\nاگر ادامه گفتگو طبیعی و مفید است، حداکثر یک سؤال مرتبط درباره درس بپرس؛ وگرنه سؤال نپرس."
    )
    messages = [{"role": "system", "content": prompt}]
    messages.extend(get_history(chat_id))
    messages.append({"role": "user", "content": user_text})

    try:
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}",
                     "Content-Type": "application/json"},
            json={"model": GROQ_MODEL, "messages": messages,
                  "temperature": 0.45, "max_tokens": 350},
            timeout=GROQ_TIMEOUT,
        )
        response.raise_for_status()
        answer = response.json()["choices"][0]["message"]["content"].strip()
        if not answer:
            return "الان پاسخ دقیقش رو نمی‌دونم؛ بعداً بهتون می‌گم."
        save_message(chat_id, "user", user_text)
        save_message(chat_id, "assistant", answer)
        if "؟" in answer or "?" in answer:
            mark_question_asked(chat_id)
        return answer
    except requests.Timeout:
        logging.warning("Groq timeout after %s seconds.", GROQ_TIMEOUT)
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

    if not chat_id or not user_text or sender.get("is_bot") or not allowed_message(chat_id, user_id):
        return

    with get_chat_lock(chat_id):
        compact = compact_text(user_text)

        # «درخدمتم» عمداً در این فهرست نیست؛ به معنی درخواست سؤال درسی نیست.
        invitations = {
            "بفرمایید", "بفرمایین", "بگید", "بفرما",
            "بلهبفرمایید", "سوالبپرسید", "سؤالبپرسید", "یهسوالبپرس", "یکسوالبپرس",
        }
        if compact in invitations:
            if invitation_recent(chat_id):
                return
            question = next_bank_question(chat_id)
            answer = "جانم، گوش می‌کنم." if question == "WAIT" else question
            save_message(chat_id, "user", user_text)
            save_message(chat_id, "assistant", answer)
            natural_response_delay(answer)
            send_message(chat_id, answer, message_id)
            return

        fixed = special_reply(user_text)
        if fixed:
            save_message(chat_id, "user", user_text)
            save_message(chat_id, "assistant", fixed)
            natural_response_delay(fixed)
            send_message(chat_id, fixed, message_id)
            return

        educational = educational_concern_reply(chat_id, user_text)
        if educational:
            save_message(chat_id, "user", user_text)
            save_message(chat_id, "assistant", educational)
            natural_response_delay(educational)
            send_message(chat_id, educational, message_id)
            return

        send_typing(chat_id)
        answer = ask_groq(chat_id, user_text)
        natural_response_delay(answer)
        send_message(chat_id, answer, message_id)


def process_update(data):
    update_id = data.get("update_id")
    if update_id is not None and not claim_update(update_id):
        return
    message = data.get("message") or data.get("edited_message")
    if not message:
        if update_id is not None:
            finish_update(update_id)
        return

    def worker():
        try:
            process_message(message)
        except Exception:
            logging.exception("خطا در worker پیام تلگرام")
        finally:
            if update_id is not None:
                finish_update(update_id)

    threading.Thread(target=worker, daemon=True).start()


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
        "question_interval_seconds": "180-240",
        "response_delay_seconds": "3-15",
        "memory": "conversation_history_filtered",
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
        logging.exception("خطا در پردازش پیام")
    return jsonify({"ok": True})


@app.route("/setup", methods=["GET"])
def setup():
    if not TELEGRAM_TOKEN or not APP_URL:
        return jsonify({"ok": False, "error": "TELEGRAM_TOKEN یا APP_URL تنظیم نشده است."}), 500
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
