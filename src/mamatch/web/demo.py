"""Passcode gate and health checks for an isolated fictional-data demo.

Disabled by default. Without the passcode, visitors see only the introduction and the illustrated
services guide (both open to search engines), the crawl files and static assets; / takes them to the
introduction. Every other page and form, including the homepage, listings and sign-in, asks for the
passcode first. After it, the whole site is open and Sign in offers one-click demo roles. The normal
role, object and workflow permissions still apply. No real data should be used in demo mode.
"""

import hashlib
import hmac
import time
from time import monotonic
from urllib.parse import quote
from xml.etree import ElementTree

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import config
from .common import get_lang, get_session, render

router = APIRouter()
COOKIE = "mm_demo_access"
MARKETING_PATHS = ("/introduction", "/services")
CRAWL_FILES = ("/robots.txt", "/sitemap.xml")


def _signature(expires: int) -> str:
    key = config.DEMO_COOKIE_KEY or config.DEMO_ACCESS_KEY
    message = f"mamatch-demo:{expires}"
    if config.DEMO_COOKIE_KEY:
        # Make a passcode rotation expire any earlier gate cookies.
        message += f":{config.DEMO_ACCESS_KEY}"
    return hmac.new(key.encode(), message.encode(), hashlib.sha256).hexdigest()


def valid_cookie(value: str | None, now: int | None = None) -> bool:
    if not value or not config.DEMO_ACCESS_KEY:
        return False
    expiry, separator, signature = value.partition(".")
    if not separator or not expiry.isdigit():
        return False
    expires = int(expiry)
    return expires > (now or int(time.time())) and hmac.compare_digest(signature, _signature(expires))


def safe_next(value: str) -> str:
    return value if value.startswith("/") and not value.startswith("//") and len(value) <= 500 else "/"


class DemoAccess:
    """Require a short-lived signed demo cookie; LanguageEditions runs outside this middleware."""

    OPEN_PATHS = {"/demo-access", "/health/live", "/health/ready"}

    @classmethod
    def is_open(cls, method: str, path: str) -> bool:
        return path in cls.OPEN_PATHS or path.startswith("/static/")

    def __init__(self, app):
        self.app = app
        self.code_window = -1
        self.code_attempts: dict[str, int] = {}

    def allow_code_attempt(self, request: Request) -> bool:
        window = int(monotonic()) // 60
        if window != self.code_window:
            self.code_window = window
            self.code_attempts.clear()
        peer = request.client.host if request.client else "unknown"
        if peer not in self.code_attempts and len(self.code_attempts) >= 4096:
            return False
        attempts = self.code_attempts.get(peer, 0)
        if attempts >= 8:
            return False
        self.code_attempts[peer] = attempts + 1
        return True

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not config.DEMO_MODE:
            await self.app(scope, receive, send)
            return

        async def send_noindex(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message["headers"] if k.lower() != b"x-robots-tag"]
                headers.append((b"x-robots-tag", b"noindex, nofollow, noarchive"))
                message = {**message, "headers": headers}
            await send(message)

        path = scope["path"]
        request = Request(scope)
        if path in MARKETING_PATHS + CRAWL_FILES and request.method in {"GET", "HEAD"}:
            await self.app(scope, receive, send)
            return
        has_code = valid_cookie(request.cookies.get(COOKIE))
        if path == "/" and request.method in {"GET", "HEAD"} and not has_code:
            response = RedirectResponse(f"/{get_lang(request)}/introduction", status_code=302,
                                        headers={"Cache-Control": "no-store", "Vary": "Cookie, Accept-Language"})
            await response(scope, receive, send)
            return
        if (path == "/demo-access" and request.method == "POST" and not has_code
                and config.short_demo_code() and not self.allow_code_attempt(request)):
            response = PlainTextResponse(
                ("尝试次数过多，请稍后重试。" if get_lang(request) == "zh"
                 else "Too many attempts. Please try again shortly."),
                status_code=429, headers={"Retry-After": "60", "Cache-Control": "no-store"},
            )
            await response(scope, receive, send_noindex)
            return
        if self.is_open(scope["method"], path) or has_code:
            await self.app(scope, receive, send_noindex)
            return
        query = scope.get("query_string", b"").decode()
        destination = path + (f"?{query}" if query else "")
        response = RedirectResponse(f"/demo-access?next={quote(destination, safe='')}", status_code=303)
        await response(scope, receive, send_noindex)


def _marketing_urls():
    base = (config.PUBLIC_BASE_URL or "https://easydeal.com.cn").rstrip("/")
    return [f"{base}/{lang}{path}" for lang in ("zh", "en") for path in MARKETING_PATHS]


@router.api_route("/robots.txt", methods=["GET", "HEAD"], response_class=PlainTextResponse)
def robots():
    if not config.DEMO_MODE:
        raise HTTPException(404)
    # Allow the bare homepage: without a code it only redirects to /<lang>/introduction.
    lines = ["User-agent: *", "Disallow: /", "Allow: /$"]
    lines.extend(f"Allow: /{lang}{path}$" for lang in ("zh", "en") for path in MARKETING_PATHS)
    base = (config.PUBLIC_BASE_URL or "https://easydeal.com.cn").rstrip("/")
    lines.extend(["Allow: /static/", "Allow: /sitemap.xml$", f"Sitemap: {base}/sitemap.xml"])
    return PlainTextResponse("\n".join(lines) + "\n")


@router.api_route("/sitemap.xml", methods=["GET", "HEAD"])
def sitemap():
    if not config.DEMO_MODE:
        raise HTTPException(404)
    root = ElementTree.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for url in _marketing_urls():
        entry = ElementTree.SubElement(root, "url")
        ElementTree.SubElement(entry, "loc").text = url
    return Response(ElementTree.tostring(root, encoding="utf-8", xml_declaration=True),
                    media_type="application/xml")


@router.api_route("/introduction", methods=["GET", "HEAD"], response_class=HTMLResponse)
def introduction(request: Request):
    if not config.DEMO_MODE:
        raise HTTPException(404)
    return render(request, "pilot.html")


@router.api_route("/services", methods=["GET", "HEAD"], response_class=HTMLResponse)
def services(request: Request):
    if not config.DEMO_MODE:
        raise HTTPException(404)
    return render(request, "services.html")


@router.get("/demo-access", response_class=HTMLResponse)
def demo_access_page(request: Request, next: str = ""):
    if valid_cookie(request.cookies.get(COOKIE)):  # already entered the code: go straight on
        return RedirectResponse(safe_next(next), status_code=303)
    response = render(request, "demo_access.html", None, portal="public", next=safe_next(next))
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post("/demo-access")
def demo_access_submit(request: Request, access_key: str = Form(""), next: str = Form("")):
    # Passcodes are often pasted from a note or DEMO_LOGIN.txt; ignore stray spaces and line breaks around them.
    expected = (config.DEMO_ACCESS_KEY or "").strip()
    if not expected or not hmac.compare_digest(access_key.strip().encode(), expected.encode()):
        response = render(request, "demo_access.html", None, portal="public", next=safe_next(next),
                          msg="访问密码不正确 Incorrect demo passcode.")
        response.headers["Cache-Control"] = "no-store"
        return response
    expires = int(time.time()) + config.DEMO_ACCESS_HOURS * 3600
    response = RedirectResponse(safe_next(next), status_code=303)
    response.set_cookie(COOKIE, f"{expires}.{_signature(expires)}", max_age=config.DEMO_ACCESS_HOURS * 3600,
                        httponly=True, samesite="lax", secure=request.url.scheme == "https" or config.SECURE_COOKIES,
                        path="/")
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/health/live")
def live():
    return JSONResponse({"status": "ok"})


@router.get("/health/ready")
def ready(s: Session = Depends(get_session)):
    try:
        s.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return JSONResponse({"status": "ready"})
