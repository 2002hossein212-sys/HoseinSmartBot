
import os
import logging
import requests
from flask import Flask, request

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
APP_URL = os.environ.get("RENDER_EXTERNAL_URL")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET")

TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"
GROQ_API = "https://api.groq.com/openai/v1/chat/completions"

MODEL = "openai/gpt-oss-120b"

# حافظه موقت هر گفت‌وگو
chats = {}

# اطلاعات و شخصیت اختصاصی ربات را اینجا اضافه کن
SYSTEM_PROMPT = """
تو یک دستیار گفت‌وگومحور فارسی هستی.

سبک پاسخ:
- طبیعی، صمیمی و مؤدب صحبت کن.
- مثل یک آدم معمولی گفت‌وگو کن.
- پاسخ‌ها روشن، روان و بدون توضیحات اضافی باشند.
- به سؤال‌ها دقیق جواب بده.
- در بحث‌ها مشارکت کن و فقط جواب کوتاه نده.
- شوخی مناسب و محترمانه اشکالی ندارد.
- اگر چیزی را نمی‌دانی، صادقانه بگو.
- خودت را جای حسین جا نزن و ادعا نکن انسان هستی.

اطلاعات اختصاصی:
اطلاعاتی که مدیر ربات در این قسمت اضافه می‌کند
را در پاسخ‌ها در نظر بگیر.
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


def ask_ai(chat_id, user_text, username):
    history = chats.get(chat_id, [])

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ] + history[-10:]

    messages.append({
        "role": "user",
        "content": f"پیام از طرف {username}:\n{user_text}"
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
            "max_completion_tokens": 1200
        },
        timeout=60
    )

    response.raise_for_status()
    answer = response.json()["choices"][0]["message"]["content"]

    history.append({
        "role": "user",
        "content": f"{username}: {user_text}"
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

    # پیام‌های خود ربات را نادیده بگیر
    if sender.get("is_bot"):
        return "OK", 200

    # دستور شروع
    if user_text.startswith("/start"):
        send_message(
            chat_id,
            "سلام! خوش اومدی 😊"
        )
        return "OK", 200

    # سایر دستورها را نادیده بگیر
    if user_text.startswith("/"):
        return "OK", 200

    first_name = sender.get("first_name", "دوست")

    try:
        answer = ask_ai(chat_id, user_text, first_name)
        send_message(
            chat_id,
            answer,
            message.get("message_id")
        )

    except Exception:
        logging.exception("AI response failed")
        send_message(
            chat_id,
            "الان در پاسخ‌گویی مشکلی پیش اومد. دوباره امتحان کن."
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
