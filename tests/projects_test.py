"""Checks projects: tasks, templates, who can do what, alerts and search.

Usage: python3 tests/projects_test.py http://localhost:8890 admin@example.com password
"""
import http.cookiejar
import json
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
PW = "projects-test-password"
users = {}
for role in ("editor", "viewer"):
    users[role] = admin.need("POST", "/api/users", {"email": f"pj-{role}@example.com", "name": f"Pj {role}", "role": role, "password": PW})["id"]
ed, viewer = Browser("pj-editor@example.com", PW), Browser("pj-viewer@example.com", PW)
org = admin.need("POST", "/api/orgs", {"name": "Projects Co"})["id"]
other = admin.need("POST", "/api/orgs", {"name": "Other Co"})["id"]
new = lambda who=ed, **x: who.api("POST", "/api/projects", {"org_id": org, "name": "Job", "start": day(0)} | x)  # noqa: E731

# --- create
templates = ed.need("GET", "/api/project-templates")
check("built-in templates are there", len(templates) == 5 and all(t["builtin"] and not t["changed"] for t in templates), [t["name"] for t in templates])
for t in templates:
    s, p = new(name=t["name"], template=t["slug"], owner_id=users["editor"])
    last = max((x["due"] for x in p["tasks"]), default="") if s == 200 else ""
    check(f"creates {t['name']}", s == 200 and p["total"] > 10 and p["status"] == "active" and p["due"] == last > day(20) and p["tasks"][0]["due"] == day(0) and p["tasks"][0]["section"] == "Plan", p)
s, p = new(name="New server", template="server-replacement", start=day(-1), due=day(60), owner_id=users["editor"], description="Findme-text")
pid, tasks = p["id"], p["tasks"]
check("its own due date is kept, and early tasks are overdue", p["due"] == day(60) and tasks[0]["overdue"] and p["overdue"] == 1 and not p["late"] and p["next"]["title"] == tasks[0]["title"], p)
s, empty = new(name="Empty", org_id=other, status="planned")
check("an empty project", s == 200 and empty["total"] == 0 and empty["due"] == "" and empty["status"] == "planned" and empty["next"] is None, empty)
bad = [new(name="  ")[0], new(org_id=99999)[0], new(due=day(-3))[0], new(owner_id=99999)[0], new(template="nope")[0], new(start="soon")[0], new(status="done")[0], new(start="9999-12-20", template="office-move")[0]]
check("bad projects are refused", bad == [400, 404, 400, 400, 404, 422, 422, 400], bad)
check("and leave nothing behind", len(ed.need("GET", "/api/projects")["items"]) == 7)
check("one client's projects", [x["id"] for x in ed.need("GET", f"/api/projects?org_id={other}")["items"]] == [empty["id"]])

# --- who can do what
check("viewer can read", viewer.need("GET", f"/api/projects/{pid}")["id"] == pid and viewer.need("GET", "/api/my-tasks") == [])
base = {"org_id": org, "name": "New server", "start": day(-1), "due": day(60), "owner_id": users["editor"]}
task = f"/api/project-tasks/{tasks[0]['id']}"
refused = [viewer.api(m, u, b)[0] for m, u, b in (
    ("POST", "/api/projects", base), ("PUT", f"/api/projects/{pid}", base), ("PUT", f"/api/projects/{pid}/status", {"status": "on_hold"}), ("POST", f"/api/projects/{pid}/tasks", {"title": "x"}),
    ("PUT", task, {"title": "x"}), ("PUT", f"{task}/state", {"state": "done"}), ("DELETE", task, None))]
check("viewer can't change anything", set(refused) == {403}, refused)
refused = [ed.api(m, u, b)[0] for m, u, b in (
    ("DELETE", f"/api/projects/{pid}", None), ("POST", f"/api/projects/{pid}/template", {"name": "x"}), ("POST", "/api/project-templates", {"name": "x", "text": "0 | x"}),
    ("PUT", "/api/project-templates/office-move", {"name": "x", "text": "0 | x"}), ("DELETE", "/api/project-templates/office-move", None))]
check("editor can't delete projects or change templates", set(refused) == {403}, refused)
admin.need("POST", "/api/users", {"email": "pj-client@example.com", "name": "Client", "role": "client", "org_id": org, "password": PW})
client = Browser("pj-client@example.com", PW)
refused = [client.api("GET", u)[0] for u in ("/api/projects", f"/api/projects/{pid}", "/api/my-tasks", "/api/project-templates")]
check("clients see none of it", set(refused) == {403} and "New server" not in str(client.need("GET", "/api/portal")), refused)

# --- tasks
t = ed.need("PUT", f"{task}/state", {"state": "done"})
check("done task records who and when", t["state"] == "done" and t["done_by"] == "Pj editor" and t["done_at"] and not t["overdue"], t)
extra = ed.need("POST", f"/api/projects/{pid}/tasks", {"title": "Call | the vendor", "section": "Plan", "detail": "Ask\nabout discounts", "due": day(3), "owner_id": users["viewer"], "note": "Private note"})
now = ed.need("GET", f"/api/projects/{pid}")
check("new task joins the end of its section", [x["title"] for x in now["tasks"] if x["section"] == "Plan"][-1] == "Call | the vendor" and now["tasks"][4]["id"] == extra["id"], [x["title"] for x in now["tasks"]][:6])
mine = viewer.need("GET", "/api/my-tasks")
check("my tasks lists what I'm assigned", [(x["title"], x["parent"], x["parent_id"], x["parent_name"], x["org_name"]) for x in mine] == [("Call | the vendor", "project", pid, "New server", "Projects Co")], mine)
mine = ed.need("GET", "/api/my-tasks")
check("and unassigned tasks of what I lead", any(x["id"] == now["tasks"][1]["id"] for x in mine) and not any(x["id"] in (extra["id"], tasks[0]["id"]) and x["parent_id"] == pid for x in mine) and mine == sorted(mine, key=lambda x: x["due"] or "9999"))
c = ed.need("POST", "/api/checklists", {"kind": "offboarding", "org_id": other, "target": day(5), "owner_id": users["viewer"]})
check("onboarding and offboarding tasks are included", sum(x["parent"] == "offboarding" and x["parent_id"] == c["id"] for x in viewer.need("GET", "/api/my-tasks")) == c["total"])
moved = ed.need("PUT", f"/api/projects/{pid}", base | {"start": day(9), "description": "Findme-text"})
by = {x["id"]: x for x in moved["tasks"]}
check("moving the start moves only open tasks", by[extra["id"]]["due"] == day(13) and by[tasks[0]["id"]]["due"] == day(-1) and by[tasks[1]["id"]]["due"] == day(10) and moved["due"] == day(60) and moved["start"] == day(9))
check("checklist tasks still work on their own", ed.need("PUT", f"/api/checklist-tasks/{c['tasks'][0]['id']}/state", {"state": "done"})["state"] == "done")

# --- where it shows
check("dashboard shows what's in progress", {pid} <= {x["id"] for x in admin.need("GET", "/api/dashboard")["projects"]} and empty["id"] not in {x["id"] for x in admin.need("GET", "/api/dashboard")["projects"]})
check("client page counts open projects", admin.need("GET", f"/api/orgs/{org}")["counts"]["projects"] == 6)
check("search finds it", any(x["kind"] == "project" and x["id"] == pid for x in ed.need("GET", "/api/search?q=findme-text")))
check("the export has projects", any(x["id"] == pid and x["tasks"] for x in admin.need("GET", "/api/backup")["projects"]))

# --- alerts and on hold
_, late = new(name="Late job", start=day(-20), due=day(-2), owner_id=users["editor"])
ed.need("POST", f"/api/projects/{late['id']}/tasks", {"title": "Late task", "due": day(-5)})
ALERTS = """from app import alerts
from app.core import SessionLocal
with SessionLocal() as db:
    c = alerts.config(db)
    print(sum(x[0] == 'Projects' for x in alerts.collect(db, c | {'projects': False})))
    print(*[x[3] for x in alerts.collect(db, c) if x[0] == 'Projects' and 'Late job' in x[3]], sep='\\n')"""
out = in_app(ALERTS)
check("alerts list late projects and tasks, and can be turned off", out.splitlines() == ["0", f"Projects Co: Late job - was due to finish {day(-2)} (Pj editor)", f"Projects Co: Late job: Late task - was due {day(-5)} (Pj editor)"], out)
check("a late project is marked", ed.need("GET", f"/api/projects/{late['id']}")["late"])
hold = ed.need("PUT", f"/api/projects/{late['id']}/status", {"status": "on_hold"})
check("on hold stops the warnings", hold["active"] and not hold["late"] and hold["overdue"] == 0 and not hold["tasks"][0]["overdue"] and "Late job" not in in_app(ALERTS) and not any(x["parent_name"] == "Late job" for x in ed.need("GET", "/api/my-tasks")), hold)

# --- finish and reopen
s, e = ed.api("PUT", f"/api/projects/{late['id']}/status", {"status": "done"})
check("can't finish with tasks left", s == 400 and e["detail"].startswith("1 task left"), e)
tid = hold["tasks"][0]["id"]
ed.need("PUT", f"/api/project-tasks/{tid}/state", {"state": "skipped"})
done = ed.need("PUT", f"/api/projects/{late['id']}/status", {"status": "done"})
check("finishing records who and when", not done["active"] and done["closed_by"] == "Pj editor" and done["closed"], done)
locked = [ed.api("PUT", f"/api/project-tasks/{tid}/state", {"state": "open"})[0], ed.api("DELETE", f"/api/project-tasks/{tid}")[0], ed.api("POST", f"/api/projects/{late['id']}/tasks", {"title": "x"})[0], ed.api("PUT", f"/api/projects/{late['id']}", base)[0]]
check("closed projects are locked", set(locked) == {400}, locked)
again = ed.need("PUT", f"/api/projects/{late['id']}/status", {"status": "active"})
check("reopening unlocks it", again["active"] and again["closed"] is None and not again["closed_by"] and ed.api("PUT", f"/api/project-tasks/{tid}/state", {"state": "open"})[0] == 200)
check("cancelling is allowed with tasks left", not ed.need("PUT", f"/api/projects/{late['id']}/status", {"status": "cancelled"})["active"])

# --- templates
own = admin.need("POST", f"/api/projects/{pid}/template", {"name": "From a job"})
lines = own["text"].splitlines()
check("a project can become a template", not own["builtin"] and lines[0] == "# Plan" and "4 | Call / the vendor | Ask about discounts" in lines and "Private note" not in own["text"], lines[:8])
s, copy = new(name="Copy", template=own["slug"], start=day(100))
order = lambda p: [(x["section"], x["title"].replace("|", "/")) for x in p["tasks"]]  # noqa: E731
check("and makes the same tasks", s == 200 and order(copy) == order(moved) and next(x for x in copy["tasks"] if x["title"] == "Call / the vendor")["due"] == day(104), copy)
check("an empty project can't", admin.api("POST", f"/api/projects/{empty['id']}/template", {"name": "x"})[0] == 400)
s, e = admin.api("PUT", "/api/project-templates/office-move", {"name": "Move", "text": "# A\nsoon | Do it"})
check("bad task lists are refused with the line", s == 400 and "Line 2" in e["detail"], e)
changed = admin.need("PUT", "/api/project-templates/office-move", {"name": "Move", "text": "5 | Only this"})
check("a built-in template can be changed", changed["changed"] and new(template="office-move")[1]["total"] == 1)
admin.need("DELETE", "/api/project-templates/office-move")
admin.need("DELETE", f"/api/project-templates/{own['slug']}")
check("and put back", admin.need("GET", "/api/project-templates") == templates)
check("unknown templates", admin.api("DELETE", "/api/project-templates/office-move")[0] == 404 and admin.api("PUT", "/api/project-templates/zzz", {"name": "x", "text": "0 | x"})[0] == 404)

# --- removal
admin.need("DELETE", f"/api/projects/{copy['id']}")
check("a deleted project is gone", ed.api("GET", f"/api/projects/{copy['id']}")[0] == 404 and ed.api("PUT", f"/api/project-tasks/{copy['tasks'][0]['id']}/state", {"state": "done"})[0] == 404)
for x in (org, other):
    admin.need("DELETE", f"/api/orgs/{x}")
left = in_app("""from sqlalchemy import func, select
from app.core import Project, ProjectTask, SessionLocal
with SessionLocal() as db: print(db.scalar(select(func.count(Project.id))), db.scalar(select(func.count(ProjectTask.id))))""")
check("deleting a client removes its projects", left == "0 0", left)
log = {(a["action"], a["kind"]) for a in admin.need("GET", "/api/audit?limit=2000")}
check("changes are logged", {(a, "project") for a in ("create", "update", "task", "finish", "reopen", "delete")} <= log, log)
logs = subprocess.run(["docker", "logs", APP], capture_output=True, text=True)
check("no crashes in the log", "Traceback" not in logs.stdout + logs.stderr, (logs.stdout + logs.stderr)[-3000:])
sys.exit(f"{len(fails)} failed: {fails}" if fails else 0)
