
import os
import requests
from flask import Flask, request

app = Flask(__name__)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
APP_URL = os.environ.get("RENDER_EXTERNAL_URL")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET")

TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"
GROQ_API = "https://api.groq.com/openai/v1/chat/completions"

# حافظه موقت گفت‌وگوها
chats = {}

SYSTEM_PROMPT = """
تو دستیار هوشمند حسین هستی.
به زبان فارسی، صمیمی، مؤدب و روشن پاسخ بده.
پاسخ‌ها را مستقیم و کاربردی بنویس.
خودت را انسان جا نزن و اگر لازم شد بگو هوش مصنوعی هستی.
"""

def send_message(chat_id, text):
    url = f"{TELEGRAM_API}/sendMessage"
    requests.post(url, json={
        "chat_id": chat_id,
        "text": text[:4000]
    }, timeout=30)

def ask_ai(chat_id, user_text):
    history = chats.get(chat_id, [])
    history.append({"role": "user", "content": user_text})

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ] + history[-12:]

    response = requests.post(
        GROQ_API,
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": "llama-3.3-70b-versatile",
            "messages": messages,
            "temperature": 0.7,
            "max_completion_tokens": 1200
        },
        timeout=60
    )
    response.raise_for_status()
    answer = response.json()["choices"][0]["message"]["content"]

    history.append({"role": "assistant", "content": answer})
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
    message = data.get("message", {})
    chat_id = message.get("chat", {}).get("id")
    user_text = message.get("text", "")

    if not chat_id or not user_text:
        return "OK", 200

    if user_text == "/start":
        send_message(
            chat_id,
            "سلام! من دستیار هوشمند حسین هستم. 😊\nپیامت را بفرست."
        )
        return "OK", 200

    try:
        answer = ask_ai(chat_id, user_text)
        send_message(chat_id, answer)
    except Exception:
        send_message(
            chat_id,
            "فعلاً در پاسخ‌گویی مشکلی پیش آمد. لطفاً دوباره تلاش کن."
        )

    return "OK", 200

@app.route("/setup")
def setup():
    if not APP_URL or not TELEGRAM_TOKEN:
        return "Missing environment variables", 500

    payload = {"url": APP_URL.rstrip("/") + "/webhook"}
    if WEBHOOK_SECRET:
        payload["secret_token"] = WEBHOOK_SECRET

    result = requests.post(
        f"{TELEGRAM_API}/setWebhook",
        json=payload,
        timeout=30
    )
    return result.text, result.status_code

if not TELEGRAM_TOKEN or not GROQ_API_KEY:
    raise RuntimeError("TELEGRAM_TOKEN and GROQ_API_KEY are required")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
