import base64
import hashlib
import hmac
import ipaddress
import logging
import os
import socket
import uuid
from datetime import datetime, timedelta
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv
from flask import Flask, abort, jsonify, request, send_from_directory
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from pymongo.mongo_client import MongoClient
from pymongo.server_api import ServerApi
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

from fashion_llm import FashionRecommendationSystem, PhotoUnreadable  # noqa: E402  (needs env loaded)
from daily_budget import DailyBudget  # noqa: E402
from scraper import scraper  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("wsmartbuy")

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
# Behind the preview gateway the client IP arrives in X-Forwarded-For.
hops = int(os.getenv("TRUSTED_PROXY_HOPS", "0"))
if hops:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[os.getenv("RATE_DEFAULT", "120 per minute")],
    storage_uri="memory://",
    headers_enabled=True,
)

budget = DailyBudget(
    os.path.join(os.getenv("DATA_DIR", os.path.dirname(os.path.abspath(__file__))), "daily_budget.json"),
    {
        "stylist": int(os.getenv("CAP_STYLIST_PER_DAY", "150")),
        "catalog": int(os.getenv("CAP_CATALOG_FETCHES_PER_DAY", "200")),
        "tryon": int(os.getenv("CAP_TRYON_PER_DAY", "30")),
    },
)

client = MongoClient(os.environ["MONGODB_URI"], server_api=ServerApi("1"), serverSelectionTimeoutMS=8000)
db = client.wsmartbuy_db
users_collection = db.users
preferences_collection = db.preferences
cache_collection = db.item_cache

fashion_system = FashionRecommendationSystem()

# Virtual try-on runs on our own GPU worker (tryon-worker/), reached over HTTP.
TRYON_URL = (os.getenv("TRYON_URL") or "").rstrip("/")
TRYON_HEADERS = {"Authorization": f"Bearer {os.getenv('TRYON_TOKEN', '')}"}
issued_jobs: set[str] = set()

DIST_DIR = os.getenv("DIST_DIR", os.path.join(os.path.dirname(__file__), "..", "dist"))


def fail(message: str, status: int):
    return jsonify({"success": False, "message": message}), status


def over_cap():
    return fail("This demo has used up today's budget for that feature. It resets at midnight.", 503)


@app.errorhandler(429)
def too_many(_e):
    return fail("Too many requests from you just now. Give it a minute.", 429)


@app.errorhandler(413)
def too_large(_e):
    return fail("That upload is too large.", 413)


# ---------- users ----------

def hash_password(password: str) -> str:
    return generate_password_hash(password)


def password_matches(stored: str, password: str) -> bool:
    # Accounts created before Dec 2026 stored an unsalted sha256 hex digest.
    if len(stored) == 64 and all(c in "0123456789abcdef" for c in stored):
        return hmac.compare_digest(stored, hashlib.sha256(password.encode()).hexdigest())
    return check_password_hash(stored, password)


def hash_token(token: str) -> str:
    # Tokens are random UUIDs, so a fast unsalted hash is enough.
    return hashlib.sha256(token.encode()).hexdigest()


def token_owns(user_id) -> bool:
    """True if the request carries the current session token of this user."""
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    # The type check also keeps a JSON object such as {"$ne": null} out of the Mongo query.
    if scheme != "Bearer" or not token or not isinstance(user_id, str):
        return False
    user = users_collection.find_one({"user_id": user_id}, {"token_hash": 1})
    stored = (user or {}).get("token_hash")
    return bool(stored) and hmac.compare_digest(stored, hash_token(token))


def sign_in_again():
    return fail("Your session has ended. Sign in again.", 401)


def register_user(email, password):
    if users_collection.find_one({"email": email}):
        return False, "That email already has an account. Try signing in."
    user_id = str(uuid.uuid4())
    token = str(uuid.uuid4())
    users_collection.insert_one(
        {"user_id": user_id, "email": email, "password": hash_password(password), "token_hash": hash_token(token)}
    )
    return True, {"user_id": user_id, "token": token}


def authenticate_user(email, password):
    user = users_collection.find_one({"email": email})
    if not user or not password_matches(user["password"], password):
        return False, "Email or password is wrong."
    token = str(uuid.uuid4())
    update = {"token_hash": hash_token(token)}
    if not user["password"].startswith(("scrypt:", "pbkdf2:")):
        update["password"] = hash_password(password)  # upgrade legacy hash on login
    # $unset drops the plaintext token that older logins stored.
    users_collection.update_one({"email": email}, {"$set": update, "$unset": {"token": ""}})
    return True, {"user_id": user["user_id"], "token": token}


def save_preferences(user_id, preferences_data):
    preferences_data["user_id"] = user_id
    preferences_collection.replace_one({"user_id": user_id}, preferences_data, upsert=True)


def get_preferences(user_id):
    if not user_id:
        return None
    preferences = preferences_collection.find_one({"user_id": user_id})
    if preferences:
        preferences.pop("_id", None)
    return preferences


scraper.preferences_lookup = get_preferences


def get_cached_items(key):
    entry = cache_collection.find_one({"query_key": key, "expires_at": {"$gt": datetime.now()}})
    return entry.get("items", []) if entry else None


def cache_items(user_id, key, items, hours=2):
    cache_collection.replace_one(
        {"query_key": key},
        {
            "user_id": user_id,
            "query_key": key,
            "items": items,
            "expires_at": datetime.now() + timedelta(hours=hours),
            "created_at": datetime.now(),
        },
        upsert=True,
    )


# ---------- images ----------

MAX_IMAGE_BYTES = 8 * 1024 * 1024


def decode_image(b64: str | None):
    """Return clean base64 (no data: prefix) or raise ValueError."""
    if not b64:
        raise ValueError("Image is missing.")
    if b64.startswith("data:"):
        b64 = b64.split(",", 1)[1]
    raw = base64.b64decode(b64, validate=True)
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Image is too large. Keep it under 8 MB.")
    return b64


def _public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


def fetch_image_b64(url: str | None) -> str:
    """Download a product image server-side (browsers hit CORS walls on store CDNs)."""
    for _ in range(3):  # follow at most two redirects, re-checking each hop
        parsed = urlparse(url or "")
        if parsed.scheme not in ("http", "https") or not parsed.hostname or not _public_host(parsed.hostname):
            raise ValueError("That product image can't be fetched. Upload it instead.")
        r = requests.get(url, timeout=15, stream=True, allow_redirects=False,
                         headers={"User-Agent": "Mozilla/5.0 wsmartbuy-preview"})
        if r.is_redirect:
            url = requests.compat.urljoin(url, r.headers.get("Location", ""))
            continue
        if r.status_code != 200 or not r.headers.get("Content-Type", "").startswith("image/"):
            raise ValueError("The store didn't return an image. Upload the product photo instead.")
        data = r.raw.read(MAX_IMAGE_BYTES + 1, decode_content=True)
        if len(data) > MAX_IMAGE_BYTES:
            raise ValueError("Product image is too large.")
        return base64.b64encode(data).decode()
    raise ValueError("Too many redirects fetching the product image.")


# ---------- API ----------

@app.route("/api/chatbot", methods=["POST"])
@limiter.limit(os.getenv("RATE_STYLIST", "6 per minute;40 per day"))
def chatbot():
    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()[:300]
    user_id = data.get("user_id") or data.get("userId")
    image_data = data.get("image")

    if user_id and not token_owns(user_id):
        return sign_in_again()
    if not message and not image_data:
        return fail("Ask something, or add a photo.", 400)
    processed_image = None
    if image_data:
        try:
            processed_image = decode_image(image_data)
        except ValueError as e:
            return fail(str(e), 400)
    if not message:
        message = "What can you tell me about this clothing item?"
    if not budget.take("stylist"):
        return over_cap()

    try:
        results = fashion_system.process_fashion_request(message, user_id, image_data=processed_image)
    except PhotoUnreadable:
        budget.refund("stylist")
        return fail("The stylist can't read photos right now. Describe the item in words instead.", 503)
    except Exception:
        log.exception("stylist request failed")
        return fail("The stylist couldn't answer that one. Try rephrasing.", 502)

    response = {
        "success": True,
        "enhanced_query": results["enhanced_query"],
        "products": results["clothes_results"],
        "total_products": results["total_products"],
        "styling_advice": results["styling_advice"],
        "trending_items": results["trending_items"],
    }
    if "image_analysis" in results:
        response["image_analysis"] = results["image_analysis"]
    return jsonify(response), 200


CATEGORY_WORDS = {
    "shirts": (lambda n: "shirt" in n and "t-shirt" not in n),
    "t-shirts": (lambda n: "t-shirt" in n or "tee" in n),
    "bottoms": (lambda n: any(w in n for w in ("pant", "jean", "trouser"))),
    "shoes": (lambda n: any(w in n for w in ("shoe", "sneaker", "boot"))),
}
PAGE_SIZE = 20


GUEST_QUERIES = [
    "trending men's shirts india",
    "trending women's tops india",
    "kurta set festive",
    "sneakers trending india",
    "wide leg jeans",
]


def guest_feed():
    """A varied shared feed: one query alone tends to return one brand's colour variants."""
    lists = [scraper.scrape_shopping_items(q, 1, None, limit=20) for q in GUEST_QUERIES]
    items, seen = [], set()
    for row in zip(*[l + [None] * (20 - len(l)) for l in lists]):  # interleave for variety
        for it in row:
            if it and it["name"].lower() not in seen:
                seen.add(it["name"].lower())
                items.append(it)
    return items


@app.route("/api/clothing", methods=["GET"])
@limiter.limit(os.getenv("RATE_CATALOG", "30 per minute"))
def get_clothing_items():
    try:
        category = request.args.get("category", "all")
        page = max(1, int(request.args.get("page", 1)))
        user_id = request.args.get("user_id") or request.args.get("userId")
        min_price = float(request.args.get("min_price", 0))
        max_price = float(request.args.get("max_price", 50000))
    except ValueError:
        return fail("Bad filter values.", 400)
    if user_id and not token_owns(user_id):
        return sign_in_again()

    prefs = get_preferences(user_id) if user_id else None
    query = fashion_system.generate_default_query(prefs) if prefs else "trending in India"

    # One upstream fetch per user (or one shared one for guests) feeds every filter and page.
    key = f"feed_{user_id or 'guest'}"
    items = get_cached_items(key)
    if items is None:
        if not budget.take("catalog"):
            return over_cap()
        if prefs:
            items = scraper.scrape_shopping_items(query, 1, user_id, limit=40)
        else:
            items = guest_feed()
        if items:
            cache_items(user_id, key, items, hours=6 if not user_id else 2)

    match = CATEGORY_WORDS.get(category, lambda n: True)
    filtered = [
        it for it in items
        if min_price <= (it.get("price") or 0) <= max_price and match((it.get("name") or "").lower())
    ]
    start = (page - 1) * PAGE_SIZE
    return jsonify({
        "success": True,
        "items": filtered[start:start + PAGE_SIZE],
        "page": page,
        "has_more": len(filtered) > start + PAGE_SIZE,
        "total_items": len(filtered),
        "query": query,
    }), 200


@app.route("/api/preferences", methods=["POST"])
@limiter.limit("20 per minute")
def save_preferences_route():
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id") or data.get("userId")
    if not token_owns(user_id):
        return sign_in_again()
    allowed = {"firstName", "lastName", "gender", "age", "height", "weight", "stylePreference",
               "seasonalPreference", "colorPreference", "budgetRange", "occasionPreference"}
    prefs = {k: str(v)[:60] for k, v in data.items() if k in allowed}
    save_preferences(user_id, prefs)
    cache_collection.delete_many({"user_id": user_id})
    return jsonify({"success": True, "message": "Preferences saved"}), 200


@app.route("/api/preferences/<user_id>", methods=["GET"])
def get_preferences_route(user_id):
    if not token_owns(user_id):
        return sign_in_again()
    prefs = get_preferences(user_id)
    if prefs:
        return jsonify({"success": True, "preferences": prefs}), 200
    return fail("No preferences found", 404)


@app.route("/api/register", methods=["POST"])
@limiter.limit("5 per minute;20 per day")
def register():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if "@" not in email or len(email) > 200:
        return fail("Enter a valid email.", 400)
    if len(password) < 8:
        return fail("Use at least 8 characters for your password.", 400)
    ok, result = register_user(email, password)
    if not ok:
        return fail(result, 400)
    return jsonify({"success": True, **result}), 201


@app.route("/api/login", methods=["POST"])
@limiter.limit("10 per minute")
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not email or not password:
        return fail("Email and password are required.", 400)
    ok, result = authenticate_user(email, password)
    if not ok:
        return fail(result, 401)
    return jsonify({"success": True, **result}), 200


@app.route("/api/tryon", methods=["POST"])
@limiter.limit(os.getenv("RATE_TRYON", "2 per minute;6 per day"))
def tryon_start():
    if not TRYON_URL:
        return fail("Virtual try-on isn't switched on for this server.", 503)
    data = request.get_json(silent=True) or {}
    try:
        person = decode_image(data.get("person_image"))
        garment = decode_image(data["garment_image"]) if data.get("garment_image") else fetch_image_b64(data.get("garment_url"))
    except (ValueError, requests.RequestException) as e:
        return fail(str(e) if isinstance(e, ValueError) else "Couldn't download the product image. Upload it instead.", 400)
    if not budget.take("tryon"):
        return over_cap()

    try:
        cloth_type = data.get("cloth_type") if data.get("cloth_type") in ("upper", "lower", "overall") else "upper"
        r = requests.post(f"{TRYON_URL}/jobs",
                          json={"person_image": person, "garment_image": garment, "cloth_type": cloth_type},
                          headers=TRYON_HEADERS, timeout=30)
    except requests.RequestException:
        budget.refund("tryon")
        log.exception("try-on worker unreachable")
        return fail("The try-on GPU is offline right now. Try again later.", 503)
    if r.status_code == 503:
        budget.refund("tryon")
        return fail("The try-on GPU is busy or still warming up. Try again in a minute.", 503)
    if not r.ok:
        budget.refund("tryon")
        log.error("try-on worker said %s: %s", r.status_code, r.text[:200])
        return fail("The try-on GPU couldn't take these photos.", 502)
    job_id = r.json()["id"]
    issued_jobs.add(job_id)
    return jsonify({"success": True, "job_id": job_id}), 202


@app.route("/api/tryon/<job_id>", methods=["GET"])
@limiter.limit("60 per minute")
def tryon_status(job_id):
    if job_id not in issued_jobs:
        return fail("Unknown job.", 404)
    try:
        r = requests.get(f"{TRYON_URL}/jobs/{job_id}", headers=TRYON_HEADERS, timeout=15)
        if r.status_code == 404:
            issued_jobs.discard(job_id)
            return jsonify({"success": True, "status": "FAILED"}), 200
        r.raise_for_status()
        out = r.json()
    except requests.RequestException:
        return jsonify({"success": True, "status": "IN_PROGRESS"}), 200
    body = {"success": True, "status": out.get("status", "UNKNOWN")}
    if out.get("result_image"):
        body["result_image"] = out["result_image"]
    if body["status"] in ("COMPLETED", "FAILED"):
        issued_jobs.discard(job_id)
    return jsonify(body), 200


def tryon_health():
    if not TRYON_URL:
        return "off"
    try:
        h = requests.get(f"{TRYON_URL}/health", timeout=2).json()
        return "on" if h.get("ready") else ("loading" if not h.get("error") else "error")
    except requests.RequestException:
        return "offline"


@app.route("/health", methods=["GET"])
@limiter.exempt
def health_check():
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "stylist": "on" if fashion_system.llm else "off",
            "catalog": "on" if scraper.serper_api_key else "off",
            "tryon": tryon_health(),
        },
        "budget_today": budget.snapshot(),
    }), 200


# ---------- frontend (production build) ----------

@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
@limiter.exempt
def frontend(path):
    if path.startswith("api/") or not os.path.isdir(DIST_DIR):
        abort(404)
    full = os.path.join(DIST_DIR, path)
    if path and os.path.isfile(full):
        max_age = 31536000 if path.startswith("assets/") else 3600
        return send_from_directory(DIST_DIR, path, max_age=max_age)
    if "." in path.rsplit("/", 1)[-1]:
        abort(404)  # a missing file, not a client-side route
    resp = send_from_directory(DIST_DIR, "index.html", max_age=0)
    resp.headers["Cache-Control"] = "no-cache"
    return resp


if __name__ == "__main__":
    try:
        client.admin.command("ping")
        log.info("Connected to MongoDB")
    except Exception as e:
        log.error("MongoDB connection error: %s", e)
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", port=int(os.getenv("PORT", "5000")), host="127.0.0.1")
