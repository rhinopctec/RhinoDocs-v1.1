"""Checks client onboarding and offboarding: checklists, templates, alerts and generated documents.

Usage: python3 tests/checklists_test.py http://localhost:8890 admin@example.com password
"""
import http.cookiejar
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta

BASE, EMAIL, PASSWORD = sys.argv[1:4]
APP = "rhinodocs"
fails = []


def check(name, ok, info=""):
    print("ok  " if ok else "FAIL", name, "" if ok else info)
    if not ok:
        fails.append(name)


class Browser:
    def __init__(self, email, password):
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.need("POST", "/api/auth/login", {"email": email, "password": password})

    def api(self, method, path, body=None):
        req = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-RhinoDocs": "1"})
        try:
            with self.opener.open(req, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, raw.decode(errors="replace")[:300]

    def need(self, method, path, body=None):
        status, data = self.api(method, path, body)
        if status != 200:
            raise SystemExit(f"FAIL {method} {path}: {status} {data}")
        return data


def in_app(code):
    r = subprocess.run(["docker", "exec", APP, "python", "-c", code], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else r.stderr[-1500:]


def day(n):
    return (date.today() + timedelta(days=n)).isoformat()


admin = Browser(EMAIL, PASSWORD)
PW = "checklist-test-password"
users = {}
for role in ("editor", "viewer"):
    users[role] = admin.need("POST", "/api/users", {"email": f"ck-{role}@example.com", "name": f"Ck {role}", "role": role, "password": PW})["id"]
ed, viewer = Browser("ck-editor@example.com", PW), Browser("ck-viewer@example.com", PW)
status = lambda oid: admin.need("GET", f"/api/orgs/{oid}")["status"]  # noqa: E731

# --- start an onboarding, creating the client
c = ed.need("POST", "/api/checklists", {"kind": "onboarding", "org_name": "Newco", "target": day(10), "owner_id": users["editor"]})
cid, org = c["id"], c["org_id"]
kick = next(t for t in c["tasks"] if t["title"] == "Hold the kickoff call")
live = next(t for t in c["tasks"] if t["title"] == "Tell all users how to get support")
check("onboarding creates the client and its tasks", c["org_name"] == "Newco" and c["total"] > 25 and c["done"] == 0 and status(org) == "Onboarding", c["total"])
check("due dates count from the go-live date", kick["due"] == day(-4) and live["due"] == day(10) and kick["overdue"] and not live["overdue"], (kick, live))
check("tasks keep the template's order and sections", c["tasks"][0]["title"].startswith("Get the signed") and [t["section"] for t in c["tasks"]][0] == "Agreement and kickoff")
check("same client name refused", ed.api("POST", "/api/checklists", {"kind": "onboarding", "org_name": "NEWCO", "target": day(1)})[0] == 409)
check("second onboarding refused", ed.api("POST", "/api/checklists", {"kind": "onboarding", "org_id": org, "target": day(1)})[0] == 409)
check("offboarding needs an existing client", ed.api("POST", "/api/checklists", {"kind": "offboarding", "org_name": "Ghost", "target": day(1)})[0] == 400)
check("bad date and bad owner refused", ed.api("POST", "/api/checklists", {"kind": "onboarding", "org_name": "X", "target": "soon"})[0] == 422
      and ed.api("POST", "/api/checklists", {"kind": "onboarding", "org_name": "X", "target": day(1), "owner_id": 99999})[0] == 400)
check("refused starts leave no client behind", not [o for o in admin.need("GET", "/api/orgs") if o["name"] in ("X", "Ghost")])

# --- viewers can only look
check("viewer can read", viewer.need("GET", f"/api/checklists/{cid}")["id"] == cid and viewer.need("GET", "/api/checklists")["items"])
refused = [viewer.api(m, p, b)[0] for m, p, b in (
    ("POST", "/api/checklists", {"kind": "offboarding", "org_id": org, "target": day(1)}), ("PUT", f"/api/checklist-tasks/{kick['id']}/state", {"state": "done"}),
    ("PUT", f"/api/checklists/{cid}", {"target": day(1)}), ("POST", f"/api/checklists/{cid}/tasks", {"title": "x"}), ("DELETE", f"/api/checklist-tasks/{kick['id']}", None),
    ("POST", f"/api/checklists/{cid}/finish", None), ("POST", f"/api/checklists/{cid}/documents", {"template": "welcome-letter"}))]
check("viewer can't change anything", set(refused) == {403}, refused)
refused = [ed.api(m, p, b)[0] for m, p, b in (
    ("DELETE", f"/api/checklists/{cid}", None), ("GET", "/api/checklist-templates", None), ("PUT", "/api/checklist-templates/onboarding", {"text": "0 | x"}),
    ("PUT", "/api/company", {"name": "x"}), ("POST", "/api/paperwork", {"kind": "onboarding", "name": "x", "body": "x"}), ("DELETE", "/api/paperwork/welcome-letter", None))]
check("editor can't delete checklists or change templates", set(refused) == {403}, refused)

# --- tasks
t = ed.need("PUT", f"/api/checklist-tasks/{kick['id']}/state", {"state": "done"})
check("done task records who and when", t["state"] == "done" and t["done_by"] == "Ck editor" and t["done_at"] and not t["overdue"], t)
t = ed.need("PUT", f"/api/checklist-tasks/{kick['id']}/state", {"state": "open"})
check("undo clears it", t["state"] == "open" and not t["done_by"] and not t["done_at"], t)
new = ed.need("POST", f"/api/checklists/{cid}/tasks", {"title": "Order a firewall", "section": "Agreement and kickoff", "due": day(3), "note": "Quote 12", "owner_id": users["viewer"]})
names = [t["title"] for t in ed.need("GET", f"/api/checklists/{cid}")["tasks"]]
check("new task joins the end of its section", names.index("Order a firewall") == 5, names[:8])
ed.need("PUT", f"/api/checklist-tasks/{kick['id']}/state", {"state": "done"})
moved = ed.need("PUT", f"/api/checklists/{cid}", {"target": day(17), "owner_id": users["editor"]})
by = {t["title"]: t for t in moved["tasks"]}
check("moving the date moves only open tasks", by["Tell all users how to get support"]["due"] == day(17) and by["Order a firewall"]["due"] == day(10) and by["Hold the kickoff call"]["due"] == day(-4))
ed.need("DELETE", f"/api/checklist-tasks/{new['id']}")
check("dashboard and client page show it", any(x["id"] == cid for x in admin.need("GET", "/api/dashboard")["checklists"]) and admin.need("GET", f"/api/orgs/{org}")["counts"]["checklists"] == 1)

# --- alerts
ed.need("PUT", f"/api/checklists/{cid}", {"target": day(-100), "owner_id": users["editor"]})
out = in_app("""from app import alerts
from app.core import SessionLocal
with SessionLocal() as db:
    c = alerts.config(db)
    print(sum(x[0] == 'Onboarding and offboarding' for x in alerts.collect(db, c)), sum(x[0] == 'Onboarding and offboarding' for x in alerts.collect(db, c | {'checklists': False})))
    print(next(x[3] for x in alerts.collect(db, c) if x[0] == 'Onboarding and offboarding'))""")
check("alerts list overdue tasks, and can be turned off", re.match(r"[1-9]\d* 0\nNewco onboarding: .* - was due \d{4}-\d\d-\d\d \(Ck editor\)", out) is not None, out)

# --- documents
check("no company details to start with", "company" in admin.need("GET", "/api/paperwork"))
admin.need("PUT", "/api/company", {"name": "Example IT", "address": "1 Main St", "phone": "555-0100", "email": "help@example.com"})
for type_, name, data in (("contact", "Second Person", {"email": "b@newco.test"}), ("contact", "Ann Lee", {"email": "ann@newco.test", "primary": True, "title": "CEO"}),
                          ("location", "HQ", {"address": "5 Elm St", "city": "Dover", "access": "ALARM-1234"}),
                          ("configuration", "FW|01 {{credentials}}", {"kind": "Firewall", "serial": "SN1", "notes": "PRIVATE-NOTE"}),
                          ("configuration", "OLD-PC", {"kind": "Workstation", "status": "Retired"}), ("domain", "newco.test", {"registrar": "<img src=x>"})):
    admin.need("POST", "/api/records", {"org_id": org, "type": type_, "name": name, "data": data})
admin.need("POST", "/api/passwords", {"org_id": org, "name": "Firewall admin", "username": "fwadmin", "password": "SECRET-VALUE", "notes": "SECRET-NOTES"})
templates = admin.need("GET", "/api/paperwork")["templates"]


def make(checklist, slug, who=ed):
    r = who.need("POST", f"/api/checklists/{checklist}/documents", {"template": slug})
    return r, admin.need("GET", f"/api/documents/{r['id']}")


r, d = make(cid, "welcome-letter")
check("welcome letter is filled in", all(x in d["body"] for x in ("Dear Ann Lee,", "Welcome to Example IT", "5 Elm St, Dover", "555-0100", "ck-editor@example.com")) and not r["missing"] and "{{" not in d["body"], (r, d["body"][:900]))
check("it's saved in the client's Onboarding folder", d["org_id"] == org and d["folder"] == "Onboarding" and d["title"] == "Welcome letter - Newco" and not d["shared"])
check("it's listed on the checklist", [x["id"] for x in ed.need("GET", f"/api/checklists/{cid}")["documents"]] == [r["id"]])
for x in [x["slug"] for x in templates if x["kind"] == "onboarding"]:
    _, d = make(cid, x)
    check(f"generates {x}", "{{" not in d["body"] and "SECRET" not in d["body"], d["body"][:300])
check("a document for the other kind is refused", ed.api("POST", f"/api/checklists/{cid}/documents", {"template": "handover"})[0] == 404)

# --- branding
PIXEL = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
wl, _ = make(cid, "welcome-letter")
head = lambda i=wl["id"]: ed.need("GET", f"/api/documents/{i}")["letterhead"]  # noqa: E731
check("generated documents have the letterhead", head() and head()["name"] == "Example IT" and head()["phone"] == "555-0100" and head()["color"] == "#ff7a00", head())
check("the built-in logo is there", urllib.request.urlopen(BASE + head()["logo"]).read(4) == b"\x89PNG")
check("a letter from the client has no letterhead", make(cid, "provider-authorization")[1]["letterhead"] is None)
check("other documents have none until it's added", ed.need("POST", "/api/documents", {"org_id": org, "title": "Plain", "body": "x"}).get("letterhead") is None)
brand = lambda **b: admin.api("PUT", "/api/branding", b)  # noqa: E731
check("only admins change the branding", ed.api("PUT", "/api/branding", {"color": "#000000"})[0] == 403)
check("own logo and color are used", brand(color="#0A5BD3", logo="data:text/html;base64," + PIXEL)[0] == 200 and head()["logo"] == "data:image/png;base64," + PIXEL and head()["color"] == "#0a5bd3", head())
check("changing the color keeps the logo", brand(color="#112233")[0] == 200 and head()["own_logo"] and head()["color"] == "#112233")
bad = [brand(color="#112233", logo="data:image/png;base64,PHN2Zz4="), brand(color="#112233", logo="data:image/png;base64,%%%"), brand(color="red;x:url(//a)"), brand(color="#112233", logo="x" * 1500000)]
check("anything that isn't an image or color is refused", [s for s, _ in bad] == [400, 400, 422, 422] and head()["own_logo"], bad)
check("the built-in logo can be put back", brand(color="#ff7a00", logo="")[0] == 200 and head()["logo"] == "/static/letterhead.png")
ed.need("PUT", f"/api/documents/{wl['id']}/branded", {"branded": False})
check("the letterhead can be removed", head() is None)
ed.need("PUT", f"/api/documents/{wl['id']}/branded", {"branded": True})
ed.need("PUT", f"/api/documents/{wl['id']}/shared", {"shared": True})
check("and added, also in the portal", head() and admin.need("GET", f"/api/portal/documents/{wl['id']}?org_id={org}")["letterhead"] == head())
ed.need("PUT", f"/api/documents/{wl['id']}/shared", {"shared": False})

# --- finish and reopen
s, e = ed.api("POST", f"/api/checklists/{cid}/finish")
check("can't finish with tasks left", s == 400 and "tasks left" in e["detail"], e)
for t in ed.need("GET", f"/api/checklists/{cid}")["tasks"]:
    if t["state"] == "open":
        ed.need("PUT", f"/api/checklist-tasks/{t['id']}/state", {"state": "skipped"})
done = ed.need("POST", f"/api/checklists/{cid}/finish")
check("finishing makes the client active", not done["active"] and done["finished_by"] == "Ck editor" and status(org) == "Active")
check("finished checklists are locked", ed.api("PUT", f"/api/checklist-tasks/{kick['id']}/state", {"state": "open"})[0] == 400 and ed.api("PUT", f"/api/checklists/{cid}", {"target": day(1)})[0] == 400)
ed.need("POST", f"/api/checklists/{cid}/reopen")
check("reopening puts the status back", status(org) == "Onboarding")
ed.need("POST", f"/api/checklists/{cid}/finish")

# --- offboarding
portal = admin.need("POST", "/api/users", {"email": "ann@newco.test", "name": "Ann", "role": "client", "org_id": org, "password": PW})
off = ed.need("POST", "/api/checklists", {"kind": "offboarding", "org_id": org, "target": day(30), "owner_id": users["editor"]})
check("offboarding shows what's still open", off["still_open"] == {"portal_users": ["ann@newco.test"], "integrations": [], "shared_documents": 0, "passwords": 1} and status(org) == "Active", off["still_open"])
_, d = make(off["id"], "handover")
body = d["body"]
check("handover lists devices, not retired ones", "Firewall" in body and "SN1" in body and "OLD-PC" not in body, body)
check("handover has no passwords, notes or alarm codes", "fwadmin" in body and not re.search("SECRET|PRIVATE-NOTE|ALARM", body), body)
check("text in a record can't act as a placeholder or tag", "FW\\|01 {{credentials}}" in body and body.count("fwadmin") == 1 and "<img" not in body, body)
for x in [x["slug"] for x in templates if x["kind"] == "offboarding"]:
    _, d = make(off["id"], x)
    check(f"generates {x}", "SECRET" not in d["body"] and "[" not in d["body"], d["body"][:300])
for t in off["tasks"]:
    ed.need("PUT", f"/api/checklist-tasks/{t['id']}/state", {"state": "done"})
ed.need("POST", f"/api/checklists/{off['id']}/finish")
check("finishing marks the client offboarded", status(org) == "Offboarded")
ed.need("POST", f"/api/checklists/{off['id']}/reopen")
check("reopening an offboarding restores the status", status(org) == "Active")

# --- editing templates
tpl = lambda text: admin.api("PUT", "/api/checklist-templates/onboarding", {"text": text})  # noqa: E731
check("bad task lists are refused with the line", "Line 2" in str(tpl("# A\nsoon | Do it")[1]) and tpl("# only a heading")[0] == 400 and "Line 1" in str(tpl("5 | ")[1]))
check("own task list is saved", tpl("# Mine\n-1 | First | why\n | No date\nJust a task")[1]["custom"])
c2 = ed.need("POST", "/api/checklists", {"kind": "onboarding", "org_name": "Second Co", "target": day(5)})
check("new checklists use it", [(t["title"], t["due"], t["section"], t["detail"]) for t in c2["tasks"]] == [("First", day(4), "Mine", "why"), ("No date", "", "Mine", ""), ("Just a task", "", "Mine", "")], c2["tasks"])
check("built-in task list comes back", not tpl("")[1]["custom"] and "kickoff" in admin.need("GET", "/api/checklist-templates")["onboarding"]["text"])
s, e = admin.api("POST", "/api/paperwork", {"kind": "onboarding", "name": "Note", "body": "Hi {{password}}"})
check("unknown placeholder refused", s == 400 and "{{password}}" in e["detail"], e)
own = admin.need("POST", "/api/paperwork", {"kind": "onboarding", "name": "Note", "body": "Hi {{ contact }} from {{company_website}}"})
r, d = make(c2["id"], own["slug"])
check("missing details are marked and reported", d["body"] == "Hi [Primary contact's name] from [Your website]" and len(r["missing"]) == 2, (d["body"], r))
admin.need("PUT", "/api/paperwork/welcome-letter", {"kind": "onboarding", "name": "Hello letter", "body": "Changed"})
check("built-in document can be changed", make(c2["id"], "welcome-letter")[1]["body"] == "Changed")
admin.need("DELETE", "/api/paperwork/welcome-letter")
admin.need("DELETE", f"/api/paperwork/{own['slug']}")
check("and put back", admin.need("GET", "/api/paperwork")["templates"] == templates)

# --- removal
admin.need("DELETE", f"/api/checklists/{c2['id']}")
check("deleting an onboarding resets the client's status", status(c2["org_id"]) == "Active")
check("the export has checklists", any(x["org_id"] == org and x["tasks"] for x in admin.need("GET", "/api/backup")["checklists"]))
admin.need("DELETE", f"/api/orgs/{org}")
admin.need("DELETE", f"/api/orgs/{c2['org_id']}")
left = in_app("""from sqlalchemy import func, select
from app.core import BrandedDocument, Checklist, ChecklistTask, SessionLocal
with SessionLocal() as db: print(db.scalar(select(func.count(Checklist.id))), db.scalar(select(func.count(ChecklistTask.id))), db.scalar(select(func.count(BrandedDocument.document_id))))""")
check("deleting a client removes its checklists and letterhead marks", left == "0 0 0", left)
log = {a["action"] for a in admin.need("GET", "/api/audit?limit=1000")}
check("changes are logged", {"task", "finish", "reopen"} <= log, log)
logs = subprocess.run(["docker", "logs", APP], capture_output=True, text=True)
check("no crashes in the log", "Traceback" not in logs.stdout + logs.stderr, (logs.stdout + logs.stderr)[-3000:])
sys.exit(f"{len(fails)} failed: {fails}" if fails else 0)
