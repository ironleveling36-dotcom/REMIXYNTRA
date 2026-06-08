"""
Telegram WebApp init-data verification.
See: https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""
import hashlib, hmac, urllib.parse, json, os
from loguru import logger

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")


def verify_init_data(init_data: str) -> dict | None:
    """
    Verify Telegram WebApp initData string.
    Returns parsed user dict on success, None on failure.
    """
    try:
        params = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
        received_hash = params.pop("hash", "")
        if not received_hash:
            return None

        # Build data-check string: sorted key=value pairs joined by \n
        data_check = "\n".join(
            f"{k}={v}" for k, v in sorted(params.items())
        )

        # HMAC-SHA256: secret_key = HMAC-SHA256("WebAppData", bot_token)
        secret_key = hmac.new(
            b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256
        ).digest()
        computed = hmac.new(secret_key, data_check.encode(), hashlib.sha256).hexdigest()

        if not hmac.compare_digest(computed, received_hash):
            logger.warning("initData hash mismatch")
            return None

        user_json = params.get("user", "{}")
        return json.loads(user_json)

    except Exception as e:
        logger.error(f"verify_init_data: {e}")
        return None
