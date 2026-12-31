import os
import html
import re
import hashlib
import logging
import threading

import requests
from flask import Flask, request

import limits
from prompt import PUBLIC, ADMIN

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
MAX_NEW_TOKENS = int(os.getenv("MAX_NEW_TOKENS", "700"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.7"))
BASE_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")

# Pehla model fail ho to agle try honge
MODELS = list(dict.fromkeys([MODEL_NAME, "gemini-3.1-flash-lite", "gemini-2.5-flash-lite"]))

TG = f"https://api.telegram.org/bot{BOT_TOKEN}"
AI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
SECRET = hashlib.sha256(BOT_TOKEN.encode()).hexdigest()
ADMIN_IDS = {x.strip() for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
BOT_USERNAME = os.getenv("BOT_USERNAME", "tonny2_bot").lower().lstrip("@")

app = Flask(__name__)
history = {}  # chat_id -> pichle messages (restart par mit jaate hain)


def tg(method, **data):
    try:
        r = requests.post(f"{TG}/{method}", json=data, timeout=30).json()
        if not r.get("ok"):
            log.error("Telegram %s: %s", method, r.get("description"))
    except requests.RequestException as e:
        # URL mein token hota hai, isliye poora error print nahi karte
        log.error("Telegram %s failed: %s", method, type(e).__name__)


def ask_ai(key, text, system):
    past = history.get(key, [])
    messages = [{"role": "system", "content": system}, *past, {"role": "user", "content": text}]
    error = "unknown"
    for model in MODELS:
        try:
            r = requests.post(
                AI_URL,
                headers={"Authorization": f"Bearer {GEMINI_API_KEY}"},
                json={"model": model, "messages": messages,
                      "max_tokens": MAX_NEW_TOKENS, "temperature": TEMPERATURE},
                timeout=90,
            )
            if r.status_code == 200:
                answer = r.json()["choices"][0]["message"].get("content") or ""
                answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.S).strip()
                if answer:
                    history[key] = (past + [{"role": "user", "content": text},
                                                {"role": "assistant", "content": answer}])[-6:]
                    return answer
                error = "empty reply"
            else:
                error = str(r.status_code)
                log.error("Gemini %s %s: %s", model, r.status_code, r.text[:300])
                if r.status_code in (401, 403):
                    break
        except Exception as e:
            error = type(e).__name__
            log.error("Gemini %s: %s", model, e)

    if error in ("401", "403"):
        return "GEMINI_API_KEY galat hai. Render mein check karein."
    if error == "429":
        return "Free limit poori ho gayi hai. Thodi der baad try karein."
    return f"Abhi jawab nahi mil paya (error: {error}). Thodi der baad try karein."


def handle(msg):
    chat, text = msg["chat"], msg["text"]
    chat_id = chat["id"]
    user = str((msg.get("from") or {}).get("id", chat_id))
    private = chat.get("type", "private") == "private"
    mention = f"@{BOT_USERNAME}"
    if not private:
        # Group mein sirf mention ya bot ke message par reply hone par bolo
        replied = ((msg.get("reply_to_message") or {}).get("from") or {}).get("username", "").lower()
        if mention not in text.lower() and replied != BOT_USERNAME:
            return
    text = re.sub(re.escape(mention), "", text, flags=re.I).strip()[:1000] or "Hii"
    key = (chat_id, user)

    def say(t):
        t = html.escape(t.replace("**", ""), quote=False)
        tg("sendMessage", chat_id=chat_id, text=f"<b>{t}</b>", parse_mode="HTML", reply_to_message_id=msg.get("message_id"),
           allow_sending_without_reply=True)

    if text.startswith("/start"):
        say("Hey! Main Tonny 🎬 Movie ya series ke baare mein kuch bhi poochho. /reset se nayi chat.")
    elif text.startswith("/reset"):
        history.pop(key, None)
        say("Done, nayi shuruaat! ✨")
    else:
        note = limits.check(user)
        if note is not None:
            if note:
                say(note)
            return
        tg("sendChatAction", chat_id=chat_id, action="typing")
        system = PUBLIC + (ADMIN if private and user in ADMIN_IDS else "")
        answer = ask_ai(key, text, system)
        for i in range(0, len(answer), 2000):
            say(answer[i:i + 2000])


@app.get("/")
def home():
    return "Bot chal raha hai"


@app.post("/webhook")
def webhook():
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != SECRET:
        return "forbidden", 403
    msg = (request.get_json(silent=True) or {}).get("message") or {}
    if msg.get("text"):
        threading.Thread(target=handle, args=(msg,), daemon=True).start()
    return "ok"


if BASE_URL:
    tg("setWebhook", url=f"{BASE_URL}/webhook", secret_token=SECRET)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
