"""Per-account Playwright browser with persistent session storage."""
import os, json, asyncio
from loguru import logger
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

SESSIONS_DIR = os.getenv("SESSIONS_DIR", "data/sessions")

def _session_path(phone: str) -> str:
    safe = phone.replace("+","").replace(" ","")
    return os.path.join(SESSIONS_DIR, f"{safe}.json")

class MyntraBrowser:
    def __init__(self, phone: str, headless: bool = True):
        self.phone = phone
        self.headless = headless
        self._pw = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self.page: Page | None = None

    async def start(self):
        os.makedirs(SESSIONS_DIR, exist_ok=True)
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(
            headless=self.headless,
            args=["--no-sandbox","--disable-blink-features=AutomationControlled",
                  "--disable-dev-shm-usage"]
        )
        sp = _session_path(self.phone)
        storage = None
        if os.path.exists(sp):
            with open(sp) as f:
                s = json.load(f)
            if s.get("cookies"):
                storage = s
            logger.info(f"Loaded session: {self.phone}")

        self._context = await self._browser.new_context(
            storage_state=storage,
            user_agent=("Mozilla/5.0 (Linux; Android 13; Pixel 7) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/121.0.0.0 Mobile Safari/537.36"),
            viewport={"width": 390, "height": 844},
            device_scale_factor=3, is_mobile=True, has_touch=True,
            locale="en-IN", timezone_id="Asia/Kolkata"
        )
        await self._context.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
        )
        self.page = await self._context.new_page()
        logger.info(f"Browser ready: {self.phone}")

    async def save_session(self) -> str:
        if self._context:
            sp = _session_path(self.phone)
            await self._context.storage_state(path=sp)
            return sp
        return ""

    async def stop(self):
        try:
            if self._context: await self.save_session()
            if self._browser: await self._browser.close()
            if self._pw:      await self._pw.stop()
        except Exception as e:
            logger.warning(f"Browser stop error: {e}")

    async def screenshot_b64(self) -> str:
        if self.page:
            import base64
            data = await self.page.screenshot(type="jpeg", quality=65, full_page=False)
            return base64.b64encode(data).decode()
        return ""

    def session_exists(self) -> bool:
        return os.path.exists(_session_path(self.phone))
