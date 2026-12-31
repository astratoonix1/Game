import os
import re
import hashlib
import logging
import threading

import requests
from flask import Flask, request

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
HF_TOKEN = os.environ["HF_TOKEN"].strip()
MODEL_NAME = os.getenv("MODEL_NAME", "Qwen/Qwen2.5-7B-Instruct").strip()
MAX_NEW_TOKENS = int(os.getenv("MAX_NEW_TOKENS", "512"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.7"))
BASE_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")

# Pehla model fail ho to agle try honge
MODELS = list(dict.fromkeys([MODEL_NAME, "meta-llama/Llama-3.1-8B-Instruct", "openai/gpt-oss-20b"]))

TG = f"https://api.telegram.org/bot{BOT_TOKEN}"
HF_URL = "https://router.huggingface.co/v1/chat/completions"
SECRET = hashlib.sha256(BOT_TOKEN.encode()).hexdigest()
SYSTEM = "You are a helpful assistant. Reply in the user's language and script (Hindi, Hinglish or English)."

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


def ask_ai(chat_id, text):
    past = history.get(chat_id, [])
    messages = [{"role": "system", "content": SYSTEM}, *past, {"role": "user", "content": text}]
    error = "unknown"
    for model in MODELS:
        try:
            r = requests.post(
                HF_URL,
                headers={"Authorization": f"Bearer {HF_TOKEN}"},
                json={"model": model, "messages": messages,
                      "max_tokens": MAX_NEW_TOKENS, "temperature": TEMPERATURE},
                timeout=90,
            )
            if r.status_code == 200:
                answer = r.json()["choices"][0]["message"].get("content") or ""
                answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.S).strip()
                if answer:
                    history[chat_id] = (past + [{"role": "user", "content": text},
                                                {"role": "assistant", "content": answer}])[-8:]
                    return answer
                error = "empty reply"
            else:
                error = str(r.status_code)
                log.error("HF %s %s: %s", model, r.status_code, r.text[:300])
                if r.status_code in (401, 402, 403):
                    break
        except Exception as e:
            error = type(e).__name__
            log.error("HF %s: %s", model, e)

    if error in ("401", "403"):
        return "HF_TOKEN galat hai ya usme Inference Providers ki permission nahi hai."
    if error == "402":
        return "Hugging Face ke free credits khatam ho gaye hain."
    return f"Abhi jawab nahi mil paya (error: {error}). Thodi der baad try karein."


def handle(chat_id, text):
    if text.startswith("/start"):
        tg("sendMessage", chat_id=chat_id, text="Namaste! Kuch bhi poochho. Nayi chat ke liye /reset.")
    elif text.startswith("/reset"):
        history.pop(chat_id, None)
        tg("sendMessage", chat_id=chat_id, text="Chat reset ho gayi.")
    else:
        tg("sendChatAction", chat_id=chat_id, action="typing")
        answer = ask_ai(chat_id, text)
        for i in range(0, len(answer), 2000):  # Telegram ki length limit
            tg("sendMessage", chat_id=chat_id, text=answer[i:i + 2000])


@app.get("/")
def home():
    return "Bot chal raha hai"


@app.post("/webhook")
def webhook():
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != SECRET:
        return "forbidden", 403
    msg = (request.get_json(silent=True) or {}).get("message") or {}
    if msg.get("text"):
        threading.Thread(target=handle, args=(msg["chat"]["id"], msg["text"]), daemon=True).start()
    return "ok"


if BASE_URL:
    tg("setWebhook", url=f"{BASE_URL}/webhook", secret_token=SECRET)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
