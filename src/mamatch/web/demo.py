"""Passcode gate and health checks for an isolated fictional-data demo.

Disabled by default. Public pages (listings, sell page, fees, teaser and document demos) and the public
sell, enquiry and report forms open without the passcode. The introduction and services pages are also
open to search engines; without the passcode, / goes to the introduction page. Signing in, registering,
invitations, /internal and every other form still need it, because the shared demo sign-ins use a
password that is in the public repository. The normal role, object and workflow permissions still apply after it. No real data should
be used in demo mode.
"""

import hashlib
import hmac
import re
import time
from urllib.parse import quote
from xml.etree import ElementTree

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import config
from .common import get_lang, get_session, render, require

router = APIRouter()
COOKIE = "mm_demo_access"
MARKETING_PATHS = ("/introduction", "/services")
CRAWL_FILES = ("/robots.txt", "/sitemap.xml")


def _signature(expires: int) -> str:
    return hmac.new(config.DEMO_ACCESS_KEY.encode(), f"mamatch-demo:{expires}".encode(), hashlib.sha256).hexdigest()


def valid_cookie(value: str | None, now: int | None = None) -> bool:
    if not value or not config.DEMO_ACCESS_KEY:
        return False
    expiry, separator, signature = value.partition(".")
    if not separator or not expiry.isdigit():
        return False
    expires = int(expiry)
    return expires > (now or int(time.time())) and hmac.compare_digest(signature, _signature(expires))


def visitor_code() -> str:
    """A shareable invitation cannot be used to sign a staff session."""
    return hmac.new(config.DEMO_ACCESS_KEY.encode(), b"easydeal-owner-preview-v1", hashlib.sha256).hexdigest()[:32]


def safe_next(value: str) -> str:
    return value if value.startswith("/") and not value.startswith("//") and len(value) <= 500 else "/"


class DemoAccess:
    """Require a short-lived signed demo cookie; LanguageEditions runs outside this middleware."""

    OPEN_PATHS = {"/demo-access", "/health/live", "/health/ready"}
    # Pages that lead to an account always need the passcode, even to view.
    GATED_PREFIXES = ("/login", "/register", "/invite", "/internal")
    # Public text forms anyone may send without an account (no uploads).
    OPEN_POSTS = re.compile(r"^/(sell|opportunities/\d+/(inquiry|report))/?$")

    @classmethod
    def is_open(cls, method: str, path: str) -> bool:
        if path in cls.OPEN_PATHS or path.startswith("/static/"):
            return True
        if any(path == p or path.startswith(p + "/") for p in cls.GATED_PREFIXES):
            return False
        if method in ("GET", "HEAD"):
            return True
        return method == "POST" and bool(cls.OPEN_POSTS.match(path))

    def __init__(self, app):
        self.app = app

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
        if path == "/visitor-preview" and request.method == "POST":
            await self.app(scope, receive, send_noindex)
            return
        if path == "/" and request.method in {"GET", "HEAD"} and not valid_cookie(request.cookies.get(COOKIE)):
            response = RedirectResponse(f"/{get_lang(request)}/introduction", status_code=302,
                                        headers={"Cache-Control": "no-store", "Vary": "Cookie, Accept-Language"})
            await response(scope, receive, send)
            return
        if self.is_open(scope["method"], path) or valid_cookie(request.cookies.get(COOKIE)):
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
    lines = ["User-agent: *", "Disallow: /"]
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
    return render(request, "pilot.html", preview=False, entry_error=False)


@router.api_route("/services", methods=["GET", "HEAD"], response_class=HTMLResponse)
def services(request: Request):
    if not config.DEMO_MODE:
        raise HTTPException(404)
    return render(request, "services.html")


@router.post("/visitor-preview", response_class=HTMLResponse)
def visitor_preview(request: Request, invitation: str = Form("")):
    if not config.DEMO_MODE or not config.DEMO_ACCESS_KEY:
        raise HTTPException(404)
    accepted = hmac.compare_digest(invitation.strip().encode(), visitor_code().encode())
    response = render(request, "pilot.html", preview=accepted, entry_error=not accepted)
    response.status_code = 200 if accepted else 403
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/internal/visitor-invitation", response_class=HTMLResponse)
def staff_invitation(request: Request, user=Depends(require("deal_manager"))):
    if not config.DEMO_MODE or not config.DEMO_ACCESS_KEY:
        raise HTTPException(404)
    response = render(request, "visitor_invitation.html", user, portal="internal", invitation=visitor_code())
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/demo-access", response_class=HTMLResponse)
def demo_access_page(request: Request, next: str = ""):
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
