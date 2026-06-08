"""Myntra automation — login, OTP, product fetch, cart, coupon, checkout."""
import asyncio, re
from loguru import logger
from playwright.async_api import Page, TimeoutError as PWTimeout

async def _click(page: Page, sel: str, timeout=8000):
    await page.click(sel, timeout=timeout)
    await asyncio.sleep(0.6)

async def _type(page: Page, sel: str, text: str):
    await page.click(sel)
    await page.fill(sel, "")
    await page.type(sel, text, delay=55)

# ── LOGIN ─────────────────────────────────────────────────────────────────────
async def open_login(page: Page):
    await page.goto("https://www.myntra.com", wait_until="domcontentloaded")
    await asyncio.sleep(2)
    for sel in ['[data-reactid*="loginTrigger"]','.desktop-profileTrigger',
                'a[href*="login"]','[class*="login"]']:
        try:
            await page.click(sel, timeout=4000)
            await asyncio.sleep(1.5)
            return
        except PWTimeout:
            pass
    await page.goto("https://www.myntra.com/login", wait_until="domcontentloaded")
    await asyncio.sleep(2)

async def enter_phone(page: Page, phone: str) -> bool:
    phone = re.sub(r"^\+91","",phone).strip()
    for sel in ['input[type="tel"]','input[placeholder*="phone" i]',
                'input[placeholder*="mobile" i]','#mobileNumber','input[name="phone"]']:
        try:
            await page.wait_for_selector(sel, timeout=4000)
            await _type(page, sel, phone)
            btn = ('button:has-text("Continue"),button:has-text("Send OTP"),'
                   'button:has-text("Get OTP"),[class*="sendOtp"],[class*="continue"]')
            await page.click(btn, timeout=5000)
            await asyncio.sleep(2)
            return True
        except PWTimeout:
            continue
    return False

async def enter_otp(page: Page, otp: str) -> bool:
    for sel in ['input[type="tel"][maxlength="4"]','input[type="number"]',
                'input[placeholder*="OTP" i]','#otp','input[name="otp"]']:
        try:
            await page.wait_for_selector(sel, timeout=8000)
            await _type(page, sel, otp)
            await asyncio.sleep(0.4)
            btn = ('button:has-text("Verify"),button:has-text("Login"),'
                   'button:has-text("Submit"),[class*="verifyOtp"],[class*="login-btn"]')
            try:
                await page.click(btn, timeout=5000)
            except PWTimeout:
                await page.keyboard.press("Enter")
            await asyncio.sleep(3)
            return True
        except PWTimeout:
            continue
    return False

async def is_logged_in(page: Page) -> bool:
    try:
        await page.wait_for_selector(
            '[class*="username"],[class*="profile"],[data-loginstate="loggedin"],.user-label',
            timeout=5000
        )
        return True
    except PWTimeout:
        return "login" not in page.url

async def skip_profile_popup(page: Page):
    for text in ["Skip","Later","Maybe Later","Remind me later","Close"]:
        try:
            await page.click(
                f'button:has-text("{text}"),a:has-text("{text}")', timeout=2000
            )
            await asyncio.sleep(0.5)
        except PWTimeout:
            pass

# ── PRODUCT ───────────────────────────────────────────────────────────────────
async def fetch_product(page: Page, url: str) -> dict:
    await page.goto(url, wait_until="domcontentloaded")
    await asyncio.sleep(2)
    info = {"url": url, "title": "", "price": "", "original_price": "",
            "discount": "", "sizes": [], "image_url": ""}

    for sel in ['h1.pdp-title','h1.pdp-name','.pdp-name','h1','.title-name']:
        try:
            el = await page.query_selector(sel)
            if el: info["title"] = (await el.inner_text()).strip(); break
        except: pass

    for sel in ['.pdp-price strong','.pdp-price','.pdp-mrp','[class*="price"]']:
        try:
            el = await page.query_selector(sel)
            if el: info["price"] = (await el.inner_text()).strip(); break
        except: pass

    try:
        el = await page.query_selector('.pdp-mrp s,[class*="mrp"]')
        if el: info["original_price"] = (await el.inner_text()).strip()
    except: pass

    try:
        el = await page.query_selector('[class*="discount"],[class*="offer"]')
        if el: info["discount"] = (await el.inner_text()).strip()
    except: pass

    try:
        size_els = await page.query_selector_all(
            '.size-buttons-buttonContainer button,.size-button-container button,'
            '[class*="size"] button,.sizeLabel'
        )
        for el in size_els:
            text = (await el.inner_text()).strip()
            disabled = await el.get_attribute("disabled")
            sold_out = await el.evaluate(
                'el => el.classList.toString().toLowerCase().includes("sold") || '
                'el.classList.toString().toLowerCase().includes("disabled")'
            )
            if text:
                info["sizes"].append({"label": text, "available": (disabled is None and not sold_out)})
    except Exception as e:
        logger.warning(f"size parse: {e}")

    for sel in ['img.pdp-image','.image-grid-image img','img[src*="assets"]']:
        try:
            el = await page.query_selector(sel)
            if el: info["image_url"] = (await el.get_attribute("src")) or ""; break
        except: pass

    return info

async def select_size(page: Page, size: str) -> bool:
    for sel in [
        f'.size-buttons-buttonContainer button:has-text("{size}")',
        f'.size-button-container button:has-text("{size}")',
    ]:
        try:
            await page.click(sel, timeout=5000)
            await asyncio.sleep(1); return True
        except PWTimeout: pass
    try:
        for btn in await page.query_selector_all("button"):
            t = (await btn.inner_text()).strip()
            if size.upper() in t.upper():
                if not await btn.get_attribute("disabled"):
                    await btn.click(); await asyncio.sleep(1); return True
    except: pass
    return False

async def add_to_bag(page: Page) -> bool:
    for sel in ['button:has-text("ADD TO BAG")','button:has-text("Add to Bag")',
                '[class*="addToBag"]','[class*="add-to-bag"]']:
        try:
            await page.click(sel, timeout=5000)
            await asyncio.sleep(2); return True
        except PWTimeout: pass
    return False

async def go_to_bag(page: Page):
    await page.goto("https://www.myntra.com/checkout/bag", wait_until="domcontentloaded")
    await asyncio.sleep(2)

# ── COUPON ────────────────────────────────────────────────────────────────────
async def apply_coupon(page: Page, code: str) -> dict:
    result = {"success": False, "message": "", "savings": ""}
    for sel in ['[class*="coupon"] input','input[placeholder*="coupon" i]',
                'input[placeholder*="promo" i]','#couponCode']:
        try:
            await page.wait_for_selector(sel, timeout=4000)
            await page.fill(sel, "")
            await page.type(sel, code, delay=55)
            apply = ('button:has-text("Apply"),[class*="couponApply"],[class*="apply-btn"]')
            await page.click(apply, timeout=5000)
            await asyncio.sleep(2)

            sel_map = [
                ('[class*="coupon"] [class*="success"]', True),
                ('[class*="promoSuccess"]',               True),
                ('.couponApplySuccess',                   True),
                ('[class*="coupon"] [class*="error"]',    False),
                ('[class*="promoError"]',                 False),
                ('.couponApplyError',                     False),
            ]
            for ms, is_ok in sel_map:
                try:
                    el = await page.query_selector(ms)
                    if el:
                        msg = (await el.inner_text()).strip()
                        result["success"] = is_ok
                        result["message"] = msg
                        m = re.search(r"[₹$]\s?[\d,]+", msg)
                        if m: result["savings"] = m.group()
                        break
                except: pass

            if not result["message"]:
                result["success"] = True
                result["message"] = f"Coupon {code} applied"
            return result
        except PWTimeout: continue
    result["message"] = "Coupon input not found"
    return result

async def apply_multiple_coupons(page: Page, codes: list[str]) -> list[dict]:
    results = []
    for i, code in enumerate(codes):
        logger.info(f"Coupon {i+1}/{len(codes)}: {code}")
        r = await apply_coupon(page, code)
        r["code"] = code
        results.append(r)
        if not r["success"]:
            for clr in ['[class*="couponClear"]','[class*="coupon-remove"]',
                        'button:has-text("Remove")','button:has-text("×")']:
                try:
                    await page.click(clr, timeout=1500)
                    await asyncio.sleep(0.8); break
                except PWTimeout: pass
        else:
            await asyncio.sleep(1)
    return results

# ── CHECKOUT ──────────────────────────────────────────────────────────────────
async def proceed_to_checkout(page: Page) -> bool:
    for sel in ['button:has-text("PLACE ORDER")','button:has-text("Place Order")',
                'button:has-text("CHECKOUT")','[class*="checkout-btn"]','[class*="placeOrder"]']:
        try:
            await page.click(sel, timeout=5000)
            await asyncio.sleep(2); return True
        except PWTimeout: pass
    return False

async def select_saved_address(page: Page, idx: int = 0) -> bool:
    try:
        items = await page.query_selector_all(
            '.address-list-container [class*="address"],[class*="address-item"],'
            '[class*="savedAddress"]'
        )
        if items and idx < len(items):
            await items[idx].click(); await asyncio.sleep(1)
            for sel in ['button:has-text("DELIVER HERE")','button:has-text("Deliver Here")']:
                try:
                    await page.click(sel, timeout=3000)
                    await asyncio.sleep(1)
                except PWTimeout: pass
            return True
    except Exception as e:
        logger.error(f"address select: {e}")
    return False

async def select_cod(page: Page) -> bool:
    for sel in ['label:has-text("Cash on Delivery")','label:has-text("COD")',
                '[class*="cod"]','input[value="COD"]','input[id*="cod"]']:
        try:
            await page.click(sel, timeout=5000)
            await asyncio.sleep(1); return True
        except PWTimeout: pass
    return False

async def confirm_order(page: Page) -> dict:
    for sel in ['button:has-text("PLACE ORDER")','button:has-text("Place Order")',
                'button:has-text("Continue")','[class*="continue-cta"]']:
        try:
            await page.click(sel, timeout=5000)
            await asyncio.sleep(4)
            order_id = ""
            for id_sel in ['[class*="orderId"]','[class*="order-id"]',
                           'h4:has-text("Order")','p:has-text("Order")']:
                try:
                    el = await page.query_selector(id_sel)
                    if el: order_id = (await el.inner_text()).strip(); break
                except: pass
            return {"success": True, "order_id": order_id, "url": page.url}
        except PWTimeout: pass
    return {"success": False, "order_id": "", "url": page.url}
