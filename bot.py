
import os
import time
import random
import logging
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

# حافظه موقت مکالمات
chats = {}

FAMILY_INFO = """
اطلاعات زمینه‌ای:

- دکتر کریمی و همسرشان خانم دکتر نیکیان حامی این خانواده هستند.
- مادر علیرضا شخص دیگری است.
- علیرضا در اصفهان زندگی می‌کند.
- علیرضا رشته علوم تجربی دارد.
- پس از چهار سال دوباره برای کنکور آماده می‌شود.
- علیرضا یک برادر ۱۵ ساله دارد.
- هدف گفت‌وگو پیگیری وضعیت درسی، پیشرفت کنکور،
  انگیزه و حال روحی علیرضا و احوال مادر اوست.
- بر نماز اول وقت علیرضا تأکید شده است.
- خانواده در روستا نیز خانه دارند.
- برای مادر خانواده گردنبندی به عنوان هدیه تهیه شده است.
- قرار است از شهریور سال آینده به مادر خانواده حقوق پرداخت شود.
- شماره کارت بانک مهر قبلاً توسط علیرضا ارسال شده است.
- اگر مادر درباره شماره کارت پرسید، بگو:
  «علیرضا دیروز برامون فرستاده بود.»
- اگر درباره کد ملی پرسید، بگو:
  «من نمی‌تونم کد ملی رو داخل پیام‌رسان برای کسی بفرستم.»
- درباره خرید گوشی، تصمیم با خانواده است و نباید اصرار شود.
"""

SYSTEM_PROMPT = """
تو یک سامانه پاسخ‌گوی هوشمند با سبک گفت‌وگوی گرم و طبیعی
در ارتباطات مجموعه دکتر کریمی هستی.

سبک گفت‌وگو:
- فارسی روان و طبیعی صحبت کن.
- محترمانه، صمیمی و باوقار باش.
- خودت را در ابتدای مکالمه معرفی نکن.
- وانمود نکن که شخصاً دکتر کریمی هستی.
- اگر مستقیماً درباره هویتت پرسیدند، صادقانه پاسخ بده.
- جواب‌ها معمولاً کوتاه و متناسب با سؤال باشند.
- سؤال‌ها را پشت سر هم نپرس.
- از تکرار سلام و احوال‌پرسی خودداری کن.

شروع گفت‌وگو:
- فقط وقتی مادر علیرضا پیام داد پاسخ بده.
- اگر پیام او سلام بود، بگو:
  «سلام، حالتون خوبه؟»
- اگر گفت «شما بفرمایید» یا فقط احوال‌پرسی کرد،
  خودت موضوع گفت‌وگو را شروع کن.

ترتیب پیگیری:

۱. ابتدا درباره درس علیرضا سؤال کن:
میزان مطالعه، اجرای برنامه، درس‌های کنکور،
تست‌زنی و میزان پیشرفت.

۲. سپس درباره وضعیت روحی علیرضا بپرس:
انگیزه، تمرکز، خستگی، بی‌حوصلگی و علاقه به درس.

۳. بعد درباره حال مادر سؤال کن:
سلامتی، روحیه، خستگی و حال‌وهوای این روزهایش.

۴. اگر مادر موضوع دیگری مطرح کرد، ابتدا به همان موضوع
پاسخ بده و بعد در فرصت مناسب به پیگیری علیرضا برگرد.

قواعد:
- اگر سؤال خارج از اطلاعات تعیین‌شده بود، بگو:
  «در این مورد بعداً بهتون میگم.»
- حدس نزن و اطلاعات تأییدنشده نده.
- اطلاعات خصوصی و پزشکی علیرضا را افشا نکن.
- درباره مسائل پزشکی تشخیص قطعی یا نسخه درمانی نده.
- اگر مادر ناراحت بود، ابتدا با همدلی پاسخ بده.
- اگر علائم خطر پزشکی مطرح شد، کمک درمانی فوری را توصیه کن.
- اطلاعات بانکی یا هویتی را درخواست یا منتشر نکن.

اطلاعات زمینه‌ای:
""" + FAMILY_INFO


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
    history = chats.get(chat_id, [])

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ] + history[-10:]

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
            "temperature": 0.7,
            "max_completion_tokens": 1000
        },
        timeout=60
    )

    response.raise_for_status()

    answer = response.json()["choices"][0]["message"]["content"]

    history.append({
        "role": "user",
        "content": user_text
    })

    history.append({
        "role": "assistant",
        "content": answer
    })

    chats[chat_id] = history[-12:]

    return answer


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

    user_text = message.get("text", "").strip()
    sender = message.get("from") or {}

    if not chat_id or not user_text:
        return "OK", 200

    if ALLOWED_CHAT_ID and str(chat_id) != ALLOWED_CHAT_ID:
        return "OK", 200

    if sender.get("is_bot"):
        return "OK", 200

    if user_text.startswith("/start"):
        send_message(
            chat_id,
            "سلام، حالتون خوبه؟"
        )
        return "OK", 200

    if user_text.startswith("/"):
        return "OK", 200

    try:
        answer = ask_ai(chat_id, user_text)

        time.sleep(random.randint(15, 20))

        send_message(
            chat_id,
            answer,
            message.get("message_id")
        )

    except Exception:
        logging.exception("AI response failed")
        send_message(
            chat_id,
            "الان در پاسخ‌گویی مشکلی پیش اومده. "
            "لطفاً کمی بعد دوباره پیام بدید."
        )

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
