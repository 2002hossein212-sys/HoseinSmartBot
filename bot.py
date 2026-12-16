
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

# تنظیمات محرمانه فقط در Render Environment Variables
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
APP_URL = os.environ.get("APP_URL") or os.environ.get("RENDER_EXTERNAL_URL", "")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")
ALLOWED_CHAT_ID = os.environ.get("ALLOWED_CHAT_ID", "")
ALLOWED_USER_ID = os.environ.get("ALLOWED_USER_ID", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "bot_memory.db")

MAX_HISTORY = 30

db_lock = threading.Lock()
chat_locks = {}
chat_locks_lock = threading.Lock()

FAMILY_INFO = """
اطلاعات عمومی خانواده:

- علیرضا در اصفهان زندگی می‌کند.
- علیرضا دانش‌آموز رشته علوم تجربی است و برای کنکور آماده می‌شود.
- علیرضا یک برادر ۱۵ ساله دارد.
- درس، برنامه‌ریزی، آزمون، مرور و انگیزه تحصیلی علیرضا از موضوعات مهم خانواده است.
- نماز اول وقت برای خانواده اهمیت دارد.
- خانواده خانه‌ای در روستا دارند.
- دکتر نیکیان همسر آقای کریمی و متخصص چشم است.
- مادر مخاطب اصلی این گفت‌وگو است.
- عبارت مشترک خانوادگی برای پاسخ به سؤال رمز: سفر مشهد.
- اگر مادر درباره رمز مشترک پرسید، فقط عبارت سفر مشهد را بگو.
- اطلاعات خصوصی یا پزشکی افراد را حدس نزن و افشا نکن.
"""

SYSTEM_PROMPT = f"""
تو در یک گفت‌وگوی خانوادگی فارسی شرکت می‌کنی.

لحن:
- گرم، صمیمی، طبیعی، محترمانه و محاوره‌ای باش.
- مثل یک گفت‌وگوی واقعی جواب بده.
- پاسخ‌ها خشک، رسمی و رباتی نباشند.
- از جمله‌های تکراری مثل «متوجه شدم»، «در خدمتم» و «خوشحال می‌شوم کمک کنم» استفاده نکن.
- بی‌دلیل سؤال نپرس و هر پاسخ را با سؤال تمام نکن.
- به حرف واقعی مخاطب جواب بده و موضوع را ناگهانی عوض نکن.
- از شکلک‌های غیرضروری استفاده نکن.

اطلاعات خانواده:
{FAMILY_INFO}

قواعد پاسخ:
- درباره علیرضا فقط اطلاعات قطعی را بیان کن.
- درباره موضوعات ناشناخته دقیقاً بگو: بعداً بهتون میگم.
- اگر مخاطب خداحافظی کرد، بگو: به‌سلامت، خدانگهدارتون.
- اگر درباره حال دکتر نیکیان پرسید، بگو: خوبه، سلام هم خدمتتون می‌رسونه.
- اگر گفت سلام نیکیان را برسانید، بگو: حتماً، سلامتون رو می‌رسونه.
- اگر بابت هدیه تشکر کرد، بگو: سلامت باشید.
- اطلاعات محرمانه، کد ملی، شماره کارت و اطلاعات خصوصی را افشا نکن.
- درباره مسائل پزشکی و خصوصی افراد پاسخ تخصصی نده.
- خودت را پزشک واقعی یا شخص دیگری معرفی نکن.
- اگر مستقیماً پرسیدند چه کسی هستی، صادقانه بگو سامانه پاسخ‌گوی خودکار هستی.
- هیچ اتفاق، قول، خرید، پرداخت یا دیداری را از خودت نساز.
"""


def normalize_text(value):
    text = str(value or "").strip().lower()

    replacements = {
        "ي": "ی",
        "ى": "ی",
        "ك": "ک",
        "ة": "ه",
        "ۀ": "ه",
        "ؤ": "و",
        "إ": "ا",
        "أ": "ا",
        "ـ": "",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    text = re.sub(r"[؟?!.,،؛:()\[\]{}\"']", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    return text


def special_reply(original_text):
    text = normalize_text(original_text)
    if re.match(r"^(سلام|سلام علیکم|درود)(\s|$)", text):
        return "سلام، وقتتون بخیر. حالتون چطوره؟"
    # رمز مشترک خانوادگی
    code_words = [
        "رمز",
        "عبارت مشترک",
        "عبارتمون",
        "عبارت ما",
        "کلمه مشترک",
        "کلمه رمزی",
    ]

    code_questions = [
        "چیه",
        "چی بود",
        "چیست",
        "یادت هست",
        "یادتونه",
        "بگو",
        "بگید",
        "میدونی",
        "می دونی",
        "میدونید",
        "می دونید",
        "چه بود",
        "چی میشه",
    ]

    has_code = any(word in text for word in code_words)

    if has_code and (
        any(word in text for word in code_questions)
        or "رمزمون" in text
        or "رمز ما" in text
        or "رمز مشترکمون" in text
        or "عبارت مشترکمون" in text
    ):
        return "سفر مشهد"

    # سلام رساندن به نیکیان
    nikian_greeting = [
        "سلام نیکیان رو برسون",
        "سلام نیکیان را برسون",
        "به نیکیان سلام برسون",
        "به نیکیان سلام برسان",
        "سلام منو به نیکیان برسون",
        "سلام من را به نیکیان برسان",
        "سلام خدمت نیکیان برسون",
        "سلامتون رو به نیکیان برسون",
        "سلامتان را به نیکیان برسان",
    ]

    if any(phrase in text for phrase in nikian_greeting):
        return "حتماً، سلامتون رو می‌رسونه."

    # پرسیدن حال نیکیان
    asks_nikian_health = (
        "نیکیان" in text
        and any(word in text for word in [
            "خوبه",
            "خوبن",
            "چطوره",
            "چطورن",
            "حالش",
            "حال",
            "چه خبر",
            "سلامته",
        ])
    )

    if asks_nikian_health:
        return "خوبه، سلام هم خدمتتون می‌رسونه."

    # تشکر بابت هدیه
    thanks_words = [
        "ممنون",
        "متشکرم",
        "تشکر",
        "سپاس",
        "دستتون درد نکنه",
        "لطف کردید",
        "زحمت کشیدید",
    ]

    gift_words = [
        "هدیه",
        "کادو",
        "تقدیمی",
        "سوغاتی",
        "هدیه تون",
        "کادوتون",
    ]

    if any(word in text for word in thanks_words) and any(
        word in text for word in gift_words
    ):
        return "سلامت باشید."

    # خداحافظی
    goodbye_phrases = [
        "خداحافظ",
        "خدانگهدار",
        "خدا نگهدار",
        "شب بخیر",
        "شب بخیرتون",
        "فعلا خداحافظ",
        "به امید دیدار",
    ]

    if any(phrase in text for phrase in goodbye_phrases):
        return "به‌سلامت، خدانگهدارتون."

    # کد ملی
    if "کد ملی" in text or "کدملی" in text:
        return "من نمی‌تونم کد ملی رو داخل پیام‌رسان برای کسی بفرستم."

    # کارت بانکی
    if any(word in text for word in [
        "شماره کارت",
        "کارت بانکی",
        "رمز کارت",
    ]):
        return "علیرضا دیروز برامون فرستاده بود."

    # خرید گوشی
    if any(word in text for word in [
        "گوشی بخریم",
        "گوشی بخرم",
        "خرید گوشی",
    ]):
        return "اگر دوست دارید بخرید؛ من اصراری ندارم."

    # مسائل خصوصی
    private_words = [
        "مسائل جنسی",
        "رابطه جنسی",
        "آلت",
        "منی",
        "خودارضایی",
        "نعوظ",
        "اندام خصوصی",
    ]

    if any(word in text for word in private_words):
        return "بعداً بهتون میگم."

    # مسائل پزشکی
    medical_words = [
        "درد دارم",
        "درد داره",
        "دردش",
        "بیماری",
        "مریض",
        "تب دارم",
        "تب داره",
        "دارو بخورم",
        "چه دارویی",
        "نسخه",
        "درمان",
        "علائم",
        "سرفه",
        "استفراغ",
        "تهوع",
        "خونریزی",
        "سرگیجه",
        "فشار خون",
    ]

    if any(word in text for word in medical_words):
        return "بعداً بهتون میگم."

    return None


def init_db():
    with db_lock:
        conn = sqlite3.connect(DATABASE_PATH)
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
                update_id INTEGER PRIMARY KEY
            )
        """)
        conn.commit()
        conn.close()


def get_chat_lock(chat_id):
    with chat_locks_lock:
        if chat_id not in chat_locks:
            chat_locks[chat_id] = threading.Lock()
        return chat_locks[chat_id]


def save_message(chat_id, role, content):
    with db_lock:
        conn = sqlite3.connect(DATABASE_PATH)

        conn.execute(
            """
            INSERT INTO messages
            (chat_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (str(chat_id), role, content, int(time.time())),
        )

        conn.execute("""
            DELETE FROM messages
            WHERE chat_id = ?
            AND id NOT IN (
                SELECT id FROM messages
                WHERE chat_id = ?
                ORDER BY id DESC
                LIMIT ?
            )
        """, (str(chat_id), str(chat_id), MAX_HISTORY))

        conn.commit()
        conn.close()


def get_history(chat_id):
    with db_lock:
        conn = sqlite3.connect(DATABASE_PATH)

        rows = conn.execute(
            """
            SELECT role, content
            FROM messages
            WHERE chat_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (str(chat_id), MAX_HISTORY),
        ).fetchall()

        conn.close()

    rows.reverse()

    return [
        {"role": role, "content": content}
        for role, content in rows
    ]


def already_processed(update_id):
    with db_lock:
        conn = sqlite3.connect(DATABASE_PATH)

        row = conn.execute(
            "SELECT update_id FROM updates WHERE update_id = ?",
            (update_id,),
        ).fetchone()

        conn.close()

    return row is not None


def mark_processed(update_id):
    with db_lock:
        conn = sqlite3.connect(DATABASE_PATH)

        conn.execute(
            "INSERT OR IGNORE INTO updates (update_id) VALUES (?)",
            (update_id,),
        )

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
            logging.error("Telegram API error: %s", result)

        return result

    except requests.RequestException:
        logging.exception("خطا در ارتباط با تلگرام")
        return None


def send_message(chat_id, message, reply_to=None):
    payload = {
        "chat_id": chat_id,
        "text": message,
    }

    if reply_to:
        payload["reply_to_message_id"] = reply_to

    return telegram_request("sendMessage", payload)


def send_typing(chat_id):
    telegram_request("sendChatAction", {
        "chat_id": chat_id,
        "action": "typing",
    })


def ask_groq(chat_id, user_text):
    if not GROQ_API_KEY:
        return "بعداً بهتون میگم."

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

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
                "temperature": 0.75,
                "max_tokens": 350,
            },
            timeout=35,
        )

        response.raise_for_status()
        data = response.json()

        answer = data["choices"][0]["message"]["content"].strip()

        if not answer:
            return "بعداً بهتون میگم."

        save_message(chat_id, "user", user_text)
        save_message(chat_id, "assistant", answer)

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

    user_text = message.get("text", "").strip()

    if not chat_id or not user_text:
        return

    if not allowed_message(chat_id, user_id):
        logging.info("پیام غیرمجاز نادیده گرفته شد.")
        return

    lock = get_chat_lock(chat_id)

    with lock:
        fixed_answer = special_reply(user_text)

        if fixed_answer:
            time.sleep(random.uniform(2, 4))
            send_message(chat_id, fixed_answer, message_id)
            return

        send_typing(chat_id)
        time.sleep(random.uniform(15, 20))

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

    thread = threading.Thread(
        target=process_message,
        args=(message,),
        daemon=True,
    )

    thread.start()


@app.route("/", methods=["GET"])
def home():
    return "HoseinSmartBot is running."


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "bot_configured": bool(TELEGRAM_TOKEN),
        "ai_configured": bool(GROQ_API_KEY),
    })


@app.route("/telegram-webhook", methods=["POST"])
def webhook():
    if WEBHOOK_SECRET:
        received_secret = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token", ""
        )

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

    webhook_url = APP_URL.rstrip("/") + "/telegram-webhook"

    payload = {"url": webhook_url}

    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET

    result = telegram_request("setWebhook", payload)

    if result and result.get("ok"):
        return jsonify({
            "ok": True,
            "message": "Webhook با موفقیت تنظیم شد.",
        })

    return jsonify({
        "ok": False,
        "result": result,
    }), 500


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
else:
    init_db()
