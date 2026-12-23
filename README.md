# wSmartBuy

An AI fashion shopping assistant. Tell it your style, budget and body type once, then shop from a feed of real products picked for you, ask a stylist chatbot for outfit advice (with photos), and try garments on virtually.

## Features

- **Personalised shop feed**: live product listings pulled from Google Shopping (via Serper), built from your saved preferences and filtered by price and category. One upstream fetch per user (or one shared feed for guests) is cached in MongoDB and serves every filter and page.
- **No account needed**: anyone can browse, ask the stylist and try things on; a profile only personalises the feed.
- **Stylist**: a language model on any OpenAI-compatible server (Gemma 4 12B on my own GPU in the preview, or Qwen3.8 27B on Groq; set with `LLM_URL` and `LLM_MODEL`) rewrites your request into better search queries, finds matching products and returns styling advice.
- **Image understanding**: upload a photo of a garment and the multimodal model describes it and finds similar items.
- **Virtual try-on (experimental)**: the API sends a person photo and a garment photo to a FASHN VTON 1.5 diffusion worker running on my own GPU ([tryon-worker](tryon-worker/README.md)), about 23 s per image. The API also downloads store images itself, because browsers hit CORS errors on store CDNs.
- **Onboarding**: register and log in, then a profile setup flow (gender, age, height, weight, style, colours, season, occasion, budget).

## Stack

| Layer | Tech |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS (route-level code splitting, self-hosted fonts) |
| Backend | Flask, PyMongo, flask-limiter, gunicorn |
| AI | Gemma 4 12B on llama.cpp or Groq, Serper (Google Shopping), FASHN VTON 1.5 on PyTorch ROCm (try-on) |
| Data | MongoDB Atlas (users, preferences, product cache) |

## How it works

```
React app ──► Flask API ──► FashionRecommendationSystem ──► Gemma or Groq (query rewrite, advice, image analysis)
                 │                     └──────────────────► Serper (products)
                 ├──► tryon-worker (virtual try-on, local GPU)
                 └──► MongoDB (users, preferences, cached results)
```

## Running locally

**Backend** (Python 3.10+)

```bash
cd backend
python -m venv .venv && .venv/Scripts/activate   # source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
cp .env.example .env    # GROQ_API_KEY, SERPER_API_KEY, MONGODB_URI, and TRYON_URL / TRYON_TOKEN for try-on
python app.py           # serves on http://localhost:5000
```

**Frontend** (Node 18+)

```bash
npm install
npm run dev             # http://localhost:5173, proxies /api to the backend
```

**One container** (the frontend build is served by the API)

```bash
docker build -t wsmartbuy .            # add --build-arg BASE_PATH=/wsmartbuy/ to serve under a sub-path
docker run --env-file backend/.env -p 8000:8000 wsmartbuy
```

## API

| Method | Route | Purpose |
|---|---|---|
| POST | `/api/register`, `/api/login` | Accounts |
| POST | `/api/preferences` | Save profile preferences |
| GET | `/api/preferences/<user_id>` | Read preferences |
| GET | `/api/clothing` | Personalised product feed (`query`, `category`, `page`, `min_price`, `max_price`) |
| POST | `/api/chatbot` | Stylist chat, text and/or base64 image |
| POST | `/api/tryon` | Start a try-on job (`person_image`, plus `garment_image` or `garment_url`) |
| GET | `/api/tryon/<job_id>` | Poll a try-on job |
| GET | `/health` | Health check, with today's usage against the daily caps |

## Status

Built as a personal project in 2025; redesigned in December 2026. Shop feed, stylist and image analysis work end to end; virtual try-on is experimental.

When it runs as a public preview, per-IP rate limits and daily caps on the paid APIs (`CAP_*` and `RATE_*` in `backend/.env.example`) keep costs bounded.
