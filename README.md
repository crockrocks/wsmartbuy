# wSmartBuy

An AI fashion shopping assistant. Tell it your style, budget and body type once, then shop from a feed of real products picked for you, ask a stylist chatbot for outfit advice (with photos), and try garments on virtually.

**Live demo:** switched on from [harsh-pant.vercel.app](https://harsh-pant.vercel.app/#projects) when my PC is running it.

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
| Data | MongoDB (users, preferences, product cache) |

## Architecture

A Flask API serves the React build and talks to three things: a language model, Google Shopping (through Serper) and a try-on worker on the GPU.

```mermaid
flowchart TB
  SPA["React SPA<br/>shop, stylist, fitting room"]
  subgraph APP["Container: Flask on gunicorn"]
    GUARD["Per-IP rate limits<br/>shared daily caps"]
    FEED["Product feed"]
    STYLIST["Stylist pipeline"]
    TRYON["Try-on proxy<br/>fetches store images safely"]
  end
  MONGO[("MongoDB<br/>users, preferences, product cache")]
  SERPER["Serper<br/>Google Shopping"]
  LLM["Language model<br/>Gemma 4 on llama.cpp, or Groq"]
  subgraph GPU["Windows process on the GPU"]
    WORKER["Try-on worker<br/>FASHN VTON 1.5"]
  end

  SPA -->|"REST /api"| GUARD
  GUARD --> FEED
  GUARD --> STYLIST
  GUARD --> TRYON
  FEED <--> MONGO
  FEED -->|"cache miss"| SERPER
  STYLIST --> LLM
  STYLIST --> SERPER
  TRYON -->|"bearer token"| WORKER
```

### Asking the stylist

```mermaid
sequenceDiagram
  actor U as Visitor
  participant A as Flask API
  participant M as Language model
  participant S as Serper

  U->>A: Question, optionally with a photo
  opt Photo attached
    A->>M: Describe the garment
  end
  A->>M: Rewrite as a shopping search
  A->>M: Write styling advice
  loop Up to 3 searches
    A->>S: Google Shopping, India
  end
  A-->>U: Advice and matching products
```

### Virtual try-on

A generation takes about 23 seconds, so it runs as a job that the browser polls.

```mermaid
sequenceDiagram
  actor U as Visitor
  participant A as Flask API
  participant W as GPU worker

  U->>A: Person photo and garment
  A->>A: Fetch the store image (public hosts only)
  A->>W: POST /jobs
  alt Queue full or model loading
    W-->>A: 503
    A-->>U: Busy, today's quota is refunded
  else Accepted
    W-->>A: Job id
    A-->>U: 202 with job id
    loop Until finished
      U->>A: GET /api/tryon/id
      A->>W: GET /jobs/id
    end
    A-->>U: Generated image
  end
```

### Design decisions

| Decision | Why | Trade-off |
|---|---|---|
| One cached fetch per feed (2 h per user, 6 h for guests) | Filters and pages cost nothing extra upstream | Prices can be hours old |
| Try-on in its own process | Docker Desktop can't pass an AMD GPU into a container | Two things to start |
| One GPU job at a time, short queue | Predictable memory use on a 16 GB card | Visitors wait in line |
| Any OpenAI-compatible model server | Switch between a local model and Groq with two settings | Only the common features are used |
| Limits and try-on jobs held in memory | No extra service to run | One web worker, and a restart forgets them |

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
| GET | `/api/clothing` | Product feed, personalised with `user_id` (`category`, `page`, `min_price`, `max_price`) |
| POST | `/api/chatbot` | Stylist chat, text and/or base64 image |
| POST | `/api/tryon` | Start a try-on job (`person_image`, plus `garment_image` or `garment_url`) |
| GET | `/api/tryon/<job_id>` | Poll a try-on job |
| GET | `/health` | Health check, with today's usage against the daily caps |

Register and login return a `user_id` and a session `token`. Both preferences routes, and the feed or stylist when a `user_id` is sent, need `Authorization: Bearer <token>` for that user and answer 401 without it. Guests leave out `user_id`. An account has one active token (only its SHA-256 hash is stored), so signing in again ends the earlier session.

## Status

Built as a personal project in 2025; redesigned in December 2026. Shop feed, stylist and image analysis work end to end; virtual try-on is experimental.

When it runs as a public preview, per-IP rate limits and daily caps on the paid APIs (`CAP_*` and `RATE_*` in `backend/.env.example`) keep costs bounded.
