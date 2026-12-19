"""Single sign-on with OpenID Connect (Microsoft Entra ID, Keycloak and others).

Authorization code flow with PKCE. The ID token's signature, issuer, audience, expiry and nonce are
all checked. An account is found by email once, then tied to the provider's permanent user ID.
"""
import base64
import hashlib
import json
import os
import secrets
import time
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from sqlalchemy import func, select

from .core import (SsoIdentity, User, decrypt, encrypt, get_setting, hash_pw, sha)

DEFAULTS = {"enabled": False, "label": "", "issuer": "", "client_id": "", "client_secret": "", "app_url": "",
            "create_users": False, "role": "viewer"}
ALGORITHMS = ("RS256", "RS384", "RS512", "PS256", "ES256", "ES384")
ENTRA_HOSTS = ("login.microsoftonline.com", "login.microsoftonline.us", "login.partner.microsoftonline.cn")
ALLOW_HTTP = bool(os.getenv("RHINODOCS_TEST_API_BASE"))  # only the automated tests set this
COOKIE, MAX_AGE = "rd_sso", 600
_found: dict[str, tuple[float, dict]] = {}


class SsoError(Exception):
    """code is shown to the person signing in, detail goes to the audit log."""
    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code, self.detail = code, detail or code


def config(db):
    return DEFAULTS | (get_setting(db, "sso") or {})


def ready(cfg):
    return bool(cfg["enabled"] and cfg["issuer"] and cfg["client_id"] and cfg["client_secret"] and cfg["app_url"])


def redirect_uri(cfg):
    return cfg["app_url"].rstrip("/") + "/api/auth/sso/callback"


def secure_url(url):
    return str(url).startswith("https://") or (ALLOW_HTTP and str(url).startswith("http://"))


def is_entra(issuer):
    return urlsplit(issuer).hostname in ENTRA_HOSTS


def discover(issuer, fresh=False):
    """The provider's own description of its addresses."""
    at, doc = _found.get(issuer, (0, None))
    if doc and not fresh and time.time() - at < 600:
        return doc
    try:
        r = httpx.get(issuer.rstrip("/") + "/.well-known/openid-configuration", timeout=10)
        r.raise_for_status()
        doc = r.json()
        urls = [doc[k] for k in ("authorization_endpoint", "token_endpoint", "jwks_uri")]
        found = doc["issuer"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        raise SsoError("failed", f"Couldn't read the provider's settings from the issuer address ({type(e).__name__})")
    if str(found).rstrip("/") != issuer.rstrip("/"):
        raise SsoError("failed", f"The provider calls itself {str(found)[:200]}. Enter that as the issuer address")
    if not all(secure_url(u) for u in urls):
        raise SsoError("failed", "The provider must use https://")
    _found[issuer] = (time.time(), doc)
    return doc


def start(cfg):
    """The provider's sign-in address, and the cookie that ties the answer to this browser."""
    doc = discover(cfg["issuer"])
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = urlencode({"client_id": cfg["client_id"], "response_type": "code", "scope": "openid email profile",
                       "redirect_uri": redirect_uri(cfg), "state": state, "nonce": nonce,
                       "code_challenge": challenge, "code_challenge_method": "S256"})
    sep = "&" if "?" in doc["authorization_endpoint"] else "?"
    cookie = encrypt(json.dumps({"state": state, "nonce": nonce, "verifier": verifier, "at": time.time()}))
    return f"{doc['authorization_endpoint']}{sep}{query}", cookie


def finish(cfg, cookie, params):
    """Check the provider's answer and return who signed in."""
    try:
        saved = json.loads(decrypt(cookie or ""))
    except ValueError:
        raise SsoError("expired", "No sign-in was started in this browser")
    if time.time() - saved["at"] > MAX_AGE or not secrets.compare_digest(saved["state"], params.get("state") or ""):
        raise SsoError("expired", "The sign-in took too long or came from another browser")
    if params.get("error") or not params.get("code"):
        raise SsoError("denied", f"The provider answered: {str(params.get('error') or 'no code')[:100]}")
    doc = discover(cfg["issuer"])
    try:
        r = httpx.post(doc["token_endpoint"], timeout=15, data={
            "grant_type": "authorization_code", "code": params["code"], "redirect_uri": redirect_uri(cfg),
            "client_id": cfg["client_id"], "client_secret": cfg["client_secret"], "code_verifier": saved["verifier"]})
        body = r.json()
        if r.status_code != 200:
            raise SsoError("failed", f"The provider refused the code: {str(body.get('error'))[:100]}")
        token = body["id_token"]
        keys = httpx.get(doc["jwks_uri"], timeout=10).json()["keys"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise SsoError("failed", f"The provider's answer couldn't be read ({type(e).__name__})")
    return check_token(cfg, doc, keys, token, saved["nonce"])


def check_token(cfg, doc, keys, token, nonce):
    try:
        head = jwt.get_unverified_header(token)
        if head.get("alg") not in ALGORITHMS:
            raise SsoError("failed", "The ID token isn't signed in a supported way")
        key = next((k for k in keys if k.get("kid") == head.get("kid") and k.get("kty") in ("RSA", "EC")), None)
        if not key:
            raise SsoError("failed", "The ID token is signed with an unknown key")
        claims = jwt.decode(token, jwt.PyJWK(key, algorithm=head["alg"]).key, algorithms=[head["alg"]], leeway=60,
                            audience=cfg["client_id"], issuer=doc["issuer"], options={"require": ["exp", "iat", "sub", "iss", "aud"]})
    except jwt.PyJWTError as e:
        raise SsoError("failed", f"The ID token was refused ({type(e).__name__})")
    if isinstance(claims["aud"], list) and len(claims["aud"]) > 1 and claims.get("azp") != cfg["client_id"]:
        raise SsoError("failed", "The ID token was made for another app")
    if not secrets.compare_digest(str(claims.get("nonce") or ""), nonce):
        raise SsoError("failed", "The ID token doesn't belong to this sign-in")
    return claims


def email_of(issuer, claims):
    """An address the provider vouches for, or an error."""
    if is_entra(issuer):
        # Entra's "email" can be set to anything by a tenant, so use the sign-in name
        email = claims.get("preferred_username")
    else:
        email = claims.get("email")
        if email and claims.get("email_verified") not in (True, "true"):
            raise SsoError("unverified", f"{email}: the provider hasn't verified this email address")
    email = str(email or "").strip().lower()
    if "@" not in email:
        raise SsoError("no_account", "The provider didn't send an email address")
    return email[:200]


def find_user(db, cfg, claims):
    """The account for this person. Returns (user, created)."""
    key = sha(f"{cfg['issuer']}\n{claims['sub']}")
    link = db.get(SsoIdentity, key)
    if link:
        u = db.get(User, link.user_id)
        if not u or not u.active:
            raise SsoError("no_account", f"{u.email if u else 'Deleted user'}: the account is disabled")
        return u, False
    email = email_of(cfg["issuer"], claims)
    u, created = db.scalar(select(User).where(func.lower(User.email) == email)), False
    if u:
        if not u.active:
            raise SsoError("no_account", f"{email}: the account is disabled")
        if db.scalar(select(SsoIdentity).where(SsoIdentity.user_id == u.id)):
            raise SsoError("linked", f"{email}: already linked to a different person at the provider")
    elif cfg["create_users"]:
        u, created = User(email=email, name=str(claims.get("name") or "")[:200], role="editor" if cfg["role"] == "editor" else "viewer",
                          pw_hash=hash_pw(secrets.token_urlsafe(32))), True
        db.add(u)
        db.flush()
    else:
        raise SsoError("no_account", f"{email}: no account with this email address")
    db.add(SsoIdentity(key=key, user_id=u.id))
    return u, created
