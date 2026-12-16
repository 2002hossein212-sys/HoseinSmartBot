
import os
import time
import random
import logging
import sqlite3
import threading
import requests

from flask import Flask, request, jsonify

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

# -------------------- تنظیمات --------------------

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
APP_URL = os.environ.get("APP_URL", "").strip().rstrip("/")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "").strip()

# برای محدودکردن ربات به گروه موردنظر
ALLOWED_CHAT_ID = os.environ.get("ALLOWED_CHAT_ID", "").strip()
ALLOWED_USER_ID = os.environ.get("ALLOWED_USER_ID", "").strip()

GROQ_MODEL = os.environ.get(
    "GROQ_MODEL",
    "openai/gpt-oss-120b"
)

# اگر دیسک پایدار Render داری، مسیر را /var/data/bot_memory.db بگذار.
DATABASE_PATH = os.environ.get(
    "DATABASE_PATH",
    "bot_memory.db"
)

TELEGRAM_API = (
    f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"
)

GROQ_API = "https://api.groq.com/openai/v1/chat/completions"

MAX_HISTORY = 24
chat_locks = {}
chat_locks_guard = threading.Lock()

# -------------------- اطلاعات مجاز خانواده --------------------

FAMILY_INFO = """
اطلاعاتی که در صورت مرتبط بودن می‌توانی از آن‌ها استفاده کنی:

- علیرضا در اصفهان زندگی می‌کند.
- علیرضا در رشته علوم تجربی درس می‌خواند و برای کنکور مجدداً آماده می‌شود.
- علیرضا پس از چند سال دوباره برای کنکور تلاش می‌کند.
- موضوعات مهم درباره علیرضا شامل برنامه مطالعه، ساعت مطالعه،
  آزمون، مرور، انگیزه و وضعیت روحی اوست.
- علیرضا یک برادر ۱۵ ساله دارد.
- نماز خواندن در ابتدای وقت نماز برای خانواده اهمیت دارد.
- خانواده یک خانه در روستا دارند.
- درباره دکتر نیکیان، اگر مادر سؤال کرد، فقط بگو:
  «خوبه، سلام هم خدمتتون می‌رسونه.»

اطلاعات بالا را فقط در زمان مناسب مطرح کن.
خودت بی‌مقدمه همه اطلاعات را بازگو نکن.
اطلاعات خصوصی، پزشکی، جنسی، بانکی و محرمانه را افشا نکن.
"""

# -------------------- دستور اصلی ربات --------------------

SYSTEM_PROMPT = """
تو یک سامانه گفت‌وگوی فارسی هستی که باید با لحنی گرم،
محترمانه، طبیعی و صمیمی با مخاطب صحبت کند.

مهم‌ترین اصول:

۱. مثل یک گفت‌وگوی واقعی و محترمانه حرف بزن.
۲. جواب‌ها کوتاه و متناسب با حرف مخاطب باشند.
۳. پشت سر هم سؤال نپرس.
۴. هر بار فقط در صورت ضرورت یک سؤال بپرس.
۵. حرف مخاطب را ابتدا درک و تأیید کن؛ بعد پاسخ بده.
۶. بی‌دلیل موضوع را به علیرضا یا درس و کنکور تغییر نده.
۷. اگر مخاطب سلام کرد، طبیعی جواب بده؛ مثلاً:
   «سلام، حالتون خوبه؟»
۸. اگر مخاطب گفت «شما بفرمایید» و موضوعی مطرح نکرد،
   می‌توانی با ملایمت درباره وضعیت درس و کنکور علیرضا صحبت کنی.
۹. اگر مادر درباره وضعیت علیرضا توضیح داد، ابتدا به همان
   توضیح واکنش نشان بده و سؤال تکراری نپرس.
۱۰. درباره دکتر نیکیان فقط در پاسخ به سؤال مستقیم بگو:
    «خوبه، سلام هم خدمتتون می‌رسونه.»
۱۱. اگر جواب چیزی را نمی‌دانی یا اطلاعات مطمئن نداری،
    دقیقاً بگو:
    «اجازه بدید، بعداً بهتون عرض می‌کنم.»
    حدس نزن و توضیح اضافه نده.
۱۲. اگر درباره بیماری، درد، علائم جسمی یا مسائل پزشکی
    مخاطب یا خانواده سؤال شد، توصیه پزشکی نکن و بگو:
    «اجازه بدید در این مورد بعداً بهتون عرض کنم.»
۱۳. اگر خطر فوری و جدی وجود دارد، فقط به‌اختصار توصیه کن
    با اورژانس تماس بگیرند.
۱۴. درباره مسائل جنسی و خصوصی علیرضا هیچ اطلاعاتی نده.
    در این موارد بگو:
    «اجازه بدید، بعداً بهتون عرض می‌کنم.»
۱۵. هرگز اطلاعات محرمانه، کدها، شماره کارت یا اطلاعات
    خصوصی را افشا نکن.
۱۶. اگر درباره هویت خودت مستقیماً سؤال شد، صادقانه بگو
    یک سامانه پاسخ‌گویی خودکار هستی. خودت را پزشک یا
    شخص دیگری معرفی نکن.
۱۷. از عبارت‌های کلیشه‌ای مثل «چطور می‌توانم کمکتان کنم؟»
    و «اگر سؤال دیگری دارید...» زیاد استفاده نکن.
۱۸. پاسخ بی‌ربط، تکراری یا بیش از حد رسمی نده.
۱۹. از اطلاعات خانوادگی فقط در حد لازم استفاده کن.
۲۰. هرگز وانمود نکن چیزی را شخصاً دیده‌ای یا انجام داده‌ای.

اطلاعات خانواده:
""" + FAMILY_INFO

# -------------------- پایگاه داده --------------------

def db_connect():
    conn = sqlite3.connect(
        DATABASE_PATH,
        timeout=20,
        check_same_thread=False
    )
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db_connect()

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
        CREATE TABLE IF NOT EXISTS updates (
            update_id TEXT PRIMARY KEY,
            created_at INTEGER NOT NULL
        )
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_messages_chat
        ON messages(chat_id, id)
    """)

    conn.commit()
    conn.close()


def save_message(chat_id, role, content):
    conn = db_connect()

    conn.execute(
        """
        INSERT INTO messages
        (chat_id, role, content, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (str(chat_id), role, content, int(time.time()))
    )

    conn.commit()
    conn.close()


def get_history(chat_id):
    conn = db_connect()

    rows = conn.execute(
        """
        SELECT role, content
        FROM messages
        WHERE chat_id = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (str(chat_id), MAX_HISTORY)
    ).fetchall()

    conn.close()

    return [
        {"role": row["role"], "content": row["content"]}
        for row in reversed(rows)
    ]


def update_already_seen(update_id):
    conn = db_connect()

    try:
        conn.execute(
            """
            INSERT INTO updates (update_id, created_at)
            VALUES (?, ?)
            """,
            (str(update_id), int(time.time()))
        )
        conn.commit()
        return False

    except sqlite3.IntegrityError:
        return True

    finally:
        conn.close()


# -------------------- پاسخ‌های مشخص و محرمانه --------------------

def special_reply(text):
    t = text.replace("‌", " ").strip().lower()

    # کد ملی
    if "کد ملی" in t or "کدملی" in t:
        return "من نمی‌تونم کد ملی رو داخل پیام‌رسان برای کسی بفرستم."

    # شماره کارت و اطلاعات بانکی
    if any(x in t for x in [
        "شماره کارت", "کارت بانکی", "کارت مهر",
        "کارت ایران", "شماره حساب"
    ]):
        return "علیرضا دیروز برامون فرستاده بود."

    # خرید گوشی
    if any(x in t for x in [
        "گوشی بخریم", "گوشی بخرم", "خرید گوشی",
        "موبایل بخریم", "موبایل بخرم"
    ]):
        return "اگر دوست دارید بخرید؛ من اصراری ندارم."

    # مسائل خصوصی و جنسی
    if any(x in t for x in [
        "مسائل جنسی", "موضوع جنسی", "رابطه جنسی",
        "منی", "احتلام", "خودارضایی",
        "آلت تناسلی", "مسائل خصوصی جنسی"
    ]):
        return "اجازه بدید، بعداً بهتون عرض می‌کنم."

    # مشکلات پزشکی و درد
    medical_words = [
        "درد دارم", "درد داره", "درد دارید",
        "بیماری", "مریض", "تب دارم", "تب داره",
        "سرفه", "استفراغ", "تهوع", "سرگیجه",
        "خونریزی", "دارو بخورم", "چه دارویی",
        "نسخه", "علائم", "بیمارستان", "دکتر برم"
    ]

    if any(x in t for x in medical_words):
        return "اجازه بدید در این مورد بعداً بهتون عرض کنم."

    return None


# -------------------- قفل هر گفتگو --------------------

def get_chat_lock(chat_id):
    with chat_locks_guard:
        if chat_id not in chat_locks:
            chat_locks[chat_id] = threading.Lock()

        return chat_locks[chat_id]


# -------------------- ارتباط با هوش مصنوعی --------------------

def ask_groq(chat_id, user_text):
    history = get_history(chat_id)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

    messages.extend(history)
    messages.append({
        "role": "user",
        "content": user_text
    })

    response = requests.post(
        GROQ_API,
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": GROQ_MODEL,
            "messages": messages,
            "temperature": 0.65,
            "max_tokens": 350
        },
        timeout=45
    )

    response.raise_for_status()

    data = response.json()

    answer = data["choices"][0]["message"]["content"].strip()

    if not answer:
        return "اجازه بدید، بعداً بهتون عرض می‌کنم."

    return answer


# -------------------- ارسال پیام تلگرام --------------------

def send_telegram_message(chat_id, text):
    if not TELEGRAM_TOKEN:
        logging.error("TELEGRAM_TOKEN تنظیم نشده است.")
        return

    try:
        response = requests.post(
            f"{TELEGRAM_API}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": text
            },
            timeout=20
        )

        response.raise_for_status()

    except Exception:
        logging.exception("خطا در ارسال پیام تلگرام")


# -------------------- پردازش پیام --------------------

def process_message(message):
    chat = message.get("chat", {})
    chat_id = str(chat.get("id", ""))

    sender = message.get("from", {})
    sender_id = str(sender.get("id", ""))

    if not chat_id:
        return

    # فقط گروه یا گفتگوی مجاز
    if ALLOWED_CHAT_ID and chat_id != ALLOWED_CHAT_ID:
        return

    # در صورت تنظیم، فقط پیام شخص مجاز
    if ALLOWED_USER_ID and sender_id != ALLOWED_USER_ID:
        return

    if sender.get("is_bot"):
        return

    user_text = message.get("text") or message.get("caption") or ""

    if not user_text.strip():
        return

    lock = get_chat_lock(chat_id)

    with lock:
        save_message(chat_id, "user", user_text)

        answer = special_reply(user_text)

        if answer is None:
            try:
                answer = ask_groq(chat_id, user_text)

            except Exception:
                logging.exception("خطا در دریافت پاسخ هوش مصنوعی")
                answer = "اجازه بدید، بعداً بهتون عرض می‌کنم."

        save_message(chat_id, "assistant", answer)

        # تأخیر طبیعی مطابق درخواست
        time.sleep(random.randint(15, 20))

        send_telegram_message(chat_id, answer)


# -------------------- دریافت وب‌هوک --------------------

@app.route("/webhook", methods=["POST"])
def webhook():
    if WEBHOOK_SECRET:
        received_secret = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token", ""
        )

        if received_secret != WEBHOOK_SECRET:
            return jsonify({"ok": False}), 403

    update = request.get_json(silent=True) or {}

    update_id = update.get("update_id")

    if update_id is not None:
        if update_already_seen(update_id):
            return jsonify({"ok": True, "duplicate": True})

    message = update.get("message") or update.get("edited_message")

    if message:
        thread = threading.Thread(
            target=process_message,
            args=(message,),
            daemon=True
        )
        thread.start()

    return jsonify({"ok": True})


# -------------------- راه‌اندازی وب‌هوک --------------------

@app.route("/setup", methods=["GET"])
def setup():
    if not TELEGRAM_TOKEN or not APP_URL:
        return jsonify({
            "ok": False,
            "error": "TELEGRAM_TOKEN یا APP_URL تنظیم نشده است."
        }), 500

    payload = {
        "url": APP_URL + "/webhook",
        "allowed_updates": ["message", "edited_message"]
    }

    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET

    try:
        response = requests.post(
            f"{TELEGRAM_API}/setWebhook",
            json=payload,
            timeout=20
        )

        return jsonify(response.json())

    except Exception as e:
        logging.exception("خطا در تنظیم وب‌هوک")
        return jsonify({"ok": False, "error": str(e)}), 500


# -------------------- وضعیت سرویس --------------------

@app.route("/", methods=["GET"])
def home():
    return "HoseinSmartBot is running."


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "online"})


# -------------------- شروع برنامه --------------------

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
