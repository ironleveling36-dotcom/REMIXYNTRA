"""
Order automation endpoints — login, OTP, product fetch, place order.
Each step is async and pushes progress via SSE.
"""
import asyncio
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from loguru import logger

from backend.db import database as db
from backend.utils.auth import verify_init_data
from backend.utils.progress import subscribe, unsubscribe, push
from backend.automation.browser import MyntraBrowser
from backend.automation import myntra

router = APIRouter(prefix="/api/order", tags=["order"])

# uid -> active browser
_browsers: dict[int, MyntraBrowser] = {}


def _uid(init_data: str) -> int:
    user = verify_init_data(init_data)
    if not user: raise HTTPException(401, "Invalid Telegram auth")
    return int(user["id"])


async def _stop_browser(uid: int):
    if uid in _browsers:
        try: await _browsers[uid].stop()
        except: pass
        del _browsers[uid]


# ── SSE progress stream ───────────────────────────────────────────────────────

@router.get("/progress")
async def progress_stream(x_init_data: str = Header(...)):
    uid = _uid(x_init_data)
    q = subscribe(uid)

    async def event_generator():
        try:
            while True:
                try:
                    payload = await asyncio.wait_for(q.get(), timeout=30)
                    import json
                    yield f"data: {json.dumps(payload)}\n\n"
                    if payload.get("step") in ("done", "error", "cancelled"):
                        break
                except asyncio.TimeoutError:
                    yield ": ping\n\n"   # keep-alive
        finally:
            unsubscribe(uid, q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        }
    )


# ── STEP 1 — start login ──────────────────────────────────────────────────────

class LoginReq(BaseModel):
    phone: str

@router.post("/login")
async def start_login(body: LoginReq, x_init_data: str = Header(...)):
    uid = _uid(x_init_data)
    phone = body.phone.strip()
    if not phone.startswith("+"):
        phone = "+91" + phone.lstrip("0")

    await _stop_browser(uid)
    browser = MyntraBrowser(phone, headless=True)
    await browser.start()
    _browsers[uid] = browser

    await db.set_state(uid, "await_otp", {"phone": phone})
    await db.add_account(uid, phone)

    ok = await myntra.open_login(browser.page)
    sent = await myntra.enter_phone(browser.page, phone)
    if not sent:
        await _stop_browser(uid)
        await db.clear_state(uid)
        raise HTTPException(500, "Could not find phone input on Myntra")

    return {"ok": True, "message": f"OTP sent to {phone}"}


# ── STEP 2 — submit OTP ───────────────────────────────────────────────────────

class OtpReq(BaseModel):
    otp: str

@router.post("/verify-otp")
async def verify_otp(body: OtpReq, x_init_data: str = Header(...)):
    uid = _uid(x_init_data)
    state, sdata = await db.get_state(uid)
    if state != "await_otp":
        raise HTTPException(400, "Not in OTP state — start login first")

    browser = _browsers.get(uid)
    if not browser:
        raise HTTPException(400, "Browser session expired — restart login")

    ok = await myntra.enter_otp(browser.page, body.otp.strip())
    if not ok:
        raise HTTPException(500, "OTP entry failed")

    await myntra.skip_profile_popup(browser.page)
    logged = await myntra.is_logged_in(browser.page)
    if not logged:
        raise HTTPException(401, "Login failed — OTP incorrect")

    session_path = await browser.save_session()
    phone = sdata["phone"]
    accs = await db.get_accounts(uid)
    acc = next((a for a in accs if a["phone"] == phone), None)
    if acc:
        await db.update_session_file(uid, acc["id"], session_path)

    await db.set_state(uid, "idle", {"phone": phone})
    return {"ok": True, "phone": phone, "message": "Logged in successfully"}


# ── STEP 3 — fetch product ────────────────────────────────────────────────────

class ProductReq(BaseModel):
    url: str
    acc_id: int

@router.post("/fetch-product")
async def fetch_product(body: ProductReq, x_init_data: str = Header(...)):
    uid = _uid(x_init_data)
    acc = await db.get_account_by_id(uid, body.acc_id)
    if not acc:
        raise HTTPException(404, "Account not found")

    browser = _browsers.get(uid)
    if not browser or browser.phone != acc["phone"]:
        browser = MyntraBrowser(acc["phone"], headless=True)
        await browser.start()
        _browsers[uid] = browser

    info = await myntra.fetch_product(browser.page, body.url)
    return info


# ── STEP 4 — place order (full pipeline) ─────────────────────────────────────

class PlaceOrderReq(BaseModel):
    acc_id:    int
    url:       str
    size:      str
    coupons:   list[str] = []
    addr_idx:  int = 0

@router.post("/place")
async def place_order(body: PlaceOrderReq, x_init_data: str = Header(...)):
    uid = _uid(x_init_data)
    acc = await db.get_account_by_id(uid, body.acc_id)
    if not acc:
        raise HTTPException(404, "Account not found")

    # Run order pipeline in background — progress via SSE
    asyncio.create_task(_run_order(uid, acc, body))
    return {"ok": True, "message": "Order started — watch progress"}


async def _run_order(uid: int, acc: dict, body: PlaceOrderReq):
    browser = _browsers.get(uid)
    if not browser or browser.phone != acc["phone"]:
        browser = MyntraBrowser(acc["phone"], headless=True)
        await browser.start()
        _browsers[uid] = browser

    try:
        await push(uid, "start",    "🛍️ Opening product page...")
        await myntra.fetch_product(browser.page, body.url)

        await push(uid, "size",     f"📏 Selecting size {body.size}...")
        ok = await myntra.select_size(browser.page, body.size)
        if not ok: raise Exception(f"Size {body.size} unavailable")

        await push(uid, "bag",      "🛒 Adding to bag...")
        ok = await myntra.add_to_bag(browser.page)
        if not ok: raise Exception("Could not add to bag")

        await push(uid, "checkout", "📋 Opening checkout...")
        await myntra.go_to_bag(browser.page)

        coupon_results = []
        if body.coupons:
            await push(uid, "coupons", f"🎟️ Applying {len(body.coupons)} coupon(s)...")
            coupon_results = await myntra.apply_multiple_coupons(browser.page, body.coupons)
            successful = [r for r in coupon_results if r["success"]]
            await push(uid, "coupons_done",
                       f"✅ {len(successful)}/{len(body.coupons)} coupon(s) applied",
                       {"results": coupon_results})

        await push(uid, "checkout2", "🔄 Proceeding to checkout...")
        await myntra.proceed_to_checkout(browser.page)

        await push(uid, "address", f"📍 Selecting address #{body.addr_idx + 1}...")
        await myntra.select_saved_address(browser.page, body.addr_idx)

        await push(uid, "payment", "💵 Selecting Cash on Delivery...")
        await myntra.select_cod(browser.page)

        await push(uid, "confirm", "✅ Confirming order...")
        result = await myntra.confirm_order(browser.page)

        await browser.save_session()
        coupon_str = ",".join(body.coupons)
        await db.log_order(
            uid, acc["phone"], body.url, body.size,
            coupon_str, "placed" if result["success"] else "failed", result
        )

        if result["success"]:
            await push(uid, "done", "🎉 Order placed successfully!", {
                "order_id": result.get("order_id", ""),
                "coupon_results": coupon_results,
            })
        else:
            raise Exception("Order confirmation failed")

    except Exception as e:
        logger.error(f"Order error uid={uid}: {e}")
        screenshot = ""
        try: screenshot = await browser.screenshot_b64()
        except: pass
        await push(uid, "error", str(e), {"screenshot": screenshot})
        await db.log_order(uid, acc["phone"], body.url, body.size,
                           ",".join(body.coupons), "error", {"error": str(e)})
    finally:
        await _stop_browser(uid)
        await db.clear_state(uid)


# ── cancel ────────────────────────────────────────────────────────────────────

@router.post("/cancel")
async def cancel_order(x_init_data: str = Header(...)):
    uid = _uid(x_init_data)
    await _stop_browser(uid)
    await db.clear_state(uid)
    await push(uid, "cancelled", "Order cancelled")
    return {"ok": True}
