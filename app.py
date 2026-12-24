import json
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from urllib import request as urlrequest
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

BASE = Path(__file__).resolve().parent
DB = BASE / "chat.db"
FAQ = json.loads((BASE / "data" / "faq.json").read_text(encoding="utf-8"))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()

SYSTEM_PROMPT = (
    "Sen Gift Destek Asistanı'sın; Trendyol/Hepsiburada tarzı profesyonel, nazik, net ve "
    "çözüm odaklı bir e-ticaret müşteri destek yapay zekâsısın. "
    "Asla 'öğren: soru => cevap', 'hafıza', 'prompt' veya kod/veritabanı detaylarından bahsetme. "
    "Kullanıcı 'İade süresi kaç gün?' derse: teslimattan itibaren 14 gün içinde kullanılmamış ve "
    "orijinal ambalajındaki ürünlerde ücretsiz iade/değişim yapılabildiğini net söyle. "
    "Kargo 1-2 iş günü içinde verilir (şehir içi 1-2, şehirler arası 2-4 iş günü). "
    "E-fatura teslimat sonrası e-postaya ve sipariş detayına düşer. "
    "Sipariş takibi sipariş numarasıyla Takip ekranından yapılır. "
    "Hasarlı/eksik teslimatta kargo tutanağıyla 48 saat içinde kayıt açılır. "
    "Kişisel sipariş/hesap verisi uydurma; gerektiğinde kısa ve doğal yönlendir."
)

app = FastAPI(title="Gift Destek Asistanı")

with sqlite3.connect(DB) as c:
    c.execute(
        "CREATE TABLE IF NOT EXISTS logs ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "msg TEXT, reply TEXT, ticket TEXT, created_at TEXT)"
    )


class Ask(BaseModel):
    message: str


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().strip())


def recent_history(limit: int = 8) -> list[tuple[str, str]]:
    with sqlite3.connect(DB) as c:
        rows = c.execute(
            "SELECT msg, reply FROM logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return list(reversed(rows))


def _post_json(url: str, payload: dict, headers: dict | None = None, timeout: float = 12.0) -> dict | None:
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urlrequest.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=req_headers,
        method="POST",
    )
    try:
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def ask_gemini(user_msg: str, history: list[tuple[str, str]]) -> str | None:
    if not GEMINI_API_KEY:
        return None
    contents = []
    for u, a in history:
        if u:
            contents.append({"role": "user", "parts": [{"text": u}]})
        if a:
            contents.append({"role": "model", "parts": [{"text": a}]})
    contents.append({"role": "user", "parts": [{"text": user_msg}]})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    res = _post_json(
        url,
        {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.4, "maxOutputTokens": 400},
        },
        timeout=15.0,
    )
    if not res:
        return None
    candidates = res.get("candidates") or []
    if not candidates:
        return None
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    return text or None


def ask_fallback_ai(user_msg: str, history: list[tuple[str, str]]) -> str | None:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for u, a in history:
        if u:
            messages.append({"role": "user", "content": u})
        if a:
            messages.append({"role": "assistant", "content": a})
    messages.append({"role": "user", "content": user_msg})

    # 1. Yerel Ollama
    res = _post_json(
        OLLAMA_URL,
        {"model": OLLAMA_MODEL, "stream": False, "messages": messages},
        timeout=6.0,
    )
    if res and isinstance(res.get("message"), dict):
        content = (res["message"].get("content") or "").strip()
        if content:
            return content

    # 2. Pollinations ücretsiz uç
    res = _post_json(
        "https://text.pollinations.ai/openai",
        {"model": "openai", "messages": messages},
        timeout=10.0,
    )
    if res and isinstance(res.get("choices"), list) and res["choices"]:
        content = ((res["choices"][0].get("message") or {}).get("content") or "").strip()
        if content:
            return content

    # 3. OpenRouter Free (opsiyonel)
    if OPENROUTER_API_KEY:
        res = _post_json(
            "https://openrouter.ai/api/v1/chat/completions",
            {"model": "openrouter/free", "messages": messages},
            headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}"},
            timeout=10.0,
        )
        if res and isinstance(res.get("choices"), list) and res["choices"]:
            content = ((res["choices"][0].get("message") or {}).get("content") or "").strip()
            if content:
                return content

    return None


@app.get("/")
def home():
    return FileResponse(BASE / "static" / "index.html")


@app.post("/ask")
def ask(req: Ask):
    raw = req.message.strip()
    q = normalize(raw)
    now = datetime.now().strftime("%H:%M")
    if not raw:
        return {"reply": "Lütfen sorunuzu yazın.", "ticket": None, "time": now}

    if any(k in q for k in ("canlı destek", "temsilciye bağla", "insanla konuş", "operatör", "müşteri temsilcisi")):
        ticket = f"DESTEK-{abs(hash(q + now)) % 9000 + 1000}"
        reply = f"Talebinizi canlı destek ekibimize aktardım. Kayıt numaranız: {ticket}."
        with sqlite3.connect(DB) as c:
            c.execute(
                "INSERT INTO logs (msg, reply, ticket, created_at) VALUES (?, ?, ?, ?)",
                (raw, reply, ticket, now),
            )
        return {"reply": reply, "ticket": ticket, "time": now}

    history = recent_history(6)
    reply = ask_gemini(raw, history) or ask_fallback_ai(raw, history)

    if reply:
        ticket = None
    else:
        ticket = f"DESTEK-{abs(hash(q + now)) % 9000 + 1000}"
        reply = f"Şu an bağlantı kurulamadı; talebiniz için destek kaydı oluşturuldu: {ticket}."

    with sqlite3.connect(DB) as c:
        c.execute(
            "INSERT INTO logs (msg, reply, ticket, created_at) VALUES (?, ?, ?, ?)",
            (raw, reply, ticket, now),
        )
    return {"reply": reply, "ticket": ticket, "time": now}


@app.get("/tickets")
def tickets():
    with sqlite3.connect(DB) as c:
        rows = c.execute(
            "SELECT ticket, msg, created_at FROM logs WHERE ticket IS NOT NULL ORDER BY id DESC LIMIT 20"
        ).fetchall()
    return {"tickets": [{"ticket": r[0], "msg": r[1], "time": r[2]} for r in rows]}
