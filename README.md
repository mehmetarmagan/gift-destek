# Gift Destek Asistanı

Ankara Üniversitesi Bilgisayar Programcılığı **NBP253** dersi bireysel dönem projesi kapsamında geliştirilen, **FastAPI + Gemini AI** tabanlı e-ticaret müşteri destek asistanı.

- **Hazırlayan:** Mehmet Armağan (`25350003`)

## Özellikler
- Mor temalı, kurumsal e-ticaret çizgisinde sohbet arayüzü (`static/index.html`)
- 22 maddelik SSS bilgi tabanı (`data/faq.json`)
- Gemini API sistem talimatı ve yedek model zinciri (Ollama / Pollinations / OpenRouter)
- `DESTEK-xxxx` canlı temsilci talebi ve SQLite (`chat.db`) loglama

## Kurulum ve Çalıştırma
```powershell
pip install -r requirements.txt
$env:GEMINI_API_KEY="<API_ANAHTARINIZ>"
$env:GEMINI_MODEL="gemini-3.8-flash"
python -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```
Ardından tarayıcıda `http://127.0.0.1:8000` adresini açın.

## Proje Yapısı
- `app.py` — FastAPI arka uç (`/`, `/ask`, `/tickets`), AI çağrısı ve yedek zincir
- `static/index.html` — Sohbet arayüzü
- `data/faq.json` — E-ticaret SSS kuralları
- `docs/nbp253-gift-destek-sunum.pptx` — Ders sunumu
- `assets/arayuz-demo.png` — Arayüz ekran görüntüsü
- `requirements.txt` — Python bağımlılıkları
- `.env.example` — Örnek ortam değişkeni dosyası
