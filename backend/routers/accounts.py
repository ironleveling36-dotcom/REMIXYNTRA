"""Account management endpoints."""
from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from backend.db import database as db
from backend.utils.auth import verify_init_data

router = APIRouter(prefix="/api/accounts", tags=["accounts"])

def _uid(init_data: str) -> int:
    user = verify_init_data(init_data)
    if not user:
        raise HTTPException(401, "Invalid Telegram auth")
    return int(user["id"])


@router.get("")
async def list_accounts(x_init_data: str = Header(...)):
    uid = _uid(x_init_data)
    return await db.get_accounts(uid)


class AddAccountReq(BaseModel):
    phone: str
    nickname: str = ""

@router.post("")
async def add_account(body: AddAccountReq, x_init_data: str = Header(...)):
    uid = _uid(x_init_data)
    acc_id = await db.add_account(uid, body.phone, body.nickname)
    return {"id": acc_id, "phone": body.phone, "nickname": body.nickname}


@router.delete("/{acc_id}")
async def delete_account(acc_id: int, x_init_data: str = Header(...)):
    uid = _uid(x_init_data)
    async with __import__("aiosqlite").connect(db.DB_PATH) as conn:
        await conn.execute(
            "DELETE FROM accounts WHERE id=? AND tg_user_id=?", (acc_id, uid)
        )
        await conn.commit()
    return {"ok": True}
