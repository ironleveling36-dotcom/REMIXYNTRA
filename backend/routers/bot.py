"""
Telegram Bot webhook — handles /start and sends the Mini App button.
"""
import os
from fastapi import APIRouter, Request
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import Application
from loguru import logger

router = APIRouter(prefix="/webhook", tags=["webhook"])

_app: Application | None = None

def get_bot_app() -> Application:
    global _app
    if _app is None:
        token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        _app = Application.builder().token(token).build()
    return _app


async def setup_webhook(base_url: str):
    """Register webhook with Telegram on startup."""
    app = get_bot_app()
    await app.initialize()
    wh_url = f"{base_url.rstrip('/')}/webhook/update"
    await app.bot.set_webhook(
        url=wh_url,
        allowed_updates=["message", "callback_query"]
    )
    logger.info(f"Webhook set: {wh_url}")


@router.post("/update")
async def telegram_update(request: Request):
    data = await request.json()
    app = get_bot_app()
    update = Update.de_json(data, app.bot)

    if update.message and update.message.text == "/start":
        public_url = os.getenv("PUBLIC_URL", "")
        mini_app_url = f"{public_url.rstrip('/')}/app"
        await update.message.reply_text(
            "🛍️ *Myntra Order Bot*\n\n"
            "Tap the button below to open the Mini App and place orders\\!",
            parse_mode="MarkdownV2",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "🛍️ Open Myntra Bot",
                    web_app=WebAppInfo(url=mini_app_url)
                )
            ]])
        )

    return {"ok": True}
