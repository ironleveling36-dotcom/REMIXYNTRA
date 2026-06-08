"""Database — accounts, coupons, orders, state"""
import aiosqlite, os, json, re
from loguru import logger
from cryptography.fernet import Fernet

DB_PATH    = os.getenv("DATABASE_PATH", "data/app.db")
_ENC_KEY   = os.getenv("ENCRYPTION_KEY", "")
_fernet    = Fernet(_ENC_KEY.encode()) if _ENC_KEY else None

def _enc(t: str) -> str:
    return _fernet.encrypt(t.encode()).decode() if (_fernet and t) else t

def _dec(t: str) -> str:
    if not (_fernet and t): return t
    try: return _fernet.decrypt(t.encode()).decode()
    except: return t

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_user_id   INTEGER NOT NULL,
    phone        TEXT    NOT NULL,
    nickname     TEXT,
    session_file TEXT,
    created_at   TEXT DEFAULT (datetime('now')),
    last_used    TEXT,
    UNIQUE(tg_user_id, phone)
);
CREATE TABLE IF NOT EXISTS coupons (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_user_id INTEGER NOT NULL,
    code       TEXT    NOT NULL,
    note       TEXT    DEFAULT '',
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS task_state (
    tg_user_id INTEGER PRIMARY KEY,
    state      TEXT DEFAULT 'idle',
    data       TEXT DEFAULT '{}',
    updated_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_user_id  INTEGER NOT NULL,
    phone       TEXT,
    product_url TEXT,
    size        TEXT,
    coupons     TEXT,
    status      TEXT DEFAULT 'pending',
    details     TEXT DEFAULT '{}',
    created_at  TEXT DEFAULT (datetime('now'))
);
"""

async def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()
    logger.info("DB ready")

# ── accounts ──────────────────────────────────────────────────────────────────
async def add_account(uid: int, phone: str, nickname: str = "") -> int:
    enc = _enc(phone)
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT OR IGNORE INTO accounts(tg_user_id,phone,nickname) VALUES(?,?,?)",
            (uid, enc, nickname or ("****" + phone[-4:]))
        )
        await db.commit()
        if cur.lastrowid:
            return cur.lastrowid
        async with db.execute(
            "SELECT id FROM accounts WHERE tg_user_id=? AND phone=?", (uid, enc)
        ) as c:
            row = await c.fetchone()
            return row[0] if row else 0

async def get_accounts(uid: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM accounts WHERE tg_user_id=? ORDER BY last_used DESC NULLS LAST,id DESC", (uid,)
        ) as c:
            rows = await c.fetchall()
    return [{**dict(r), "phone": _dec(r["phone"])} for r in rows]

async def get_account_by_id(uid: int, acc_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM accounts WHERE tg_user_id=? AND id=?", (uid, acc_id)
        ) as c:
            row = await c.fetchone()
    return {**dict(row), "phone": _dec(row["phone"])} if row else None

async def update_session_file(uid: int, acc_id: int, path: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE accounts SET session_file=?,last_used=datetime('now') WHERE id=? AND tg_user_id=?",
            (path, acc_id, uid)
        )
        await db.commit()

# ── coupons ───────────────────────────────────────────────────────────────────
async def add_coupon(uid: int, code: str, note: str = ""):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO coupons(tg_user_id,code,note) VALUES(?,?,?)",
            (uid, code.strip().upper(), note)
        )
        await db.commit()

async def get_coupons(uid: int) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM coupons WHERE tg_user_id=? ORDER BY id DESC", (uid,)
        ) as c:
            rows = await c.fetchall()
    return [dict(r) for r in rows]

async def delete_coupon(uid: int, cid: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM coupons WHERE id=? AND tg_user_id=?", (cid, uid))
        await db.commit()

# ── task state ────────────────────────────────────────────────────────────────
async def get_state(uid: int) -> tuple[str, dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT state,data FROM task_state WHERE tg_user_id=?", (uid,)) as c:
            row = await c.fetchone()
    return (row["state"], json.loads(row["data"])) if row else ("idle", {})

async def set_state(uid: int, state: str, data: dict = None):
    d = json.dumps(data or {})
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO task_state(tg_user_id,state,data,updated_at) VALUES(?,?,?,datetime('now')) "
            "ON CONFLICT(tg_user_id) DO UPDATE SET state=excluded.state,data=excluded.data,updated_at=excluded.updated_at",
            (uid, state, d)
        )
        await db.commit()

async def clear_state(uid: int):
    await set_state(uid, "idle", {})

# ── orders ────────────────────────────────────────────────────────────────────
async def log_order(uid: int, phone: str, url: str, size: str,
                    coupons: str, status: str, details: dict):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO orders(tg_user_id,phone,product_url,size,coupons,status,details) VALUES(?,?,?,?,?,?,?)",
            (uid, phone, url, size, coupons, status, json.dumps(details))
        )
        await db.commit()

async def get_orders(uid: int, limit: int = 20) -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM orders WHERE tg_user_id=? ORDER BY id DESC LIMIT ?", (uid, limit)
        ) as c:
            rows = await c.fetchall()
    return [dict(r) for r in rows]
