"""Order history endpoint."""
from fastapi import APIRouter, Header, HTTPException
from backend.db import database as db
from backend.utils.auth import verify_init_data

router = APIRouter(prefix="/api/orders", tags=["orders"])

def _uid(init_data: str) -> int:
    user = verify_init_data(init_data)
    if not user: raise HTTPException(401, "Invalid Telegram auth")
    return int(user["id"])

@router.get("")
async def list_orders(x_init_data: str = Header(...)):
    return await db.get_orders(_uid(x_init_data))
