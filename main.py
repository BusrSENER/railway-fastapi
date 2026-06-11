import os
import hmac
import hashlib
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from dotenv import load_dotenv

load_dotenv()

N8N_WEBHOOK_SECRET = os.getenv("N8N_WEBHOOK_SECRET", "")
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "*").split(",")


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("App starting up...")
    yield
    print("App shutting down...")


app = FastAPI(
    title="Railway FastAPI + n8n",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Helpers ──────────────────────────────────────────────────────────────────

def verify_signature(payload: bytes, signature: str) -> bool:
    """n8n webhook secret doğrulaması (HMAC-SHA256)."""
    if not N8N_WEBHOOK_SECRET:
        return True  # secret tanımlanmamışsa geç
    expected = hmac.new(
        N8N_WEBHOOK_SECRET.encode(),
        payload,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok"}


# ── n8n Webhook Endpoints ─────────────────────────────────────────────────────

@app.post("/webhook/n8n")
async def n8n_webhook(
    request: Request,
    x_n8n_signature: str | None = Header(default=None),
):
    """n8n'den gelen genel webhook."""
    raw_body = await request.body()

    if x_n8n_signature and not verify_signature(raw_body, x_n8n_signature):
        raise HTTPException(status_code=401, detail="Invalid signature")

    payload: dict[str, Any] = await request.json()

    # TODO: İş mantığını buraya ekle
    print(f"[n8n webhook] payload: {payload}")

    return JSONResponse({"received": True, "keys": list(payload.keys())})


@app.post("/webhook/n8n/{event_type}")
async def n8n_event_webhook(
    event_type: str,
    request: Request,
    x_n8n_signature: str | None = Header(default=None),
):
    """n8n'den gelen event bazlı webhook — /webhook/n8n/order-created vb."""
    raw_body = await request.body()

    if x_n8n_signature and not verify_signature(raw_body, x_n8n_signature):
        raise HTTPException(status_code=401, detail="Invalid signature")

    payload: dict[str, Any] = await request.json()

    handlers = {
        "order-created": handle_order_created,
        "user-registered": handle_user_registered,
    }

    handler = handlers.get(event_type)
    if handler is None:
        raise HTTPException(status_code=404, detail=f"Unknown event type: {event_type}")

    result = await handler(payload)
    return JSONResponse(result)


# ── Event Handlers ────────────────────────────────────────────────────────────

async def handle_order_created(payload: dict[str, Any]) -> dict[str, Any]:
    # TODO: sipariş oluşturma mantığı
    return {"event": "order-created", "status": "processed", "data": payload}


async def handle_user_registered(payload: dict[str, Any]) -> dict[str, Any]:
    # TODO: kullanıcı kayıt mantığı
    return {"event": "user-registered", "status": "processed", "data": payload}


# ── n8n'e geri tetikleme (outbound) ──────────────────────────────────────────

@app.post("/trigger/n8n")
async def trigger_n8n(payload: dict[str, Any], request: Request):
    """Bu uygulama üzerinden n8n workflow'u tetikler."""
    import httpx

    n8n_url = os.getenv("N8N_TRIGGER_URL")
    if not n8n_url:
        raise HTTPException(status_code=500, detail="N8N_TRIGGER_URL not configured")

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(n8n_url, json=payload)
        resp.raise_for_status()

    return {"triggered": True, "n8n_status": resp.status_code}
