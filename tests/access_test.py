"""Checks the client portal, file attachments, the network diagram and single sign-on.

Usage: python3 tests/access_test.py http://localhost:8890 admin@example.com password
The app must run with RHINODOCS_TEST_API_BASE set, which lets the stand-in sign-in provider use http.
"""
import base64
import hashlib
import http.cookiejar
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE, EMAIL, PASSWORD = sys.argv[1:4]
APP = "rhinodocs"
GATEWAY = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}", APP],
                         capture_output=True, text=True, check=True).stdout.strip()
ISSUER = f"http://{GATEWAY}:9998/realms/test"
CLIENT_PW = "client-test-password"
fails = []


def check(name, ok, info=""):
    print("ok  " if ok else "FAIL", name, "" if ok else info)
    if not ok:
        fails.append(name)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


class Browser:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar), NoRedirect)

    def raw(self, method, path, body=None, headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        req = urllib.request.Request(path if path.startswith("http") else BASE + path, method=method, data=body,
                                     headers={"Content-Type": "application/json", "X-RhinoDocs": "1"} | (headers or {}))
        try:
            with self.opener.open(req, timeout=60) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def api(self, method, path, body=None):
        status, _, raw = self.raw(method, path, body)
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, raw.decode(errors="replace")[:300]

    def need(self, method, path, body=None):
        status, data = self.api(method, path, body)
        if status != 200:
            raise SystemExit(f"FAIL {method} {path}: {status} {data}")
        return data

    def login(self, email, password):
        return self.api("POST", "/api/auth/login", {"email": email, "password": password})[0]

    def upload(self, kind, oid, name, content):
        status, _, raw = self.raw("POST", f"/api/files?kind={kind}&obj_id={oid}&name={urllib.parse.quote(name)}", content, {"Content-Type": "application/octet-stream"})
        return status, json.loads(raw)


def in_app(code):
    return subprocess.run(["docker", "exec", APP, "python", "-c", code], capture_output=True, text=True, check=True).stdout.strip()


admin = Browser()
check("admin signs in", admin.login(EMAIL, PASSWORD) == 200)
mine, theirs = (admin.need("POST", "/api/orgs", {"name": n, "quick_notes": f"SECRET-quick {n}", "description": "SECRET-desc"})["id"] for n in ("Portal One", "Portal Two"))


def record(org, type_, name, data=None, **kw):
    return admin.need("POST", "/api/records", {"org_id": org, "type": type_, "name": name, "data": data or {}} | kw)["id"]


other_loc = record(theirs, "location", "SECRET-other place", {"address": "x"})
loc = record(mine, "location", "Main office", {"address": "1 Main", "access": "SECRET-alarm 1234"})
fw = record(mine, "configuration", "FW-01", {"kind": "Firewall", "ip": "10.1.0.1", "notes": "SECRET-notes", "teamviewer_id": "SECRET-tv", "mgmt_url": "https://SECRET-mgmt",
                                             "location": str(loc), "rmm_id": "SECRET-rmm"}, tags="SECRET-tag")
srv = record(mine, "configuration", "SRV-01", {"kind": "Server", "location": str(other_loc)})
record(mine, "configuration", "SECRET-archived", {"kind": "Server"})
arch = next(r for r in admin.need("GET", f"/api/records?org_id={mine}&type=configuration") if r["name"] == "SECRET-archived")
admin.need("PUT", f"/api/records/{arch['id']}", {"org_id": mine, "type": "configuration", "name": "SECRET-archived", "data": {}, "archived": True})
bkp = record(mine, "backup", "SECRET-backup", {"product": "Veeam", "scope": "all"})
other_rec = record(theirs, "configuration", "SECRET-other server", {"kind": "Server"})
app_rec = record(mine, "application", "ERP", {"hosted_on": str(srv)})
pw = admin.need("POST", "/api/passwords", {"org_id": mine, "name": "SECRET-pw", "username": "SECRET-user", "password": "SECRET-value"})["id"]
doc = admin.need("POST", "/api/documents", {"org_id": mine, "title": "Support hours", "body": "Call us"})["id"]
hidden_doc = admin.need("POST", "/api/documents", {"org_id": mine, "title": "SECRET-runbook", "body": "SECRET-body"})["id"]
other_doc = admin.need("POST", "/api/documents", {"org_id": theirs, "title": "SECRET-other doc", "body": "SECRET"})["id"]
kb = admin.need("POST", "/api/documents", {"org_id": None, "title": "SECRET-kb", "body": "SECRET"})["id"]
for a, b, note in ((fw, srv, "SECRET-link"), (fw, bkp, ""), (srv, other_rec, "")):
    admin.need("POST", "/api/relations", {"a_kind": "record", "a_id": a, "b_kind": "record", "b_id": b, "note": note})

# --- files
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
s, rack = admin.upload("record", fw, "../../etc/Rack front é.png", PNG)
check("file uploaded, path removed from its name", s == 200 and rack["name"] == "Rack front é.png" and rack["mime"] == "image/png" and rack["size"] == len(PNG), rack)
s, h, body = admin.raw("GET", f"/api/files/{rack['id']}")
check("image opens in the browser unchanged", s == 200 and body == PNG and h["Content-Type"] == "image/png" and h["Content-Disposition"].startswith("inline"), dict(h))
_, page = admin.upload("org", mine, "SECRET-page.png", b"<html><script>alert(1)</script>")
s, h, _ = admin.raw("GET", f"/api/files/{page['id']}")
check("a web page named .png is only ever a download", h["Content-Type"] == "application/octet-stream" and h["Content-Disposition"].startswith("attachment") and h["X-Content-Type-Options"] == "nosniff", dict(h))
_, svg = admin.upload("org", mine, "SECRET-x.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>")
check("SVG is a download", svg["mime"] == "")
check("too large is refused", admin.upload("org", mine, "big.bin", b"x" * (25 * 1024 * 1024 + 1))[0] == 413)
check("empty is refused", admin.upload("org", mine, "empty.txt", b"")[0] == 400)
check("files need a real parent", admin.upload("record", 999999, "a.txt", b"x")[0] == 404 and admin.upload("password", pw, "a.txt", b"x")[0] == 400)
_, other_file = admin.upload("org", theirs, "SECRET-other.pdf", b"%PDF-1.4 other")
_, doc_file = admin.upload("document", doc, "Guide.pdf", b"%PDF-1.4 guide")
_, kb_file = admin.upload("document", kb, "SECRET-kb.pdf", b"%PDF-1.4 kb")
for f in (rack, other_file, doc_file):
    admin.need("PUT", f"/api/files/{f['id']}/shared", {"shared": True})
check("knowledge base can't be shared", admin.api("PUT", f"/api/files/{kb_file['id']}/shared", {"shared": True})[0] == 400 and admin.api("PUT", f"/api/documents/{kb}/shared", {"shared": True})[0] == 400)
for d in (doc, other_doc):
    admin.need("PUT", f"/api/documents/{d}/shared", {"shared": True})
check("organization lists all its files", len(admin.need("GET", f"/api/orgs/{mine}/files")) == 4)
check("no partial files left behind", in_app("import os; print(sum(f.endswith('.part') for f in os.listdir('/data/files')))") == "0")

# --- client user
check("a client needs an organization", admin.api("POST", "/api/users", {"email": "c@one.test", "role": "client", "password": CLIENT_PW})[0] == 400
      and not any(u["email"] == "c@one.test" for u in admin.need("GET", "/api/users")))
cid = admin.need("POST", "/api/users", {"email": "c@one.test", "name": "Cleo", "role": "client", "password": CLIENT_PW, "org_id": mine})["id"]
client = Browser()
check("client signs in", client.login("c@one.test", CLIENT_PW) == 200 and client.need("GET", "/api/auth/me")["org_id"] == mine)
p = client.need("GET", "/api/portal")
text = json.dumps(p)
check("portal shows the organization", sorted(r["name"] for r in p["records"]) == ["ERP", "FW-01", "Main office", "SRV-01"] and p["org"]["id"] == mine, p["records"])
check("portal leaves out everything internal", "SECRET" not in text, re.findall(r"SECRET[\w-]*(?: \w+)?", text))
check("portal shows linked names", next(r for r in p["records"] if r["id"] == fw)["data"]["location"] == "Main office" and "location" not in next(r for r in p["records"] if r["id"] == srv)["data"])
check("only shared documents and files", [d["id"] for d in p["documents"]] == [doc] and sorted(f["id"] for f in p["files"]) == sorted([rack["id"], doc_file["id"]]), (p["documents"], p["files"]))
check("shared document opens", client.need("GET", f"/api/portal/documents/{doc}")["body"] == "Call us")
check("shared file opens", client.raw("GET", f"/api/portal/files/{rack['id']}")[2] == PNG)
for what, path in (("unshared document", f"documents/{hidden_doc}"), ("another client's document", f"documents/{other_doc}"), ("knowledge base", f"documents/{kb}"),
                   ("unshared file", f"files/{page['id']}"), ("another client's file", f"files/{other_file['id']}"), ("knowledge base file", f"files/{kb_file['id']}")):
    check(f"client can't open: {what}", client.api("GET", f"/api/portal/{path}")[0] == 404 and client.api("GET", f"/api/portal/{path}?org_id={theirs}")[0] == 404)
check("client can't ask for another organization", client.api("GET", f"/api/portal?org_id={theirs}")[0] == 404 and client.api("GET", f"/api/portal/diagram?org_id={theirs}")[0] == 404)
g = client.need("GET", "/api/portal/diagram")
check("client diagram has only portal items", sorted(n["name"] for n in g["nodes"]) == ["ERP", "FW-01", "SRV-01"] and len(g["edges"]) == 2 and "SECRET" not in json.dumps(g), g)
g = admin.need("GET", f"/api/orgs/{mine}/diagram")
check("staff diagram has links, fields and labels", {(e["a"], e["b"]): e["note"] for e in g["edges"]} == {(min(fw, srv), max(fw, srv)): "SECRET-link", (min(fw, bkp), max(fw, bkp)): "", (min(srv, app_rec), max(srv, app_rec)): "Hosted On"}, g["edges"])

# --- every endpoint in the app, tried as a client with real IDs
spec = admin.need("GET", "/openapi.json")
OPEN = {"/api/setup", "/api/auth/login", "/api/auth/logout", "/api/auth/me", "/api/auth/password", "/api/auth/sso/login", "/api/auth/sso/callback", "/health", "/",
        "/api/auth/authenticator/setup", "/api/auth/authenticator/enable", "/api/auth/authenticator/recovery-codes", "/api/auth/authenticator/disable",
        "/api/portal", "/api/portal/diagram", "/api/portal/documents/{did}", "/api/portal/files/{fid}"}
ids = {"oid": mine, "rid": fw, "pid": pw, "did": doc, "fid": rack["id"], "uid": cid, "tid": 1, "kid": 1, "cid": 1, "name": "snipeit"}
tried, leaks = 0, []
for path, methods in spec["paths"].items():
    if path in OPEN:
        continue
    for method, op in methods.items():
        url = path.format(**ids)
        extra = {"kind": "record", "id": fw, "obj_id": fw, "q": "FW", "name": "x", "org_id": mine}
        qs = urllib.parse.urlencode({x["name"]: extra[x["name"]] for x in op.get("parameters", []) if x["in"] == "query" and x["name"] in extra})
        status, data = client.api(method.upper(), f"{url}?{qs}", {} if method in ("post", "put") else None)
        tried += 1
        if status != 403:
            leaks.append((method, path, status, str(data)[:120]))
check(f"client is refused by all {tried} staff endpoints", tried > 60 and not leaks, leaks)
check("client data wasn't changed by that", admin.need("GET", f"/api/records/{fw}")["name"] == "FW-01")
anon = Browser()
check("portal needs sign-in", all(anon.api("GET", x)[0] == 401 for x in ("/api/portal", "/api/portal/diagram", f"/api/portal/files/{rack['id']}", f"/api/files/{rack['id']}")))
check("staff can preview a portal", admin.need("GET", f"/api/portal?org_id={theirs}")["org"]["id"] == theirs)

# --- changes that must take access away
types = [t["slug"] for t in admin.need("GET", "/api/portal-settings") if t["shown"]]
check("backups and vendors are off by default", "backup" not in types and "vendor" not in types and "configuration" in types, types)
admin.need("PUT", "/api/portal-settings", {"types": ["contact"]})
check("turning a type off hides it", not client.need("GET", "/api/portal")["records"] and not client.need("GET", "/api/portal/diagram")["nodes"])
admin.need("PUT", "/api/portal-settings", {"types": types})
d = admin.need("GET", f"/api/documents/{other_doc}")
admin.need("PUT", f"/api/documents/{other_doc}", {"org_id": mine, "title": d["title"], "body": d["body"]})
check("a moved document stops being shared", client.api("GET", f"/api/portal/documents/{other_doc}")[0] == 404)
admin.need("PUT", f"/api/files/{rack['id']}/shared", {"shared": False})
check("unsharing works at once", client.api("GET", f"/api/portal/files/{rack['id']}")[0] == 404)
tech = admin.need("POST", "/api/users", {"email": "t@staff.test", "role": "editor", "password": CLIENT_PW})["id"]
tb = Browser()
tb.login("t@staff.test", CLIENT_PW)
key = tb.need("POST", "/api/apikeys", {"name": "k"})["key"]
check("editor sees everything", tb.api("GET", "/api/orgs")[0] == 200 and Browser().raw("GET", "/api/orgs", headers={"X-API-Key": key})[0] == 200)
admin.need("PUT", f"/api/users/{tech}", {"email": "t@staff.test", "role": "client", "org_id": theirs})
check("changing staff to client works at once", tb.api("GET", "/api/orgs")[0] == 403 and Browser().raw("GET", "/api/orgs", headers={"X-API-Key": key})[0] == 401)
viewer = admin.need("POST", "/api/users", {"email": "v@staff.test", "role": "viewer", "password": CLIENT_PW})["id"]
vb = Browser()
vb.login("v@staff.test", CLIENT_PW)
check("viewers can open files but not change them", vb.raw("GET", f"/api/files/{rack['id']}")[0] == 200 and vb.upload("org", mine, "x.txt", b"x")[0] == 403
      and vb.api("DELETE", f"/api/files/{rack['id']}")[0] == 403 and vb.api("PUT", f"/api/documents/{doc}/shared", {"shared": True})[0] == 403)

# --- backup and deleting
in_app("from app.backup import main; main()")
kept = int(in_app("import os; print(len(os.listdir('/data/backups/files')))"))
check("backup includes every file", kept == int(in_app("import os; print(len(os.listdir('/data/files')))")) and kept == 6, kept)
admin.need("DELETE", f"/api/records/{fw}")
check("deleting an item deletes its files", admin.api("GET", f"/api/files/{rack['id']}")[0] == 404 and in_app("import os; print(len(os.listdir('/data/files')))") == str(kept - 1))
in_app("from app.backup import main; main()")
check("backup keeps deleted files for a while", in_app("import os; print(len(os.listdir('/data/backups/files')))") == str(kept))
admin.need("DELETE", f"/api/orgs/{theirs}")
check("a client of a deleted organization sees nothing", tb.api("GET", "/api/portal")[0] == 403)
again = admin.need("POST", "/api/orgs", {"name": "Portal Three"})["id"]
check("nor the next organization, even with the same ID", tb.api("GET", "/api/portal")[0] == 403, again)


# --- single sign-on with a stand-in provider
tmp = tempfile.mkdtemp()
for k in ("good", "evil"):
    subprocess.run(["openssl", "genrsa", "-out", f"{tmp}/{k}.pem", "2048"], check=True, capture_output=True)
b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
modulus = subprocess.run(["openssl", "rsa", "-in", f"{tmp}/good.pem", "-modulus", "-noout"], capture_output=True, text=True, check=True).stdout.strip().split("=")[1]
person, codes, tweak = {}, {}, {}


def sign(claims, key="good", alg="RS256"):
    part = b64(json.dumps({"alg": alg, "kid": "k1", "typ": "JWT"}).encode()) + "." + b64(json.dumps(claims).encode())
    if alg == "none":
        return part + "."
    sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", f"{tmp}/{key}.pem"], input=part.encode(), capture_output=True, check=True).stdout
    return part + "." + b64(sig)


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, body, status=200):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path.endswith("/.well-known/openid-configuration"):
            return self.reply({"issuer": ISSUER, "authorization_endpoint": ISSUER + "/auth", "token_endpoint": ISSUER + "/token", "jwks_uri": ISSUER + "/certs"})
        if path.endswith("/certs"):
            return self.reply({"keys": [{"kty": "RSA", "kid": "k1", "alg": "RS256", "use": "sig", "n": b64(bytes.fromhex(modulus)), "e": "AQAB"}]})
        if path.endswith("/auth"):
            q = dict(urllib.parse.parse_qsl(query))
            code = os.urandom(8).hex()
            codes[code] = q
            self.send_response(302)
            self.send_header("Location", f"{q['redirect_uri']}?code={code}&state={q['state']}")
            return self.end_headers()
        self.reply({}, 404)

    def do_POST(self):
        f = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
        q = codes.pop(f.get("code"), None)
        pkce = q and b64(hashlib.sha256(f["code_verifier"].encode()).digest()) == q["code_challenge"] and q["code_challenge_method"] == "S256"
        if not pkce or f["client_secret"] != "idp-secret" or f["redirect_uri"] != q["redirect_uri"]:
            return self.reply({"error": "invalid_grant"}, 400)
        now = int(time.time())
        claims = {"iss": ISSUER, "aud": "docs-app", "iat": now, "exp": now + 300, "nonce": q["nonce"]} | person | tweak.get("claims", {})
        self.reply({"id_token": sign(claims, tweak.get("key", "good"), tweak.get("alg", "RS256"))})


threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 9998), Provider).serve_forever, daemon=True).start()


def sso(who, **change):
    """Sign in through the provider like a browser does. Returns (browser, where it ended)."""
    person.clear()
    person.update(who)
    tweak.clear()
    tweak.update(change)
    b, url = Browser(), "/api/auth/sso/login"
    for _ in range(3):
        status, h, _ = b.raw("GET", url)
        url = h.get("Location") or ""
        if url.startswith("/"):
            break
    return b, url


check("off until set up", admin.need("GET", "/api/setup")["sso"] == "" and sso({})[1] == "/?sso=off")
cfg = {"enabled": True, "label": "Test ID", "issuer": ISSUER, "client_id": "docs-app", "client_secret": "idp-secret", "app_url": BASE}
check("shared Microsoft address refused", "tenant" in str(admin.api("PUT", "/api/sso", cfg | {"issuer": "https://login.microsoftonline.com/common/v2.0"})[1]))
check("wrong issuer explained", admin.api("PUT", "/api/sso", cfg | {"issuer": ISSUER + "/nope"})[0] == 400)
check("new accounts can't be admins", admin.api("PUT", "/api/sso", cfg | {"role": "admin"})[0] == 400)
out = admin.need("PUT", "/api/sso", cfg)
check("secret is never returned", "idp-secret" not in json.dumps([out, admin.need("GET", "/api/sso")]) and out["redirect_uri"] == BASE + "/api/auth/sso/callback", out)
check("button appears at sign-in", anon.need("GET", "/api/setup")["sso"] == "Test ID")
check("only admins see the settings", vb.api("GET", "/api/sso")[0] == 403)
vee = {"sub": "v-1", "email": "V@staff.test", "email_verified": True, "name": "Vee"}
b, end = sso(vee)
check("existing account signs in by email", end == "/" and b.need("GET", "/api/auth/me")["email"] == "v@staff.test" and b.need("GET", "/api/auth/me")["role"] == "viewer", end)
check("then by permanent ID, after an email change", sso(vee | {"email": "new@staff.test"})[1] == "/")
check("someone else can't take the linked account", sso(vee | {"sub": "v-2"})[1] == "/?sso=linked")
check("unverified email refused", sso({"sub": "a-1", "email": EMAIL, "email_verified": False})[1] == "/?sso=unverified" and sso({"sub": "a-1", "email": EMAIL})[1] == "/?sso=unverified")
check("unknown person refused", sso({"sub": "n-1", "email": "new@x.test", "email_verified": True})[1] == "/?sso=no_account")
t = int(time.time())
for what, change in (("another key", {"key": "evil"}), ("no signature", {"alg": "none"}), ("another app", {"claims": {"aud": "other"}}), ("another issuer", {"claims": {"iss": "http://evil"}}),
                     ("an expired token", {"claims": {"iat": t - 900, "exp": t - 600}}), ("another sign-in's nonce", {"claims": {"nonce": "x"}})):
    b, end = sso(vee, **change)
    check(f"token refused: {what}", end == "/?sso=failed" and b.api("GET", "/api/auth/me")[0] == 401, end)
b = Browser()
url = b.raw("GET", "/api/auth/sso/login")[1]["Location"]
person.clear(); person.update(vee); tweak.clear()  # noqa: E702
back = b.raw("GET", url)[1]["Location"]
check("a sign-in link from another browser is refused", Browser().raw("GET", back)[1]["Location"] == "/?sso=expired")
check("a changed state is refused", b.raw("GET", re.sub(r"state=[^&]+", "state=x", back))[1]["Location"] == "/?sso=expired")
cl = {"sub": "c-1", "email": "c@one.test", "email_verified": True}
b, end = sso(cl)
check("a client can use it and stays a client", end == "/" and b.api("GET", "/api/portal")[0] == 200 and b.api("GET", "/api/orgs")[0] == 403)
admin.need("PUT", f"/api/users/{cid}", {"email": "c@one.test", "role": "client", "org_id": mine, "active": False})
check("a disabled account can't sign in", sso(cl)[1] == "/?sso=no_account" and b.api("GET", "/api/portal")[0] == 401)
admin.need("PUT", "/api/sso", cfg | {"client_secret": "", "create_users": True, "role": "editor"})
b, end = sso({"sub": "n-1", "email": "new@x.test", "email_verified": True, "name": "New"})
check("new account gets the chosen role", end == "/" and b.need("GET", "/api/auth/me")["role"] == "editor", end)
check("unlinking lets a new identity claim the account", admin.api("DELETE", f"/api/users/{viewer}/sso")[0] == 200 and sso(vee | {"sub": "v-2"})[1] == "/")
check("a new provider needs its secret", admin.api("PUT", "/api/sso", cfg | {"client_id": "other", "client_secret": ""})[0] == 400)
entra = in_app("""
from app.sso import email_of, is_entra
i = 'https://login.microsoftonline.com/t/v2.0'
print(is_entra(i), email_of(i, {'email': 'boss@x.test', 'preferred_username': 'me@x.test'}), is_entra('https://login.microsoftonline.com.evil.test/t'))""")
check("Entra's editable email is ignored", entra == "True me@x.test False", entra)
check("password sign-in still works", Browser().login(EMAIL, PASSWORD) == 200)
log = [(a["action"], a["detail"]) for a in admin.need("GET", "/api/audit?limit=500")]
check("sign-ins and failures are logged", ("login", "single sign-on") in log and sum(a == "sso_failed" for a, _ in log) > 8)
admin.need("PUT", "/api/sso", {"enabled": False})
check("turning it off removes the button", admin.need("GET", "/api/setup")["sso"] == "")

# --- browsers must not keep running old files after an update
_, h, page = admin.raw("GET", "/")
version = admin.need("GET", "/health")["version"]
links = re.findall(r'(?:src|href)="(/static/[^"]+\.(?:js|css)[^"]*)"', page.decode())
check("the page asks for this version's files", len(links) == 4 and all(x.endswith("?v=" + version) for x in links) and h["Cache-Control"] == "no-cache", links)
got = [admin.raw("GET", x) for x in links]
check("browsers check for changes", all(s == 200 and h["Cache-Control"] == "no-cache" and h["ETag"] for s, h, _ in got))
s, h, body = admin.raw("GET", links[0], headers={"If-None-Match": got[0][1]["ETag"]})
check("unchanged files aren't sent again", s == 304 and not body and h["Cache-Control"] == "no-cache", (s, len(body)))

out = subprocess.run(["docker", "logs", APP], capture_output=True, text=True)
check("no crashes in the log", "Traceback" not in out.stdout + out.stderr, (out.stdout + out.stderr)[-3000:])
sys.exit(f"{len(fails)} failed: {fails}" if fails else 0)
