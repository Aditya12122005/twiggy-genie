import asyncio
import hashlib
import json
import os
import secrets
import time
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from google.auth import exceptions as google_errors
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field

import gateway
from commerce import (
    Profile,
    Rule,
    allergy_names,
    centers,
    db,
    digest,
    init,
    integrity_errors,
    lookup,
    save,
    user,
)
from genie import respond
from invoice import render_invoice
from tools import mcp

transport = mcp.streamable_http_app()


@asynccontextmanager
async def life(app):
    init()
    async with mcp.session_manager.run():
        yield


app = FastAPI(lifespan=life)
app.add_api_route(
    "/api/orders/{order_id}/test-checkout", gateway.checkout, methods=["POST"]
)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Never echo a password, bearer, or other submitted value in validation errors.
    return JSONResponse(
        {
            "detail": [
                {
                    "loc": e["loc"],
                    "msg": e["msg"]
                    if e["loc"][-1:] != ("password",)
                    else "Password must be 10–256 characters.",
                }
                for e in exc.errors()
            ]
        },
        422,
    )


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=10, max_length=256)


class Registration(Credentials):
    profile: Profile | None = None


def password_hash(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt.encode(), n=2**15, r=8, p=3, maxmem=128 * 1024**2
    ).hex()


def session(c, u):
    token = secrets.token_urlsafe(32)
    c.execute(
        "insert into sessions values(?,?,?)", (digest(token), u, time.time() + 86400)
    )
    return {"token": token}


@app.post("/api/eval/token")
def evaluate(profile: Profile):
    with db() as c:
        return session(
            c,
            c.execute(
                "insert into users(profile) values(?) returning id",
                (profile.model_dump_json(),),
            ).fetchone()["id"],
        )


@app.post("/api/signup")
def signup(data: Registration):
    if data.profile and (error := data.profile.delivery_error()):
        raise HTTPException(422, error)
    profile = data.profile or Profile(city="Bengaluru", diet="veg", budget=500)
    salt = secrets.token_hex(16)
    encoded = salt + ":" + password_hash(data.password, salt)
    try:
        with db() as c:
            return session(
                c,
                c.execute(
                    "insert into users(profile,email,password) values(?,?,?) returning id",
                    (profile.model_dump_json(), data.email.lower(), encoded),
                ).fetchone()["id"],
            )
    except integrity_errors:
        raise HTTPException(409, "Email already registered.")


@app.post("/api/login")
def login(data: Credentials):
    with db() as c:
        r = c.execute(
            "select * from users where email=?", (data.email.lower(),)
        ).fetchone()
    salt, expected = r["password"].split(":") if r and r["password"] else ("0" * 32, "")
    if not secrets.compare_digest(password_hash(data.password, salt), expected):
        raise HTTPException(401, "Invalid credentials.")
    with db() as c:
        return session(c, r["id"])


def google_client():
    client = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client:
        raise HTTPException(503, "Google sign-in is not configured.")
    return client


@app.post("/api/google/nonce")
def challenge():
    google_client()
    nonce = secrets.token_urlsafe(32)
    with db() as c:
        c.execute("delete from google_nonces where expires<=?", (time.time(),))
        c.execute(
            "insert into google_nonces values(?,?)", (digest(nonce), time.time() + 600)
        )
    return {"nonce": nonce}


class GoogleLogin(BaseModel):
    credential: str = Field(min_length=32, max_length=8192)


def google_identity(data):
    audience = google_client()
    try:
        transport = GoogleRequest()
        claims = id_token.verify_oauth2_token(
            data.credential,
            lambda url, **kw: transport(url, timeout=8, **kw),
            audience=audience,
        )
    except google_errors.TransportError:
        raise HTTPException(503, "Google verification unavailable. Try again.")
    except (ValueError, TypeError, KeyError, google_errors.GoogleAuthError):
        raise HTTPException(401, "Google credential is invalid or expired.")
    if (
        claims.get("email_verified") is not True
        or not claims.get("email")
        or not claims.get("sub")
        or not claims.get("nonce")
    ):
        raise HTTPException(401, "A verified Google account is required.")
    with db() as c:
        used = c.execute(
            "delete from google_nonces where challenge=? and expires>? returning challenge",
            (digest(claims["nonce"]), time.time()),
        ).fetchone()
        if not used:
            raise HTTPException(401, "Google sign-in expired. Try again.")
    return claims["sub"], claims["email"].lower()


@app.post("/api/google/login")
def google_login(data: GoogleLogin):
    subject, email = google_identity(data)
    try:
        with db() as c:
            existing = c.execute(
                "select uid from google_accounts where subject=?", (subject,)
            ).fetchone()
            if existing:
                return session(c, existing["uid"])
            profile = Profile(city="Bengaluru", diet="veg", budget=500)
            uid = c.execute(
                "insert into users(profile,email) values(?,?) returning id",
                (profile.model_dump_json(), email),
            ).fetchone()["id"]
            c.execute("insert into google_accounts values(?,?)", (subject, uid))
            return session(c, uid)
    except integrity_errors:
        raise HTTPException(
            409,
            "Email already registered. Sign in with your password and link Google in Account.",
        )


@app.post("/api/google/link")
def google_link(request: Request, data: GoogleLogin):
    subject, email = google_identity(data)
    uid = request.state.uid
    try:
        with db() as c:
            row, _, _ = user(c, uid)
            if not row["password"] or row["email"] != email:
                raise HTTPException(
                    403, "Choose the Google account matching your Twiggy email."
                )
            c.execute("insert into google_accounts values(?,?)", (subject, uid))
    except integrity_errors:
        raise HTTPException(409, "This Google account is already linked.")
    return {"linked": True}


@app.middleware("http")
async def auth(request: Request, call_next):
    path = request.url.path
    if (path.startswith(("/api/", "/mcp"))) and path not in [
        "/api/login",
        "/api/google/nonce",
        "/api/google/login",
        "/api/signup",
        "/api/eval/token",
        "/api/options",
    ]:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        with db() as c:
            r = c.execute(
                "select uid from sessions where token=? and expires>?",
                (digest(token), time.time()),
            ).fetchone()
        if scheme.lower() != "bearer" or not r:
            return JSONResponse(
                {"detail": "Bearer token required"},
                401,
                headers={"WWW-Authenticate": "Bearer"},
            )
        request.state.uid = r["uid"]
    response = await call_next(request)
    if path.startswith(("/api/", "/mcp")):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.get("/api/options")
def options():
    return {
        "cities": list(centers),
        "allergens": sorted(allergy_names),
        "centers": centers,
        "razorpayTest": gateway.configured(),
        "googleClient": os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        "mapsKey": os.getenv("GOOGLE_MAPS_BROWSER_KEY", "").strip(),
    }


@app.post("/api/logout")
def logout(request: Request):
    with db() as c:
        c.execute(
            "update users set confirmation=NULL,stage=0 where id=?",
            (request.state.uid,),
        )
        c.execute(
            "delete from sessions where token=?",
            (digest(request.headers["authorization"].split(" ", 1)[1]),),
        )
    return {"ok": True}


@app.get("/api/account")
def account(request: Request):
    with db() as c:
        row, p, _ = user(c, request.state.uid)
        if row["email"] is None:
            raise HTTPException(401, "Please sign in to a Twiggy account.")
        linked = c.execute(
            "select uid from google_accounts where uid=?", (request.state.uid,)
        ).fetchone()
        return {
            "profile": p,
            "needs_address": bool(p.delivery_error()),
            "linked": bool(linked),
        }


@app.get("/api/profile")
def profile(request: Request):
    with db() as c:
        return user(c, request.state.uid)[1]


@app.put("/api/profile")
def edit(request: Request, p: Profile):
    with db() as c:
        u = request.state.uid
        row, _, _ = user(c, u)
        if row["email"] is not None and (error := p.delivery_error()):
            raise HTTPException(422, error)
        c.execute("update users set profile=? where id=?", (p.model_dump_json(), u))
        save(c, u, {})
    return p


@asynccontextmanager
async def client(request):
    # Loop back through ASGI, preserving bearer auth and the full MCP wire protocol.
    async with (
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            headers={"Authorization": request.headers["authorization"]},
        ) as http,
        streamable_http_client("http://localhost/mcp", http_client=http) as (
            read,
            write,
            _,
        ),
        ClientSession(read, write) as s,
    ):
        await s.initialize()
        yield s


async def invoke(s, name, args):
    result = await s.call_tool(name, args)
    if result.isError:
        raise Rule(result.content[0].text.split(": ", 1)[-1])
    return result.structuredContent


@app.post("/api/tools/{name}")
async def commerce(request: Request, name: str, args: dict):
    async with client(request) as s:
        try:
            return await invoke(s, name, args)
        except Rule as e:
            return JSONResponse({"detail": str(e)}, 400)


@app.get("/api/orders/{order_id}/invoice")
def invoice(request: Request, order_id: str):
    with db() as c:
        try:
            order = lookup(c, request.state.uid, order_id)
        except Rule:
            raise HTTPException(404, "Order not found.")
    if order.payment_status != "PAID":
        raise HTTPException(
            409, "An invoice is available only for a paid, active order."
        )
    return Response(
        content=render_invoice(order),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="Twiggy-{order.order_id}.pdf"'
        },
    )


class Turn(BaseModel):
    payment_method: Literal["COD", "UPI_DEMO", "RAZORPAY_TEST"] = "COD"
    message: str = Field(min_length=1, max_length=600)
    confirmation_id: str | None = None


@app.post("/api/chat")
async def chat(request: Request, turn: Turn):
    async def stream():
        q = asyncio.Queue()

        async def run():
            try:
                async with client(request) as s:

                    async def call(name, **args):
                        await q.put(
                            {
                                "tool": name,
                                "args": {
                                    k: v
                                    for k, v in args.items()
                                    if k != "confirmation_id"
                                },
                            }
                        )
                        started = time.perf_counter()
                        try:
                            data = await invoke(s, name, args)
                        except Rule:
                            await q.put(
                                {
                                    "outcome": "Blocked",
                                    "ms": round(
                                        (time.perf_counter() - started) * 1000, 1
                                    ),
                                }
                            )
                            raise
                        label = "Completed"
                        if name == "search_restaurants":
                            label = f"{len(data['restaurants'])} matches"
                        elif name == "get_menu":
                            label = f"{len(data['dishes'])} eligible dishes"
                        elif name == "place_order":
                            label = (
                                "Second approval needed"
                                if data.get("second_confirmation_id")
                                else "Placed"
                            )
                        elif name == "preview_order":
                            label = "Ready for approval"
                        elif name in ("view_cart", "add_to_cart"):
                            label = f"Cart ₹{data['total']}"
                        await q.put(
                            {
                                "outcome": label,
                                "ms": round((time.perf_counter() - started) * 1000, 1),
                            }
                        )
                        return data

                    try:
                        reply = await respond(
                            turn.message,
                            turn.confirmation_id,
                            call,
                            request.state.uid,
                            turn.payment_method,
                        )
                    except Rule as e:
                        reply = {"kind": "refuse", "text": str(e)}
                    for word in reply.pop("text").split(" "):
                        await q.put({"delta": word + " "})
                        await asyncio.sleep(0)
                    await q.put(reply)
            except Exception:
                import logging

                logging.getLogger(__name__).exception("Chat interrupted")
                await q.put(
                    {
                        "kind": "error",
                        "delta": "Connection interrupted. Check your cart and orders before retrying.",
                    }
                )
            finally:
                await q.put(None)

        task = asyncio.create_task(run())
        try:
            while (event := await q.get()) is not None:
                yield json.dumps(event) + "\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        stream(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )


@app.get("/api/events/{order_id}")
async def events(request: Request, order_id: str):
    u = request.state.uid
    try:
        with db() as c:
            lookup(c, u, order_id)
    except Rule:
        raise HTTPException(404, "Unknown order")

    async def changes():
        prev = None
        until = time.monotonic() + 24
        while time.monotonic() < until:
            with db() as c:
                state = lookup(c, u, order_id).status
            if state != prev:
                yield "data: " + state + "\n\n"
            else:
                yield ": heartbeat\n\n"
            if state in ["CANCELLED", "DELIVERED"]:
                break
            prev = state
            await asyncio.sleep(2)

    return StreamingResponse(
        changes(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


@app.get("/")
def index():
    return FileResponse("web/index.html")


app.mount("/web", StaticFiles(directory="web"))
app.mount("/", transport)
