"""Checks Spanish: the page, the default language, letters, checklists, the handbook, and that nothing is left untranslated.

Usage: python3 tests/language_test.py http://localhost:8890 admin@example.com password
"""
import http.cookiejar
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

BASE, EMAIL, PASSWORD = sys.argv[1:4]
APP = "rhinodocs"
ROOT = Path(__file__).resolve().parent.parent
fails = []


def check(name, ok, info=""):
    print("ok  " if ok else "FAIL", name, "" if ok else info)
    if not ok:
        fails.append(name)


opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def api(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "X-RhinoDocs": "1"})
    try:
        with opener.open(req, timeout=60) as r:
            raw = r.read().decode()
            status = r.status
    except urllib.error.HTTPError as e:
        raw, status = e.read().decode(errors="replace"), e.code
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw


def need(method, path, body=None):
    status, data = api(method, path, body)
    if status != 200:
        raise SystemExit(f"FAIL {method} {path}: {status} {str(data)[:500]}")
    return data


def page(cookie=""):
    with urllib.request.urlopen(urllib.request.Request(BASE + "/", headers={"Cookie": cookie} if cookie else {}), timeout=30) as r:
        return r.read().decode()


def in_app(code):
    r = subprocess.run(["docker", "exec", APP, "python", "-c", code], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else r.stderr[-1500:]


# --- the translation file is complete
es = (ROOT / "app/static/lang/es.js").read_text(encoding="utf-8")
app = (ROOT / "app/static/app.js").read_text(encoding="utf-8")


def section(name):
    return json.loads("{" + es.split(f"\n  {name}: {{\n", 1)[1].split("\n  },", 1)[0].strip().rstrip(",") + "}")


text, fields = section("text"), section("fields")
used = {json.loads(f'"{s}"') for s in re.findall(r'\bT\("((?:[^"\\]|\\.)*)"(?! \+)', app)}
check("every text on the screens has Spanish", not used - text.keys(), sorted(used - text.keys()))
bad = [k for k, v in (text | section("server")).items() if set(re.findall(r"\{(\d)", v)) - set(re.findall(r"\{(\d)", k))]
check("translations use only the values they are given", not bad, bad)

# --- which page people get
need("POST", "/api/auth/login", {"email": EMAIL, "password": PASSWORD})
english = {t["slug"]: t for t in need("GET", "/api/project-templates")}
check("English by default", 'lang="en"' in page() and "lang/es.js" not in page())
spanish = page("rd-lang=es")
check("one person can choose Spanish", 'lang="es"' in spanish and re.search(r'/static/lang/es\.js\?v=[\d.]+"></script>\s*<script src="/static/app\.js', spanish), spanish)
check("an unknown choice is ignored", 'lang="en"' in page("rd-lang=xx"))
types = need("GET", "/api/types")
labels = {t["name"] for t in types if t.get("builtin")} | {f["label"] for t in types if t.get("builtin") for f in t["fields"]}
labels |= {o for t in types if t.get("builtin") for f in t["fields"] for o in f.get("options") or []}
missing = sorted(x for x in labels if x not in fields and x not in text)
check("asset types and fields have Spanish", labels and not missing, missing)

catalog = need("GET", "/api/connections")["catalog"].values()
shown = {x for v in catalog for x in (v["group"], v["desc"], v["help"], *(f["label"] for f in v["fields"]))} | set(need("GET", "/api/paperwork")["placeholders"].values())
missing = sorted(x for x in shown if x not in section("server") and x not in text)
check("integrations and placeholders have Spanish", shown and not missing, missing)

# --- the default language
check("the setting is read", need("GET", "/api/language") == {"language": "en"})
check("other languages are refused", api("PUT", "/api/language", {"language": "fr"})[0] == 400)
need("PUT", "/api/language", {"language": "es"})
check("Spanish for everyone", 'lang="es"' in page() and 'lang="en"' in page("rd-lang=en"))

target, c = date.today() + timedelta(days=5), None
for kind, first, title in (("onboarding", "Obtener el contrato de servicio firmado", "Carta de bienvenida"),
                           ("offboarding", "Obtener la cancelación por escrito y confirmar el último día", "Carta de confirmación de baja")):
    c = need("POST", "/api/checklists", {"kind": kind, "target": target.isoformat()} | ({"org_id": c["org_id"]} if c else {"org_name": "Prueba"}))
    check(f"{kind} tasks are in Spanish", any(t["title"] == first for t in c["tasks"]), c["tasks"][:2])
    templates = [t for t in need("GET", "/api/paperwork")["templates"] if t["kind"] == kind]
    check(f"{kind} templates are in Spanish", templates and templates[0]["name"] == title, [t["name"] for t in templates])
    for t in templates:
        d = need("POST", f"/api/checklists/{c['id']}/documents", {"template": t["slug"]})
        body = need("GET", f"/api/documents/{d['id']}")["body"]
        check(f"  {t['name']}", "{{" not in body and not re.search(r"\b(the|and|your|None recorded|Primary)\b", body), body)
        if t["slug"] in ("welcome-letter", "offboarding-letter"):
            months = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
            check("  dates are written in Spanish", f"{target.day} de {months[target.month - 1]} de {target.year}" in body, body)
    check(f"{kind} documents are listed", len(need("GET", f"/api/checklists/{c['id']}")["documents"]) == len(templates))
    book = need("GET", f"/api/orgs/{c['org_id']}/export.md")
    check("the handbook is in Spanish", "Manual del entorno de TI" in book and "Handbook" not in book, book[:300])

shape = lambda t: [x.split("|")[0].strip() if "|" in x else x[:1] for x in t["text"].splitlines()]  # noqa: E731  days, sections and blank lines
for t in need("GET", "/api/project-templates"):
    check(f"project template {t['name']} matches the English one", t["name"] != english[t["slug"]]["name"] and shape(t) == shape(english[t["slug"]]), t["text"])
p = need("POST", "/api/projects", {"org_id": c["org_id"], "name": "Prueba", "start": target.isoformat(), "template": "server-replacement"})
check("project tasks are in Spanish", p["tasks"][0]["section"] == "Planificación", p["tasks"][:2])

print(in_app("""
from datetime import date
from app import language as l
assert l.word("es", "expires in {0} days", 3) == "vence en 3 días"
assert l.field("es", "Contacts") == "Contactos" and l.field("en", "Contacts") == "Contacts"
assert l.message("es", "Zabbix refused the key or password (HTTP 401).") == "Zabbix rechazó la clave o contraseña (HTTP 401)."
assert l.message("es", "Something else") == "Something else"
print("ok   words and messages")
""") or "FAIL words and messages")

# --- existing work is kept when the language changes back
need("PUT", "/api/language", {"language": "en"})
check("English again", need("GET", "/api/paperwork")["templates"][0]["name"] == "Welcome letter")
check("documents made in Spanish are still listed", need("GET", f"/api/checklists/{c['id']}")["documents"])

if fails:
    raise SystemExit(f"{len(fails)} failed: {fails}")
print("All language checks passed")
