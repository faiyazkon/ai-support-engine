"""The web chat page and the address it talks to.

    GET  /          the chat page (app/web/index.html)
    POST /web/chat  one message from the page. Needs no API key, because the page is public.

Why no API key here: anything written in a web page can be read by every visitor, so a key in the page
would not be a secret. The Telegram bot (a server) uses POST /message with the key. The browser uses this
address, which has no key but has other protections:
  - the person is identified by a random session cookie, and then goes through the same Layers 2 to 10
  - one network address may only send WEB_IP_PER_MINUTE messages a minute, so making new sessions does not help
  - the shop-wide daily cap (Layer 3) still stops the bill from growing
"""
import re
import secrets
import time
from collections import deque
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Request, Response
from fastapi.responses import FileResponse

from app import pipeline
from app.api.schemas import IncomingMessage, Reply, WebMessage
from app.core.config import get_settings
from app.layers.replies import fixed_reply

router = APIRouter()

PAGE = Path(__file__).resolve().parent.parent / "web" / "index.html"
COOKIE_NAME = "session_id"
COOKIE_MAX_AGE = 30 * 24 * 60 * 60  # 30 days
SESSION_PATTERN = re.compile(r"^[0-9a-f]{32}$")


class IpLimiter:
    """Counts messages per network address over the last 60 seconds. Kept in memory."""

    def __init__(self, per_minute: int, clock=time.time):
        self.per_minute = per_minute
        self.clock = clock
        self.recent = {}

    def allow(self, ip: str) -> bool:
        now = self.clock()
        if len(self.recent) > 5000:  # keep memory from growing forever
            self.recent = {}

        window = self.recent.setdefault(ip, deque())
        while len(window) > 0 and window[0] <= now - 60:
            window.popleft()
        window.append(now)
        return len(window) <= self.per_minute


@lru_cache
def get_ip_limiter() -> IpLimiter:
    return IpLimiter(get_settings().web_ip_per_minute)


def get_session_id(request: Request) -> tuple:
    """(session id, is_new). A cookie that doesn't look right is ignored and replaced."""
    cookie = request.cookies.get(COOKIE_NAME, "")
    if SESSION_PATTERN.match(cookie):
        return cookie, False
    return secrets.token_hex(16), True


@router.get("/", include_in_schema=False)
async def chat_page() -> FileResponse:
    return FileResponse(PAGE, media_type="text/html")


@router.post("/web/chat", response_model=Reply)
async def web_chat(body: WebMessage, request: Request, response: Response) -> Reply:
    session_id, is_new = get_session_id(request)
    if is_new:
        response.set_cookie(COOKIE_NAME, session_id, max_age=COOKIE_MAX_AGE, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https")

    ip = "unknown"
    if request.client is not None:
        ip = request.client.host
    if not get_ip_limiter().allow(ip):
        return fixed_reply("rate", get_settings().max_message_chars)

    message = IncomingMessage(channel="web", user_id=session_id, text=body.text)
    return await pipeline.handle(message)
