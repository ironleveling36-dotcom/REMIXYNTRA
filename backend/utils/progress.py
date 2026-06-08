"""
Server-Sent Events progress broadcaster.
One SSE stream per user — order steps are pushed in real-time.
"""
import asyncio
from collections import defaultdict
from loguru import logger

# uid -> list of asyncio.Queue
_subscribers: dict[int, list[asyncio.Queue]] = defaultdict(list)


def subscribe(uid: int) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=50)
    _subscribers[uid].append(q)
    logger.debug(f"SSE subscribe uid={uid}, total={len(_subscribers[uid])}")
    return q


def unsubscribe(uid: int, q: asyncio.Queue):
    try:
        _subscribers[uid].remove(q)
    except ValueError:
        pass
    logger.debug(f"SSE unsubscribe uid={uid}")


async def push(uid: int, step: str, message: str, data: dict = None):
    """Push a progress event to all SSE listeners for this uid."""
    payload = {"step": step, "message": message, **(data or {})}
    dead = []
    for q in list(_subscribers.get(uid, [])):
        try:
            await q.put(payload)
        except asyncio.QueueFull:
            dead.append(q)
    for q in dead:
        unsubscribe(uid, q)
