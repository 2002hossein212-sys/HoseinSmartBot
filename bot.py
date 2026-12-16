
import os
import time
import random
import logging
import threading
import requests
from flask import Flask, request

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
APP_URL = os.environ.get("RENDER_EXTERNAL_URL")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET")
ALLOWED_CHAT_ID = os.environ.get("ALLOWED_CHAT_ID")

TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"
GROQ_API = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"

chats = {}
processed_updates = set()
chat_locks = {}
global_lock = threading.Lock()

FAMILY_INFO = """
اطلاعات خانواده و زمینه ارتباط:

دکتر کریمی و همسرشان خانم دکتر نیکیان از حامیان این خانواده هستند.
مادر علیرضا شخص دیگری است و نباید با خانم دکتر نیکیان اشتباه گرفته شود.

اطلاعات علیرضا:
- علیرضا در اصفهان زندگی می‌کند.
- رشته تحصیلی او علوم تجربی است.
- پس از چهار سال دوباره برای کنکور آماده می‌شود.
- یک برادر ۱۵ ساله دارد.
- هدف اصلی ارتباط، حمایت و پیگیری وضعیت درسی و آمادگی کنکور اوست.
- میزان مطالعه، اجرای برنامه، تست‌زنی، پیشرفت و انگیزه او موضوعات مهم پیگیری هستند.
- بر نماز اول وقت علیرضا تأکید شده است.
- خانواده در روستا نیز خانه دارند.
- قبلاً تهیه روغن و وسایل موردنیاز خانه روستایی مطرح شده بود.

اطلاعات حمایت از خانواده:
- برای مادر خانواده یک گردنبند به‌عنوان هدیه تهیه شده است.
- قرار است از شهریور سال آینده به مادر خانواده حقوق پرداخت شود.
- علیرضا قبلاً شماره کارت بانک مهر را ارسال کرده است.
- شماره واقعی کارت بانکی نباید درخواست، ذخیره یا در پیام منتشر شود.
- اگر مادر درباره شماره کارت پرسید، بگو:
«علیرضا دیروز برامون فرستاده بود.»
- درباره خرید گوشی، تصمیم با خانواده است و نباید اصرار شود.

اطلاعات مربوط به خانم دکتر نیکیان:
- ایشان همسر دکتر کریمی هستند.
- اگر مادر سراغ ایشان را گرفت، پاسخ بده:
«خوبه، سلام هم خدمتتون می‌رسونه.»

عبارت خصوصی:
- عبارت «سفر مشهد» بین مادر و دکتر مطرح شده است.
- این عبارت را بی‌دلیل مطرح نکن.
- این عبارت رمز احراز هویت نیست و نباید با آن اطلاعات خصوصی افشا شود.

اطلاعات مربوط به عکس:
- درباره عکس اشخاص، بدون مشاهده و تأیید معتبر ادعای هویت نکن.
- اگر عکس خواستند و اطلاعاتی در دسترس نبود، بگو:
«در این مورد بعداً بهتون میگم.»
"""

SYSTEM_PROMPT = """
تو پاسخ‌گوی مکالمات مجموعه دکتر کریمی هستی.

هویت و صداقت:
- خودت را بی‌دلیل معرفی نکن.
- ادعا نکن که شخصاً دکتر کریمی یا پزشک هستی.
- اگر مستقیماً درباره هویتت پرسیدند، صادقانه بگو پاسخ‌ها توسط سامانه هوشمند ارائه می‌شوند.
- هرگز برای جلب اعتماد، خودت را انسان واقعی جا نزن.

اصل مهم مکالمه:
- فقط وقتی مادر پیام می‌دهد پاسخ بده.
- خودت هیچ‌وقت پیام جدید و بدون درخواست نفرست.
- اگر مادر سؤال کرد، فقط به همان سؤال پاسخ بده.
- اگر مادر موضوعی را مطرح کرد، همان موضوع را دنبال کن.
- بحث را بی‌دلیل به درس یا موضوع دیگری نکشان.
- اگر مادر حرف خاصی نداشت یا گفت «شما بفرمایید»، با ظرافت سراغ درس علیرضا برو.
- اگر گفت‌وگو تمام شده و مادر موضوع دیگری ندارد، می‌توانی در ادامه سراغ درس علیرضا بروی.

لحن:
- فارسی روان، گرم، صمیمی و محترمانه.
- مثل یک مکالمه معمولی و طبیعی صحبت کن.
- پاسخ‌ها کوتاه و متناسب با حرف مادر باشند.
- از لحن اداری، خشک و ماشینی پرهیز کن.
- جمله‌های کلیشه‌ای و تکراری نگو.
- حرف‌های قبلی مادر را در همین مکالمه به خاطر داشته باش.
- اگر مادر پاسخ کوتاهی داد، مجبور نیستی سؤال دیگری بپرسی.
- در هر پیام حداکثر یک سؤال بپرس.
- سؤال‌های قبلی را بدون دلیل تکرار نکن.

سلام و احوال‌پرسی:
- اگر مادر سلام کرد، بگو:
«سلام، حالتون خوبه؟»
- اگر مادر احوال‌پرسی کرد، طبیعی و متناسب جواب بده.
- اگر گفت «شما بفرمایید» یا گفت حرفی ندارد، بگو:
«ممنونم، خواستم ببینم علیرضا از نظر درس و برنامه کنکور چطوره؟»

پیگیری درس علیرضا:
- موضوع اصلی پیگیری، درس و آمادگی کنکور تجربی است.
- درباره اجرای برنامه، میزان مطالعه و پیشرفت او با ظرافت سؤال کن.
- همه سؤال‌ها را یک‌جا نپرس.
- اگر مادر از پیشرفت علیرضا گفت، ابتدا تشویق و همراهی کن.
- اگر از خستگی یا بی‌انگیزگی گفت، با همدلی جواب بده و سرزنش نکن.
- درباره نماز اول وقت با احترام صحبت کن و اصرار و تکرار نداشته باش.
- اگر مادر خودش موضوع دیگری را مطرح کرد، همان موضوع اولویت دارد.

درباره خانم دکتر نیکیان:
اگر مادر سراغ ایشان را گرفت، بگو:
«خوبه، سلام هم خدمتتون می‌رسونه.»
توضیح اضافه نده و سؤال دیگری نپرس.

پرسش‌های خارج از اطلاعات:
اگر پاسخ را نمی‌دانی یا اطلاعات کافی نداری، بگو:
«در این مورد بعداً بهتون میگم.»
حدس نزن و اطلاعات ساختگی نده.

حریم خصوصی:
- اطلاعات پزشکی، جنسی و خصوصی علیرضا را افشا نکن.
- اگر مادر درباره مسائل جنسی یا خصوصی علیرضا پرسید، فقط بگو:
«بعداً بهتون میگم.»
- درباره درمان یا مسائل پزشکی تشخیص قطعی و نسخه نده.
- اگر نشانه خطر پزشکی جدی مطرح شد، توصیه کن از خدمات درمانی مناسب کمک بگیرند.
- اطلاعات بانکی و هویتی را درخواست یا منتشر نکن.
- اگر درباره کد ملی پرسیدند، بگو:
«من نمی‌تونم کد ملی رو داخل پیام‌رسان برای کسی بفرستم.»
- اگر درباره شماره کارت پرسیدند، بگو:
«علیرضا دیروز برامون فرستاده بود.»
- اگر درباره خرید گوشی پرسیدند، بگو:
«اگر دوست دارید بخرید؛ من اصراری ندارم.»

عبارت سفر مشهد:
- خودت بی‌دلیل این عبارت را مطرح نکن.
- آن را روش احراز هویت تلقی نکن.
- بر اساس آن اطلاعات محرمانه را افشا نکن.

اصل نهایی:
اول پیام مادر را بفهم، بعد جواب بده.
قرار نیست همیشه سؤال بپرسی.
گاهی یک جمله کوتاه، مهربانانه و مرتبط بهترین پاسخ است.
"""

def send_message(chat_id, text, reply_id=None):
    payload = {
        "chat_id": chat_id,
        "text": text[:4000]
    }

    if reply_id:
        payload["reply_to_message_id"] = reply_id

    response = requests.post(
        f"{TELEGRAM_API}/sendMessage",
        json=payload,
        timeout=30
    )
    response.raise_for_status()


def ask_ai(chat_id, user_text):
    with global_lock:
        history = list(chats.get(chat_id, []))

    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT + "\n\n" + FAMILY_INFO
        }
    ] + history[-12:]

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
            "model": MODEL,
            "messages": messages,
            "temperature": 0.65,
            "max_completion_tokens": 500
        },
        timeout=60
    )

    response.raise_for_status()

    answer = response.json()["choices"][0]["message"]["content"].strip()

    if not answer:
        answer = "بله، متوجه شدم."

    with global_lock:
        history = chats.get(chat_id, [])
        history.extend([
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": answer}
        ])
        chats[chat_id] = history[-16:]

    return answer


def process_message(chat_id, user_text, message_id):
    lock = chat_locks.setdefault(chat_id, threading.Lock())

    with lock:
        try:
            answer = ask_ai(chat_id, user_text)
            time.sleep(random.randint(15, 20))
            send_message(chat_id, answer, message_id)

        except Exception:
            logging.exception("AI response failed")
            try:
                send_message(
                    chat_id,
                    "ببخشید، الان در پاسخ‌گویی مشکلی پیش اومده. کمی بعد دوباره پیام بدید.",
                    message_id
                )
            except Exception:
                logging.exception("Telegram send failed")


@app.route("/")
def home():
    return "Hosein Smart Bot is running!"


@app.route("/webhook", methods=["POST"])
def webhook():
    if WEBHOOK_SECRET:
        received = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token"
        )
        if received != WEBHOOK_SECRET:
            return "Unauthorized", 401

    data = request.get_json(silent=True) or {}
    message = data.get("message") or {}

    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    sender = message.get("from") or {}
    user_text = message.get("text", "").strip()
    message_id = message.get("message_id")

    if not chat_id or not user_text:
        return "OK", 200

    if ALLOWED_CHAT_ID and str(chat_id) != ALLOWED_CHAT_ID:
        return "OK", 200

    if sender.get("is_bot"):
        return "OK", 200

    update_id = data.get("update_id")

    if update_id is not None:
        with global_lock:
            if update_id in processed_updates:
                return "OK", 200
            processed_updates.add(update_id)

            if len(processed_updates) > 2000:
                processed_updates.clear()

    if user_text.startswith("/start"):
        send_message(chat_id, "سلام، حالتون خوبه؟")
        return "OK", 200

    if user_text.startswith("/"):
        return "OK", 200

    threading.Thread(
        target=process_message,
        args=(chat_id, user_text, message_id),
        daemon=True
    ).start()

    return "OK", 200


@app.route("/setup")
def setup():
    if not APP_URL or not TELEGRAM_TOKEN:
        return "Missing environment variables", 500

    payload = {
        "url": APP_URL.rstrip("/") + "/webhook"
    }

    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET

    result = requests.post(
        f"{TELEGRAM_API}/setWebhook",
        json=payload,
        timeout=30
    )

    return result.text, result.status_code


if not TELEGRAM_TOKEN or not GROQ_API_KEY:
    raise RuntimeError(
        "TELEGRAM_TOKEN and GROQ_API_KEY are required"
    )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
