"""Local virtual try-on worker for wsmartbuy.

Runs a try-on model on this PC's GPU and exposes a tiny job API the wsmartbuy backend polls, shaped like
RunPod's (IN_QUEUE -> IN_PROGRESS -> COMPLETED | FAILED), so the frontend does not care which model runs.

TRYON_MODE picks the model:
- fashn (default): FASHN VTON 1.5, mask-free, see fashn_local.py.
- hybrid, masked, maskfree: CatVTON, the previous model, kept as a fallback. See README.md.

One GPU, one job at a time: jobs wait in a short queue; when it is full callers get 503.
"""
import base64
import io
import logging
import os
import queue
import threading
import time
import uuid

# RDNA4 (gfx1200) only gets fused attention through AOTriton's "experimental" switch. Set before torch loads.
os.environ.setdefault("TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL", "1")

import torch  # noqa: E402
from fastapi import FastAPI, Header, HTTPException  # noqa: E402
from PIL import Image, ImageOps  # noqa: E402
from pydantic import BaseModel  # noqa: E402

TOKEN = os.getenv("TRYON_TOKEN", "")
STEPS = int(os.getenv("TRYON_STEPS", "0"))  # 0 = the model's own default
MAX_QUEUE = int(os.getenv("TRYON_MAX_QUEUE", "4"))
JOB_TTL = 15 * 60
MODE = os.getenv("TRYON_MODE", "fashn")
MODES = ("fashn", "hybrid", "masked", "maskfree")
CLOTH_TYPES = ("upper", "lower", "overall")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tryon")

app = FastAPI(title="wsmartbuy try-on worker")
jobs: dict[str, dict] = {}
pending: "queue.Queue[str]" = queue.Queue(maxsize=MAX_QUEUE)
state = {"ready": False, "error": None, "device": None, "last_seconds": None}
engine = None


class JobIn(BaseModel):
    person_image: str
    garment_image: str
    cloth_type: str = "upper"  # upper | lower | overall (dress / full outfit)
    steps: int | None = None
    seed: int | None = None


def _decode(b64: str) -> Image.Image:
    if b64.startswith("data:"):
        b64 = b64.split(",", 1)[1]
    img = Image.open(io.BytesIO(base64.b64decode(b64)))
    return ImageOps.exif_transpose(img).convert("RGB")


def _encode(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


def _check(auth: str | None):
    if TOKEN and auth != f"Bearer {TOKEN}":
        raise HTTPException(status_code=401, detail="bad token")


def load_engine():
    global engine
    try:
        if MODE not in MODES:
            raise ValueError(f"TRYON_MODE must be one of {MODES}, not {MODE!r}")
        if not torch.cuda.is_available():
            raise RuntimeError("No GPU visible to PyTorch (ROCm build not active?)")
        state["device"] = torch.cuda.get_device_name(0)
        log.info("loading %s on %s", MODE, state["device"])
        t = time.time()
        # Imported here so each model only needs its own packages and files.
        if MODE == "fashn":
            from fashn_local import FashnTryOn
            engine = FashnTryOn()
        else:
            from catvton_local import CatVTONTryOn
            engine = CatVTONTryOn(MODE)
        # The first pass compiles GPU kernels (cached in ~/.miopen, minutes on a fresh machine for CatVTON),
        # so pay it here, not on a visitor's job.
        engine.warm_up()
        torch.cuda.empty_cache()
        state["ready"] = True
        log.info("%s ready (incl. warm-up) in %.0fs", MODE, time.time() - t)
    except Exception as e:  # keep serving /health so the failure is visible
        state["error"] = f"{type(e).__name__}: {e}"
        log.exception("try-on model failed to load")


def run_jobs():
    while True:
        job_id = pending.get()
        job = jobs.get(job_id)
        if not job:
            continue
        job["status"] = "IN_PROGRESS"
        t = time.time()
        try:
            result = engine(job.pop("person"), job.pop("garment"), job["cloth_type"], job["steps"], job["seed"])
            job["result_image"] = _encode(result)
            job["status"] = "COMPLETED"
        except Exception:
            log.exception("job %s failed", job_id)
            job["status"] = "FAILED"
        finally:
            state["last_seconds"] = round(time.time() - t, 1)
            job["finished"] = time.time()
            log.info("job %s %s in %.1fs", job_id, job["status"], time.time() - t)
            torch.cuda.empty_cache()


def reap():
    while True:
        time.sleep(60)
        cutoff = time.time() - JOB_TTL
        for k in [k for k, j in jobs.items() if j.get("finished", time.time()) < cutoff]:
            jobs.pop(k, None)


@app.on_event("startup")
def startup():
    threading.Thread(target=load_engine, daemon=True).start()
    threading.Thread(target=run_jobs, daemon=True).start()
    threading.Thread(target=reap, daemon=True).start()


@app.get("/health")
def health():
    return {**state, "mode": MODE, "queued": pending.qsize(), "steps": STEPS or getattr(engine, "default_steps", None)}


@app.post("/jobs", status_code=202)
def create_job(body: JobIn, authorization: str | None = Header(default=None)):
    _check(authorization)
    if body.cloth_type not in CLOTH_TYPES:
        raise HTTPException(status_code=400, detail=f"cloth_type must be one of {CLOTH_TYPES}")
    if not state["ready"]:
        raise HTTPException(status_code=503, detail=state["error"] or "model is still loading")
    try:
        person, garment = _decode(body.person_image), _decode(body.garment_image)
    except Exception:
        raise HTTPException(status_code=400, detail="images could not be decoded")
    job_id = uuid.uuid4().hex
    jobs[job_id] = {
        "status": "IN_QUEUE",
        "person": person,
        "garment": garment,
        "cloth_type": body.cloth_type,
        "steps": max(10, min(body.steps or STEPS or engine.default_steps, 50)),
        "seed": body.seed,
    }
    try:
        pending.put_nowait(job_id)
    except queue.Full:
        jobs.pop(job_id, None)
        raise HTTPException(status_code=503, detail="try-on queue is full")
    return {"id": job_id, "status": "IN_QUEUE", "position": pending.qsize()}


@app.get("/jobs/{job_id}")
def get_job(job_id: str, authorization: str | None = Header(default=None)):
    _check(authorization)
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="unknown job")
    out = {"id": job_id, "status": job["status"]}
    if job["status"] == "COMPLETED":
        out["result_image"] = job["result_image"]
    return out
