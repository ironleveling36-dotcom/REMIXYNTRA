"""Coupon CRUD endpoints."""
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from backend.db import database as db
from backend.utils.auth import verify_init_data

router = APIRouter(prefix="/api/coupons", tags=["coupons"])

def _uid(init_data: str) -> int:
    user = verify_init_data(init_data)
    if not user: raise HTTPException(401, "Invalid Telegram auth")
    return int(user["id"])


@router.get("")
async def list_coupons(x_init_data: str = Header(...)):
    return await db.get_coupons(_uid(x_init_data))


class AddCouponReq(BaseModel):
    code: str
    note: str = ""

@router.post("")
async def add_coupon(body: AddCouponReq, x_init_data: str = Header(...)):
    uid = _uid(x_init_data)
    await db.add_coupon(uid, body.code, body.note)
    coupons = await db.get_coupons(uid)
    return coupons[0] if coupons else {}


@router.delete("/{coupon_id}")
async def delete_coupon(coupon_id: int, x_init_data: str = Header(...)):
    await db.delete_coupon(_uid(x_init_data), coupon_id)
    return {"ok": True}
