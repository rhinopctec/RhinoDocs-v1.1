"""RhinoDocs - IT documentation platform API + web UI."""
import base64
import json
import os
import re
import secrets
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, func, or_, select

from . import alerts, checklists, connectors, integrations, language, paperwork, portal, projects, sso, sync, totp
from .alerts import expirations
from .core import (APP_NAME, COOKIE_SECURE, FILES_DIR, MAX_UPLOAD_MB, STALE_DOC_DAYS, ApiKey, Attachment,
                   Audit, Base, BrandedDocument, Checklist, ChecklistTask, ClientAccess, Connection, Document, DocumentVersion, ExternalLink,
                   Organization, Password, Project, ProjectTask, Record, RecordType, Relation, SessionLocal, SessionToken,
                   SharedDocument, SsoIdentity, Ticket, User, UserTotp, check_pw, decrypt,
                   encrypt, engine, get_setting, hash_pw, new_session_token, put_setting,
                   session_expiry, sha, utcnow)
from .seed import BUILTIN_TYPES

VERSION = "1.8.0"
STATIC = os.path.join(os.path.dirname(__file__), "static")
app = FastAPI(title="RhinoDocs API", version=VERSION, docs_url="/api/docs", redoc_url=None)


# --------------------------------------------------------------------------- startup
@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)
    os.makedirs(FILES_DIR, exist_ok=True)
    with SessionLocal() as db:
        for t in BUILTIN_TYPES:
            rt = db.scalar(select(RecordType).where(RecordType.slug == t["slug"]))
            if not rt:
                db.add(RecordType(builtin=True, **t))
            elif rt.builtin:
                rt.fields, rt.name, rt.icon, rt.sort = t["fields"], t["name"], t["icon"], t["sort"]
        db.commit()
        # Optional bootstrap admin from env (only when no users exist)
        email, pw = os.getenv("RHINODOCS_ADMIN_EMAIL"), os.getenv("RHINODOCS_ADMIN_PASSWORD")
        if email and pw and not db.scalar(select(func.count(User.id))):
            db.add(User(email=email.lower(), name="Administrator", pw_hash=hash_pw(pw), role="admin"))
            db.commit()
    sync.start_scheduler()


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"  # keep a copy, but ask whether it changed before using it
    if not request.url.path.startswith("/api/docs"):
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; frame-ancestors 'none'")
    return resp


# --------------------------------------------------------------------------- deps
STAFF = ("admin", "editor", "viewer")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def client_ip(request: Request) -> str:
    return (request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "").split(",")[0]
            or (request.client.host if request.client else ""))


def signed_in(request: Request, db=Depends(get_db)) -> User:
    """Anyone with a valid session, clients included. Use only for a person's own account and the portal."""
    # API key (integrations / scripts)
    key = request.headers.get("x-api-key") or ""
    auth = request.headers.get("authorization", "")
    if not key and auth.lower().startswith("bearer rd_"):
        key = auth[7:]
    if key:
        ak = db.scalar(select(ApiKey).where(ApiKey.key_hash == sha(key)))
        if ak:
            u = db.get(User, ak.user_id)
            if u and u.active:
                ak.last_used = utcnow()
                db.commit()
                return u
        raise HTTPException(401, "Invalid API key")
    # Browser session
    tok = request.cookies.get("rd_session")
    if tok:
        s = db.get(SessionToken, sha(tok))
        if s and s.expires > utcnow():
            u = db.get(User, s.user_id)
            if u and u.active:
                if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-rhinodocs") != "1":
                    raise HTTPException(403, "Missing CSRF header")
                return u
    raise HTTPException(401, "Not authenticated")


def current_user(u: User = Depends(signed_in)) -> User:
    """Staff only. Everything uses this, so a client is refused unless an endpoint was written for the portal."""
    if u.role not in STAFF:
        raise HTTPException(403, "Not available in the client portal")
    return u


def editor(u: User = Depends(current_user)) -> User:
    if u.role not in ("admin", "editor"):
        raise HTTPException(403, "Editor role required")
    return u


def admin(u: User = Depends(current_user)) -> User:
    if u.role != "admin":
        raise HTTPException(403, "Admin role required")
    return u


def audit(db, request, user, action, kind="", obj_id=None, org_id=None, detail=""):
    db.add(Audit(user=getattr(user, "email", str(user or "")), action=action, kind=kind, obj_id=obj_id,
                 org_id=org_id, detail=detail[:500], ip=client_ip(request) if request else ""))


def iso(d):
    return d.isoformat() + "Z" if isinstance(d, datetime) else d


def get_or_404(db, model, obj_id):
    obj = db.get(model, obj_id)
    if not obj:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


# --------------------------------------------------------------------------- auth
_failed: dict[str, list[float]] = defaultdict(list)


def _check_lockout(key: str):
    now = time.time()
    _failed[key] = [t for t in _failed[key] if now - t < 900]
    if len(_failed[key]) >= 8:
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")


class LoginIn(BaseModel):
    email: str
    password: str
    code: str = ""  # authenticator or recovery code, when the account uses one


class SetupIn(BaseModel):
    email: str
    name: str = "Administrator"
    password: str = Field(min_length=10)


def _start_session(db, user, response: Response):
    tok = new_session_token()
    db.add(SessionToken(token_hash=sha(tok), user_id=user.id, expires=session_expiry()))
    user.last_login = utcnow()
    db.commit()
    response.set_cookie("rd_session", tok, httponly=True, samesite="strict", secure=COOKIE_SECURE,
                        max_age=60 * 60 * 24)


@app.get("/api/setup")
def setup_status(db=Depends(get_db)):
    cfg = sso.config(db)
    return {"needs_setup": not db.scalar(select(func.count(User.id))), "brand": APP_NAME, "version": VERSION,
            "sso": (cfg["label"] or "single sign-on") if sso.ready(cfg) else ""}


@app.post("/api/setup")
def setup(data: SetupIn, request: Request, response: Response, db=Depends(get_db)):
    if db.scalar(select(func.count(User.id))):
        raise HTTPException(400, "Setup already completed")
    u = User(email=data.email.strip().lower(), name=data.name, pw_hash=hash_pw(data.password), role="admin")
    db.add(u)
    db.commit()
    audit(db, request, u, "setup", "user", u.id)
    _start_session(db, u, response)
    return {"ok": True}


@app.post("/api/auth/login")
def login(data: LoginIn, request: Request, response: Response, db=Depends(get_db)):
    ip = client_ip(request)
    _check_lockout(ip)
    u = db.scalar(select(User).where(User.email == data.email.strip().lower()))
    if not u or not u.active or not check_pw(data.password, u.pw_hash):
        _failed[ip].append(time.time())
        audit(db, request, data.email, "login_failed", "user")
        db.commit()
        raise HTTPException(401, "Invalid email or password")
    method = ""
    row = _totp_row(db, u)
    if row:
        if not data.code.strip():
            return {"ok": False, "code_required": True}
        method = _use_code(db, request, u, row, data.code, 401)
    _failed.pop(ip, None)
    audit(db, request, u, "login", "user", u.id, detail=f"{method} code" if method else "")
    _start_session(db, u, response)
    return {"ok": True}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, db=Depends(get_db)):
    tok = request.cookies.get("rd_session")
    if tok:
        s = db.get(SessionToken, sha(tok))
        if s:
            db.delete(s)
            db.commit()
    response.delete_cookie("rd_session")
    return {"ok": True}


@app.get("/api/auth/me")
def me(u: User = Depends(signed_in), db=Depends(get_db)):
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "brand": APP_NAME, "version": VERSION,
            "authenticator": bool(_totp_row(db, u)), "org_id": portal.org_for(db, u) if u.role == "client" else None}


class PwChange(BaseModel):
    current: str
    new: str = Field(min_length=10)


@app.post("/api/auth/password")
def change_password(data: PwChange, request: Request, u: User = Depends(signed_in), db=Depends(get_db)):
    u = db.get(User, u.id)
    if not check_pw(data.current, u.pw_hash):
        raise HTTPException(400, "Current password is incorrect")
    u.pw_hash = hash_pw(data.new)
    audit(db, request, u, "password_change", "user", u.id)
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- authenticator app
def _totp_row(db, u) -> Optional[UserTotp]:
    """The user's authenticator, if it is turned on."""
    row = db.get(UserTotp, u.id)
    return row if row and row.enabled else None


def _use_code(db, request, u, row, code: str, status: int = 400) -> str:
    # Limited per account, because the client IP can come from a spoofed header
    key = f"code:{u.id}"
    _check_lockout(key)
    method = totp.use_code(db, row, code)
    if not method:
        _failed[key].append(time.time())
        audit(db, request, u, "code_failed", "user", u.id)
        db.commit()
        raise HTTPException(status, "That code is wrong, expired or already used. Try the next one.")
    _failed.pop(key, None)
    return method


def _confirm_password(u, password: str):
    key = f"password:{u.id}"
    _check_lockout(key)
    if not check_pw(password, u.pw_hash):
        _failed[key].append(time.time())
        raise HTTPException(400, "Password is incorrect")
    _failed.pop(key, None)


def browser_user(request: Request, u: User = Depends(signed_in)) -> User:
    """Sign-in security can only be changed from a signed-in browser, never with an API key."""
    if request.headers.get("x-api-key") or request.headers.get("authorization"):
        raise HTTPException(403, "Not available with an API key")
    return u


class TotpSetupIn(BaseModel):
    password: str


class TotpCodeIn(BaseModel):
    code: str


class TotpChangeIn(BaseModel):
    password: str
    code: str


@app.post("/api/auth/authenticator/setup")
def authenticator_setup(data: TotpSetupIn, u: User = Depends(browser_user), db=Depends(get_db)):
    """Start setup. Sign-in does not change until a code is confirmed."""
    _confirm_password(u, data.password)
    if _totp_row(db, u):
        raise HTTPException(400, "An authenticator is already set up")
    secret = totp.new_secret()
    db.merge(UserTotp(user_id=u.id, secret_enc=encrypt(secret), enabled=False, last_step=0))
    db.commit()
    return {"secret": secret, "qr": totp.qr_data_uri(totp.setup_uri(secret, APP_NAME, u.email))}


@app.post("/api/auth/authenticator/enable")
def authenticator_enable(data: TotpCodeIn, request: Request, u: User = Depends(browser_user), db=Depends(get_db)):
    row = db.get(UserTotp, u.id)
    if not row or row.enabled:
        raise HTTPException(400, "Start the authenticator setup again")
    _use_code(db, request, u, row, data.code)
    row.enabled = True
    codes = totp.new_recovery_codes(db, u.id)
    # Sign out everywhere else, since those sessions never needed a code
    current = sha(request.cookies.get("rd_session", ""))
    for s in db.scalars(select(SessionToken).where(SessionToken.user_id == u.id, SessionToken.token_hash != current)):
        db.delete(s)
    audit(db, request, u, "authenticator_on", "user", u.id)
    db.commit()
    return {"recovery_codes": codes}


@app.post("/api/auth/authenticator/recovery-codes")
def authenticator_recovery_codes(data: TotpChangeIn, request: Request, u: User = Depends(browser_user), db=Depends(get_db)):
    _confirm_password(u, data.password)
    row = _totp_row(db, u)
    if not row:
        raise HTTPException(400, "No authenticator is set up")
    _use_code(db, request, u, row, data.code)
    codes = totp.new_recovery_codes(db, u.id)
    audit(db, request, u, "recovery_codes", "user", u.id, detail="replaced")
    db.commit()
    return {"recovery_codes": codes}


@app.post("/api/auth/authenticator/disable")
def authenticator_disable(data: TotpChangeIn, request: Request, u: User = Depends(browser_user), db=Depends(get_db)):
    _confirm_password(u, data.password)
    row = _totp_row(db, u)
    if not row:
        raise HTTPException(400, "No authenticator is set up")
    _use_code(db, request, u, row, data.code)
    totp.remove(db, u.id)
    audit(db, request, u, "authenticator_off", "user", u.id)
    db.commit()
    return {"ok": True}


@app.delete("/api/users/{uid}/authenticator")
def authenticator_reset(uid: int, request: Request, me_: User = Depends(admin), _: User = Depends(browser_user), db=Depends(get_db)):
    """Admin reset for a user who lost their phone and recovery codes."""
    if uid == me_.id:
        raise HTTPException(400, "Turn off your own authenticator under Account")
    u = get_or_404(db, User, uid)
    totp.remove(db, u.id)
    _failed.pop(f"code:{u.id}", None)
    audit(db, request, me_, "authenticator_reset", "user", u.id, detail=u.email)
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- single sign-on
@app.get("/api/auth/sso/login")
def sso_login(request: Request, db=Depends(get_db)):
    cfg = sso.config(db)
    if not sso.ready(cfg):
        return RedirectResponse("/?sso=off", 303)
    try:
        url, cookie = sso.start(cfg)
    except sso.SsoError as e:
        audit(db, request, "", "sso_failed", "user", detail=e.detail)
        db.commit()
        return RedirectResponse(f"/?sso={e.code}", 303)
    resp = RedirectResponse(url, 303)
    # Lax, because the provider sends the browser back from another site
    resp.set_cookie(sso.COOKIE, cookie, max_age=sso.MAX_AGE, path="/api/auth/sso", httponly=True, samesite="lax", secure=COOKIE_SECURE)
    return resp


@app.get("/api/auth/sso/callback")
def sso_callback(request: Request, db=Depends(get_db)):
    cfg = sso.config(db)
    try:
        if not sso.ready(cfg):
            raise sso.SsoError("off", "Single sign-on is turned off")
        u, created = sso.find_user(db, cfg, sso.finish(cfg, request.cookies.get(sso.COOKIE), request.query_params))
    except sso.SsoError as e:
        db.rollback()
        audit(db, request, "", "sso_failed", "user", detail=e.detail)
        db.commit()
        resp = RedirectResponse(f"/?sso={e.code}", 303)
    else:
        resp = RedirectResponse("/", 303)
        if created:
            audit(db, request, u, "create", "user", u.id, detail=f"{u.email} (single sign-on)")
        audit(db, request, u, "login", "user", u.id, detail="single sign-on")
        _start_session(db, u, resp)
    resp.delete_cookie(sso.COOKIE, path="/api/auth/sso")
    return resp


class SsoIn(BaseModel):
    enabled: bool = False
    label: str = Field("", max_length=40)
    issuer: str = ""
    client_id: str = ""
    client_secret: str = ""  # blank keeps the saved one
    app_url: str = ""
    create_users: bool = False
    role: str = "viewer"


def sso_out(cfg):
    out = {k: v for k, v in cfg.items() if k != "client_secret"}
    return out | {"saved": bool(cfg["client_secret"]), "redirect_uri": sso.redirect_uri(cfg) if cfg["app_url"] else ""}


@app.get("/api/sso")
def get_sso(_: User = Depends(admin), db=Depends(get_db)):
    return sso_out(sso.config(db))


@app.put("/api/sso")
def save_sso(data: SsoIn, request: Request, u: User = Depends(admin), _: User = Depends(browser_user), db=Depends(get_db)):
    old = sso.config(db)
    cfg = data.model_dump() | {k: getattr(data, k).strip() for k in ("label", "issuer", "client_id", "client_secret", "app_url")}
    cfg["issuer"], cfg["app_url"] = cfg["issuer"].rstrip("/"), cfg["app_url"].rstrip("/")
    moved = (cfg["issuer"], cfg["client_id"]) != (old["issuer"], old["client_id"])
    if cfg["role"] not in ("viewer", "editor"):
        raise HTTPException(400, "New accounts can only be viewers or editors")
    if not cfg["client_secret"]:
        if moved and old["client_secret"] and cfg["enabled"]:
            raise HTTPException(400, "The provider changed, so enter the client secret again")
        cfg["client_secret"] = "" if moved else old["client_secret"]
    if cfg["enabled"]:
        if not (cfg["issuer"] and cfg["client_id"] and cfg["client_secret"]):
            raise HTTPException(400, "Enter the issuer address, client ID and client secret")
        if not re.match(r"https?://[^/\s]+$", cfg["app_url"]):
            raise HTTPException(400, "Enter this site's address, such as https://docs.example.com")
        if not sso.secure_url(cfg["issuer"]):
            raise HTTPException(400, "The issuer address must start with https://")
        if sso.is_entra(cfg["issuer"]) and re.search(r"/(common|organizations|consumers)(/|$)", cfg["issuer"]):
            raise HTTPException(400, "Use your own tenant ID in the issuer address. Otherwise people from any company could sign in.")
        try:
            sso.discover(cfg["issuer"], fresh=True)
        except sso.SsoError as e:
            raise HTTPException(400, e.detail)
    if moved:
        for x in db.scalars(select(SsoIdentity)):
            db.delete(x)
    put_setting(db, "sso", cfg)
    audit(db, request, u, "update", "sso", detail=f"{'on' if cfg['enabled'] else 'off'}, {cfg['issuer']}")
    db.commit()
    return sso_out(cfg)


@app.delete("/api/users/{uid}/sso")
def sso_unlink(uid: int, request: Request, me_: User = Depends(admin), _: User = Depends(browser_user), db=Depends(get_db)):
    """Let the next person with this email address at the provider claim the account."""
    u = get_or_404(db, User, uid)
    for x in db.scalars(select(SsoIdentity).where(SsoIdentity.user_id == uid)):
        db.delete(x)
    audit(db, request, me_, "sso_unlink", "user", uid, detail=u.email)
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- users & API keys
class UserIn(BaseModel):
    email: str
    name: str = ""
    role: str = "editor"
    org_id: Optional[int] = None  # for clients, the organization they can see
    password: Optional[str] = None
    active: bool = True


def _set_role(db, u, data: UserIn):
    """Set the role, and for a client the one organization they can see."""
    if data.role not in (*STAFF, "client"):
        raise HTTPException(400, "Bad role")
    if data.role == "client" and not (data.org_id and db.get(Organization, data.org_id)):
        raise HTTPException(400, "Choose the organization this client belongs to")
    u.role = data.role
    db.flush()
    row = db.get(ClientAccess, u.id)
    if data.role == "client":
        if row:
            row.org_id = data.org_id
        else:
            db.add(ClientAccess(user_id=u.id, org_id=data.org_id))
        for k in db.scalars(select(ApiKey).where(ApiKey.user_id == u.id)):
            db.delete(k)
    elif row:
        db.delete(row)


def user_out(u):
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": u.active,
            "last_login": iso(u.last_login), "created": iso(u.created)}


@app.get("/api/users")
def list_users(_: User = Depends(admin), db=Depends(get_db)):
    on = set(db.scalars(select(UserTotp.user_id).where(UserTotp.enabled.is_(True))))
    linked = set(db.scalars(select(SsoIdentity.user_id)))
    access = {x.user_id: x.org_id for x in db.scalars(select(ClientAccess))}
    return [user_out(u) | {"authenticator": u.id in on, "sso": u.id in linked, "org_id": access.get(u.id)} for u in db.scalars(select(User).order_by(User.email))]


@app.post("/api/users")
def create_user(data: UserIn, request: Request, me_: User = Depends(admin), db=Depends(get_db)):
    if not data.password or len(data.password) < 10:
        raise HTTPException(400, "Password must be at least 10 characters")
    if db.scalar(select(User).where(User.email == data.email.lower())):
        raise HTTPException(400, "Email already exists")
    u = User(email=data.email.lower(), name=data.name, role="client", pw_hash=hash_pw(data.password), active=data.active)
    db.add(u)
    _set_role(db, u, data)
    db.commit()
    audit(db, request, me_, "create", "user", u.id, detail=u.email)
    db.commit()
    return user_out(u)


@app.put("/api/users/{uid}")
def update_user(uid: int, data: UserIn, request: Request, me_: User = Depends(admin), db=Depends(get_db)):
    u = get_or_404(db, User, uid)
    _set_role(db, u, data)
    u.name, u.active = data.name, data.active
    if data.password:
        if len(data.password) < 10:
            raise HTTPException(400, "Password must be at least 10 characters")
        u.pw_hash = hash_pw(data.password)
    if not u.active:
        for s in db.scalars(select(SessionToken).where(SessionToken.user_id == u.id)):
            db.delete(s)
    audit(db, request, me_, "update", "user", u.id, detail=u.email)
    db.commit()
    return user_out(u)


@app.get("/api/apikeys")
def list_keys(u: User = Depends(current_user), db=Depends(get_db)):
    q = select(ApiKey) if u.role == "admin" else select(ApiKey).where(ApiKey.user_id == u.id)
    return [{"id": k.id, "name": k.name, "prefix": k.prefix, "user_id": k.user_id, "created": iso(k.created),
             "last_used": iso(k.last_used)} for k in db.scalars(q)]


class KeyIn(BaseModel):
    name: str


@app.post("/api/apikeys")
def create_key(data: KeyIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    raw = "rd_" + secrets.token_urlsafe(32)
    k = ApiKey(name=data.name, prefix=raw[:10], key_hash=sha(raw), user_id=u.id)
    db.add(k)
    db.commit()
    audit(db, request, u, "create", "apikey", k.id, detail=data.name)
    db.commit()
    return {"id": k.id, "key": raw, "note": "Copy this key now - it will not be shown again."}


@app.delete("/api/apikeys/{kid}")
def delete_key(kid: int, request: Request, u: User = Depends(current_user), db=Depends(get_db)):
    k = get_or_404(db, ApiKey, kid)
    if u.role != "admin" and k.user_id != u.id:
        raise HTTPException(403, "Not your key")
    db.delete(k)
    audit(db, request, u, "delete", "apikey", kid)
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- organizations
class OrgIn(BaseModel):
    name: str
    short_name: str = ""
    org_type: str = "Client"
    status: str = "Active"
    description: str = ""
    quick_notes: str = ""


def org_out(o):
    return {"id": o.id, "name": o.name, "short_name": o.short_name, "org_type": o.org_type, "status": o.status,
            "description": o.description, "quick_notes": o.quick_notes, "created": iso(o.created), "updated": iso(o.updated)}


@app.get("/api/orgs")
def list_orgs(u: User = Depends(current_user), db=Depends(get_db)):
    orgs = db.scalars(select(Organization).order_by(Organization.name)).all()
    counts = dict(db.execute(select(Record.org_id, func.count(Record.id)).where(Record.archived == False).group_by(Record.org_id)).all())  # noqa: E712
    out = []
    for o in orgs:
        d = org_out(o)
        d["record_count"] = counts.get(o.id, 0)
        d["health"] = org_health(db, o.id)["score"]
        out.append(d)
    return out


@app.post("/api/orgs")
def create_org(data: OrgIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    o = Organization(**data.model_dump())
    db.add(o)
    db.commit()
    audit(db, request, u, "create", "org", o.id, o.id, o.name)
    db.commit()
    return org_out(o)


@app.get("/api/orgs/{oid}")
def get_org(oid: int, u: User = Depends(current_user), db=Depends(get_db)):
    o = get_or_404(db, Organization, oid)
    d = org_out(o)
    d["counts"] = {slug: n for slug, n in db.execute(
        select(RecordType.slug, func.count(Record.id)).join(Record, Record.type_id == RecordType.id)
        .where(Record.org_id == oid, Record.archived == False).group_by(RecordType.slug)).all()}  # noqa: E712
    d["counts"]["passwords"] = db.scalar(select(func.count(Password.id)).where(Password.org_id == oid))
    d["counts"]["documents"] = db.scalar(select(func.count(Document.id)).where(Document.org_id == oid))
    d["counts"]["files"] = len(portal.org_files(db, oid))
    d["counts"]["checklists"] = db.scalar(select(func.count(Checklist.id)).where(Checklist.org_id == oid, Checklist.finished == None))  # noqa: E711
    d["counts"]["projects"] = db.scalar(select(func.count(Project.id)).where(Project.org_id == oid, Project.status.in_(projects.OPEN)))
    d["health"] = org_health(db, oid)
    d["expirations"] = expirations(db, oid)
    d["tickets"] = [{"number": t.number, "title": t.title, "state": t.state, "priority": t.priority, "url": t.url, "updated": t.updated}
                    for t in db.scalars(select(Ticket).where(Ticket.org_id == oid).order_by(Ticket.updated.desc()))]
    return d


@app.put("/api/orgs/{oid}")
def update_org(oid: int, data: OrgIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    o = get_or_404(db, Organization, oid)
    for k, v in data.model_dump().items():
        setattr(o, k, v)
    audit(db, request, u, "update", "org", oid, oid, o.name)
    db.commit()
    return org_out(o)


@app.delete("/api/orgs/{oid}")
def delete_org(oid: int, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    o = get_or_404(db, Organization, oid)
    # IDs can be used again, so nothing may be left pointing at them
    gone = _drop_files(db, "org", oid)
    _drop_relations(db, "org", oid)
    for c in db.scalars(select(ClientAccess).where(ClientAccess.org_id == oid)):
        db.delete(c)
    for m, kind in ((Record, "record"), (Password, "password"), (Document, "document")):
        for x in db.scalars(select(m).where(m.org_id == oid)):
            gone += _drop_files(db, kind, x.id)
            _drop_relations(db, kind, x.id)
            if kind == "document":
                _unshare(db, x.id)
                _unbrand(db, x.id)
            for link in db.scalars(select(ExternalLink).where(ExternalLink.kind == kind, ExternalLink.obj_id == x.id)):
                db.delete(link)
            db.delete(x)
    for t in db.scalars(select(Ticket).where(Ticket.org_id == oid)):
        db.delete(t)
    for c in db.scalars(select(Checklist).where(Checklist.org_id == oid)):
        checklists.drop(db, c)
    for p in db.scalars(select(Project).where(Project.org_id == oid)):
        projects.drop(db, p)
    for c in db.scalars(select(Connection).where(Connection.org_id == oid)):
        sync.forget(db, c)  # otherwise it would start filling other organizations
    db.delete(o)
    audit(db, request, u, "delete", "org", oid, oid, o.name)
    db.commit()
    _remove_stored(gone)
    return {"ok": True}


# --------------------------------------------------------------------------- record types
class TypeIn(BaseModel):
    name: str
    icon: str = "box"
    fields: list[dict]
    sort: int = 100


def type_out(t):
    return {"id": t.id, "slug": t.slug, "name": t.name, "icon": t.icon, "fields": t.fields, "builtin": t.builtin, "sort": t.sort}


@app.get("/api/types")
def list_types(u: User = Depends(current_user), db=Depends(get_db)):
    return [type_out(t) for t in db.scalars(select(RecordType).order_by(RecordType.sort, RecordType.name))]


def _clean_fields(fields):
    valid = {"text", "textarea", "number", "date", "bool", "select", "url", "ip", "email", "phone", "ref"}
    out, seen = [], set()
    for f in fields:
        key = re.sub(r"[^a-z0-9_]", "_", (f.get("key") or f.get("label", "")).strip().lower())[:40]
        if not key or key in seen:
            continue
        seen.add(key)
        t = f.get("type", "text") if f.get("type") in valid else "text"
        out.append({"key": key, "label": f.get("label") or key, "type": t, "options": f.get("options") or [],
                    "ref": f.get("ref", ""), "required": bool(f.get("required")), "expiry": bool(f.get("expiry")) and t == "date",
                    "list": bool(f.get("list"))})
    return out


@app.post("/api/types")
def create_type(data: TypeIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    slug = re.sub(r"[^a-z0-9]+", "-", data.name.lower()).strip("-")[:50] or "type"
    if db.scalar(select(RecordType).where(RecordType.slug == slug)):
        slug += "-" + secrets.token_hex(2)
    t = RecordType(slug=slug, name=data.name, icon=data.icon, fields=_clean_fields(data.fields), sort=data.sort)
    db.add(t)
    db.commit()
    audit(db, request, u, "create", "type", t.id, detail=t.name)
    db.commit()
    return type_out(t)


@app.put("/api/types/{tid}")
def update_type(tid: int, data: TypeIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    t = get_or_404(db, RecordType, tid)
    if t.builtin:
        raise HTTPException(400, "Built-in types are managed by RhinoDocs. Create a custom type instead.")
    t.name, t.icon, t.fields, t.sort = data.name, data.icon, _clean_fields(data.fields), data.sort
    audit(db, request, u, "update", "type", t.id, detail=t.name)
    db.commit()
    return type_out(t)


@app.delete("/api/types/{tid}")
def delete_type(tid: int, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    t = get_or_404(db, RecordType, tid)
    if t.builtin:
        raise HTTPException(400, "Built-in types cannot be deleted")
    if db.scalar(select(func.count(Record.id)).where(Record.type_id == tid)):
        raise HTTPException(400, "Type still has records")
    db.delete(t)
    audit(db, request, u, "delete", "type", tid, detail=t.name)
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- records
class RecordIn(BaseModel):
    org_id: int
    type: str  # slug
    name: str
    data: dict[str, Any] = {}
    tags: str = ""
    archived: bool = False


def record_out(r, t=None, org=None):
    d = {"id": r.id, "org_id": r.org_id, "type_id": r.type_id, "name": r.name, "data": r.data or {}, "tags": r.tags,
         "archived": r.archived, "source": r.source, "created": iso(r.created), "updated": iso(r.updated),
         "updated_by": r.updated_by}
    if t:
        d["type"] = t.slug
        d["type_name"] = t.name
        d["icon"] = t.icon
    if org:
        d["org_name"] = org.name
    return d


def _validate(t: RecordType, data: dict) -> dict:
    keys = {f["key"]: f for f in t.fields}
    clean = {}
    for k, v in (data or {}).items():
        if k not in keys:
            continue
        f = keys[k]
        if f["type"] == "date" and v:
            try:
                date.fromisoformat(str(v)[:10])
                v = str(v)[:10]
            except ValueError:
                raise HTTPException(400, f"{f['label']}: invalid date")
        if f["type"] == "bool":
            v = bool(v)
        clean[k] = v
    return clean


@app.get("/api/records")
def list_records(org_id: Optional[int] = None, type: Optional[str] = None, q: str = "", archived: bool = False,
                 u: User = Depends(current_user), db=Depends(get_db)):
    types = {t.id: t for t in db.scalars(select(RecordType))}
    stmt = select(Record).where(Record.archived == archived)
    if org_id:
        stmt = stmt.where(Record.org_id == org_id)
    if type:
        t = next((t for t in types.values() if t.slug == type), None)
        if not t:
            raise HTTPException(404, "Unknown type")
        stmt = stmt.where(Record.type_id == t.id)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Record.name).like(like), func.lower(cast(Record.data, String)).like(like),
                              func.lower(Record.tags).like(like)))
    orgs = {o.id: o for o in db.scalars(select(Organization))}
    return [record_out(r, types.get(r.type_id), orgs.get(r.org_id)) for r in db.scalars(stmt.order_by(Record.name).limit(2000))]


@app.post("/api/records")
def create_record(data: RecordIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    get_or_404(db, Organization, data.org_id)
    t = db.scalar(select(RecordType).where(RecordType.slug == data.type))
    if not t:
        raise HTTPException(404, "Unknown type")
    r = Record(org_id=data.org_id, type_id=t.id, name=data.name, data=_validate(t, data.data), tags=data.tags,
               updated_by=u.email, source="api" if request.headers.get("x-api-key") else "manual")
    db.add(r)
    db.commit()
    audit(db, request, u, "create", t.slug, r.id, r.org_id, r.name)
    db.commit()
    return record_out(r, t)


@app.get("/api/records/{rid}")
def get_record(rid: int, u: User = Depends(current_user), db=Depends(get_db)):
    r = get_or_404(db, Record, rid)
    d = record_out(r, db.get(RecordType, r.type_id), db.get(Organization, r.org_id))
    conns = {c.id: c for c in db.scalars(select(Connection))}
    d["links"] = [{"service": conns[x.connection_id].name, "kind": conns[x.connection_id].kind, "state": x.state, "detail": x.detail,
                   "url": x.url, "seen": iso(x.seen)}
                  for x in db.scalars(select(ExternalLink).where(ExternalLink.kind == "record", ExternalLink.obj_id == rid))
                  if x.connection_id in conns]
    return d


@app.put("/api/records/{rid}")
def update_record(rid: int, data: RecordIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    r = get_or_404(db, Record, rid)
    t = db.get(RecordType, r.type_id)
    r.name, r.data, r.tags, r.archived, r.updated_by = data.name, _validate(t, data.data), data.tags, data.archived, u.email
    r.updated = utcnow()
    audit(db, request, u, "update", t.slug, r.id, r.org_id, r.name)
    db.commit()
    return record_out(r, t)


@app.delete("/api/records/{rid}")
def delete_record(rid: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    r = get_or_404(db, Record, rid)
    _drop_relations(db, "record", rid)
    _drop_links(db, "record", rid)
    gone = _drop_files(db, "record", rid)
    db.delete(r)
    audit(db, request, u, "delete", "record", rid, r.org_id, r.name)
    db.commit()
    _remove_stored(gone)
    return {"ok": True}


# --------------------------------------------------------------------------- password vault
class PasswordIn(BaseModel):
    org_id: int
    name: str
    category: str = "General"
    username: str = ""
    password: Optional[str] = None  # omit on update to keep existing
    url: str = ""
    notes: str = ""
    rotate_days: int = 0


def pw_out(p, org=None):
    due = None
    if p.rotate_days:
        due = (p.rotated_at + timedelta(days=p.rotate_days)).date().isoformat()
    d = {"id": p.id, "org_id": p.org_id, "name": p.name, "category": p.category, "username": p.username, "url": p.url,
         "rotate_days": p.rotate_days, "rotated_at": iso(p.rotated_at), "rotation_due": due,
         "overdue": bool(due and due < date.today().isoformat()), "updated": iso(p.updated), "updated_by": p.updated_by}
    if org:
        d["org_name"] = org.name
    return d


@app.get("/api/passwords")
def list_passwords(org_id: Optional[int] = None, q: str = "", u: User = Depends(current_user), db=Depends(get_db)):
    stmt = select(Password)
    if org_id:
        stmt = stmt.where(Password.org_id == org_id)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Password.name).like(like), func.lower(Password.username).like(like),
                              func.lower(Password.url).like(like), func.lower(Password.category).like(like)))
    orgs = {o.id: o for o in db.scalars(select(Organization))}
    return [pw_out(p, orgs.get(p.org_id)) for p in db.scalars(stmt.order_by(Password.name))]


@app.post("/api/passwords")
def create_password(data: PasswordIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    get_or_404(db, Organization, data.org_id)
    p = Password(org_id=data.org_id, name=data.name, category=data.category, username=data.username,
                 secret_enc=encrypt(data.password or ""), url=data.url, notes_enc=encrypt(data.notes),
                 rotate_days=data.rotate_days, updated_by=u.email)
    db.add(p)
    db.commit()
    audit(db, request, u, "create", "password", p.id, p.org_id, p.name)
    db.commit()
    return pw_out(p)


@app.put("/api/passwords/{pid}")
def update_password(pid: int, data: PasswordIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    p = get_or_404(db, Password, pid)
    p.name, p.category, p.username, p.url, p.rotate_days = data.name, data.category, data.username, data.url, data.rotate_days
    p.notes_enc = encrypt(data.notes)
    if data.password is not None and data.password != "":
        if decrypt(p.secret_enc) != data.password:
            p.rotated_at = utcnow()
        p.secret_enc = encrypt(data.password)
    p.updated_by, p.updated = u.email, utcnow()
    audit(db, request, u, "update", "password", p.id, p.org_id, p.name)
    db.commit()
    return pw_out(p)


@app.post("/api/passwords/{pid}/reveal")
def reveal_password(pid: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    p = get_or_404(db, Password, pid)
    audit(db, request, u, "reveal", "password", p.id, p.org_id, p.name)
    db.commit()
    return {"password": decrypt(p.secret_enc), "notes": decrypt(p.notes_enc) if p.notes_enc else ""}


@app.delete("/api/passwords/{pid}")
def delete_password(pid: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    p = get_or_404(db, Password, pid)
    _drop_relations(db, "password", pid)
    _drop_links(db, "password", pid)
    db.delete(p)
    audit(db, request, u, "delete", "password", pid, p.org_id, p.name)
    db.commit()
    return {"ok": True}


@app.get("/api/generate-password")
def gen_password(length: int = 24, u: User = Depends(current_user)):
    import string
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*-_=+?"
    length = max(12, min(length, 128))
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw):
            return {"password": pw}


# --------------------------------------------------------------------------- documents
class DocIn(BaseModel):
    org_id: Optional[int] = None  # None = global knowledge base
    title: str
    folder: str = "General"
    body: str = ""
    tags: str = ""
    review_days: int = 0


def doc_out(d, full=True, org=None):
    limit = d.review_days or STALE_DOC_DAYS
    out = {"id": d.id, "org_id": d.org_id, "title": d.title, "folder": d.folder, "tags": d.tags,
           "review_days": d.review_days, "created": iso(d.created), "updated": iso(d.updated),
           "reviewed": iso(d.reviewed), "updated_by": d.updated_by,
           "stale": (utcnow() - max(d.reviewed, d.updated)).days > limit}
    if full:
        out["body"] = d.body
    if org:
        out["org_name"] = org.name
    return out


@app.get("/api/documents")
def list_docs(org_id: Optional[int] = None, scope: str = "", q: str = "", u: User = Depends(current_user), db=Depends(get_db)):
    stmt = select(Document)
    if org_id:
        stmt = stmt.where(Document.org_id == org_id)
    elif scope == "global":
        stmt = stmt.where(Document.org_id.is_(None))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Document.title).like(like), func.lower(Document.body).like(like),
                              func.lower(Document.tags).like(like)))
    orgs = {o.id: o for o in db.scalars(select(Organization))}
    shared = set(db.scalars(select(SharedDocument.document_id)))
    return [doc_out(d, False, orgs.get(d.org_id)) | {"shared": d.id in shared} for d in db.scalars(stmt.order_by(Document.folder, Document.title))]


@app.post("/api/documents")
def create_doc(data: DocIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    if data.org_id:
        get_or_404(db, Organization, data.org_id)
    d = Document(**data.model_dump(), updated_by=u.email)
    db.add(d)
    db.commit()
    db.add(DocumentVersion(document_id=d.id, title=d.title, body=d.body, author=u.email))
    audit(db, request, u, "create", "document", d.id, d.org_id, d.title)
    db.commit()
    return doc_out(d)


def _letterhead(db, did):
    return paperwork.letterhead(db) if db.get(BrandedDocument, did) else None


@app.get("/api/documents/{did}")
def get_doc(did: int, u: User = Depends(current_user), db=Depends(get_db)):
    d = get_or_404(db, Document, did)
    return doc_out(d, True, db.get(Organization, d.org_id) if d.org_id else None) | {
        "shared": bool(db.get(SharedDocument, did)), "letterhead": _letterhead(db, did)}


class ShareIn(BaseModel):
    shared: bool


class BrandedIn(BaseModel):
    branded: bool


def _unshare(db, did):
    row = db.get(SharedDocument, did)
    if row:
        db.delete(row)


def _unbrand(db, did):
    row = db.get(BrandedDocument, did)
    if row:
        db.delete(row)


@app.put("/api/documents/{did}/branded")
def brand_doc(did: int, data: BrandedIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    """Add or remove the company letterhead."""
    d = get_or_404(db, Document, did)
    if data.branded:
        db.merge(BrandedDocument(document_id=did))
    else:
        _unbrand(db, did)
    audit(db, request, u, "update", "document", did, d.org_id, f"{d.title}: letterhead {'added' if data.branded else 'removed'}")
    db.commit()
    return {"ok": True}


@app.put("/api/documents/{did}/shared")
def share_doc(did: int, data: ShareIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    """Show or hide a document in the client portal."""
    d = get_or_404(db, Document, did)
    if not d.org_id:
        raise HTTPException(400, "Knowledge base articles are for your team. Only an organization's documents can be shared.")
    if data.shared:
        db.merge(SharedDocument(document_id=did))
    else:
        _unshare(db, did)
    audit(db, request, u, "share" if data.shared else "unshare", "document", did, d.org_id, d.title)
    db.commit()
    return {"ok": True}


@app.put("/api/documents/{did}")
def update_doc(did: int, data: DocIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    d = get_or_404(db, Document, did)
    changed = d.body != data.body or d.title != data.title
    if data.org_id != d.org_id:  # it must not reach a different client by being moved
        _unshare(db, did)
        for x in db.scalars(select(Attachment).where(Attachment.kind == "document", Attachment.obj_id == did)):
            x.shared = False
    for k, v in data.model_dump().items():
        setattr(d, k, v)
    d.updated_by = u.email
    if changed:
        d.updated = utcnow()
        db.add(DocumentVersion(document_id=d.id, title=d.title, body=d.body, author=u.email))
    audit(db, request, u, "update", "document", d.id, d.org_id, d.title)
    db.commit()
    return doc_out(d)


@app.post("/api/documents/{did}/reviewed")
def mark_reviewed(did: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    d = get_or_404(db, Document, did)
    d.reviewed = utcnow()
    audit(db, request, u, "reviewed", "document", d.id, d.org_id, d.title)
    db.commit()
    return doc_out(d)


@app.get("/api/documents/{did}/versions")
def doc_versions(did: int, u: User = Depends(current_user), db=Depends(get_db)):
    return [{"id": v.id, "title": v.title, "body": v.body, "created": iso(v.created), "author": v.author}
            for v in db.scalars(select(DocumentVersion).where(DocumentVersion.document_id == did)
                                .order_by(DocumentVersion.created.desc()))]


@app.delete("/api/documents/{did}")
def delete_doc(did: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    d = get_or_404(db, Document, did)
    _drop_links(db, "document", did)
    for v in db.scalars(select(DocumentVersion).where(DocumentVersion.document_id == did)):
        db.delete(v)
    _drop_relations(db, "document", did)
    _unshare(db, did)
    _unbrand(db, did)
    gone = _drop_files(db, "document", did)
    db.delete(d)
    audit(db, request, u, "delete", "document", did, d.org_id, d.title)
    db.commit()
    _remove_stored(gone)
    return {"ok": True}


# --------------------------------------------------------------------------- files
FILE_PARENTS = {"record": Record, "document": Document, "org": Organization}


def _file_type(head: bytes) -> str:
    """Only these open in the browser. Everything else is always a download, whatever its name says."""
    for start, mime in ((b"\x89PNG\r\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF8", "image/gif"), (b"%PDF-", "application/pdf")):
        if head.startswith(start):
            return mime
    return "image/webp" if head[:4] == b"RIFF" and head[8:12] == b"WEBP" else ""


def file_out(f):
    return {"id": f.id, "kind": f.kind, "obj_id": f.obj_id, "name": f.name, "mime": f.mime, "size": f.size, "shared": f.shared,
            "created": iso(f.created), "created_by": f.created_by}


def _drop_files(db, kind, oid):
    """Forget an item's files. Returns what to remove from disk once the change is saved."""
    rows = db.scalars(select(Attachment).where(Attachment.kind == kind, Attachment.obj_id == oid)).all()
    for f in rows:
        db.delete(f)
    return [f.stored for f in rows]


def _remove_stored(names):
    for n in names:
        try:
            os.remove(os.path.join(FILES_DIR, n))
        except FileNotFoundError:
            pass


def _send_file(f):
    path = os.path.join(FILES_DIR, f.stored)
    if not os.path.exists(path):
        raise HTTPException(404, "The file is missing from the server")
    return FileResponse(path, media_type=f.mime or "application/octet-stream", filename=f.name, headers={"Cache-Control": "private, no-cache"},
                        content_disposition_type="inline" if f.mime else "attachment")


@app.get("/api/files")
def list_files(kind: str, obj_id: int, u: User = Depends(current_user), db=Depends(get_db)):
    return [file_out(f) for f in db.scalars(select(Attachment).where(Attachment.kind == kind, Attachment.obj_id == obj_id).order_by(Attachment.name))]


@app.get("/api/orgs/{oid}/files")
def list_org_files(oid: int, u: User = Depends(current_user), db=Depends(get_db)):
    get_or_404(db, Organization, oid)
    return [file_out(f) | {"parent": None if f.kind == "org" else _label(db, f.kind, f.obj_id)} for f in portal.org_files(db, oid)]


@app.post("/api/files")
async def upload_file(kind: str, obj_id: int, name: str, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    """The request body is the file itself."""
    if kind not in FILE_PARENTS:
        raise HTTPException(400, "Files can be attached to assets, documents and organizations")
    parent = get_or_404(db, FILE_PARENTS[kind], obj_id)
    name = re.sub(r"[\x00-\x1f\x7f]", "", name.replace("\\", "/").split("/")[-1]).strip()
    if len(name) > 200:
        stem, ext = os.path.splitext(name)
        name = stem[:200 - len(ext[:20])] + ext[:20]
    if not name:
        raise HTTPException(400, "The file needs a name")
    stored, limit, size, head = secrets.token_hex(24), MAX_UPLOAD_MB * 1024 * 1024, 0, b""
    part = os.path.join(FILES_DIR, stored + ".part")
    try:
        with open(part, "wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"Files can be up to {MAX_UPLOAD_MB} MB")
                if len(head) < 16:
                    head += chunk[:16]
                out.write(chunk)
        if not size:
            raise HTTPException(400, "The file is empty")
        os.replace(part, os.path.join(FILES_DIR, stored))
    except OSError:
        raise HTTPException(507, "The server couldn't save the file. Check its free disk space.")
    finally:
        _remove_stored([stored + ".part"])
    f = Attachment(kind=kind, obj_id=obj_id, name=name, stored=stored, mime=_file_type(head), size=size, created_by=u.email)
    db.add(f)
    db.flush()
    audit(db, request, u, "upload", "file", f.id, obj_id if kind == "org" else parent.org_id, name)
    db.commit()
    return file_out(f)


@app.get("/api/files/{fid}")
def get_file(fid: int, u: User = Depends(current_user), db=Depends(get_db)):
    return _send_file(get_or_404(db, Attachment, fid))


@app.put("/api/files/{fid}/shared")
def share_file(fid: int, data: ShareIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    """Show or hide a file in the client portal."""
    f = get_or_404(db, Attachment, fid)
    oid = portal.file_org(db, f)
    if not oid:
        raise HTTPException(400, "Knowledge base files are for your team. Only an organization's files can be shared.")
    f.shared = data.shared
    audit(db, request, u, "share" if data.shared else "unshare", "file", fid, oid, f.name)
    db.commit()
    return file_out(f)


@app.delete("/api/files/{fid}")
def delete_file(fid: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    f = get_or_404(db, Attachment, fid)
    audit(db, request, u, "delete", "file", fid, portal.file_org(db, f), f.name)
    db.delete(f)
    db.commit()
    _remove_stored([f.stored])
    return {"ok": True}


# --------------------------------------------------------------------------- network diagram and client portal
@app.get("/api/orgs/{oid}/diagram")
def org_diagram(oid: int, u: User = Depends(current_user), db=Depends(get_db)):
    get_or_404(db, Organization, oid)
    return portal.diagram(db, oid)


def portal_org(org_id: Optional[int] = None, u: User = Depends(signed_in), db=Depends(get_db)) -> Organization:
    """A client always gets their own organization. Staff can preview any of them."""
    oid = org_id
    if u.role == "client":
        oid = portal.org_for(db, u)
        if not oid:
            raise HTTPException(403, "Your account isn't linked to an organization yet. Ask your IT provider.")
        if org_id is not None and org_id != oid:
            raise HTTPException(404, "Organization not found")
    elif u.role not in STAFF:
        raise HTTPException(403, "Not allowed")
    return get_or_404(db, Organization, oid or 0)


@app.get("/api/portal")
def portal_overview(org: Organization = Depends(portal_org), db=Depends(get_db)):
    return portal.overview(db, org)


@app.get("/api/portal/diagram")
def portal_diagram(org: Organization = Depends(portal_org), db=Depends(get_db)):
    return portal.diagram(db, org.id, client=True)


@app.get("/api/portal/documents/{did}")
def portal_document(did: int, org: Organization = Depends(portal_org), db=Depends(get_db)):
    d = portal.shared_document(db, org.id, did)
    if not d:
        raise HTTPException(404, "Document not found")
    return {"id": d.id, "title": d.title, "body": d.body, "updated": iso(d.updated), "letterhead": _letterhead(db, did)}


@app.get("/api/portal/files/{fid}")
def portal_file(fid: int, request: Request, org: Organization = Depends(portal_org), u: User = Depends(signed_in), db=Depends(get_db)):
    f = db.get(Attachment, fid)
    if not f or not f.shared or portal.file_org(db, f) != org.id:
        raise HTTPException(404, "File not found")
    if u.role == "client":
        audit(db, request, u, "download", "file", fid, org.id, f.name)
        db.commit()
    return _send_file(f)


class PortalIn(BaseModel):
    types: list[str]


@app.get("/api/portal-settings")
def get_portal_settings(u: User = Depends(admin), db=Depends(get_db)):
    on = portal.shown_slugs(db)
    return [{"slug": t.slug, "name": t.name, "icon": t.icon, "shown": t.slug in on, "fields": [f["label"] for f in portal.shown_fields(t)]}
            for t in db.scalars(select(RecordType).order_by(RecordType.sort, RecordType.name))]


@app.put("/api/portal-settings")
def save_portal_settings(data: PortalIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    put_setting(db, "portal", {"types": data.types})
    audit(db, request, u, "update", "portal", detail=", ".join(data.types))
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- client onboarding and offboarding
class ChecklistIn(BaseModel):
    kind: str = Field(pattern="^(onboarding|offboarding)$")
    org_id: Optional[int] = None
    org_name: str = Field("", max_length=200)  # onboarding only: creates the client
    target: date
    owner_id: Optional[int] = None


class ChecklistEdit(BaseModel):
    target: date
    owner_id: Optional[int] = None


class TaskIn(BaseModel):
    title: str = Field(max_length=300)
    section: str = Field("", max_length=200)
    detail: str = Field("", max_length=1000)
    due: Optional[date] = None
    owner_id: Optional[int] = None
    note: str = Field("", max_length=5000)
    state: str = Field("open", pattern="^(open|done|skipped)$")


class TaskStateIn(BaseModel):
    state: str = Field(pattern="^(open|done|skipped)$")


class TemplateIn(BaseModel):
    text: str = Field("", max_length=60000)  # empty = go back to the built-in list


def _summaries(db, org_id=None, active=None):
    names = {o.id: o.name for o in db.scalars(select(Organization))}
    stmt = select(Checklist).order_by(Checklist.target)
    if org_id:
        stmt = stmt.where(Checklist.org_id == org_id)
    if active is not None:
        stmt = stmt.where(Checklist.finished == None if active else Checklist.finished != None)  # noqa: E711
    return [checklists.summary(db, c, names.get(c.org_id, "")) for c in db.scalars(stmt)]


def _staff(db):
    """Names only, because editors can't list users. Disabled people stay so old checklists still name them."""
    return [{"id": x.id, "name": x.name or x.email, "active": x.active} for x in db.scalars(select(User).where(User.role.in_(STAFF)).order_by(User.name))]


def _check_owner(db, uid):
    if uid is not None:
        x = db.get(User, uid)
        if not x or x.role not in STAFF:
            raise HTTPException(400, "Choose someone on your team")


def _one_active(db, org_id, kind):
    if db.scalar(select(Checklist.id).where(Checklist.org_id == org_id, Checklist.kind == kind, Checklist.finished == None)):  # noqa: E711
        raise HTTPException(409, f"This client already has an {kind} in progress")


def _open_checklist(db, cid):
    c = get_or_404(db, Checklist, cid)
    if c.finished:
        raise HTTPException(400, "This checklist is finished. Reopen it to make changes.")
    return c


def _set_state(t, state, u):
    if t.state != state:
        t.state = state
        t.done_at, t.done_by = (None, "") if state == "open" else (utcnow(), u.name or u.email)


def checklist_out(db, c):
    org, tasks = db.get(Organization, c.org_id), checklists.tasks_of(db, c.id)
    d = checklists.summary(db, c, org.name if org else "", tasks) | {"tasks": [checklists.task_out(t) for t in tasks], "staff": _staff(db)}
    d["documents"] = [{"id": x.id, "title": x.title, "updated": iso(x.updated)} for x in db.scalars(
        select(Document).where(Document.org_id == c.org_id, Document.folder.in_([checklists.folder(x, c.kind) for x in language.LANGUAGES])).order_by(Document.updated.desc()))]
    if c.kind == "offboarding":
        d["still_open"] = checklists.still_open(db, c.org_id)
    else:
        h = org_health(db, c.org_id)
        d["health"] = {"score": h["score"], "findings": h["findings"][:6]}
    return d


@app.get("/api/checklists")
def list_checklists(org_id: Optional[int] = None, u: User = Depends(current_user), db=Depends(get_db)):
    return {"items": _summaries(db, org_id), "staff": _staff(db)}


@app.post("/api/checklists")
def start_checklist(data: ChecklistIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    _check_owner(db, data.owner_id)
    name = data.org_name.strip()
    if data.org_id:
        org = get_or_404(db, Organization, data.org_id)
        _one_active(db, org.id, data.kind)
    elif name and data.kind == "onboarding":
        if db.scalar(select(Organization.id).where(func.lower(Organization.name) == name.lower())):
            raise HTTPException(409, "An organization with that name already exists. Choose it from the list.")
        org = Organization(name=name)
        db.add(org)
        db.flush()
        audit(db, request, u, "create", "org", org.id, org.id, org.name)
    else:
        raise HTTPException(400, "Choose a client")
    c = Checklist(org_id=org.id, kind=data.kind, target=data.target.isoformat(), owner_id=data.owner_id, prev_status=org.status or "Active", created_by=u.name or u.email)
    db.add(c)
    db.flush()
    try:
        checklists.fill(db, c)
    except (ValueError, OverflowError) as e:
        db.rollback()
        raise HTTPException(400, f"The template can't be used. {e}")
    if data.kind == "onboarding":
        org.status = "Onboarding"
    audit(db, request, u, "create", data.kind, c.id, org.id, org.name)
    db.commit()
    return checklist_out(db, c)


@app.get("/api/checklists/{cid}")
def get_checklist(cid: int, u: User = Depends(current_user), db=Depends(get_db)):
    return checklist_out(db, get_or_404(db, Checklist, cid))


@app.put("/api/checklists/{cid}")
def update_checklist(cid: int, data: ChecklistEdit, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    c = _open_checklist(db, cid)
    _check_owner(db, data.owner_id)
    target = data.target.isoformat()
    try:
        if target != c.target:
            checklists.move(db, c, target)
    except OverflowError:
        raise HTTPException(400, "Choose a realistic date")
    c.owner_id = data.owner_id
    audit(db, request, u, "update", c.kind, cid, c.org_id, f"date {target}")
    db.commit()
    return checklist_out(db, c)


@app.post("/api/checklists/{cid}/finish")
def finish_checklist(cid: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    c = _open_checklist(db, cid)
    left = sum(t.state == "open" for t in checklists.tasks_of(db, cid))
    if left:
        raise HTTPException(400, f"{left} task{'s' * (left != 1)} left. Finish them, or mark them as not needed.")
    org = get_or_404(db, Organization, c.org_id)
    c.finished, c.finished_by = utcnow(), u.name or u.email
    org.status = "Active" if c.kind == "onboarding" else "Offboarded"
    audit(db, request, u, "finish", c.kind, cid, org.id, org.name)
    db.commit()
    return checklist_out(db, c)


@app.post("/api/checklists/{cid}/reopen")
def reopen_checklist(cid: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    c = get_or_404(db, Checklist, cid)
    if not c.finished:
        raise HTTPException(400, "This checklist is already open")
    _one_active(db, c.org_id, c.kind)
    org = get_or_404(db, Organization, c.org_id)
    c.finished, c.finished_by = None, ""
    org.status = "Onboarding" if c.kind == "onboarding" else c.prev_status
    audit(db, request, u, "reopen", c.kind, cid, org.id, org.name)
    db.commit()
    return checklist_out(db, c)


@app.delete("/api/checklists/{cid}")
def delete_checklist(cid: int, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    c = get_or_404(db, Checklist, cid)
    org = db.get(Organization, c.org_id)
    if org and not c.finished and c.kind == "onboarding" and org.status == "Onboarding":
        org.status = "Active" if c.prev_status == "Onboarding" else c.prev_status
    checklists.drop(db, c)
    audit(db, request, u, "delete", c.kind, cid, c.org_id, org.name if org else "")
    db.commit()
    return {"ok": True}


def _fill_task(db, t, data: TaskIn, u):
    _check_owner(db, data.owner_id)
    if not data.title.strip():
        raise HTTPException(400, "Enter a task name")
    t.title, t.section, t.detail, t.note = data.title.strip(), data.section.strip(), data.detail.strip(), data.note.strip()
    t.due, t.owner_id = data.due.isoformat() if data.due else "", data.owner_id
    _set_state(t, data.state, u)


@app.post("/api/checklists/{cid}/tasks")
def add_task(cid: int, data: TaskIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    c = _open_checklist(db, cid)
    tasks = checklists.tasks_of(db, cid)
    if len(tasks) >= checklists.MAX_TASKS:
        raise HTTPException(400, f"A checklist can have up to {checklists.MAX_TASKS} tasks")
    same = [t.sort for t in tasks if t.section == data.section.strip()]
    t = ChecklistTask(checklist_id=cid, state="open", sort=max(same or [x.sort for x in tasks] or [0]) + 1)
    _fill_task(db, t, data, u)
    db.add(t)
    audit(db, request, u, "task", c.kind, cid, c.org_id, f"added: {t.title}")
    db.commit()
    return checklists.task_out(t)


@app.put("/api/checklist-tasks/{tid}")
def update_task(tid: int, data: TaskIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    t = get_or_404(db, ChecklistTask, tid)
    c = _open_checklist(db, t.checklist_id)
    _fill_task(db, t, data, u)
    audit(db, request, u, "task", c.kind, c.id, c.org_id, f"{t.state}: {t.title}")
    db.commit()
    return checklists.task_out(t)


@app.put("/api/checklist-tasks/{tid}/state")
def set_task_state(tid: int, data: TaskStateIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    t = get_or_404(db, ChecklistTask, tid)
    c = _open_checklist(db, t.checklist_id)
    _set_state(t, data.state, u)
    audit(db, request, u, "task", c.kind, c.id, c.org_id, f"{t.state}: {t.title}")
    db.commit()
    return checklists.task_out(t)


@app.delete("/api/checklist-tasks/{tid}")
def delete_task(tid: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    t = get_or_404(db, ChecklistTask, tid)
    c = _open_checklist(db, t.checklist_id)
    db.delete(t)
    audit(db, request, u, "task", c.kind, c.id, c.org_id, f"deleted: {t.title}")
    db.commit()
    return {"ok": True}


@app.get("/api/checklist-templates")
def get_checklist_templates(u: User = Depends(admin), db=Depends(get_db)):
    own = get_setting(db, "checklist_templates") or {}
    return {k: {"text": checklists.template(db, k), "custom": bool(own.get(k))} for k in checklists.KINDS}


@app.put("/api/checklist-templates/{name}")
def save_checklist_template(name: str, data: TemplateIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    if name not in checklists.KINDS:
        raise HTTPException(404, "Unknown checklist")
    text = data.text.strip()
    if text:
        try:
            checklists.parse(text)
        except ValueError as e:
            raise HTTPException(400, str(e))
    own = get_setting(db, "checklist_templates") or {}
    own[name] = "" if text == checklists.built_in(db, name).strip() else text
    put_setting(db, "checklist_templates", own)
    audit(db, request, u, "update", "checklist template", detail=name)
    db.commit()
    return {"text": checklists.template(db, name), "custom": bool(own[name])}


# --------------------------------------------------------------------------- projects
class ProjectIn(BaseModel):
    org_id: int
    name: str = Field(max_length=200)
    description: str = Field("", max_length=5000)
    start: date
    due: Optional[date] = None
    owner_id: Optional[int] = None


class ProjectNew(ProjectIn):
    status: str = Field("active", pattern="^(planned|active|on_hold)$")
    template: str = ""  # empty = no tasks


class ProjectStatusIn(BaseModel):
    status: str = Field(pattern="^(planned|active|on_hold|done|cancelled)$")


class ProjectTemplateIn(BaseModel):
    name: str = Field(max_length=150)
    text: str = Field(max_length=60000)


class NameIn(BaseModel):
    name: str = Field(max_length=150)


def _projects(db, *where):
    names = {o.id: o.name for o in db.scalars(select(Organization))}
    return sorted((projects.summary(db, p, names.get(p.org_id, "")) for p in db.scalars(select(Project).where(*where))),
                  key=lambda p: (p["due"] or "9999", p["name"].lower()))


def _open_project(db, pid):
    p = get_or_404(db, Project, pid)
    if p.status in projects.CLOSED:
        raise HTTPException(400, "This project is closed. Reopen it to make changes.")
    return p


def _fill_project(db, p, data: ProjectIn):
    get_or_404(db, Organization, data.org_id)
    _check_owner(db, data.owner_id)
    if not data.name.strip():
        raise HTTPException(400, "Enter a project name")
    if data.due and data.due < data.start:
        raise HTTPException(400, "The due date is before the start date")
    p.org_id, p.name, p.description = data.org_id, data.name.strip(), data.description.strip()
    p.due, p.owner_id = data.due.isoformat() if data.due else "", data.owner_id


def project_out(db, p):
    org, tasks = db.get(Organization, p.org_id), projects.tasks_of(db, p.id)
    return projects.summary(db, p, org.name if org else "", tasks) | {"tasks": [projects.task_out(p, t) for t in tasks], "staff": _staff(db)}


@app.get("/api/projects")
def list_projects(org_id: Optional[int] = None, u: User = Depends(current_user), db=Depends(get_db)):
    return {"items": _projects(db, *([Project.org_id == org_id] if org_id else [])), "staff": _staff(db)}


@app.get("/api/my-tasks")
def my_tasks(u: User = Depends(current_user), db=Depends(get_db)):
    """Your open tasks in projects, onboardings and offboardings."""
    return projects.mine(db, u.id)


@app.post("/api/projects")
def add_project(data: ProjectNew, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    p = Project(start=data.start.isoformat(), status=data.status, created_by=u.name or u.email)
    _fill_project(db, p, data)
    text = ""
    if data.template:
        text = next((t["text"] for t in projects.templates(db) if t["slug"] == data.template), None)
        if text is None:
            raise HTTPException(404, "Template not found")
    db.add(p)
    db.flush()
    if text:
        try:
            projects.fill(db, p, text)
        except (ValueError, OverflowError) as e:
            db.rollback()
            raise HTTPException(400, f"The template can't be used. {e}")
    audit(db, request, u, "create", "project", p.id, p.org_id, p.name)
    db.commit()
    return project_out(db, p)


@app.get("/api/projects/{pid}")
def get_project(pid: int, u: User = Depends(current_user), db=Depends(get_db)):
    return project_out(db, get_or_404(db, Project, pid))


@app.put("/api/projects/{pid}")
def update_project(pid: int, data: ProjectIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    p = _open_project(db, pid)
    _fill_project(db, p, data)
    start = data.start.isoformat()
    try:
        if start != p.start:
            projects.move(db, p, start)
    except OverflowError:
        raise HTTPException(400, "Choose a realistic date")
    audit(db, request, u, "update", "project", pid, p.org_id, p.name)
    db.commit()
    return project_out(db, p)


@app.put("/api/projects/{pid}/status")
def set_project_status(pid: int, data: ProjectStatusIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    p = get_or_404(db, Project, pid)
    if data.status == "done":
        left = sum(t.state == "open" for t in projects.tasks_of(db, pid))
        if left:
            raise HTTPException(400, f"{left} task{'s' * (left != 1)} left. Finish them, or mark them as not needed.")
    if data.status != p.status:
        was_closed, p.status = p.status in projects.CLOSED, data.status
        closed = data.status in projects.CLOSED
        p.closed, p.closed_by = (utcnow(), u.name or u.email) if closed else (None, "")
        audit(db, request, u, "finish" if data.status == "done" else "reopen" if was_closed and not closed else "update", "project", pid, p.org_id, f"{p.name}: {data.status}")
        db.commit()
    return project_out(db, p)


@app.delete("/api/projects/{pid}")
def delete_project(pid: int, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    p = get_or_404(db, Project, pid)
    projects.drop(db, p)
    audit(db, request, u, "delete", "project", pid, p.org_id, p.name)
    db.commit()
    return {"ok": True}


@app.post("/api/projects/{pid}/tasks")
def add_project_task(pid: int, data: TaskIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    p = _open_project(db, pid)
    tasks = projects.tasks_of(db, pid)
    if len(tasks) >= projects.MAX_TASKS:
        raise HTTPException(400, f"A project can have up to {projects.MAX_TASKS} tasks")
    same = [t.sort for t in tasks if t.section == data.section.strip()]
    t = ProjectTask(project_id=pid, state="open", sort=max(same or [x.sort for x in tasks] or [0]) + 1)
    _fill_task(db, t, data, u)
    db.add(t)
    audit(db, request, u, "task", "project", pid, p.org_id, f"added: {t.title}")
    db.commit()
    return projects.task_out(p, t)


def _project_task(db, tid):
    t = get_or_404(db, ProjectTask, tid)
    return t, _open_project(db, t.project_id)


@app.put("/api/project-tasks/{tid}")
def update_project_task(tid: int, data: TaskIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    t, p = _project_task(db, tid)
    _fill_task(db, t, data, u)
    audit(db, request, u, "task", "project", p.id, p.org_id, f"{t.state}: {t.title}")
    db.commit()
    return projects.task_out(p, t)


@app.put("/api/project-tasks/{tid}/state")
def set_project_task_state(tid: int, data: TaskStateIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    t, p = _project_task(db, tid)
    _set_state(t, data.state, u)
    audit(db, request, u, "task", "project", p.id, p.org_id, f"{t.state}: {t.title}")
    db.commit()
    return projects.task_out(p, t)


@app.delete("/api/project-tasks/{tid}")
def delete_project_task(tid: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    t, p = _project_task(db, tid)
    db.delete(t)
    audit(db, request, u, "task", "project", p.id, p.org_id, f"deleted: {t.title}")
    db.commit()
    return {"ok": True}


@app.get("/api/project-templates")
def list_project_templates(u: User = Depends(current_user), db=Depends(get_db)):
    return projects.templates(db)


def _save_project_template(db, request, u, slug, data):
    name, text = data.name.strip(), data.text.strip()
    if not name:
        raise HTTPException(400, "Enter a template name")
    try:
        checklists.parse(text)
    except ValueError as e:
        raise HTTPException(400, str(e))
    own = get_setting(db, "project_templates") or {}
    own[slug] = {"name": name, "text": text}
    put_setting(db, "project_templates", own)
    audit(db, request, u, "update", "project template", detail=name)
    db.commit()
    return next(t for t in projects.templates(db) if t["slug"] == slug)


@app.post("/api/project-templates")
def add_project_template(data: ProjectTemplateIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    return _save_project_template(db, request, u, f"custom-{secrets.token_hex(4)}", data)


@app.put("/api/project-templates/{name}")
def save_project_template(name: str, data: ProjectTemplateIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    if name not in {t["slug"] for t in projects.templates(db)}:
        raise HTTPException(404, "Template not found")
    return _save_project_template(db, request, u, name, data)


@app.delete("/api/project-templates/{name}")
def delete_project_template(name: str, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    """Deletes a template added here, or puts a built-in one back the way it was."""
    own = get_setting(db, "project_templates") or {}
    old = own.pop(name, None)
    if not old:
        raise HTTPException(404, "There are no changes to remove")
    put_setting(db, "project_templates", own)
    audit(db, request, u, "delete", "project template", detail=old["name"])
    db.commit()
    return {"ok": True}


@app.post("/api/projects/{pid}/template")
def project_as_template(pid: int, data: NameIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    """Saves a project's tasks as a new template."""
    p = get_or_404(db, Project, pid)
    text = projects.as_template(p, projects.tasks_of(db, pid))
    return _save_project_template(db, request, u, f"custom-{secrets.token_hex(4)}", ProjectTemplateIn.model_construct(name=data.name, text=text))


# --------------------------------------------------------------------------- onboarding and offboarding documents
class GenerateIn(BaseModel):
    template: str


class PaperIn(BaseModel):
    kind: str = Field(pattern="^(onboarding|offboarding)$")
    name: str = Field(min_length=1, max_length=150)
    body: str = Field(min_length=1, max_length=100000)


class CompanyIn(BaseModel):
    name: str = Field("", max_length=200)
    address: str = Field("", max_length=300)
    phone: str = Field("", max_length=60)
    email: str = Field("", max_length=200)
    website: str = Field("", max_length=200)


@app.get("/api/paperwork")
def list_paperwork(u: User = Depends(current_user), db=Depends(get_db)):
    return {"templates": paperwork.templates(db), "placeholders": paperwork.PLACEHOLDERS, "company": paperwork.company(db),
            "letterhead": paperwork.letterhead(db)}


@app.post("/api/checklists/{cid}/documents")
def generate_document(cid: int, data: GenerateIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    c = get_or_404(db, Checklist, cid)
    t = next((t for t in paperwork.templates(db) if t["slug"] == data.template and t["kind"] == c.kind), None)
    if not t:
        raise HTTPException(404, "Choose a document")
    d, missing = paperwork.generate(db, c, t)
    d.updated_by = u.email
    db.add(d)
    db.flush()
    if t["slug"] not in paperwork.FROM_CLIENT:
        db.add(BrandedDocument(document_id=d.id))
    db.add(DocumentVersion(document_id=d.id, title=d.title, body=d.body, author=u.email))
    audit(db, request, u, "create", "document", d.id, d.org_id, d.title)
    db.commit()
    return {"id": d.id, "title": d.title, "missing": missing}


@app.put("/api/company")
def save_company(data: CompanyIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    put_setting(db, "company", {k: v.strip() for k, v in data.model_dump().items()})
    audit(db, request, u, "update", "company details")
    db.commit()
    return paperwork.company(db)


class BrandingIn(BaseModel):
    color: str = Field(pattern="^#[0-9a-fA-F]{6}$")
    logo: Optional[str] = Field(None, max_length=1_400_000)  # a data: address, "" for the built-in logo, or nothing to keep the current one


@app.put("/api/branding")
def save_branding(data: BrandingIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    own = {"logo": (get_setting(db, "branding") or {}).get("logo", ""), "color": data.color.lower()}
    if data.logo is not None:
        own["logo"] = ""
    if data.logo:
        try:
            raw = base64.b64decode(data.logo.partition(",")[2], validate=True)
        except ValueError:
            raw = b""
        mime = _file_type(raw[:16])
        if not mime.startswith("image/"):
            raise HTTPException(400, "Choose a PNG, JPEG, GIF or WebP image")
        own["logo"] = f"data:{mime};base64,{base64.b64encode(raw).decode()}"
    put_setting(db, "branding", own)
    audit(db, request, u, "update", "document branding")
    db.commit()
    return paperwork.letterhead(db)


@app.post("/api/paperwork")
def add_paperwork(data: PaperIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    return _save_paper(db, request, u, f"custom-{secrets.token_hex(4)}", data)


@app.put("/api/paperwork/{name}")
def save_paperwork(name: str, data: PaperIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    if name not in {t["slug"] for t in paperwork.templates(db)}:
        raise HTTPException(404, "Template not found")
    return _save_paper(db, request, u, name, data)


def _save_paper(db, request, u, slug, data):
    bad = paperwork.unknown(data.body)
    if bad:
        raise HTTPException(400, "Unknown placeholder: " + ", ".join("{{" + x[:40] + "}}" for x in bad[:5]))
    own = get_setting(db, "paperwork") or {}
    own[slug] = {"kind": data.kind, "name": data.name.strip(), "body": data.body}
    put_setting(db, "paperwork", own)
    audit(db, request, u, "update", "document template", detail=data.name)
    db.commit()
    return next(t for t in paperwork.templates(db) if t["slug"] == slug)


@app.delete("/api/paperwork/{name}")
def delete_paperwork(name: str, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    """Deletes a template added here, or puts a built-in one back the way it was."""
    own = get_setting(db, "paperwork") or {}
    old = own.pop(name, None)
    if not old:
        raise HTTPException(404, "There are no changes to remove")
    put_setting(db, "paperwork", own)
    audit(db, request, u, "delete", "document template", detail=old["name"])
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- relations
KINDS = {"record": Record, "password": Password, "document": Document, "org": Organization}


class RelIn(BaseModel):
    a_kind: str
    a_id: int
    b_kind: str
    b_id: int
    note: str = ""


def _label(db, kind, oid):
    obj = db.get(KINDS[kind], oid)
    if not obj:
        return None
    if kind == "record":
        t = db.get(RecordType, obj.type_id)
        return {"kind": kind, "id": oid, "label": obj.name, "sub": t.name if t else "", "icon": t.icon if t else "box"}
    if kind == "password":
        return {"kind": kind, "id": oid, "label": obj.name, "sub": "Password", "icon": "key-round"}
    if kind == "document":
        return {"kind": kind, "id": oid, "label": obj.title, "sub": "Document", "icon": "file-text"}
    return {"kind": kind, "id": oid, "label": obj.name, "sub": "Organization", "icon": "building-2"}


def _drop_links(db, kind, oid):
    """Keep the link but empty it, so the next sync does not bring the item back."""
    for x in db.scalars(select(ExternalLink).where(ExternalLink.kind == kind, ExternalLink.obj_id == oid)):
        x.obj_id = None


def _drop_relations(db, kind, oid):
    for r in db.scalars(select(Relation).where(or_((Relation.a_kind == kind) & (Relation.a_id == oid),
                                                   (Relation.b_kind == kind) & (Relation.b_id == oid)))):
        db.delete(r)


@app.get("/api/relations")
def get_relations(kind: str, id: int, u: User = Depends(current_user), db=Depends(get_db)):
    out = []
    for r in db.scalars(select(Relation).where(or_((Relation.a_kind == kind) & (Relation.a_id == id),
                                                   (Relation.b_kind == kind) & (Relation.b_id == id)))):
        other = (r.b_kind, r.b_id) if (r.a_kind, r.a_id) == (kind, id) else (r.a_kind, r.a_id)
        lab = _label(db, *other)
        if lab:
            lab.update({"relation_id": r.id, "note": r.note})
            out.append(lab)
    # Reverse "ref" fields: records whose data points at this record
    if kind == "record":
        for rec in db.scalars(select(Record).where(cast(Record.data, String).like(f"%{id}%"))):
            t = db.get(RecordType, rec.type_id)
            for f in t.fields:
                if f["type"] == "ref" and str((rec.data or {}).get(f["key"], "")) == str(id):
                    out.append({"kind": "record", "id": rec.id, "label": rec.name, "sub": f"{t.name} ({f['label']})",
                                "icon": t.icon, "relation_id": None, "note": "via field"})
    return out


@app.post("/api/relations")
def add_relation(data: RelIn, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    if data.a_kind not in KINDS or data.b_kind not in KINDS:
        raise HTTPException(400, "Bad kind")
    if not _label(db, data.a_kind, data.a_id) or not _label(db, data.b_kind, data.b_id):
        raise HTTPException(404, "Object not found")
    r = Relation(**data.model_dump())
    db.add(r)
    audit(db, request, u, "link", data.a_kind, data.a_id, detail=f"{data.b_kind}:{data.b_id}")
    db.commit()
    return {"id": r.id}


@app.delete("/api/relations/{rid}")
def del_relation(rid: int, request: Request, u: User = Depends(editor), db=Depends(get_db)):
    r = get_or_404(db, Relation, rid)
    db.delete(r)
    audit(db, request, u, "unlink", r.a_kind, r.a_id, detail=f"{r.b_kind}:{r.b_id}")
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- search
@app.get("/api/search")
def search(q: str, u: User = Depends(current_user), db=Depends(get_db)):
    q = q.strip()
    if len(q) < 2:
        return []
    like = f"%{q.lower()}%"
    orgs = {o.id: o for o in db.scalars(select(Organization))}
    types = {t.id: t for t in db.scalars(select(RecordType))}
    res = []
    for o in orgs.values():
        if q.lower() in o.name.lower() or q.lower() in (o.short_name or "").lower():
            res.append({"kind": "org", "id": o.id, "label": o.name, "sub": o.org_type, "icon": "building-2"})
    for p in db.scalars(select(Project).where(or_(func.lower(Project.name).like(like), func.lower(Project.description).like(like))).limit(30)):
        res.append({"kind": "project", "id": p.id, "label": p.name, "icon": "folder-kanban",
                    "sub": f"Project · {orgs[p.org_id].name if p.org_id in orgs else ''}"})
    for r in db.scalars(select(Record).where(or_(func.lower(Record.name).like(like), func.lower(cast(Record.data, String)).like(like),
                                                 func.lower(Record.tags).like(like))).limit(60)):
        t = types.get(r.type_id)
        match = next((f"{f['label']}: {r.data.get(f['key'])}" for f in t.fields
                      if q.lower() in str((r.data or {}).get(f["key"], "")).lower()), "") if t else ""
        res.append({"kind": "record", "id": r.id, "label": r.name, "icon": t.icon if t else "box",
                    "sub": f"{t.name if t else ''} · {orgs[r.org_id].name if r.org_id in orgs else ''}" + (f" · {match}" if match else ""),
                    "archived": r.archived})
    for p in db.scalars(select(Password).where(or_(func.lower(Password.name).like(like), func.lower(Password.username).like(like),
                                                   func.lower(Password.url).like(like))).limit(30)):
        res.append({"kind": "password", "id": p.id, "label": p.name, "icon": "key-round",
                    "sub": f"Password · {p.username} · {orgs[p.org_id].name if p.org_id in orgs else ''}"})
    for d in db.scalars(select(Document).where(or_(func.lower(Document.title).like(like), func.lower(Document.body).like(like),
                                                   func.lower(Document.tags).like(like))).limit(30)):
        res.append({"kind": "document", "id": d.id, "label": d.title, "icon": "file-text",
                    "sub": f"Document · {orgs[d.org_id].name if d.org_id in orgs else 'Global KB'} · {d.folder}"})
    return res


# --------------------------------------------------------------------------- health / expirations / dashboard
CORE_TYPES = ["contact", "location", "network", "configuration", "backup", "internet"]


def org_health(db, org_id):
    """Documentation health score (0-100) with actionable findings."""
    types = {t.id: t for t in db.scalars(select(RecordType))}
    recs = db.scalars(select(Record).where(Record.org_id == org_id, Record.archived == False)).all()  # noqa: E712
    findings = []
    # 1. Completeness of required fields (30)
    incomplete = []
    for r in recs:
        t = types.get(r.type_id)
        virtual = (r.data or {}).get("kind") == "Virtual Machine"  # has no serial number
        miss = [f["label"] for f in (t.fields if t else []) if f.get("required") and not (r.data or {}).get(f["key"])
                and not (virtual and f["key"] == "serial")]
        if miss:
            incomplete.append((r, miss))
    completeness = 1 - len(incomplete) / len(recs) if recs else 0
    for r, miss in incomplete[:10]:
        findings.append({"severity": "low", "text": f"{r.name}: missing {', '.join(m.lower() for m in miss)}", "kind": "record", "id": r.id})
    # 2. Coverage of core documentation areas (25)
    present = {types[r.type_id].slug for r in recs if r.type_id in types}
    missing_core = [s for s in CORE_TYPES if s not in present]
    names = {t.slug: t.name for t in types.values()}
    for s in missing_core:
        findings.append({"severity": "medium", "text": f"No {' '.join(w if w.isupper() else w.lower() for w in names.get(s, s).split())} documented", "kind": "type", "id": s})
    coverage = 1 - len(missing_core) / len(CORE_TYPES)
    # 3. Documents fresh (15)
    docs = db.scalars(select(Document).where(Document.org_id == org_id)).all()
    stale = [d for d in docs if doc_out(d, False)["stale"]]
    if not docs:
        findings.append({"severity": "medium", "text": "No documents or runbooks yet", "kind": "documents"})
    for d in stale[:10]:
        findings.append({"severity": "low", "text": f"Document '{d.title}' is overdue for review", "kind": "document", "id": d.id})
    doc_score = (1 - len(stale) / len(docs)) if docs else 0
    # 4. Passwords rotation (15)
    pws = db.scalars(select(Password).where(Password.org_id == org_id)).all()
    overdue = [p for p in pws if pw_out(p)["overdue"]]
    for p in overdue[:10]:
        findings.append({"severity": "high", "text": f"Password '{p.name}' is overdue for rotation", "kind": "password", "id": p.id})
    pw_score = (1 - len(overdue) / len(pws)) if pws else 0.5
    # 5. Expirations (15)
    exp = expirations(db, org_id, 30)
    expired = [e for e in exp if e["days_left"] < 0]
    for e in exp[:10]:
        sev = "high" if e["days_left"] < 0 else "medium"
        d = e["days_left"]
        msg = f"{e['name']}: {e['field'].lower()} {e['date']} ({str(-d) + ' days ago' if d < 0 else 'in ' + str(d) + ' days'})"
        findings.append({"severity": sev, "text": msg, "kind": "record", "id": e["record_id"]})
    tracked = sum(1 for r in recs for f in (types[r.type_id].fields if r.type_id in types else []) if f.get("expiry") and (r.data or {}).get(f["key"]))
    exp_score = 1 - (len(expired) / tracked) if tracked else 1
    score = round(completeness * 30 + coverage * 25 + doc_score * 15 + pw_score * 15 + exp_score * 15)
    if not recs and not docs and not pws:
        score = 0
    order = {"high": 0, "medium": 1, "low": 2}
    return {"score": score, "findings": sorted(findings, key=lambda f: order[f["severity"]]),
            "parts": {"completeness": round(completeness * 100), "coverage": round(coverage * 100),
                      "documents": round(doc_score * 100), "passwords": round(pw_score * 100), "expirations": round(exp_score * 100)}}


@app.get("/api/dashboard")
def dashboard(u: User = Depends(current_user), db=Depends(get_db)):
    orgs = db.scalars(select(Organization).order_by(Organization.name)).all()
    orgmap = {o.id: o.name for o in orgs}
    pws = db.scalars(select(Password)).all()
    docs = db.scalars(select(Document)).all()
    recent = db.scalars(select(Audit).where(Audit.action.in_(["create", "update", "delete", "reveal", "reviewed"]))
                        .order_by(Audit.ts.desc()).limit(25)).all()
    return {
        "totals": {"organizations": len(orgs),
                   "records": db.scalar(select(func.count(Record.id)).where(Record.archived == False)),  # noqa: E712
                   "passwords": len(pws), "documents": len(docs)},
        "expirations": expirations(db),
        "checklists": _summaries(db, active=True),
        "projects": _projects(db, Project.status == "active"),
        "rotation_due": [pw_out(p) | {"org_name": orgmap.get(p.org_id, "")} for p in pws if pw_out(p)["overdue"]],
        "stale_docs": [doc_out(d, False) | {"org_name": orgmap.get(d.org_id, "Global KB")} for d in docs if doc_out(d, False)["stale"]][:25],
        "health": sorted([{"org_id": o.id, "name": o.name, "score": org_health(db, o.id)["score"]} for o in orgs], key=lambda x: x["score"]),
        "recent": [{"ts": iso(a.ts), "user": a.user, "action": a.action, "kind": a.kind, "obj_id": a.obj_id,
                    "detail": a.detail, "org_name": orgmap.get(a.org_id, "")} for a in recent],
    }


@app.get("/api/audit")
def audit_log(limit: int = 200, org_id: Optional[int] = None, action: str = "", u: User = Depends(admin), db=Depends(get_db)):
    stmt = select(Audit)
    if org_id:
        stmt = stmt.where(Audit.org_id == org_id)
    if action:
        stmt = stmt.where(Audit.action == action)
    return [{"ts": iso(a.ts), "user": a.user, "action": a.action, "kind": a.kind, "obj_id": a.obj_id, "org_id": a.org_id,
             "detail": a.detail, "ip": a.ip} for a in db.scalars(stmt.order_by(Audit.ts.desc()).limit(min(limit, 2000)))]


# --------------------------------------------------------------------------- exports
@app.get("/api/orgs/{oid}/export.md", response_class=PlainTextResponse)
def export_markdown(oid: int, request: Request, u: User = Depends(current_user), db=Depends(get_db)):
    """IT Environment Handbook for one organization (no secrets)."""
    o = get_or_404(db, Organization, oid)
    types = db.scalars(select(RecordType).order_by(RecordType.sort)).all()
    recs = db.scalars(select(Record).where(Record.org_id == oid, Record.archived == False).order_by(Record.name)).all()  # noqa: E712
    names = {r.id: r.name for r in recs}
    h, lang = org_health(db, oid), language.current(db)

    def say(text):
        return language.word(lang, text)
    L = [f"# {o.name} - {say('IT Environment Handbook')}", "",
         f"_{say('Generated by')} {APP_NAME} {say('on')} {utcnow():%Y-%m-%d %H:%M} UTC · {say('Documentation health')}: {h['score']}/100_", ""]
    if o.description:
        L += [o.description, ""]
    if o.quick_notes:
        L += [f"## {say('Quick Notes')}", "", o.quick_notes, ""]
    for t in types:
        rows = [r for r in recs if r.type_id == t.id]
        if not rows:
            continue
        L += [f"## {language.field(lang, t.name)}", ""]
        for r in rows:
            L += [f"### {r.name}", ""]
            for f in t.fields:
                v = (r.data or {}).get(f["key"])
                if v in (None, "", False):
                    continue
                if f["type"] == "ref":
                    v = names.get(int(v), v) if str(v).isdigit() else v
                if f["type"] == "bool":
                    v = say("Yes")
                if f["type"] == "select":
                    v = language.field(lang, v)
                if f["type"] == "textarea":
                    L += [f"**{language.field(lang, f['label'])}:**", "", str(v), ""]
                else:
                    L.append(f"- **{language.field(lang, f['label'])}:** {v}")
            L.append("")
    pws = db.scalars(select(Password).where(Password.org_id == oid).order_by(Password.category, Password.name)).all()
    if pws:
        L += [f"## {say('Credentials Index (secrets stored in vault only)')}", "", f"| {say('Name')} | {say('Category')} | {say('Username')} | URL |", "|---|---|---|---|"]
        L += [f"| {p.name} | {p.category} | {p.username} | {p.url} |" for p in pws]
        L.append("")
    for d in db.scalars(select(Document).where(Document.org_id == oid).order_by(Document.folder, Document.title)):
        L += [f"## {say('Procedure')}: {d.title}", f"_{say('Folder')}: {d.folder} · {say('Updated')} {d.updated:%Y-%m-%d} {say('by')} {d.updated_by}_", "", d.body, ""]
    audit(db, request, u, "export", "org", oid, oid, "markdown")
    db.commit()
    return PlainTextResponse("\n".join(L), headers={"Content-Disposition": f'attachment; filename="{re.sub(r"[^A-Za-z0-9_-]+", "_", o.name)}_Handbook.md"'})


@app.get("/api/backup")
def full_backup(request: Request, include_secrets: bool = False, u: User = Depends(admin), db=Depends(get_db)):
    """JSON export of everything. Secrets are only included (decrypted) when explicitly requested."""
    def rows(model, fn):
        return [fn(x) for x in db.scalars(select(model))]
    data = {
        "app": APP_NAME, "version": VERSION, "exported": iso(utcnow()),
        "organizations": rows(Organization, org_out),
        "types": rows(RecordType, type_out),
        "records": rows(Record, record_out),
        "documents": rows(Document, doc_out),
        "relations": rows(Relation, lambda r: {"a_kind": r.a_kind, "a_id": r.a_id, "b_kind": r.b_kind, "b_id": r.b_id, "note": r.note}),
        "checklists": rows(Checklist, lambda c: checklists.summary(db, c, "") | {"tasks": [checklists.task_out(t) for t in checklists.tasks_of(db, c.id)]}),
        "projects": rows(Project, lambda p: projects.summary(db, p, "") | {"tasks": [projects.task_out(p, t) for t in projects.tasks_of(db, p.id)]}),
        "passwords": rows(Password, lambda p: pw_out(p) | ({"password": decrypt(p.secret_enc), "notes": decrypt(p.notes_enc)} if include_secrets else {})),
    }
    audit(db, request, u, "backup", "system", detail=f"include_secrets={include_secrets}")
    db.commit()
    return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="rhinodocs-backup-{date.today()}.json"'})


# --------------------------------------------------------------------------- integrations
@app.get("/api/integrations")
def integrations_status(u: User = Depends(current_user), db=Depends(get_db)):
    env = get_setting(db, "env_sync") or {}
    st = integrations.status()
    for k in st:
        st[k] |= {x: (env.get(k) or {}).get(x) for x in ("last_run", "last_ok", "error")}
    return st | {"schedule": {"interval": env.get("interval") or 0, "create_orgs": env.get("create_orgs", True)}}


class EnvSyncIn(BaseModel):
    interval: int = Field(ge=0, le=10080)
    create_orgs: bool = True


@app.put("/api/integrations/schedule")
def integrations_schedule(data: EnvSyncIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    put_setting(db, "env_sync", (get_setting(db, "env_sync") or {}) | data.model_dump())
    audit(db, request, u, "update", "integration", detail=f"Snipe-IT and TacticalRMM schedule: every {data.interval} minutes")
    db.commit()
    return {"ok": True}


class SyncIn(BaseModel):
    create_orgs: bool = True


@app.post("/api/integrations/{name}/sync")
def integrations_sync(name: str, data: SyncIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    if name not in ("snipeit", "tacticalrmm"):
        raise HTTPException(404, "Unknown integration")
    try:
        return sync.run_env(name, u.email, data.create_orgs)
    except integrations.IntegrationError as e:
        raise HTTPException(400, str(e))


class ConnectionIn(BaseModel):
    kind: str = ""
    name: str = Field(min_length=1, max_length=200)
    org_id: Optional[int] = None
    settings: dict[str, Any] = {}  # blank secrets keep the saved value
    interval: int = Field(0, ge=0, le=10080)
    create_orgs: bool = False
    create_items: bool = True


def connection_out(c):
    spec = connectors.CATALOG[c.kind]
    return {"id": c.id, "kind": c.kind, "service": spec["name"], "name": c.name, "org_id": c.org_id, "settings": c.settings,
            "interval": c.interval, "create_orgs": c.create_orgs, "create_items": c.create_items, "last_run": iso(c.last_run),
            "last_ok": iso(c.last_ok), "last_result": c.last_result, "last_error": c.last_error, "once": spec["once"],
            "running": str(c.id) in sync.running}


def _fill_connection(db, c, data: ConnectionIn, saved: dict):
    spec = connectors.CATALOG[c.kind]
    if data.org_id:
        get_or_404(db, Organization, data.org_id)
    elif data.create_items and not spec["by_name"]:
        raise HTTPException(400, f"Choose an organization. {spec['name']} doesn't say which client each item belongs to.")
    plain, hidden = {}, {}
    for f in spec["fields"]:
        v = str(data.settings.get(f["key"]) or "")
        v = v if f["secret"] else v.strip()
        if f["key"] == "url":
            v = v.rstrip("/")
            if not re.match(r"https?://[^/\s]+", v):
                raise HTTPException(400, "The address must start with https:// or http://")
        if f["options"] and v not in f["options"]:
            raise HTTPException(400, f"Choose a {f['label'].lower()}")
        (hidden if f["secret"] else plain)[f["key"]] = v
    if spec["self_hosted"]:
        plain["verify_tls"] = data.settings.get("verify_tls") is not False
        # Never send a saved key to a different server than the one it was entered for
        if saved and plain["url"] != (c.settings or {}).get("url") and not all(hidden.values()):
            raise HTTPException(400, "The address changed, so enter the key or password again.")
    for f in spec["fields"]:
        box = hidden if f["secret"] else plain
        if f["secret"] and not box[f["key"]]:
            box[f["key"]] = saved.get(f["key"], "")
        if not box[f["key"]]:
            raise HTTPException(400, f"{f['label']} is required")
    c.name, c.org_id, c.settings, c.secrets_enc = data.name.strip(), data.org_id, plain, encrypt(json.dumps(hidden))
    c.interval = 0 if spec["once"] else data.interval
    c.create_orgs, c.create_items = data.create_orgs and spec["by_name"], data.create_items


@app.get("/api/connections")
def list_connections(u: User = Depends(admin), db=Depends(get_db)):
    return {"catalog": {k: {x: v[x] for x in v if x != "pull"} for k, v in connectors.CATALOG.items()},
            "connections": [connection_out(c) for c in db.scalars(select(Connection).order_by(Connection.name))]}


@app.post("/api/connections")
def create_connection(data: ConnectionIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    if data.kind not in connectors.CATALOG:
        raise HTTPException(404, "Unknown integration")
    c = Connection(kind=data.kind, last_result={})
    _fill_connection(db, c, data, {})
    db.add(c)
    db.commit()
    audit(db, request, u, "create", "integration", c.id, c.org_id, c.name)
    db.commit()
    return connection_out(c)


@app.put("/api/connections/{cid}")
def update_connection(cid: int, data: ConnectionIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    c = get_or_404(db, Connection, cid)
    try:
        saved = json.loads(decrypt(c.secrets_enc))
    except ValueError:
        saved = {}
    _fill_connection(db, c, data, saved)
    audit(db, request, u, "update", "integration", cid, c.org_id, c.name)
    db.commit()
    return connection_out(c)


@app.delete("/api/connections/{cid}")
def delete_connection(cid: int, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    c = get_or_404(db, Connection, cid)
    if str(cid) in sync.running:
        raise HTTPException(409, "This integration is syncing. Try again when it finishes.")
    sync.forget(db, c)
    audit(db, request, u, "delete", "integration", cid, detail=c.name)
    db.commit()
    return {"ok": True}


@app.post("/api/connections/{cid}/sync")
def sync_connection(cid: int, u: User = Depends(admin), db=Depends(get_db)):
    get_or_404(db, Connection, cid)
    if not sync.start(cid, u.email):
        raise HTTPException(409, "This integration is already syncing.")
    return {"ok": True}


class ImportIn(BaseModel):
    org_id: int  # for logins whose collection does not match an organization
    data: dict[str, Any]


@app.post("/api/import/bitwarden")
def import_bitwarden(data: ImportIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    fallback = get_or_404(db, Organization, data.org_id)
    try:
        result = sync.import_passwords(db, connectors.bitwarden(data.data), fallback)
    except connectors.ConnectorError as e:
        raise HTTPException(400, str(e))
    audit(db, request, u, "import", "password", detail=f"Vaultwarden or Bitwarden: {result['created']} created, {result['skipped']} skipped")
    db.commit()
    return result


# --------------------------------------------------------------------------- alerts
class AlertsIn(BaseModel):
    enabled: bool = False
    days: int = Field(30, ge=1, le=365)
    hour: int = Field(8, ge=0, le=23)
    timezone: str = "UTC"
    weekly: bool = False
    app_url: str = ""
    expirations: bool = True
    rotations: bool = True
    sync_failures: bool = True
    backups: bool = True
    checklists: bool = True
    projects: bool = True
    email_to: str = ""
    email_from: str = ""
    smtp_host: str = ""
    smtp_port: int = Field(587, ge=1, le=65535)
    smtp_security: str = Field("starttls", pattern="^(starttls|ssl|none)$")
    smtp_user: str = ""
    smtp_password: str = ""  # blank secrets keep the saved value
    teams_url: str = ""
    slack_url: str = ""
    clear: list[str] = []  # secrets to remove


def alerts_out(db):
    cfg, st = alerts.config(db), get_setting(db, "alert_state") or {}
    return {k: v for k, v in cfg.items() if k not in alerts.SECRETS} | {
        "saved": [k for k in alerts.SECRETS if cfg[k]], "last_sent": st.get("sent") and st["sent"] + "Z", "errors": st.get("errors") or {}}


@app.get("/api/alerts")
def get_alerts(u: User = Depends(admin), db=Depends(get_db)):
    return alerts_out(db)


@app.put("/api/alerts")
def save_alerts(data: AlertsIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    old, new = alerts.config(db), data.model_dump(exclude={"clear"})
    if not alerts.zone(new["timezone"]):
        raise HTTPException(400, "Unknown time zone")
    if new["email_to"] and new["smtp_host"] and not (new["email_from"] or new["smtp_user"]):
        raise HTTPException(400, "Enter the address emails are sent from")
    if re.search(r"[\r\n]", new["email_to"] + new["email_from"]):
        raise HTTPException(400, "Email addresses must be on one line")
    moved = (new["smtp_host"], new["smtp_port"]) != (old["smtp_host"], old["smtp_port"]) or (old["smtp_security"] != "none" and new["smtp_security"] == "none")
    if moved and new["smtp_host"] and old["smtp_password"] and not new["smtp_password"] and "smtp_password" not in data.clear:
        raise HTTPException(400, "The mail server settings changed, so enter its password again.")
    for k in alerts.SECRETS:
        new[k] = "" if k in data.clear else new[k] or old[k]
    for k, name in (("teams_url", "Teams"), ("slack_url", "Slack")):
        if new[k] and not re.match(r"https?://", new[k]):
            raise HTTPException(400, f"The {name} webhook must be a full web address")
    if new["enabled"] and not alerts.channels(new):
        raise HTTPException(400, "Set up email, Teams or Slack before turning alerts on")
    put_setting(db, "alerts", new)
    st = get_setting(db, "alert_state") or {}
    if not old["enabled"] and new["enabled"]:
        st = {}  # start fresh: the first message lists everything
    put_setting(db, "alert_state", st | {"retry": ""})
    audit(db, request, u, "update", "alerts", detail="on" if new["enabled"] else "off")
    db.commit()
    return alerts_out(db)


@app.post("/api/alerts/test")
def test_alerts(u: User = Depends(admin), db=Depends(get_db)):
    cfg = alerts.config(db)
    if not alerts.channels(cfg):
        raise HTTPException(400, "Set up email, Teams or Slack first, then save")
    lang = language.current(db)
    subject = f"{APP_NAME}: {language.word(lang, 'test message')}"
    return alerts.send(cfg, subject, f"{subject}\n\n{language.word(lang, 'Alerts from {0} will arrive here.', APP_NAME)}")


# --------------------------------------------------------------------------- language
class LanguageIn(BaseModel):
    language: str


@app.get("/api/language")
def get_language(_: User = Depends(admin), db=Depends(get_db)):
    return {"language": language.current(db)}


@app.put("/api/language")
def save_language(data: LanguageIn, request: Request, u: User = Depends(admin), db=Depends(get_db)):
    if data.language not in language.LANGUAGES:
        raise HTTPException(400, "Unknown language")
    put_setting(db, "language", data.language)
    audit(db, request, u, "update", "language", detail=data.language)
    db.commit()
    return {"language": language.current(db)}


# --------------------------------------------------------------------------- health & UI
@app.get("/health")
def health():
    return {"status": "ok", "version": VERSION}


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index(request: Request, db=Depends(get_db)):
    """The version in each address makes browsers and proxies fetch the new files after an update."""
    with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as f:
        page = f.read()
    lang = language.for_page(request, db)
    if lang != "en":
        page = page.replace('<html lang="en">', f'<html lang="{lang}">').replace(
            '<script src="/static/app.js">', f'<script src="/static/lang/{lang}.js"></script>\n<script src="/static/app.js">')
    page = re.sub(r'(="/static/[^"]+\.(?:js|css))"', rf'\1?v={VERSION}"', page)
    return Response(page, media_type="text/html", headers={"Vary": "Cookie"})
