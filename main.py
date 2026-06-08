"""
Myntra Mini App — FastAPI entry point.
Serves:
  /app          → Mini App HTML
  /api/*        → REST API (auth via Telegram initData)
  /webhook/*    → Telegram bot webhook
"""
import os
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from loguru import logger
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

load_dotenv()

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
logger.remove()
logger.add("logs/app.log", rotation="10 MB", retention="7 days", level=LOG_LEVEL)
logger.add(lambda m: print(m, end=""), level=LOG_LEVEL, colorize=True)

os.makedirs("data/sessions", exist_ok=True)
os.makedirs("logs", exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    from backend.db.database import init_db
    await init_db()

    public_url = os.getenv("PUBLIC_URL", "")
    if public_url:
        from backend.routers.bot import setup_webhook
        try:
            await setup_webhook(public_url)
        except Exception as e:
            logger.warning(f"Webhook setup failed (expected locally): {e}")

    yield
    # shutdown — nothing needed


app = FastAPI(title="Myntra Mini App", lifespan=lifespan)

# ── routers ───────────────────────────────────────────────────────────────────
from backend.routers import accounts, coupons, orders, automation, bot
app.include_router(accounts.router)
app.include_router(coupons.router)
app.include_router(orders.router)
app.include_router(automation.router)
app.include_router(bot.router)

# ── static + mini app shell ───────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory="frontend"), name="static")

@app.get("/app")
async def mini_app():
    return FileResponse("frontend/index.html")

@app.get("/health")
async def health():
    return {"status": "ok"}
