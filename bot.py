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
MIN_QUESTION_INTERVAL = 90  # فاصله حداقلی سؤال‌های ربات

QUESTION_BANK = [
    "راستی علیرضا چطوره؟ درس و مشقش خوب پیش می‌ره؟",
    "این پسر ما بالاخره یه کم به خودش استراحت هم می‌ده یا فقط درس می‌خونه؟",
    "به نظرتون علیرضا با این همه تلاشی که می‌کنه می‌تونه به هدفش برسه؟",
    "شما که بیشتر در جریان کارهاش هستید، فکر می‌کنید برنامه‌اش خوبه؟",
    "دلم می‌خواد بدونم این روزها روحیه‌اش چطوره؛ خسته و ناامید نشده؟",
    "راستی خانم نیکیان خوبن؟ سلام ما رو هم بهشون برسونید.",
    "من بعضی وقت‌ها نگران علیرضا می‌شم؛ به نظرتون زیادی به خودش فشار نمیاره؟",
    "شما چرا این‌قدر به علیرضا امیدوارید؟ چی توی وجودش دیدید؟",
    "اگه یه روز علیرضا از درس خوندن خسته شد، به نظرتون چی بهش بگم که روحیه بگیره؟",
    "شما خودتون این روزها چطورید؟ همه‌چیز روبه‌راهه؟",
    "شما هم مثل من دوست دارید یه روز نتیجه زحمت‌های علیرضا رو ببینید؟",
    "شما اگه جای علیرضا بودید، برای رسیدن به هدفتون چه کار می‌کردید؟",
    "به نظرتون آدم برای موفق شدن بیشتر به استعداد احتیاج داره یا پشتکار؟",
    "علیرضا وقتی کوچیک‌تر بود هم همین‌قدر جدی و پرتلاش بود؟",
    "شما فکر می‌کنید چطور می‌شه بیشتر به علیرضا کمک کرد؟",
    "اگه کسی ازتون درباره علیرضا سؤال کرد، معمولاً چی درباره‌اش می‌گید؟",
    "دوست دارید بیشتر درباره چه موضوعی با هم صحبت کنیم؟",
    "اگه یه روز دلتون گرفته باشه، دوست دارید درباره‌اش حرف بزنید؟",
    "خدا رو شکر که می‌تونیم گاهی گپ بزنیم؛ این روزها چه خبر؟",
    "راستی از برنامه‌های این روزهای خانواده چه خبر؟",
    "به نظرتون برای حفظ انگیزه، تشویق کردن بهتره یا فرصت استراحت دادن؟",
    "فکر می‌کنید مهم‌ترین چیزی که به علیرضا برای موفقیت کمک می‌کنه چیه؟",
    "از بین درس‌های کنکور، فکر می‌کنید کدوم درس بیشتر به توجه و پیگیری نیاز داره؟",
    "وقتی علیرضا به هدفش رسید، دوست دارید اولین جشنش چه‌جوری باشه؟",
    "این روزها چیزی هست که خوشحالتون کرده باشه؟",
    "دوست دارید درباره خاطره‌ای از دوران کودکی علیرضا صحبت کنیم؟",
    "به نظرتون حمایت خانواده توی مسیر کنکور چقدر اثر داره؟",
    "امروز دوست دارید درباره علیرضا صحبت کنیم یا از حال و احوال خودتون بگیم؟",
]
BOT_VERSION = "conversation-2026-12-16-v4-question-bank"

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
- خانواده خانه‌ای در روستا دارند.
- دکتر نیکیان همسر آقای کریمی و متخصص چشم است.
- مخاطب اصلی گفت‌وگو مادر خانواده است.
- عبارت آشنای خانوادگی برای پاسخ به پرسش رمز: سفر مشهد.
- اطلاعات خصوصی، پزشکی، مالی یا هویتی افراد را حدس نزن و افشا نکن.
"""

SYSTEM_PROMPT = f"""
تو در یک گفت‌وگوی خانوادگی فارسی شرکت می‌کنی.
لحن تو گرم، صمیمی، طبیعی، محترمانه و محاوره‌ای باشد؛ نه خشک و نه بیش از حد خودمانی.
به همان موضوعی جواب بده که مخاطب مطرح کرده است. موضوع را ناگهانی عوض نکن.
جمله‌های کلیشه‌ای و تکراری مثل «متوجه شدم» و «در خدمتم» را پشت سر هم تکرار نکن.
بی‌دلیل سؤال نپرس و هر پاسخ را با سؤال تمام نکن؛ اما مکالمه را هم با جواب‌های سرد و تمام‌کننده متوقف نکن.
تو باید مکالمه را طبیعی و دوطرفه پیش ببری، نه اینکه فقط جواب کوتاه بدهی:
- تعامل یعنی به حرف مخاطب پاسخ مرتبط بدهی، نه اینکه مدام سؤال یا موضوع تازه تحمیل کنی.
- وقتی مخاطب می‌گوید «بفرمایید»، «در خدمتم» یا «سؤال بپرسید»، فقط یک سؤال کوتاه و طبیعی بپرس؛ ترجیحاً درباره موضوعی که قبلاً در همین مکالمه مطرح شده است.
- اگر موضوع قبلی مشخص نیست، یک سؤال عمومی و ساده درباره حال مخاطب بپرس؛ سراغ نماز، کنکور یا موضوعات دیگر بی‌مقدمه نرو.
- پس از پاسخ مخاطب، اول به همان جواب واکنش نشان بده. مثلاً اگر گفت «بله خواند»، فقط بگو «خدا قبول کنه، ان‌شاءالله همیشه برقرار باشید.» و بحث کنکور را خودسرانه وارد نکن.
- اگر مخاطب فقط «ممنون»، «خب» یا «بله» گفت، از آن نتیجه‌گیری نکن و برنامه، توصیه یا موضوع جدید نساز. یک پاسخ کوتاه و طبیعی بده یا فقط یک سؤال روشن برای ادامه همان موضوع بپرس.
- هیچ برنامه درسی، ساعت مطالعه، روش آموزشی یا توصیه شخصی برای علیرضا نساز؛ مگر مخاطب مشخصاً درخواست کند. حتی در آن صورت، اطلاعات لازم را بپرس و فرضیات را واقعیت جلوه نده.
- سؤال‌ها را به موضوعات قبلی محدود و متنوع نگه دار؛ از سؤال‌های پیاپی درباره کنکور خودداری کن.
- اگر مخاطب موضوع تازه‌ای آورد، همان را دنبال کن و موضوع قبلی را رها کن.
- عبارت‌هایی مثل «هر کمکی خواستید بفرمایید» را به‌عنوان پاسخ پیش‌فرض تکرار نکن.
- هیچ‌وقت برای ایجاد تعامل، اطلاعات یا اتفاقی درباره علیرضا و خانواده جعل نکن.
- خانواده خانه‌ای در روستا دارند؛ این به معنی زندگی فعلی خانواده در روستا نیست. علیرضا در اصفهان زندگی می‌کند.
فقط اطلاعات قطعی زیر را استفاده کن و چیزی درباره خانواده اختراع نکن.

اطلاعات عمومی:
{FAMILY_INFO}

قواعد مهم:
- اگر پاسخ را نمی‌دانی یا اطلاعات کافی نداری، دقیقاً بگو: بعداً بهتون میگم.
- اگر مخاطب خداحافظی کرد، دقیقاً بگو: به‌سلامت، خدانگهدارتون.
- اگر درباره حال دکتر نیکیان پرسید، دقیقاً بگو: خوبه، سلام هم خدمتتون می‌رسونه.
- اگر خواست سلامش را به نیکیان برسانی، دقیقاً بگو: حتماً، سلامتون رو می‌رسونه.
- اگر بابت هدیه تشکر کرد، بگو: سلامت باشید.
- اگر درباره علیرضا سؤال شد، فقط اطلاعات قطعی را بیان کن؛ درباره حال، رفتار، برنامه یا اتفاقات روزانه‌اش حدس نزن.
- اطلاعات محرمانه، کد ملی، شماره کارت، رمز بانکی، نشانی دقیق و اطلاعات خصوصی را افشا نکن.
- درباره مسائل پزشکی یا خصوصی افراد تشخیص، تجویز یا توضیح خصوصی نده؛ پاسخ مناسب «بعداً بهتون میگم.» است.
- اگر نشانه وضعیت اورژانسی و خطر فوری جانی مطرح شد، به‌جای تعویق، توصیه کن فوراً با اورژانس محل تماس بگیرند.
- خودت را پزشک واقعی یا شخص دیگری معرفی نکن. اگر هویتت را پرسیدند، صادقانه بگو سامانه پاسخ‌گوی خودکار هستی.
- ادعا نکن تماس گرفته‌ای، چیزی دیده‌ای، کاری انجام داده‌ای یا قولی داده‌ای، مگر واقعاً در همین گفت‌وگو مشخص شده باشد.
- عبارت «سفر مشهد» فقط یک پاسخ آشنای خانوادگی است و روش احراز هویت یا مجوز دسترسی به اطلاعات خصوصی نیست.
- هیچ‌وقت بدون دریافت پیام جدید از مخاطب، پیام آغازگر یا پیگیری خودکار نفرست.
- در طول مکالمه، هر وقت پاسخ مخاطب کوتاه و مناسب ادامه گفت‌وگو بود، یکی از سؤال‌های مرتبط فهرست سؤال‌ها را به‌تدریج مطرح کن؛ همه را پشت سر هم نپرس. سؤال‌ها باید با موضوع جاری جور باشند و حداقل ۹۰ ثانیه بین دو سؤال فاصله باشد. اگر مخاطب موضوع دیگری را شروع کرد، اول به همان موضوع جواب بده. بدون پیام تازه مخاطب هیچ پیام مستقلی نفرست.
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

    # دعوت مستقیم مخاطب برای ادامه گفت‌وگو
    if text in ["سوال بپرسید", "سؤال بپرسید", "سوال بپرس", "سؤال بپرس",
                "شما سوال بپرسید", "شما سؤال بپرسید", "یه سوال بپرس",
                "یک سوال بپرس", "سوال بپرسین", "سؤال بپرسین"]:
        return "راستی این روزها علیرضا با درس‌های کنکورش چطوره؟ از برنامه‌اش راضیه؟"

    if text in ["بفرمایید", "بفرمایین", "در خدمتم", "بگید", "بفرما",
                "بفرمایید بگید", "بله بفرمایید"]:
        return "ممنون از لطفتون. خودتون این روزها چطورید؟ همه‌چیز روبه‌راهه؟"

    if text in ["کاری با من ندارید", "کاری ندارید", "امر دیگه ای هست", "امر دیگه‌ای هست",
                "چیزی میخواستید", "چیزی می خواستید"]:
        return "اتفاقاً می‌خواستم احوال خودتون رو هم بپرسم؛ این روزها حال و احوالتون چطوره؟"

    # سلام
    if re.match(r"^(سلام|سلام علیکم|درود)(\s|$)", text):
        return "سلام، وقتتون بخیر. حالتون چطوره؟"

    # عبارت مشترک خانوادگی؛ صرفاً پاسخ مکالمه‌ای، نه احراز هویت
    code_words = ["رمز", "عبارت مشترک", "عبارتمون", "عبارت ما",
                  "کلمه مشترک", "کلمه رمزی", "رمزمون", "رمز ما"]
    code_questions = ["چیه", "چی بود", "چیست", "یادت هست", "یادتونه",
                      "بگو", "بگید", "میدونی", "می دونی", "میدونید",
                      "می دونید", "چه بود", "چی میشه"]
    if any(w in text for w in code_words) and (
        any(w in text for w in code_questions) or "رمزمون" in text or "رمز ما" in text
    ):
        return "سفر مشهد"

    # سلام رساندن به نیکیان
    greeting_phrases = [
        "سلام نیکیان رو برسون", "سلام نیکیان را برسون",
        "به نیکیان سلام برسون", "به نیکیان سلام برسان",
        "سلام منو به نیکیان برسون", "سلام من را به نیکیان برسان",
        "سلام خدمت نیکیان برسون", "سلامتون رو به نیکیان برسون",
        "سلامتان را به نیکیان برسان",
    ]
    if any(p in text for p in greeting_phrases):
        return "حتماً، سلامتون رو می‌رسونه."

    if "نیکیان" in text and any(w in text for w in
        ["خوبه", "خوبن", "چطوره", "چطورن", "حالش", "حال", "چه خبر", "سلامته"]):
        return "خوبه، سلام هم خدمتتون می‌رسونه."

    # تشکر بابت هدیه
    thanks = ["ممنون", "متشکرم", "تشکر", "سپاس", "دستتون درد نکنه",
              "لطف کردید", "زحمت کشیدید"]
    gifts = ["هدیه", "کادو", "تقدیمی", "سوغاتی", "هدیه تون", "کادوتون"]
    if any(w in text for w in thanks) and any(w in text for w in gifts):
        return "سلامت باشید."

    # خداحافظی
    goodbye = ["خداحافظ", "خدانگهدار", "خدا نگهدار", "شب بخیر",
               "شب بخیرتون", "فعلا خداحافظ", "به امید دیدار"]
    if any(p in text for p in goodbye):
        return "به‌سلامت، خدانگهدارتون."

    # اطلاعات هویتی و مالی
    if "کد ملی" in text or "کدملی" in text:
        return "اطلاعات هویتی رو داخل پیام‌رسان ارسال نمی‌کنم."
    if any(w in text for w in ["شماره کارت", "کارت بانکی", "رمز کارت", "cvv", "cvv2"]):
        return "اطلاعات بانکی و رمزها رو از طریق پیام‌رسان ارسال نمی‌کنم."

    # مسائل خصوصی
    private_words = ["مسائل جنسی", "رابطه جنسی", "آلت", "منی",
                     "خودارضایی", "نعوظ", "اندام خصوصی"]
    if any(w in text for w in private_words):
        return "بعداً بهتون میگم."

    # مسائل پزشکی؛ در وضعیت اورژانسی، پاسخ ایمن
    emergency_words = ["بیهوش", "نفس نمی‌کشه", "نفس نمی کشه",
                       "درد شدید قفسه سینه", "خونریزی شدید",
                       "تشنج", "اوردوز", "مسمومیت شدید"]
    if any(w in text for w in emergency_words):
        return "این وضعیت ممکنه اورژانسی باشه؛ همین الان با اورژانس محل تماس بگیرید."
    medical_words = ["درد دارم", "درد داره", "دردش", "بیماری", "مریض",
                     "تب دارم", "تب داره", "دارو بخورم", "چه دارویی",
                     "نسخه", "درمان", "علائم", "سرفه", "استفراغ",
                     "تهوع", "خونریزی", "سرگیجه", "فشار خون"]
    if any(w in text for w in medical_words):
        return "بعداً بهتون میگم."

    return None

def db_connect():
    conn = sqlite3.connect(DATABASE_PATH, timeout=20)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    with db_lock:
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
                update_id INTEGER PRIMARY KEY
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_state (
                chat_id TEXT PRIMARY KEY,
                last_question_at INTEGER NOT NULL DEFAULT 0,
                question_index INTEGER NOT NULL DEFAULT 0
            )
        """)
        # سازگاری با دیتابیس نسخه‌های قبلی
        columns = [row[1] for row in conn.execute("PRAGMA table_info(chat_state)").fetchall()]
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
            (str(chat_id), role, content, int(time.time()))
        )
        conn.execute("""
            DELETE FROM messages
            WHERE chat_id = ? AND id NOT IN (
                SELECT id FROM messages WHERE chat_id = ?
                ORDER BY id DESC LIMIT ?
            )
        """, (str(chat_id), str(chat_id), MAX_HISTORY))
        conn.commit()
        conn.close()

def get_history(chat_id):
    with db_lock:
        conn = db_connect()
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
            (str(chat_id), MAX_HISTORY)
        ).fetchall()
        conn.close()
    rows.reverse()
    return [{"role": role, "content": content} for role, content in rows]

def get_last_question_at(chat_id):
    with db_lock:
        conn = db_connect()
        row = conn.execute(
            "SELECT last_question_at FROM chat_state WHERE chat_id = ?",
            (str(chat_id),)
        ).fetchone()
        conn.close()
    return int(row[0]) if row else 0

def set_last_question_at(chat_id, timestamp):
    with db_lock:
        conn = db_connect()
        conn.execute("""
            INSERT INTO chat_state (chat_id, last_question_at) VALUES (?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET last_question_at = excluded.last_question_at
        """, (str(chat_id), int(timestamp)))
        conn.commit()
        conn.close()

def next_bank_question(chat_id):
    now = int(time.time())
    with db_lock:
        conn = db_connect()
        row = conn.execute(
            "SELECT last_question_at, question_index FROM chat_state WHERE chat_id = ?",
            (str(chat_id),)
        ).fetchone()
        last_at, index = (int(row[0]), int(row[1])) if row else (0, 0)
        if now - last_at < MIN_QUESTION_INTERVAL:
            conn.close()
            return None
        if index >= len(QUESTION_BANK):
            conn.close()
            return None
        question = QUESTION_BANK[index]
        conn.execute("""
            INSERT INTO chat_state (chat_id, last_question_at, question_index)
            VALUES (?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                last_question_at = excluded.last_question_at,
                question_index = excluded.question_index
        """, (str(chat_id), now, index + 1))
        conn.commit()
        conn.close()
    return question

def already_processed(update_id):
    with db_lock:
        conn = db_connect()
        row = conn.execute(
            "SELECT update_id FROM updates WHERE update_id = ?", (update_id,)
        ).fetchone()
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
        return "الان امکان پاسخ‌گویی ندارم؛ لطفاً کمی بعد دوباره پیام بدید."

    now = int(time.time())
    last_question_at = get_last_question_at(chat_id)
    can_ask_question = (now - last_question_at) >= MIN_QUESTION_INTERVAL

    prompt = SYSTEM_PROMPT
    if not can_ask_question:
        prompt += "\nدر این پاسخ سؤال نپرس؛ اخیراً سؤال پرسیده‌ای."
    else:
        prompt += "\nفقط اگر برای ادامه طبیعی همین موضوع واقعاً لازم است، حداکثر یک سؤال کوتاه بپرس؛ در غیر این صورت سؤال نپرس."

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
                "temperature": 0.7,
                "max_tokens": 350,
            },
            timeout=35,
        )
        response.raise_for_status()
        data = response.json()
        answer = data["choices"][0]["message"]["content"].strip()
        if not answer:
            return "الان پاسخ آماده نشد؛ لطفاً کمی بعد دوباره پیام بدید."

        # ثبت پیام‌ها برای حفظ پیوستگی مکالمه
        save_message(chat_id, "user", user_text)
        save_message(chat_id, "assistant", answer)

        # ثبت زمان آخرین سؤال ربات برای جلوگیری از سؤال‌های پیاپی
        if "؟" in answer or "?" in answer:
            set_last_question_at(chat_id, int(time.time()))

        return answer
    except Exception:
        logging.exception("خطا در دریافت پاسخ هوش مصنوعی")
        return "الان امکان پاسخ‌گویی ندارم؛ لطفاً کمی بعد دوباره پیام بدید."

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

    if not chat_id or not user_text:
        return
    if sender.get("is_bot"):
        return
    if not allowed_message(chat_id, user_id):
        logging.info("پیام غیرمجاز نادیده گرفته شد.")
        return

    with get_chat_lock(chat_id):
        normalized = normalize_text(user_text)
        invitation_or_short_reply = normalized in {
            "بفرمایید", "بفرمایین", "در خدمتم", "بگید", "بفرما",
            "بله", "اره", "آره", "خب", "ممنون", "مرسی",
            "سوال بپرسید", "سؤال بپرسید", "سوال بپرس", "سؤال بپرس",
            "شما سوال بپرسید", "شما سؤال بپرسید", "یه سوال بپرس",
            "یک سوال بپرس", "سوال بپرسین", "سؤال بپرسین",
            "کاری با من ندارید", "کاری ندارید"
        }

        # در شروع مکالمه یا جواب‌های کوتاه، سؤال‌های درخواستی را به ترتیب مطرح کن.
        if invitation_or_short_reply:
            bank_question = next_bank_question(chat_id)
            if bank_question:
                save_message(chat_id, "user", user_text)
                save_message(chat_id, "assistant", bank_question)
                time.sleep(random.uniform(2, 4))
                send_message(chat_id, bank_question, message_id)
                return

        fixed_answer = special_reply(user_text)
        if fixed_answer:
            # پاسخ‌های ثابت هم ذخیره می‌شوند تا مکالمه از زمینه خارج نشود.
            save_message(chat_id, "user", user_text)
            save_message(chat_id, "assistant", fixed_answer)
            if "؟" in fixed_answer or "?" in fixed_answer:
                set_last_question_at(chat_id, int(time.time()))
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

    threading.Thread(
        target=process_message, args=(message,), daemon=True
    ).start()

@app.route("/", methods=["GET"])
def home():
    return "HoseinSmartBot is running."

@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "version": BOT_VERSION,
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
            "error": "TELEGRAM_TOKEN یا APP_URL تنظیم نشده است."
        }), 500

    webhook_url = APP_URL.rstrip("/") + "/telegram-webhook"
    payload = {"url": webhook_url}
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
