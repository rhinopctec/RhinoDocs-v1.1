"""Checks every integration, the schedule and alerts against stand-in services.

Usage: python3 tests/integrations_test.py http://localhost:8890 admin@example.com password
The app must run with RHINODOCS_TEST_API_BASE=http://<docker gateway>:9999
"""
import base64
import http.cookiejar
import json
import re
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE, EMAIL, PASSWORD = sys.argv[1:4]
GATEWAY = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}", "rhinodocs"],
                         capture_output=True, text=True, check=True).stdout.strip()
FAKE = f"http://{GATEWAY}:9999"
hooks, mails, writes, fails = [], [], [], []
kuma_up, veeam_tries = [1], []
now = time.time()


def check(name, ok, info=""):
    print("ok  " if ok else "FAIL", name, "" if ok else info)
    if not ok:
        fails.append(name)


def basic(u, p):
    return "Basic " + base64.b64encode(f"{u}:{p}".encode()).decode()


def attrs(rows, path):
    return {"data": [{"id": str(i + 1), "type": path, "attributes": r} for i, r in enumerate(rows)], "meta": {"total-pages": 1}}


class Fake(BaseHTTPRequestHandler):
    """Answers like the real services, and refuses wrong credentials."""
    def log_message(self, *_):
        pass

    def reply(self, body, status=200):
        raw = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain" if isinstance(body, str) else "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.handle_any(b"")

    def do_DELETE(self):
        self.handle_any(b"")

    def do_POST(self):
        self.handle_any(self.rfile.read(int(self.headers.get("Content-Length") or 0)))

    def handle_any(self, raw):
        path, _, query = self.path.partition("?")
        q, auth = urllib.parse.parse_qs(query), self.headers.get("Authorization", "")
        key = self.headers.get("X-API-KEY", "")
        svc, _, rest = path.lstrip("/").partition("/")
        fn = getattr(self, "s_" + svc.replace(".", "_").replace("-", "_"), None)
        if self.command == "POST" and svc not in ("hook", "badhook"):
            writes.append(path)
        body = fn(rest, q, auth, key, raw) if fn else None
        if isinstance(body, tuple):
            return self.reply(*body)
        self.reply(body if body is not None else {"error": "not found"}, 200 if body is not None else 404)

    def s_hook(self, rest, q, auth, key, raw):
        hooks.append((rest, json.loads(raw)))
        return "ok"

    def s_badhook(self, *_):
        return {"error": "no"}, 500

    def s_login_microsoftonline_com(self, rest, q, auth, key, raw):
        f = urllib.parse.parse_qs(raw.decode())
        return {"access_token": "graph"} if f["client_secret"] == ["m365-secret"] and rest == "tenant-1/oauth2/v2.0/token" else ({"error": "x"}, 401)

    def s_graph_microsoft_com(self, rest, q, auth, key, raw):
        if auth != "Bearer graph":
            return {}, 401
        if rest == "v1.0/users" and "$skiptoken" not in q:
            return {"@odata.nextLink": "https://graph.microsoft.com/v1.0/users?$skiptoken=2", "value": [
                {"id": "u1", "displayName": "Ann Lee", "mail": "ann@acme.test", "jobTitle": "CFO", "businessPhones": ["555-0100"], "accountEnabled": True, "assignedLicenses": [{}]},
                {"id": "u2", "displayName": "Room 1", "mail": "room@acme.test", "accountEnabled": True, "assignedLicenses": []}]}
        if rest == "v1.0/users":
            return {"value": [{"id": "u3", "displayName": "Bo Ray", "userPrincipalName": "bo@acme.test", "businessPhones": [], "accountEnabled": True, "assignedLicenses": [{}]}]}
        if rest == "v1.0/subscribedSkus":
            return {"value": [{"skuId": "s1", "skuPartNumber": "SPB", "appliesTo": "User", "consumedUnits": 24, "prepaidUnits": {"enabled": 25}}]}
        return {"error": "no Intune"}, 403

    def s_zammad(self, rest, q, auth, key, raw):
        if auth != "Token token=zt":
            return {}, 401
        if rest == "api/v1/ticket_states":
            return [{"id": 1, "name": "new", "state_type": "new"}, {"id": 2, "name": "open", "state_type": "open"}, {"id": 4, "name": "closed", "state_type": "closed"}]
        if rest == "api/v1/tickets/search" and q["condition[ticket.state_id][value][]"] == ["1", "2"]:
            return [{"id": 7, "number": "31007", "title": "Printer <b>jam</b>", "state": "open", "priority": "2 normal", "organization": "Acme", "updated_at": "2026-01-01T00:00:00Z"},
                    {"id": 8, "number": "31008", "title": "Other client", "state": "new", "priority": "2 normal", "organization": "Nobody Known", "updated_at": "2026-01-01T00:00:00Z"}]

    def s_zabbix(self, rest, q, auth, key, raw):
        b = json.loads(raw)
        if b["method"] == "apiinfo.version":
            return {"result": "7.0.1"} if not auth else {"error": {"data": "must be called without authorization"}}
        if auth != "Bearer zbx" or "auth" in b:
            return {"error": {"data": "Not authorized."}}
        if b["method"] == "trigger.get":
            return {"result": [{"description": "Disk full", "priority": "4", "hosts": [{"hostid": "10"}]}, {"description": "High CPU", "priority": "2", "hosts": [{"hostid": "10"}]}]}
        return {"result": [{"hostid": "10", "host": "dc01.acme.test", "name": "DC01 Acme", "maintenance_status": "0", "interfaces": [{"ip": "10.0.0.10", "dns": ""}]},
                           {"hostid": "11", "host": "unknown-box", "name": "unknown-box", "maintenance_status": "0", "interfaces": []}]}

    def s_kuma(self, rest, q, auth, key, raw):
        if auth != basic("", "uk1"):
            return "no", 401
        return ('# HELP monitor_status x\nmonitor_status{monitor_id="3",monitor_name="DC \\"one\\"",monitor_type="ping",monitor_url="null",monitor_hostname="10.0.0.10",monitor_port="null"} ' + str(kuma_up[0]) +
                '\nmonitor_response_time{monitor_id="3"} 4\n')

    def s_cmk(self, rest, q, auth, key, raw):
        if auth != "Bearer automation cmk1":
            return {}, 401
        if rest == "check_mk/api/1.0/domain-types/host/collections/all" and "state" in q["columns"]:
            return {"value": [{"id": "dc01", "extensions": {"name": "dc01", "alias": "dc01", "address": "10.0.0.10", "state": 0, "num_services_crit": 2, "num_services_warn": 1, "num_services_unknown": 0}}]}

    def s_wazuh(self, rest, q, auth, key, raw):
        if rest == "security/user/authenticate":
            return {"data": {"token": "wz"}} if auth == basic("wazuh", "wz-pass") else ({}, 401)
        return {"data": {"total_affected_items": 2, "affected_items": [
            {"id": "000", "name": "manager", "status": "active"},
            {"id": "001", "name": "dc01", "ip": "10.0.0.10", "status": "disconnected", "os": {"name": "Microsoft Windows Server 2022", "version": "10.0.20348"},
             "version": "Wazuh v4.9.0", "lastKeepAlive": "2026-01-02T00:00:00Z", "group": ["default", "acme"]}]}} if auth == "Bearer wz" else ({}, 401)

    def s_pve(self, rest, q, auth, key, raw):
        if auth != "PVEAPIToken=docs@pve!ro=pve1":
            return {}, 401
        if rest == "api2/json/cluster/status":
            return {"data": [{"type": "cluster", "name": "c"}, {"type": "node", "name": "pve1", "ip": "10.0.0.5"}]}
        return {"data": [{"id": "node/pve1", "type": "node", "node": "pve1", "status": "online", "maxcpu": 16, "maxmem": 68719476736},
                         {"id": "qemu/100", "type": "qemu", "vmid": 100, "name": "dc01", "node": "pve1", "status": "running", "maxcpu": 4, "maxmem": 8589934592},
                         {"id": "qemu/101", "type": "qemu", "vmid": 101, "name": "app01", "node": "pve1", "status": "stopped", "maxcpu": 2, "maxmem": 4294967296},
                         {"id": "qemu/900", "type": "qemu", "vmid": 900, "name": "tmpl", "node": "pve1", "template": 1}, {"id": "storage/x", "type": "storage"}]}

    def s_vc(self, rest, q, auth, key, raw):
        if rest == "api/session":
            return "\"vs1\"" if self.command == "DELETE" or auth == basic("ro@vsphere.local", "vc-pass") else ({}, 401)
        if self.headers.get("vmware-api-session-id") != "vs1":
            return {}, 401
        return {"api/vcenter/host": [{"host": "host-1", "name": "esx1.acme.test", "connection_state": "CONNECTED"}],
                "api/vcenter/vm": [{"vm": "vm-1", "name": "sql01", "power_state": "POWERED_ON", "cpu_count": 4, "memory_size_MiB": 16384}, {"vm": "vm-2", "name": "old", "power_state": "POWERED_OFF"}],
                "api/vcenter/vm/vm-1/guest/identity": {"host_name": "sql01.acme.test", "ip_address": "10.0.0.20", "full_name": {"default_message": "Windows Server 2022"}}}.get(rest)

    def s_veeam(self, rest, q, auth, key, raw):
        if rest == "api/oauth2/token":
            veeam_tries.append(1)
            f = urllib.parse.parse_qs(raw.decode())
            return {"access_token": "vb"} if f["password"] == ["vb-pass"] and self.headers.get("x-api-version") else ({"message": "Invalid credentials"}, 400)
        return {"data": [{"id": "j1", "name": "Nightly", "type": "Backup", "status": "inactive", "lastResult": "Failed", "lastRun": "2026-01-05T02:00:00Z", "repositoryName": "NAS", "objectsCount": 5}]} if auth == "Bearer vb" else ({}, 401)

    def s_api_datto_com(self, rest, q, auth, key, raw):
        if auth != basic("pub", "sec"):
            return {}, 401
        page = {"pagination": {"totalPages": 1}}
        if rest == "v1/bcdr/device":
            return page | {"items": [{"serialNumber": "D1", "name": "acme-siris", "model": "S4", "clientCompanyName": "Acme", "internalIP": "10.0.0.30", "lastSeenDate": "2026-01-01T00:00:00+00:00"}]}
        return page | {"items": [{"name": "fs01", "agentId": "a1", "volume": "v1", "os": "Windows", "lastSnapshot": now - 3600, "latestOffsite": now, "isPaused": False, "isArchived": False},
                                 {"name": "fs02", "agentId": "a2", "volume": "v2", "lastSnapshot": now - 900000, "isPaused": False, "isArchived": False}]}

    def s_api_ui_com(self, rest, q, auth, key, raw):
        if key != "ui1":
            return {}, 401
        if "nextToken" not in q:
            return {"nextToken": "n2", "data": [{"hostId": "h", "hostName": "Acme", "devices": [
                {"id": "x1", "mac": "AA:BB:CC:00:00:01", "name": "core-sw", "model": "USW Pro 24", "shortname": "USPRO", "ip": "10.0.0.2", "productLine": "network", "status": "online", "version": "7.1", "isConsole": False}]}]}
        return {"data": [{"hostId": "h", "hostName": "Acme", "devices": [
            {"id": "x2", "mac": "AA:BB:CC:00:00:02", "name": "lobby-ap", "model": "U6 Pro", "shortname": "UAP6MP", "ip": "10.0.0.3", "productLine": "network", "status": "offline", "version": "6.6", "isConsole": False}]}]}

    def s_rc(self, rest, q, auth, key, raw):
        return [{"id": "dev-1", "deviceName": "DC01", "isOnline": True, "osDescription": "Windows Server 2022", "macAddresses": ["AABB"], "lastOnline": "2026-01-01T00:00:00Z"}] if key == "kid:ksec" else ({}, 403)

    def s_webapi_teamviewer_com(self, rest, q, auth, key, raw):
        if auth != "Bearer tv1":
            return {}, 401
        return {"groups": [{"id": "g1", "name": "Acme"}]} if rest.endswith("groups") else {"devices": [{"device_id": "d5", "remotecontrol_id": "r123456789", "alias": "dc01", "groupid": "g1", "online_state": "Online"}]}

    def s_v1_api_anydesk_com(self, rest, q, auth, key, raw):
        ok = re.fullmatch(r"AD lic1:\d+:[A-Za-z0-9+/]{27}=", auth)
        return {"list": [{"cid": 987654321, "alias": "dc01@ad", "client-version": "8", "online": False, "online-time": 0}]} if ok and rest == "clients" else ({}, 401)

    def s_api_itglue_com(self, rest, q, auth, key, raw):
        if key != "itg":
            return {}, 403
        org = {"organization-name": "Globex"}
        one = {"name": "Router admin", "username": "root", "url": "https://r", "password-category-name": "Network"} | org
        return {"organizations": attrs([{"name": "Globex", "quick-notes": "<p>Gate 42</p>"}], "o"),
                "configurations": attrs([org | {"name": "GX-FW", "serial-number": "FW9", "configuration-type-name": "Managed Firewall", "warranty-expires-at": "2030-01-01"}], "c"),
                "contacts": attrs([org | {"name": "Gil Ex", "contact-emails": [{"value": "b@gx.test", "primary": False}, {"value": "gil@gx.test", "primary": True}]}], "c"),
                "locations": attrs([org | {"name": "HQ", "address-1": "1 Main", "address-2": "Floor 2", "city": "Reno"}], "l"),
                "domains": attrs([org | {"name": "gx.test", "registrar-name": "Reg", "expires-on": "2030-05-01T00:00:00Z"}], "d"),
                "flexible_asset_types": attrs([{"name": "Door Codes"}], "t"),
                "flexible_assets": attrs([org | {"name": "Front door", "traits": {"code-hint": "Ask Gil", "sites": {"type": "Locations", "values": [{"name": "HQ"}]}}}], "f"),
                "passwords": attrs([one], "p"), "passwords/1": {"data": {"id": "1", "attributes": one | ({"password": "itg-secret"} if q.get("show_password") else {})}}}.get(rest)

    def s_hudu(self, rest, q, auth, key, raw):
        if key != "hd":
            return {}, 401
        name = rest.split("/")[-1]
        rows = {"companies": [{"id": 1, "name": "Initech", "notes": ""}], "asset_layouts": [{"id": 5, "name": "Computer Assets"}, {"id": 6, "name": "Alarm Panels"}],
                "assets": [{"id": 1, "company_id": 1, "asset_layout_id": 5, "name": "IT-PC1", "primary_serial": "HD1", "fields": [{"label": "IP Address", "value": "10.9.9.9"}, {"label": "Color", "value": "Beige"}]},
                           {"id": 2, "company_id": 1, "asset_layout_id": 6, "name": "Lobby alarm", "fields": [{"label": "Vendor Name", "value": "ADT"}]}],
                "articles": [{"id": 1, "company_id": 1, "name": "Onboarding", "content": "<h1>Steps</h1>"}],
                "asset_passwords": [{"id": 1, "company_id": 1, "name": "WiFi", "username": "", "password": "hudu-secret"}]}.get(name)
        return {name: rows if q["page"] == ["1"] else []} if rows else None


class Mail(socketserver.StreamRequestHandler):
    def handle(self):
        def say(t):
            self.wfile.write(t.encode() + b"\r\n")
        say("220 test")
        while line := self.rfile.readline().decode().strip():
            cmd = line[:4].upper()
            if cmd == "DATA":
                say("354 go")
                body = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    body += part
                mails.append(body.decode())
                say("250 ok")
            elif cmd == "QUIT":
                return say("221 bye")
            else:
                say("250 ok")


class Mailer(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True


threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 9999), Fake).serve_forever, daemon=True).start()
threading.Thread(target=Mailer(("0.0.0.0", 2525), Mail).serve_forever, daemon=True).start()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def api(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "X-RhinoDocs": "1"})
    try:
        with opener.open(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        raw = e.read()
        return e.code, json.loads(raw) if raw.startswith(b"{") else {"detail": raw.decode()[:300]}


def need(method, path, body=None):
    status, data = api(method, path, body)
    if status != 200:
        raise SystemExit(f"FAIL {method} {path}: {status} {data}")
    return data


def conn(cid):
    return next(c for c in need("GET", "/api/connections")["connections"] if c["id"] == cid)


def finish(cid):
    for _ in range(80):
        c = conn(cid)
        if not c["running"]:
            return c
        time.sleep(0.5)
    raise SystemExit("FAIL sync never finished")


def connect(kind, settings, url="", org=None, **kw):
    """Add a connection, sync it twice and check that the second run adds nothing."""
    body = {"kind": kind, "name": kind, "org_id": org, "settings": settings | ({"url": f"{FAKE}/{url}/"} if url else {})} | kw
    c = need("POST", "/api/connections", body)
    need("POST", f"/api/connections/{c['id']}/sync")
    first = finish(c["id"])
    need("POST", f"/api/connections/{c['id']}/sync")
    second = finish(c["id"])
    check(f"{kind}: syncs", not first["last_error"] and first["last_ok"], first["last_error"])
    check(f"{kind}: second run adds nothing", second["last_result"].get("created") == 0, second["last_result"])
    return first | {"body": body}


def records(type_, org=None):
    return {r["name"]: r for r in need("GET", f"/api/records?type={type_}" + (f"&org_id={org}" if org else ""))}


def link(rid, kind):
    return next((x for x in need("GET", f"/api/records/{rid}")["links"] if x["kind"] == kind), {})


need("POST", "/api/auth/login", {"email": EMAIL, "password": PASSWORD})
check("catalog needs an admin", urllib.request.build_opener().open(BASE + "/health").status == 200 and api("GET", "/api/connections")[0] == 200)
acme = need("POST", "/api/orgs", {"name": "Acme"})["id"]
other = need("POST", "/api/orgs", {"name": "Other Co"})["id"]
dc = need("POST", "/api/records", {"org_id": acme, "type": "configuration", "name": "DC01", "data": {"kind": "Server", "serial": "S1", "ip": "10.0.0.10", "os": "Typed by hand"}})["id"]

# --- monitoring attaches to the existing device and adds nothing
r = connect("zabbix", {"token": "zbx"}, "zabbix", create_items=False)
check("zabbix: only known devices", r["last_result"]["skipped"] == 1 and len(records("configuration")) == 1, r["last_result"])
check("zabbix: worst problem shown", link(dc, "zabbix")["state"] == "bad" and link(dc, "zabbix")["detail"] == "Disk full (+1 more)", link(dc, "zabbix"))
connect("checkmk", {"username": "automation", "secret": "cmk1"}, "cmk", create_items=False)
check("checkmk: problem counts", link(dc, "checkmk").get("detail") == "Up: 2 critical, 1 warning", link(dc, "checkmk"))
connect("wazuh", {"username": "wazuh", "password": "wz-pass"}, "wazuh", create_items=False)
check("wazuh: disconnected agent", link(dc, "wazuh").get("state") == "bad" and "Agent disconnected, last seen 2026-01-02" in link(dc, "wazuh")["detail"], link(dc, "wazuh"))
kuma = connect("uptime_kuma", {"api_key": "uk1"}, "kuma", create_items=False, interval=0)
check("kuma: up", link(dc, "uptime_kuma").get("detail") == "Up (ping check)", link(dc, "uptime_kuma"))
connect("rhinoconnect", {"key_id": "kid", "secret": "ksec"}, "rc", create_items=False)
check("rhinoconnect: opens the device", link(dc, "rhinoconnect").get("url") == f"{FAKE}/rc/device-details/dev-1", link(dc, "rhinoconnect"))
connect("teamviewer", {"token": "tv1"}, create_items=False)
connect("anydesk", {"license_id": "lic1", "api_password": "adpw"}, create_items=False)
d = need("GET", f"/api/records/{dc}")["data"]
check("remote IDs saved", (d.get("teamviewer_id"), d.get("anydesk_id")) == ("123456789", "987654321"), d)
check("typed values are kept", d["os"] == "Typed by hand" and d["kind"] == "Server", d)

# --- inventory
connect("proxmox", {"token_id": "docs@pve!ro", "secret": "pve1"}, "pve", acme)
c = records("configuration", acme)
check("proxmox: added once, matched by name, no templates", sorted(c) == ["DC01", "app01", "pve1"] and c["pve1"]["data"]["kind"] == "Hypervisor", sorted(c))
connect("vmware", {"username": "ro@vsphere.local", "password": "vc-pass"}, "vc", acme)
c = records("configuration", acme)
check("vmware: guest details", c["sql01"]["data"].get("ip") == "10.0.0.20" and "esx1.acme.test" in c, c.get("sql01"))
connect("unifi", {"api_key": "ui1"}, create_orgs=False)
c = records("configuration", acme)
check("unifi: pages and kinds", (c["core-sw"]["data"]["kind"], c["lobby-ap"]["data"]["kind"]) == ("Switch", "Access Point"), c)
connect("datto", {"public_key": "pub", "secret_key": "sec"})
b = records("backup", acme)
check("datto: old backup flagged", link(b["fs01 (Datto)"]["id"], "datto")["state"] == "ok" and link(b["fs02 (Datto)"]["id"], "datto")["state"] == "bad", b)
connect("veeam", {"username": "u", "password": "vb-pass"}, "veeam", acme)
b = records("backup", acme)
check("veeam: failed job", link(b["Nightly"]["id"], "veeam")["detail"] == "Last result: failed on 2026-01-05", link(b["Nightly"]["id"], "veeam"))
r = connect("m365", {"tenant_id": "tenant-1", "client_id": "c", "client_secret": "m365-secret"}, org=acme)
check("m365: licensed users from every page", sorted(records("contact", acme)) == ["Ann Lee", "Bo Ray"], records("contact", acme))
check("m365: license count", link(records("application", acme)["Microsoft 365 Business Premium"]["id"], "m365")["detail"] == "24 of 25 licenses used")
check("m365: missing permission explained", "DeviceManagementManagedDevices.Read.All" in str(r["last_result"].get("warnings")), r["last_result"])
zm = connect("zammad", {"token": "zt"}, "zammad", create_items=False)
t = need("GET", f"/api/orgs/{acme}")["tickets"]
check("zammad: tickets on the right organization", [x["number"] for x in t] == ["31007"] and not need("GET", f"/api/orgs/{other}")["tickets"], t)

# --- edits and deletions made here win
rec = records("configuration", acme)["app01"]
need("PUT", f"/api/records/{rec['id']}", {"org_id": acme, "type": "configuration", "name": "App server", "data": rec["data"] | {"model": "My model"}})
gone = records("configuration", acme)["pve1"]["id"]
need("DELETE", f"/api/records/{gone}")
pve = next(x for x in need("GET", "/api/connections")["connections"] if x["kind"] == "proxmox")
need("POST", f"/api/connections/{pve['id']}/sync")
finish(pve["id"])
c = records("configuration", acme)
check("edited values stay", c.get("App server", {}).get("data", {}).get("model") == "My model", c.get("App server"))
check("deleted records stay deleted", "pve1" not in c, sorted(c))

# --- imports
r = connect("itglue", {"api_key": "itg", "region": "US"}, create_orgs=True)
orgs = {o["name"]: o["id"] for o in need("GET", "/api/orgs")}
gx = orgs["Globex"]
check("itglue: records", records("configuration", gx)["GX-FW"]["data"]["kind"] == "Firewall" and records("contact", gx)["Gil Ex"]["data"]["email"] == "gil@gx.test"
      and records("domain", gx)["gx.test"]["data"]["expires"] == "2030-05-01")
check("itglue: flexible asset becomes a custom type", records("custom_door_codes", gx)["Front door"]["data"] == {"code_hint": "Ask Gil", "sites": "HQ"}, records("custom_door_codes", gx))
p = need("GET", f"/api/passwords?org_id={gx}")
check("itglue: password value", len(p) == 1 and need("POST", f"/api/passwords/{p[0]['id']}/reveal")["password"] == "itg-secret", p)
connect("hudu", {"api_key": "hd"}, "hudu", create_orgs=True)
ini = {o["name"]: o["id"] for o in need("GET", "/api/orgs")}["Initech"]
pc = records("configuration", ini)["IT-PC1"]["data"]
check("hudu: fields mapped, extras in notes", (pc["serial"], pc["ip"], pc["notes"], pc["kind"]) == ("HD1", "10.9.9.9", "Color: Beige", "Workstation"), pc)
check("hudu: custom type, article and password", "Lobby alarm" in records("custom_alarm_panels", ini) and need("GET", f"/api/documents?org_id={ini}")[0]["title"] == "Onboarding"
      and len(need("GET", f"/api/passwords?org_id={ini}")) == 1)
export = {"encrypted": False, "folders": [{"id": "f", "name": "Other Co"}], "items": [
    {"id": "b1", "type": 1, "name": "Mail", "folderId": "f", "login": {"username": "x", "password": "bw-secret", "uris": [{"uri": "https://m"}], "totp": "ABC"}},
    {"id": "b2", "type": 2, "name": "Note", "notes": "hi"}, {"id": "b3", "type": 3, "name": "Card"}]}
r1, r2 = (need("POST", "/api/import/bitwarden", {"org_id": acme, "data": export}) for _ in range(2))
p = need("GET", f"/api/passwords?org_id={other}")
check("vaultwarden: import once, right organization", (r1["created"], r2["created"], len(p)) == (2, 0, 1), (r1, r2))
check("vaultwarden: encrypted export refused", api("POST", "/api/import/bitwarden", {"org_id": acme, "data": {"encrypted": True, "items": []}})[0] == 400)

# --- keys stay secret
raw = json.dumps(need("GET", "/api/connections"))
check("saved keys are never returned", not any(s in raw for s in ("zbx", "vb-pass", "m365-secret", "wz-pass", "itg\"")))
s, e = api("PUT", f"/api/connections/{kuma['id']}", kuma["body"] | {"settings": {"url": f"{FAKE}/elsewhere", "api_key": ""}})
check("a new address needs the key again", s == 400 and "enter the key" in e["detail"], e)
need("PUT", f"/api/connections/{kuma['id']}", kuma["body"] | {"settings": {"url": f"{FAKE}/kuma", "api_key": ""}, "interval": 15})
check("blank key keeps the saved one", not conn(kuma["id"])["last_error"])
check("inventory needs an organization", api("POST", "/api/connections", {"kind": "proxmox", "name": "x", "settings": {"url": FAKE, "token_id": "a", "secret": "b"}})[0] == 400)
n = len(veeam_tries)
bad = need("POST", "/api/connections", {"kind": "veeam", "name": "Bad Veeam", "org_id": acme, "settings": {"url": f"{FAKE}/veeam", "username": "u", "password": "nope"}})
need("POST", f"/api/connections/{bad['id']}/sync")
bad = finish(bad["id"])
check("wrong password explained, tried once", bad["last_error"] == "Veeam refused the user name or password." and len(veeam_tries) == n + 1, (bad["last_error"], len(veeam_tries) - n))

# --- schedule: the app syncs by itself
kuma_up[0] = 0
subprocess.run(["docker", "exec", "rhinodocs", "python", "-c",
                "from app.core import *\nwith SessionLocal() as db:\n c=db.get(Connection," + str(kuma["id"]) + "); c.last_run=utcnow()-timedelta(minutes=16); db.commit()"], check=True)
for _ in range(40):
    if link(dc, "uptime_kuma")["state"] == "bad":
        break
    time.sleep(1)
check("schedule runs on its own", link(dc, "uptime_kuma")["state"] == "bad", link(dc, "uptime_kuma"))

# --- alerts
soon, past = (date.today() + timedelta(days=5)).isoformat(), (date.today() - timedelta(days=2)).isoformat()
need("POST", "/api/records", {"org_id": acme, "type": "domain", "name": "acme.test", "data": {"registrar": "R", "expires": soon}})
need("POST", "/api/records", {"org_id": acme, "type": "ssl", "name": "<old> cert", "data": {"common_name": "x", "expires": past}})
cfg = {"enabled": True, "hour": 0, "timezone": "America/New_York", "email_to": "a@b.test", "email_from": "docs@b.test", "smtp_host": GATEWAY, "smtp_port": 2525, "smtp_security": "none",
       "teams_url": f"{FAKE}/hook/teams", "slack_url": f"{FAKE}/badhook/secret-part"}
check("alerts need a channel", api("PUT", "/api/alerts", {"enabled": True})[0] == 400)
check("bad time zone refused", api("PUT", "/api/alerts", cfg | {"timezone": "Mars/Base"})[0] == 400)
res = need("PUT", "/api/alerts", cfg)
check("webhook addresses are never returned", "hook" not in json.dumps(res), res)
test = need("POST", "/api/alerts/test")
check("test message reports each channel", (test["Email"], test["Teams"]) == ("", "") and "500" in test["Slack"] and "secret-part" not in test["Slack"], test)
for _ in range(40):
    if len(mails) > 1:
        break
    time.sleep(1)
time.sleep(2)
body = mails[-1].replace("=\r\n", "") if mails else ""
check("daily alert lists what needs attention", all(x in body for x in ("acme.test - Expires expires in", "old> cert", "Nightly", "Bad Veeam")), body)
check("Teams gets a card", hooks[-1][1]["attachments"][0]["content"]["type"] == "AdaptiveCard" and "acme.test" in json.dumps(hooks[-1][1]), hooks[-1:])
count = len(mails)
reset = ("from app.core import *\nwith SessionLocal() as db:\n s=get_setting(db,'alert_state'); s['day']=''; put_setting(db,'alert_state',s); db.commit()")
subprocess.run(["docker", "exec", "rhinodocs", "python", "-c", reset], check=True)
time.sleep(25)
check("the next day does not repeat the same items", len(mails) == count, len(mails) - count)
out = need("GET", "/api/alerts")
check("a failed channel is shown", "Slack" in out["errors"], out["errors"])
need("PUT", "/api/alerts", {"enabled": False, "clear": ["teams_url", "slack_url"], "smtp_host": ""})
check("saved webhooks can be removed", need("GET", "/api/alerts")["saved"] == [])

# --- removing
need("DELETE", f"/api/connections/{zm['id']}")
check("removing Zammad clears its tickets", not need("GET", f"/api/orgs/{acme}")["tickets"])
allowed = re.compile(r"oauth2|api_jsonrpc|authenticate|api/session")
check("the app never changed a service", all(allowed.search(w) for w in writes), writes)
log = subprocess.run(["docker", "logs", "rhinodocs"], capture_output=True, text=True)
check("no crashes in the log", "Traceback" not in log.stdout + log.stderr, (log.stdout + log.stderr)[-3000:])
sys.exit(f"{len(fails)} failed: {fails}" if fails else 0)
