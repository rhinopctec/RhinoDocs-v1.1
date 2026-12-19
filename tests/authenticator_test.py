"""End-to-end test of authenticator sign-in against a running install (standard library only).

Usage: python3 tests/authenticator_test.py http://localhost:8890 admin@example.com password
Needs the container to be running on this machine, for the lockout reset tool.
"""
import base64
import hashlib
import hmac
import http.cookiejar
import json
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE, EMAIL, PASSWORD = sys.argv[1:4]
AUTH = "/api/auth/authenticator"


class Client:
    def __init__(self, headers=None):
        self.headers = {"Content-Type": "application/json", "X-RhinoDocs": "1"} | (headers or {})
        self.http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None):
        req = urllib.request.Request(BASE + path, method=method, headers=self.headers,
                                     data=None if body is None else json.dumps(body).encode())
        try:
            with self.http.open(req) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def login(self, code=None, email=EMAIL, password=PASSWORD):
        return self.call("POST", "/api/auth/login", {"email": email, "password": password} | ({"code": code} if code else {}))

    def signed_in(self):
        return self.call("GET", "/api/auth/me")[0] == 200


def code(secret, offset=0):
    """Independent TOTP calculation, so a bug in the app can't hide itself."""
    step = int(time.time()) // 30 + offset
    mac = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    at = mac[-1] & 15
    return str((struct.unpack(">I", mac[at:at + 4])[0] & 0x7FFFFFFF) % 10**6).zfill(6)


def next_window():
    time.sleep(30 - time.time() % 30 + 1)


def wrong(secret):
    valid = {code(secret, o) for o in range(-2, 4)}
    return next(c for c in ("000000", "111111", "222222", "333333", "444444", "555555", "666666") if c not in valid)


def check(name, ok, info=""):
    print(("ok    " if ok else "FAIL  ") + name, "" if ok else info, flush=True)
    if not ok:
        sys.exit(1)


def in_container(*args):
    return subprocess.run(["docker", "exec", "rhinodocs", "python", *args], capture_output=True, text=True)


# RFC 6238 published test values
rfc = in_container("-c", "import base64; from app.totp import code_at; s = base64.b32encode(b'12345678901234567890').decode(); "
                         "print(code_at(s, 59 // 30), code_at(s, 1111111109 // 30), code_at(s, 20000000000 // 30))")
check("codes match the RFC 6238 test values", rfc.stdout.split() == ["287082", "081804", "353130"], rfc.stdout + rfc.stderr)

a, other = Client(), Client()
check("password alone works before setup", a.login()[1] == {"ok": True} and other.login()[0] == 200)
check("setup needs the right password", a.call("POST", AUTH + "/setup", {"password": "not-the-password"})[0] == 400)
status, key = a.call("POST", "/api/apikeys", {"name": "test"})
api = Client({"X-API-Key": key["key"]})
check("an API key can't change sign-in security", api.call("POST", AUTH + "/setup", {"password": PASSWORD})[0] == 403)

status, setup = a.call("POST", AUTH + "/setup", {"password": PASSWORD})
secret = setup["secret"]
check("setup returns a QR code", status == 200 and setup["qr"].startswith("data:image/svg+xml"))
check("unconfirmed setup doesn't affect sign-in", Client().login()[1] == {"ok": True})
check("a wrong code doesn't turn it on", a.call("POST", AUTH + "/enable", {"code": wrong(secret)})[0] == 400)
first = code(secret)
status, on = a.call("POST", AUTH + "/enable", {"code": first})
check("the right code turns it on", status == 200 and len(set(on["recovery_codes"])) == 10, on)
check("this browser stays signed in, others are signed out", a.signed_in() and not other.signed_in())
check("the account shows it as on", a.call("GET", "/api/auth/me")[1]["authenticator"] is True)

b = Client()
check("password alone now asks for a code", b.login()[1] == {"ok": False, "code_required": True} and not b.signed_in())
check("a wrong password never asks for a code", b.login(password="not-the-password")[0] == 401)
check("a wrong code is refused", b.login(wrong(secret))[0] == 401 and not b.signed_in())
check("a used code is refused", b.login(first)[0] == 401 and not b.signed_in())
next_window()
check("a new code signs in", b.login(code(secret))[1] == {"ok": True} and b.signed_in())
r = on["recovery_codes"][0]
check("a recovery code signs in", Client().login(r.upper())[1] == {"ok": True})
check("a recovery code works only once", Client().login(r)[0] == 401)
check("API keys still work", api.signed_in())

next_window()
status, fresh = a.call("POST", AUTH + "/recovery-codes", {"password": PASSWORD, "code": code(secret)})
check("recovery codes can be replaced", status == 200 and Client().login(on["recovery_codes"][1])[0] == 401)
check("turning it off needs a code", a.call("POST", AUTH + "/disable", {"password": PASSWORD, "code": wrong(secret)})[0] == 400)
check("it can be turned off", a.call("POST", AUTH + "/disable", {"password": PASSWORD, "code": fresh["recovery_codes"][0]})[0] == 200)
check("then the password alone works again", Client().login()[1] == {"ok": True})

# Another user: admin reset, lockout, and the server reset tool
USER = {"email": "tech@example.com", "name": "Tech", "role": "viewer", "password": "tech-test-password"}
uid = a.call("POST", "/api/users", USER)[1]["id"]
who = {"email": USER["email"], "password": USER["password"]}


def enroll():
    t = Client()
    t.login(**who)
    s = t.call("POST", AUTH + "/setup", {"password": USER["password"]})[1]["secret"]
    return t, s, t.call("POST", AUTH + "/enable", {"code": code(s)})[1]["recovery_codes"]


t, s, recovery = enroll()
check("a viewer can use it", Client().login(**who)[1] == {"ok": False, "code_required": True})
listed = {u["email"]: u["authenticator"] for u in a.call("GET", "/api/users")[1]}
check("the user list shows who has it", (listed[EMAIL], listed[USER["email"]]) == (False, True), listed)
check("a non-admin can't reset it", t.call("DELETE", f"/api/users/{uid}/authenticator")[0] == 403)
check("an admin can reset it", a.call("DELETE", f"/api/users/{uid}/authenticator")[0] == 200 and Client().login(**who)[1] == {"ok": True})

t, s, recovery = enroll()
bad = wrong(s)
codes = [Client({"CF-Connecting-IP": f"203.0.113.{i}"}).login(bad, **who)[0] for i in range(10)]
check("guessing is blocked after 8 tries, even from changing addresses", codes == [401] * 8 + [429] * 2, codes)
check("the block also covers correct codes", Client({"CF-Connecting-IP": "203.0.113.50"}).login(recovery[0], **who)[0] == 429)
tool = in_container("-m", "app.reset_authenticator", USER["email"])
check("the server tool turns it off", tool.returncode == 0 and Client().login(**who)[1] == {"ok": True}, tool.stderr)
actions = {e["action"] for e in a.call("GET", "/api/audit?limit=500")[1]}
check("changes are in the audit log", {"authenticator_on", "authenticator_off", "authenticator_reset", "code_failed"} <= actions, actions)
print("All authenticator checks passed")
