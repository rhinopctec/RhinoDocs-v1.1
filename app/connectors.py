"""Read-only connectors. Each one fetches from a service and returns a Result; sync.py stores it.

CATALOG describes every service: its form fields, defaults and pull function.
"""
import base64
import hashlib
import hmac
import ipaddress
import os
import re
import time
from datetime import datetime
from urllib.parse import quote, urlsplit

import httpx

# For automated tests only: sends cloud API calls to a stand-in server instead of the real service
TEST_BASE = os.getenv("RHINODOCS_TEST_API_BASE", "").rstrip("/")
CLOUD_HOSTS = {"graph.microsoft.com", "login.microsoftonline.com", "api.ui.com", "api.datto.com", "webapi.teamviewer.com",
               "v1.api.anydesk.com", "api.itglue.com", "api.eu.itglue.com", "api.au.itglue.com"}


class ConnectorError(Exception):
    """The message is shown to the admin, so keep secrets out of it."""
    status = 0
    body = ""


class Result:
    def __init__(self):
        self.items, self.orgs, self.passwords, self.documents, self.warnings = [], [], [], [], []
        self.tickets = None  # a list replaces the stored tickets

    def add(self, type_, ext, name, org="", fields=None, state="", detail="", url="", hosts=(), ips=(), labels=()):
        self.items.append({
            "type": type_, "ext": ext, "name": str(name or ""), "org": org or "", "fields": fields or {}, "state": state,
            "detail": detail or "", "url": url or "", "hosts": [h for h in hosts if h], "ips": [i for i in ips if i],
            "labels": list(labels)})


class Api:
    def __init__(self, base, label, verify=True, headers=None, auth=None):
        parts = urlsplit(base)
        if TEST_BASE and parts.hostname in CLOUD_HOSTS:
            base = f"{TEST_BASE}/{parts.hostname}{parts.path}"
        self.base, self.label = base.rstrip("/"), label
        self.http = httpx.Client(verify=verify, timeout=60, headers={"Accept": "application/json"} | (headers or {}), auth=auth)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.http.close()

    def call(self, method, path, **kw):
        url = path if path.startswith("http") else self.base + path
        for attempt in range(6):
            r = self.http.request(method, url, **kw)
            if r.status_code != 429 or attempt == 5:
                break
            wait = r.headers.get("retry-after", "")
            time.sleep(min(int(wait) if wait.isdigit() else 10 * (attempt + 1), 60))
        if r.status_code in (200, 201):
            return r
        why = {400: "rejected the request", 401: "refused the key or password",
               403: "says this key or account isn't allowed to read this",
               404: "doesn't have that page. Check the address",
               429: "is limiting requests. Try again later"}.get(r.status_code, "returned an error")
        if 300 <= r.status_code < 400:
            why = "sent a redirect. Check the address, including https"
        err = ConnectorError(f"{self.label} {why} (HTTP {r.status_code}).")
        err.status, err.body = r.status_code, r.text[:2000]
        raise err

    def get(self, path, **kw):
        r = self.call("GET", path, **kw)
        try:
            return r.json()
        except ValueError:
            raise ConnectorError(f"{self.label} answered with a web page instead of data. Check the address.")


def _day(v):
    return str(v)[:10] if v and re.match(r"\d{4}-\d\d-\d\d", str(v)) else ""


def _ago(ts):
    """Epoch seconds to (text, hours)."""
    hours = max(0, (time.time() - float(ts)) / 3600)
    return (f"{int(hours)}h ago" if hours < 48 else f"{int(hours / 24)}d ago"), hours


def _is_ip(v):
    try:
        ipaddress.ip_address(v or "")
        return True
    except ValueError:
        return False


def _words(camel):
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(camel or ""))


KINDS = [("virtual|vm", "Virtual Machine"), ("server", "Server"), ("laptop|notebook", "Laptop"),
         ("workstation|desktop|computer", "Workstation"), ("firewall", "Firewall"), ("router|gateway", "Router"),
         ("switch", "Switch"), ("access point|wireless", "Access Point"), ("nas|san|storage", "NAS / SAN"),
         ("print", "Printer"), ("ups|battery", "UPS"), ("phone|mobile|tablet", "Phone"), ("hypervisor|esx", "Hypervisor")]


def kind_of(text, default="Other"):
    return next((kind for rx, kind in KINDS if re.search(rf"\b({rx})", (text or "").lower())), default)


# --------------------------------------------------------------------------- Microsoft 365
SKU_NAMES = {
    "O365_BUSINESS_ESSENTIALS": "Microsoft 365 Business Basic", "O365_BUSINESS_PREMIUM": "Microsoft 365 Business Standard",
    "SPB": "Microsoft 365 Business Premium", "O365_BUSINESS": "Microsoft 365 Apps for business", "SPE_E3": "Microsoft 365 E3",
    "SPE_E5": "Microsoft 365 E5", "SPE_F1": "Microsoft 365 F3", "ENTERPRISEPACK": "Office 365 E3",
    "ENTERPRISEPREMIUM": "Office 365 E5", "STANDARDPACK": "Office 365 E1", "EXCHANGESTANDARD": "Exchange Online (Plan 1)",
    "EXCHANGEENTERPRISE": "Exchange Online (Plan 2)", "AAD_PREMIUM": "Microsoft Entra ID P1",
    "AAD_PREMIUM_P2": "Microsoft Entra ID P2", "POWER_BI_PRO": "Power BI Pro", "INTUNE_A": "Microsoft Intune Plan 1",
    "FLOW_FREE": "Power Automate Free", "POWER_BI_STANDARD": "Power BI (free)"}


def m365(c):
    res = Result()
    with Api("https://login.microsoftonline.com", "Microsoft 365") as a:
        try:
            token = a.call("POST", f"/{quote(c['tenant_id'], safe='')}/oauth2/v2.0/token", data={
                "grant_type": "client_credentials", "client_id": c["client_id"], "client_secret": c["client_secret"],
                "scope": "https://graph.microsoft.com/.default"}).json()["access_token"]
        except ConnectorError as e:
            if e.status in (400, 401):
                raise ConnectorError("Microsoft 365 refused the sign-in. Check the tenant ID, client ID and client secret, "
                                     "and that the secret hasn't expired.")
            raise
    with Api("https://graph.microsoft.com/v1.0", "Microsoft 365", headers={"Authorization": f"Bearer {token}"}) as a:
        def pages(path):
            while path:
                j = a.get(path)
                yield from j.get("value", [])
                path = (j.get("@odata.nextLink") or "").replace("https://graph.microsoft.com/v1.0", "")

        def users():
            for u in pages("/users?$top=999&$select=id,displayName,mail,userPrincipalName,jobTitle,businessPhones,"
                           "mobilePhone,accountEnabled,userType,assignedLicenses"):
                if u.get("accountEnabled") and u.get("assignedLicenses") and u.get("userType") != "Guest":
                    res.add("contact", f"user/{u['id']}", u.get("displayName"), fields={
                        "title": u.get("jobTitle"), "email": u.get("mail") or u.get("userPrincipalName"),
                        "phone": (u.get("businessPhones") or [""])[0], "mobile": u.get("mobilePhone")})

        def licenses():
            for s in pages("/subscribedSkus"):
                total, used = (s.get("prepaidUnits") or {}).get("enabled") or 0, s.get("consumedUnits") or 0
                if total and s.get("appliesTo", "User") == "User":
                    sku = s.get("skuPartNumber") or ""
                    res.add("application", f"sku/{s.get('skuId')}", SKU_NAMES.get(sku, sku.replace("_", " ").title()),
                            fields={"vendor": "Microsoft", "seats": total, "admin_url": "https://admin.microsoft.com"},
                            state="bad" if used > total else "ok", detail=f"{used} of {total} licenses used")

        def devices():
            for d in pages("/deviceManagement/managedDevices?$select=id,deviceName,serialNumber,manufacturer,model,"
                           "operatingSystem,osVersion,complianceState,lastSyncDateTime,wiFiMacAddress"):
                phone = (d.get("operatingSystem") or "").lower() in ("ios", "android", "ipados")
                ok = d.get("complianceState") or "unknown"
                res.add("configuration", f"device/{d['id']}", d.get("deviceName"), fields={
                    "kind": "Phone" if phone else "Workstation", "status": "Active", "hostname": d.get("deviceName"),
                    "serial": d.get("serialNumber"), "manufacturer": d.get("manufacturer"), "model": d.get("model"),
                    "os": f"{d.get('operatingSystem') or ''} {d.get('osVersion') or ''}".strip(), "mac": d.get("wiFiMacAddress")},
                    state={"compliant": "ok", "noncompliant": "bad", "inGracePeriod": "warn"}.get(ok, ""),
                    detail=f"Intune: {_words(ok).lower()}, last check-in {_day(d.get('lastSyncDateTime')) or 'unknown'}",
                    url="https://intune.microsoft.com/#view/Microsoft_Intune_Devices/DeviceSettingsMenuBlade/~/overview/"
                        f"mdmDeviceId/{d['id']}")

        for name, permission, fn in (("Users", "User.Read.All", users), ("Licenses", "Organization.Read.All", licenses),
                                     ("Intune devices", "DeviceManagementManagedDevices.Read.All", devices)):
            try:
                fn()
            except ConnectorError as e:
                if e.status not in (400, 403, 404):
                    raise
                res.warnings.append(f"{name} skipped. This app needs the {permission} permission, and Intune needs a license.")
    if len(res.warnings) == 3:
        raise ConnectorError("This app can't read anything yet. Add the permissions in Entra ID and grant admin consent.")
    return res


# --------------------------------------------------------------------------- tickets
def zammad(c):
    res = Result()
    res.tickets = []
    with Api(c["url"], "Zammad", c["verify_tls"], {"Authorization": f"Token token={c['token']}"}) as a:
        states = [s["id"] for s in a.get("/api/v1/ticket_states", params={"expand": "true"})
                  if str(s.get("state_type") or s.get("name")).lower() in ("new", "open", "pending reminder", "pending action")]
        params = [("expand", "true"), ("per_page", "200"), ("sort_by", "updated_at"), ("order_by", "desc"),
                  ("condition[ticket.state_id][operator]", "is")]
        params += [("condition[ticket.state_id][value][]", str(s)) for s in states]
        for page in range(1, 26):
            rows = a.get("/api/v1/tickets/search", params=[*params, ("page", str(page))])
            if not isinstance(rows, list):
                rows = rows.get("records") or []
            for t in rows:
                res.tickets.append({
                    "org": t.get("organization") or "", "number": t.get("number"), "title": t.get("title"),
                    "state": t.get("state") or "", "priority": re.sub(r"^\d+ ", "", t.get("priority") or ""),
                    "url": f"{c['url']}/#ticket/zoom/{t['id']}", "updated": t.get("updated_at")})
            if len(rows) < 200:
                break
    return res


# --------------------------------------------------------------------------- monitoring and security
def zabbix(c):
    res = Result()
    with Api(c["url"], "Zabbix", c["verify_tls"]) as a:
        def rpc(method, params, login=""):
            body, headers = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, {}
            if login == "header":
                headers["Authorization"] = f"Bearer {c['token']}"
            elif login == "body":  # before Zabbix 6.4
                body["auth"] = c["token"]
            j = a.call("POST", "/api_jsonrpc.php", json=body, headers=headers).json()
            if "error" in j:
                raise ConnectorError(f"Zabbix: {str(j['error'].get('data') or j['error'].get('message'))[:200]}")
            return j["result"]

        version = [int(x) for x in re.findall(r"\d+", rpc("apiinfo.version", []))[:2]]
        login = "header" if version >= [6, 4] else "body"
        problems = {}
        for t in rpc("trigger.get", {"output": ["description", "priority"], "selectHosts": ["hostid"], "only_true": True,
                                     "monitored": True, "skipDependent": True, "expandDescription": True, "min_severity": 2}, login):
            for h in t.get("hosts", []):
                problems.setdefault(h["hostid"], []).append((int(t["priority"]), t["description"]))
        hosts = rpc("host.get", {"output": ["hostid", "host", "name", "maintenance_status"],
                                 "selectInterfaces": ["ip", "dns", "main"], "filter": {"status": 0}}, login)
    for h in hosts:
        p = sorted(problems.get(h["hostid"], []), reverse=True)
        ips = [i["ip"] for i in h.get("interfaces", []) if i.get("ip") not in ("", "127.0.0.1", None)]
        state, detail = "ok", "No problems"
        if h.get("maintenance_status") == "1":
            state, detail = "warn", "In maintenance"
        elif p:
            state = "bad" if p[0][0] >= 4 else "warn"
            detail = p[0][1] + (f" (+{len(p) - 1} more)" if len(p) > 1 else "")
        res.add("configuration", h["hostid"], h.get("name") or h["host"], state=state, detail=detail, ips=ips,
                hosts=[h["host"], *(i.get("dns") for i in h.get("interfaces", []))],
                fields={"hostname": h["host"], "ip": ips[0] if ips else ""},
                url=f"{c['url']}/zabbix.php?action=problem.view&filter_set=1&hostids%5B%5D={h['hostid']}")
    return res


def uptime_kuma(c):
    res = Result()
    with Api(c["url"], "Uptime Kuma", c["verify_tls"], auth=("", c["api_key"])) as a:
        text = a.call("GET", "/metrics", headers={"Accept": "text/plain"}).text
    if "monitor_status" not in text and "<html" in text.lower():
        raise ConnectorError("Uptime Kuma answered with a web page instead of metrics. Check the address.")
    for labels, value in re.findall(r"^monitor_status\{(.*)\}\s+([\d.]+)", text, re.M):
        m = {k: re.sub(r"\\(.)", r"\1", v) for k, v in re.findall(r'(\w+)="((?:[^"\\]|\\.)*)"', labels)}
        m = {k: "" if v == "null" else v for k, v in m.items()}
        if m.get("monitor_type") == "group":
            continue
        link = m.get("monitor_url", "")
        host = m.get("monitor_hostname") or (urlsplit(link).hostname if "://" in link else "") or ""
        ip = host if _is_ip(host) else ""
        state, word = {0: ("bad", "Down"), 1: ("ok", "Up"), 2: ("warn", "Pending"),
                       3: ("warn", "In maintenance")}.get(int(float(value)), ("", "Unknown"))
        mid = m.get("monitor_id")
        res.add("configuration", mid or f"{m.get('monitor_name')}|{m.get('monitor_type')}|{host}", m.get("monitor_name"),
                hosts=["" if ip else host], ips=[ip], fields={"hostname": "" if ip else host, "ip": ip}, state=state,
                detail=f"{word} ({m.get('monitor_type', '')} check)", url=f"{c['url']}/dashboard" + (f"/{mid}" if mid else ""))
    return res


def checkmk(c):
    res = Result()
    cols = [("columns", x) for x in ("name", "alias", "address", "state", "num_services_crit", "num_services_warn", "num_services_unknown")]
    path = "/check_mk/api/{}/domain-types/host/collections/all"
    with Api(c["url"], "Checkmk", c["verify_tls"], {"Authorization": f"Bearer {c['username']} {c['secret']}"}) as a:
        try:
            j = a.get(path.format("1.0"), params=cols)
        except ConnectorError as e:
            if e.status != 404:
                raise
            j = a.get(path.format("v1"), params=cols)  # newer versions
    for v in j.get("value", []):
        x = v.get("extensions") or {}
        name = x.get("name") or v.get("id")
        counts = [f"{x[k]} {w}" for k, w in (("num_services_crit", "critical"), ("num_services_warn", "warning"),
                                            ("num_services_unknown", "unknown")) if x.get(k)]
        down = x.get("state") not in (0, None)
        res.add("configuration", name, name, hosts=[x.get("alias")], ips=[x.get("address")],
                fields={"hostname": name, "ip": x.get("address") if _is_ip(x.get("address")) else ""},
                state="bad" if down or x.get("num_services_crit") else "warn" if counts else "ok",
                detail=("Down" if down else "Up") + (f": {', '.join(counts)}" if counts else ""),
                url=f"{c['url']}/check_mk/index.py?start_url={quote(f'view.py?host={quote(name)}&view_name=host', safe='')}")
    return res


def wazuh(c):
    res = Result()
    with Api(c["url"], "Wazuh", c["verify_tls"]) as a:
        token = a.call("POST", "/security/user/authenticate", auth=(c["username"], c["password"])).json()["data"]["token"]
        a.http.headers["Authorization"] = f"Bearer {token}"
        offset, total = 0, 1
        while offset < total:
            d = a.get("/agents", params={"limit": 500, "offset": offset})["data"]
            for g in d.get("affected_items", []):
                if g["id"] == "000":  # the Wazuh server itself
                    continue
                os_, status = g.get("os") or {}, g.get("status") or "unknown"
                ip, seen = g.get("ip") if _is_ip(g.get("ip")) else "", _day(g.get("lastKeepAlive"))
                detail = f"Agent {status.replace('_', ' ')}"
                if status != "active" and seen:
                    detail += f", last seen {seen}"
                if g.get("version"):
                    detail += f", {g['version']}"
                res.add("configuration", g["id"], g.get("name"), org=next((x for x in g.get("group") or [] if x != "default"), ""),
                        ips=[ip], fields={"hostname": g.get("name"), "ip": ip, "os": f"{os_.get('name') or ''} {os_.get('version') or ''}".strip()},
                        state={"active": "ok", "disconnected": "bad", "pending": "warn", "never_connected": "warn"}.get(status, ""), detail=detail)
            offset, total = offset + 500, int(d.get("total_affected_items") or 0)
    return res


# --------------------------------------------------------------------------- virtualization
def proxmox(c):
    res = Result()
    with Api(c["url"], "Proxmox", c["verify_tls"], {"Authorization": f"PVEAPIToken={c['token_id']}={c['secret']}"}) as a:
        rows = a.get("/api2/json/cluster/resources")["data"]
        try:
            ips = {n["name"]: n.get("ip") for n in a.get("/api2/json/cluster/status")["data"] if n.get("type") == "node"}
        except ConnectorError:
            ips = {}
    if not any(r.get("type") == "node" and r.get("maxcpu") for r in rows):
        res.warnings.append("This token can't see the hosts' details. Give it the PVEAuditor role on /.")
    for r in rows:
        if r.get("template") or r.get("type") not in ("node", "qemu", "lxc"):
            continue
        size = f"{int(r.get('maxcpu') or 0)} CPU, {round((r.get('maxmem') or 0) / 1024 ** 3)} GB RAM"
        if r["type"] == "node":
            name, up, ip = r["node"], r.get("status") == "online", ips.get(r["node"])
            res.add("configuration", r["id"], name, ips=[ip], url=c["url"], state="ok" if up else "bad",
                    detail=f"{'Running' if up else 'Offline'}, {size}",
                    fields={"kind": "Hypervisor", "status": "Active", "hostname": name, "ip": ip, "os": "Proxmox VE", "mgmt_url": c["url"]})
        else:
            name, up = r.get("name") or f"VM {r.get('vmid')}", r.get("status") == "running"
            res.add("configuration", r["id"], name, url=c["url"], state="ok" if up else "off",
                    detail=f"{'Running' if up else 'Stopped'} on {r.get('node', '')}, {size}",
                    fields={"kind": "Virtual Machine", "status": "Active", "hostname": name,
                            "model": "LXC container" if r["type"] == "lxc" else "Proxmox VM"})
    return res


def vmware(c):
    res = Result()
    with Api(c["url"], "vCenter", c["verify_tls"]) as a:
        a.http.headers["vmware-api-session-id"] = a.call("POST", "/api/session", auth=(c["username"], c["password"])).json()
        try:
            for h in a.get("/api/vcenter/host"):
                ip = h["name"] if _is_ip(h["name"]) else ""
                res.add("configuration", h["host"], h["name"], ips=[ip], url=f"{c['url']}/ui",
                        state="ok" if h.get("connection_state") == "CONNECTED" else "bad",
                        detail=(h.get("connection_state") or "Unknown").replace("_", " ").capitalize(),
                        fields={"kind": "Hypervisor", "status": "Active", "hostname": h["name"], "ip": ip, "os": "VMware ESXi",
                                "mgmt_url": f"https://{h['name']}"})
            for v in a.get("/api/vcenter/vm"):
                on, g = v.get("power_state") == "POWERED_ON", {}
                if on:
                    try:
                        g = a.get(f"/api/vcenter/vm/{quote(v['vm'])}/guest/identity")
                    except ConnectorError:
                        pass  # VMware Tools isn't running in this VM
                os_name = g.get("full_name") or ""
                if isinstance(os_name, dict):
                    os_name = os_name.get("default_message") or ""
                res.add("configuration", v["vm"], v["name"], hosts=[g.get("host_name")], ips=[g.get("ip_address")], url=f"{c['url']}/ui",
                        state="ok" if on else "off",
                        detail=f"{(v.get('power_state') or 'unknown').replace('_', ' ').capitalize()}, {v.get('cpu_count') or 0} CPU, "
                               f"{round((v.get('memory_size_MiB') or 0) / 1024)} GB RAM",
                        fields={"kind": "Virtual Machine", "status": "Active", "hostname": g.get("host_name") or v["name"],
                                "ip": g.get("ip_address"), "os": os_name, "model": "VMware VM"})
        finally:
            try:
                a.http.delete(a.base + "/api/session")
            except httpx.HTTPError:
                pass
    return res


# --------------------------------------------------------------------------- backup
def veeam(c):
    res = Result()
    with Api(c["url"], "Veeam", c["verify_tls"]) as a:
        token = None
        for version in ("1.1-rev0", "1.2-rev0", "1.3-rev1"):
            a.http.headers["x-api-version"] = version
            try:
                token = a.call("POST", "/api/oauth2/token", data={"grant_type": "password", "username": c["username"],
                                                                  "password": c["password"]}).json()["access_token"]
                break
            except ConnectorError as e:
                # Only an unsupported version is worth another try: repeated wrong passwords could lock the account
                if "version" not in e.body.lower():
                    if e.status in (400, 401):
                        raise ConnectorError("Veeam refused the user name or password.")
                    raise
        if not token:
            raise ConnectorError("This Veeam version isn't supported. It needs Backup & Replication 12 or later.")
        a.http.headers["Authorization"] = f"Bearer {token}"
        skip, rows = 0, [None] * 200
        while len(rows) == 200:
            rows = a.get("/api/v1/jobs/states", params={"skip": skip, "limit": 200}).get("data", [])
            skip += 200
            for j in rows:
                last, status, ran = j.get("lastResult") or "None", (j.get("status") or "").lower(), _day(j.get("lastRun"))
                detail = f"Last result: {last.lower()}" + (f" on {ran}" if ran > "2000" else "")
                if status in ("running", "working"):
                    detail = "Running now. " + detail
                off = status == "disabled"
                res.add("backup", j["id"], j.get("name"), detail="Disabled" if off else detail,
                        state="off" if off else {"Success": "ok", "Warning": "warn", "Failed": "bad"}.get(last, ""),
                        fields={"product": "Veeam Backup & Replication", "target": j.get("repositoryName"),
                                "scope": f"{_words(j.get('type') or 'Backup job')}, {j.get('objectsCount') or 0} objects"})
    return res


def datto(c):
    res = Result()
    with Api("https://api.datto.com/v1", "Datto", auth=(c["public_key"], c["secret_key"])) as a:
        def pages(path):
            page = total = 1
            while page <= total:
                j = a.get(path, params={"_page": page, "_perPage": 100})
                if isinstance(j, list):
                    yield from j
                    return
                yield from j.get("items", [])
                total = (j.get("pagination") or {}).get("totalPages") or 1
                page += 1

        for d in list(pages("/bcdr/device")):
            sn, org = d.get("serialNumber"), d.get("clientCompanyName") or d.get("organizationName") or ""
            seen, text, hours = d.get("lastSeenDate"), "", 0
            if isinstance(seen, str) and _day(seen):
                seen = datetime.fromisoformat(seen.replace("Z", "+00:00")).timestamp()
            if seen:
                text, hours = _ago(seen)
            name = d.get("name") or d.get("hostname") or sn
            res.add("configuration", f"device/{sn}", name, org=org, state="bad" if hours > 24 else "ok" if seen else "",
                    detail="Backup appliance" + (f", last seen {text}" if text else ""),
                    fields={"kind": "NAS / SAN", "status": "Active", "hostname": name, "ip": d.get("internalIP"), "serial": sn,
                            "manufacturer": "Datto", "model": d.get("model")})
            for x in pages(f"/bcdr/device/{quote(str(sn))}/asset"):
                if x.get("isArchived"):
                    continue
                system, last = x.get("name") or x.get("hostname") or x.get("agentId"), x.get("lastSnapshot")
                text, hours = _ago(last) if last else ("never", 999)
                shot_failed = bool(x.get("lastScreenshotAttempt")) and x.get("lastScreenshotAttemptStatus") is False
                state, detail = "ok", f"Last backup {text}"
                if x.get("isPaused"):
                    state, detail = "off", "Paused"
                elif hours > 48:
                    state = "bad"
                elif shot_failed:
                    state, detail = "warn", detail + ", boot screenshot failed"
                res.add("backup", f"asset/{sn}/{x.get('volume') or x.get('agentId') or system}", f"{system} (Datto)", org=org,
                        state=state, detail=detail,
                        fields={"product": "Datto BCDR", "scope": f"{system} {x.get('os') or ''}".strip(), "target": name,
                                "offsite": True if x.get("latestOffsite") else None})
    return res


# --------------------------------------------------------------------------- network
def _unifi_kind(d):
    code, model = (d.get("shortname") or "").upper(), d.get("model") or ""
    if d.get("isConsole"):
        return "Firewall"
    if d.get("productLine") not in (None, "network"):
        return "Other"  # cameras, door access and so on
    if re.match(r"US|FLEX", code) or re.search(r"switch|\bUSW|\bUS[ -]", model, re.I):
        return "Switch"
    return "Access Point" if re.match(r"U", code) or re.search(r"\bU\d|UAP|\bAP\b", model) else "Other"


def unifi(c):
    res = Result()
    with Api("https://api.ui.com/v1", "UniFi", headers={"X-API-KEY": c["api_key"]}) as a:
        token = ""
        while token is not None:
            j = a.get("/devices", params={"nextToken": token} if token else {})
            token = j.get("nextToken") or None
            for host in j.get("data", []):
                for d in host.get("devices", []):
                    status, mac = (d.get("status") or "unknown").lower(), d.get("mac") or ""
                    res.add("configuration", d.get("id") or mac, d.get("name") or d.get("model"), org=host.get("hostName"), ips=[d.get("ip")],
                            state={"online": "ok", "offline": "bad", "unknown": ""}.get(status, "warn"),
                            detail=status.capitalize() + (", update available" if d.get("firmwareStatus") == "updateAvailable" else ""),
                            url="https://unifi.ui.com",
                            fields={"kind": _unifi_kind(d), "status": "Active", "hostname": d.get("name"), "ip": d.get("ip"), "mac": mac,
                                    "serial": re.sub(r"[^0-9A-Fa-f]", "", mac).upper(), "manufacturer": "Ubiquiti", "model": d.get("model"),
                                    "os": f"Firmware {d['version']}" if d.get("version") else "", "mgmt_url": "https://unifi.ui.com"})
    return res


# --------------------------------------------------------------------------- remote access
def rhinoconnect(c):
    res = Result()
    with Api(c["url"], "RhinoConnect", c["verify_tls"], {"X-Api-Key": f"{c['key_id']}:{c['secret']}"}) as a:
        for d in a.get("/api/devices"):
            on, seen = d.get("isOnline"), _day(d.get("lastOnline"))
            res.add("configuration", d["id"], d.get("alias") or d.get("deviceName"), hosts=[d.get("deviceName")],
                    state="ok" if on else "off", detail="Online" if on else "Offline" + (f", last seen {seen}" if seen else ""),
                    url=f"{c['url']}/device-details/{quote(d['id'])}",
                    fields={"kind": "Server" if "server" in (d.get("osDescription") or "").lower() else "Workstation", "status": "Active",
                            "hostname": d.get("deviceName"), "os": d.get("osDescription"), "mac": ", ".join(d.get("macAddresses") or [])[:100]})
    return res


def teamviewer(c):
    res = Result()
    with Api("https://webapi.teamviewer.com/api/v1", "TeamViewer", headers={"Authorization": f"Bearer {c['token']}"}) as a:
        try:
            groups = {g["id"]: g.get("name") for g in a.get("/groups").get("groups", [])}
        except ConnectorError:
            groups = {}
        for d in a.get("/devices").get("devices", []):
            rid, on = (d.get("remotecontrol_id") or "").lstrip("r"), (d.get("online_state") or "").lower() == "online"
            res.add("configuration", d.get("device_id") or rid, d.get("alias") or rid, org=groups.get(d.get("groupid")),
                    state="ok" if on else "off", detail="Online" if on else "Offline",
                    fields={"teamviewer_id": rid, "hostname": d.get("alias")})
    return res


def anydesk(c):
    res, resource, stamp = Result(), "/clients", str(int(time.time()))
    content = base64.b64encode(hashlib.sha1(b"").digest()).decode()
    sig = base64.b64encode(hmac.new(c["api_password"].encode(), f"GET\n{resource}\n{stamp}\n{content}".encode(), hashlib.sha1).digest()).decode()
    with Api("https://v1.api.anydesk.com:8081", "AnyDesk", headers={"Authorization": f"AD {c['license_id']}:{stamp}:{sig}"}) as a:
        rows = a.get(resource).get("list", [])
    for d in rows:
        cid, on, alias = str(d.get("cid")), d.get("online"), (d.get("alias") or "").split("@")[0]
        name = (d.get("comment") or "").split("\n")[0].strip() or alias or cid
        res.add("configuration", cid, name, hosts=[alias], fields={"anydesk_id": cid, "hostname": name},
                state="ok" if on else "off", detail="Online" if on else "Offline")
    return res


# --------------------------------------------------------------------------- one-time imports
def fkey(label):
    return re.sub(r"[^a-z0-9_]", "_", str(label or "").strip().lower())[:40]


# Which built-in type an asset layout belongs to. Anything else becomes a custom type.
TYPE_WORDS = [
    ("contact", r"^(people|contacts?|users?|employees|staff)$"), ("location", r"^(locations?|sites?|offices?)$"),
    ("domain", r"^domains?$|domain names?"), ("ssl", r"\bssl\b|certificate"), ("internet", r"internet|\bwan\b|\bisp\b"),
    ("network", r"^(networks?|lan|subnets?|vlans?)$"), ("vendor", r"^(vendors?|suppliers?)$"), ("backup", r"^backups?$"),
    ("application", r"^(applications?|apps|licen[sc](es|ing)|software)$"),
    ("configuration", r"computer|server|workstation|laptop|desktop|firewall|router|switch|printer|access point|wireless|"
                      r"\bnas\b|\bups\b|phone|hypervisor|virtual machine|configuration|network device")]
LABELS = {
    "email": "email email_address e_mail", "phone": "phone office_phone phone_number work_phone",
    "mobile": "mobile cell mobile_phone cell_phone", "title": "title job_title position",
    "address": "address street street_address address_1", "city": "city", "state": "state province region",
    "postal": "postal zip zip_code postal_code", "hostname": "hostname host_name computer_name",
    "ip": "ip ip_address primary_ip management_ip", "mac": "mac mac_address", "manufacturer": "manufacturer make brand",
    "model": "model", "serial": "serial serial_number", "os": "os operating_system", "asset_tag": "asset_tag",
    "warranty_expires": "warranty_expires warranty_expiration warranty_end_date", "purchase_date": "purchase_date purchased",
    "registrar": "registrar", "expires": "expires expiration expiration_date expiry_date", "dns_host": "dns_host dns dns_provider",
    "issuer": "issuer", "common_name": "common_name", "cidr": "cidr subnet network", "vlan": "vlan vlan_id",
    "gateway": "gateway default_gateway", "isp": "isp provider", "website": "website url", "support_phone": "support_phone",
    "account_number": "account_number", "vendor": "vendor", "version": "version", "product": "product"}
TYPE_KEYS = {
    "contact": "title email phone mobile", "location": "address city state postal phone", "domain": "registrar expires dns_host",
    "ssl": "common_name issuer expires", "internet": "isp support_phone", "network": "cidr vlan gateway",
    "vendor": "website support_phone account_number", "backup": "product", "application": "vendor version",
    "configuration": "hostname ip mac manufacturer model serial os asset_tag warranty_expires purchase_date"}
DATES = {"expires", "warranty_expires", "purchase_date"}


def plain(v):
    """Any API value to readable text."""
    if v is None or v == "":
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, list):
        return ", ".join(filter(None, map(plain, v)))
    if isinstance(v, dict):
        return plain(v["values"] if "values" in v else v.get("name") or v.get("value") or v.get("label") or "")
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", str(v))
    return re.sub(r"[ \t]+", " ", re.sub(r"</?[a-zA-Z][^>]*>", " ", text)).strip()


def asset(res, ext, org, name, layout, pairs, url=""):
    """Put an imported asset in the closest built-in type, or in a custom type named after its layout."""
    pairs = [(str(k), plain(v)) for k, v in pairs if fkey(k) and plain(v)]
    slug = next((s for s, rx in TYPE_WORDS if re.search(rx, layout.strip().lower())), None)
    if not slug:
        res.add(f"custom:{layout.strip() or 'Imported'}", ext, name, org=org, url=url,
                fields={fkey(k): v for k, v in pairs}, labels=[(fkey(k), k) for k, _ in pairs])
        return
    fields, rest = {}, []
    for k, v in pairs:
        key = next((t for t in TYPE_KEYS[slug].split() if fkey(k) in LABELS[t].split() and t not in fields), None)
        if key in DATES:
            v = _day(v) or v
            key = key if _day(v) else None
        if key:
            fields[key] = v
        else:
            rest.append(f"{k}: {v}")
    if slug == "configuration":
        fields |= {"kind": kind_of(layout), "status": "Active"}
    fields["notes"] = "\n".join(rest)
    res.add(slug, ext, name, org=org, fields=fields, url=url)


def hudu(c):
    res = Result()
    with Api(c["url"] + "/api/v1", "Hudu", c["verify_tls"], {"x-api-key": c["api_key"]}) as a:
        def pages(key):
            page, rows = 1, []
            while page == 1 or rows:  # until an empty page, because Hudu may return fewer rows than asked for
                rows = a.get(f"/{key}", params={"page": page, "page_size": 100}).get(key, [])
                yield from rows
                page += 1

        names = {}
        for o in pages("companies"):
            names[o["id"]] = o["name"]
            res.orgs.append({"name": o["name"], "quick_notes": plain(o.get("notes"))})
        layouts = {x["id"]: x.get("name") or "" for x in pages("asset_layouts")}
        for x in pages("assets"):
            if x.get("archived"):
                continue
            pairs = [("Serial", x.get("primary_serial")), ("Model", x.get("primary_model")),
                     ("Manufacturer", x.get("primary_manufacturer")), ("Email", x.get("primary_mail"))]
            have = {fkey(k) for k, v in pairs if v}
            pairs += [(f.get("label"), f.get("value")) for f in x.get("fields") or [] if fkey(f.get("label")) not in have]
            asset(res, f"asset/{x['id']}", names.get(x.get("company_id"), ""), x.get("name"),
                  layouts.get(x.get("asset_layout_id")) or x.get("asset_type") or "", pairs, x.get("url") or "")
        for d in pages("articles"):
            if not d.get("archived"):
                res.documents.append({"ext": f"article/{d['id']}", "org": names.get(d.get("company_id"), ""), "title": d.get("name"),
                                      "folder": "Hudu", "body": d.get("content") or ""})
        hidden = 0
        for p in pages("asset_passwords"):
            hidden += not p.get("password")
            notes = [plain(p.get("description")), f"Authenticator secret: {p['otp_secret']}" if p.get("otp_secret") else ""]
            res.passwords.append({"ext": f"password/{p['id']}", "org": names.get(p.get("company_id"), ""), "name": p.get("name"),
                                  "username": p.get("username"), "password": p.get("password"), "url": p.get("url"),
                                  "notes": "\n".join(filter(None, notes)), "category": p.get("password_type") or "Imported"})
        if hidden:
            res.warnings.append(f"{hidden} passwords came without a value. Check that the Hudu API key has password access.")
    return res


def itglue(c):
    res = Result()
    base = {"EU": "https://api.eu.itglue.com", "AU": "https://api.au.itglue.com"}.get(c.get("region"), "https://api.itglue.com")
    with Api(base, "IT Glue", headers={"x-api-key": c["api_key"], "Accept": "application/vnd.api+json"}) as a:
        def pages(path, **params):
            page = total = 1
            while page <= total:
                j = a.get(path, params={"page[size]": 500, "page[number]": page, **params})
                for x in j.get("data", []):
                    t = x.get("attributes") or {}
                    if not t.get("archived"):
                        yield x["id"], t
                total = int((j.get("meta") or {}).get("total-pages") or 1)
                page += 1

        def first(rows):
            return next((r.get("value") for r in sorted(rows or [], key=lambda r: not r.get("primary"))), "")

        for _, o in pages("/organizations"):
            res.orgs.append({"name": o["name"], "description": plain(o.get("description")), "quick_notes": plain(o.get("quick-notes"))})
        for i, x in pages("/configurations"):
            retired = re.search("inactive|retired", x.get("configuration-status-name") or "", re.I)
            res.add("configuration", f"configuration/{i}", x.get("name"), org=x.get("organization-name"), url=x.get("resource-url"), fields={
                "kind": kind_of(x.get("configuration-type-name")), "status": "Retired" if retired else "Active", "hostname": x.get("hostname"),
                "ip": x.get("primary-ip"), "mac": x.get("mac-address"), "serial": x.get("serial-number"), "asset_tag": x.get("asset-tag"),
                "manufacturer": x.get("manufacturer-name"), "model": x.get("model-name"), "os": x.get("operating-system-name"),
                "warranty_expires": _day(x.get("warranty-expires-at")), "purchase_date": _day(x.get("purchased-at")), "notes": plain(x.get("notes"))})
        for i, x in pages("/contacts"):
            res.add("contact", f"contact/{i}", x.get("name") or f"{x.get('first-name') or ''} {x.get('last-name') or ''}".strip(),
                    org=x.get("organization-name"), fields={"title": x.get("title"), "email": first(x.get("contact-emails")),
                                                            "phone": first(x.get("contact-phones")), "notes": plain(x.get("notes"))})
        for i, x in pages("/locations"):
            res.add("location", f"location/{i}", x.get("name"), org=x.get("organization-name"), fields={
                "address": ", ".join(filter(None, [x.get("address-1"), x.get("address-2")])), "city": x.get("city"), "state": x.get("region-name"),
                "postal": x.get("postal-code"), "phone": x.get("formatted-phone") or x.get("phone"), "notes": plain(x.get("notes"))})
        for i, x in pages("/domains"):
            res.add("domain", f"domain/{i}", x.get("name"), org=x.get("organization-name"), fields={
                "registrar": x.get("registrar-name"), "expires": _day(x.get("expires-on")), "notes": plain(x.get("notes"))})
        for tid, t in list(pages("/flexible_asset_types")):
            for i, x in pages("/flexible_assets", **{"filter[flexible-asset-type-id]": tid}):
                pairs = [(k.replace("-", " ").capitalize(), v) for k, v in (x.get("traits") or {}).items()]
                asset(res, f"flexible/{i}", x.get("organization-name"), x.get("name"), t.get("name") or "", pairs, x.get("resource-url") or "")
        hidden = 0
        for i, x in list(pages("/passwords")):
            full = a.get(f"/passwords/{i}", params={"show_password": "true"})["data"]["attributes"]  # the list leaves the value out
            hidden += not full.get("password")
            res.passwords.append({"ext": f"password/{i}", "org": x.get("organization-name"), "name": x.get("name"), "username": x.get("username"),
                                  "password": full.get("password"), "url": x.get("url"), "notes": plain(x.get("notes")),
                                  "category": x.get("password-category-name") or "Imported"})
        if hidden:
            res.warnings.append(f"{hidden} passwords came without a value. Turn on password access for the IT Glue API key.")
        res.warnings.append("Documents aren't included, because this import doesn't cover them. Export those from IT Glue and add them by hand.")
    return res


def bitwarden(data):
    """Unencrypted JSON export from Vaultwarden or Bitwarden."""
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise ConnectorError("This isn't a Vaultwarden or Bitwarden JSON export.")
    if data.get("encrypted"):
        raise ConnectorError("This export is encrypted. Export again and choose the plain .json format.")
    res = Result()
    groups = {g["id"]: g.get("name") or "" for g in (data.get("collections") or []) + (data.get("folders") or []) if g.get("id")}
    other = 0
    for x in data["items"]:
        if x.get("type") not in (1, 2):  # logins and secure notes; cards and identities stay out
            other += 1
            continue
        login = x.get("login") or {}
        group = groups.get(next(iter(x.get("collectionIds") or []), None) or x.get("folderId"), "")
        uris = [u["uri"] for u in login.get("uris") or [] if u.get("uri")]
        notes = [x.get("notes") or "", f"Authenticator secret: {login['totp']}" if login.get("totp") else "",
                 *(f"{f.get('name')}: {f.get('value')}" for f in x.get("fields") or []), *(f"Also used at: {u}" for u in uris[1:])]
        res.passwords.append({
            "ext": x.get("id") or hashlib.sha256(f"{x.get('name')}|{login.get('username')}".encode()).hexdigest(),
            "org": group.split("/")[0], "name": x.get("name"), "username": login.get("username"), "password": login.get("password"),
            "url": uris[0] if uris else "", "notes": "\n".join(filter(None, notes)), "category": group.split("/")[-1] or "Imported"})
    if other:
        res.warnings.append(f"{other} items skipped. Only logins and secure notes are imported.")
    return res


# --------------------------------------------------------------------------- catalog
def F(key, label, placeholder="", secret=False, options=()):
    return {"key": key, "label": label, "placeholder": placeholder, "secret": secret, "options": list(options)}


def _entry(name, group, pull, desc, help_, fields, interval=1440, create=True, url="", by_name=True, once=False):
    """url: example address for self-hosted services, empty for cloud ones.
    by_name: the service says which client each item belongs to."""
    return {"name": name, "group": group, "pull": pull, "desc": desc, "help": help_, "interval": interval, "create": create,
            "by_name": by_name, "once": once, "self_hosted": bool(url), "fields": ([F("url", "Address", url)] if url else []) + fields}


MON, NET, BAK, REM, ONCE = "Monitoring and security", "Servers and network", "Backup", "Remote access", "One-time import"
CATALOG = {
    "m365": _entry(
        "Microsoft 365", "Cloud and tickets", m365, "Licensed users, licenses and Intune devices for one tenant. Add it once per client.",
        "In Entra ID, open App registrations and create an app. Add these Microsoft Graph application permissions and grant admin consent: "
        "User.Read.All, Organization.Read.All and DeviceManagementManagedDevices.Read.All. Then create a client secret.",
        [F("tenant_id", "Tenant ID"), F("client_id", "Client ID"), F("client_secret", "Client secret", secret=True)], by_name=False),
    "zammad": _entry(
        "Zammad", "Cloud and tickets", zammad, "Open tickets for each organization.",
        "In Zammad, open your profile, then Token Access. Create a token with the ticket.agent permission.",
        [F("token", "Access token", secret=True)], 15, False, "https://zammad.example.com"),
    "zabbix": _entry(
        "Zabbix", MON, zabbix, "Current problems on each device.",
        "In Zabbix, open Users, then API tokens. Create a token for a user with read access.",
        [F("token", "API token", secret=True)], 15, False, "https://zabbix.example.com", False),
    "uptime_kuma": _entry(
        "Uptime Kuma", MON, uptime_kuma, "Whether each device or site is up.", "In Uptime Kuma, open Settings, then API Keys, and add a key.",
        [F("api_key", "API key", secret=True)], 15, False, "https://uptime.example.com", False),
    "checkmk": _entry(
        "Checkmk", MON, checkmk, "Host state and problem counts.",
        "Create an automation user in Checkmk and use its automation secret. Include the site name in the address.",
        [F("username", "Automation user", "automation"), F("secret", "Automation secret", secret=True)], 15, False,
        "https://checkmk.example.com/mysite", False),
    "wazuh": _entry(
        "Wazuh", MON, wazuh, "Security agent status and operating system. Agent groups can be matched to organizations.",
        "Use the Wazuh server API address, usually port 55000, with an API user that has the agents_readonly role.",
        [F("username", "API user"), F("password", "API password", secret=True)], 60, False, "https://wazuh.example.com:55000"),
    "proxmox": _entry(
        "Proxmox VE", NET, proxmox, "Hosts, virtual machines and containers.",
        "In Proxmox, open Datacenter, Permissions, API Tokens. Create a token and give it the PVEAuditor role on /.",
        [F("token_id", "Token ID", "docs@pve!readonly"), F("secret", "Token secret", secret=True)], url="https://proxmox.example.com:8006", by_name=False),
    "vmware": _entry(
        "VMware vCenter", NET, vmware, "ESXi hosts and virtual machines. Needs vCenter 7.0 Update 2 or later, because standalone ESXi hosts don't offer this API.",
        "Use a vCenter account with the Read-only role.",
        [F("username", "User name", "docs@vsphere.local"), F("password", "Password", secret=True)], url="https://vcenter.example.com", by_name=False),
    "unifi": _entry(
        "UniFi", NET, unifi, "Gateways, switches and access points from UniFi Site Manager. Each console can be matched to an organization.",
        "Sign in at unifi.ui.com, open Settings, then API Keys, and create a key.", [F("api_key", "API key", secret=True)]),
    "veeam": _entry(
        "Veeam", BAK, veeam, "Backup jobs and their last result. Needs Backup & Replication 12 or later.",
        "Use the backup server address with port 9419 and an account with the Veeam Backup Viewer role.",
        [F("username", "User name", "DOMAIN\\user"), F("password", "Password", secret=True)], 360, url="https://veeam.example.com:9419", by_name=False),
    "datto": _entry(
        "Datto BCDR", BAK, datto, "Backup appliances and the last backup of each protected system.",
        "In the Datto Partner Portal, open Admin, Integrations, API Keys.",
        [F("public_key", "Public key"), F("secret_key", "Secret key", secret=True)], 360),
    "rhinoconnect": _entry(
        "RhinoConnect", REM, rhinoconnect, "Online status, and a button that opens the device in RhinoConnect. You still sign in there with your own account.",
        "In RhinoConnect, open API Keys and create a key.",
        [F("key_id", "Key ID"), F("secret", "Key secret", secret=True)], 15, False, "https://rhinoconnect.example.com", False),
    "teamviewer": _entry(
        "TeamViewer", REM, teamviewer, "Device IDs, online status and a Connect button. Groups can be matched to organizations.",
        "In the TeamViewer Management Console, edit your profile, open Apps, and create a script token that can view groups and computers.",
        [F("token", "Script token", secret=True)], 60, False),
    "anydesk": _entry(
        "AnyDesk", REM, anydesk, "Device IDs, online status and a Connect button. Needs a license that includes the AnyDesk REST API.",
        "Use the license ID and API password from my.anydesk. Ask AnyDesk support if you can't see them.",
        [F("license_id", "License ID"), F("api_password", "API password", secret=True)], 60, False, by_name=False),
    "itglue": _entry(
        "IT Glue", ONCE, itglue, "Organizations, configurations, contacts, locations, domains, flexible assets and passwords.",
        "In IT Glue, open Account, Settings, API Keys. Turn on password access for the key if you want passwords.",
        [F("api_key", "API key", secret=True), F("region", "Region", options=("US", "EU", "AU"))], 0, once=True),
    "hudu": _entry(
        "Hudu", ONCE, hudu, "Companies, assets, articles and passwords.",
        "In Hudu, open Admin, API Keys. Turn on password access for the key if you want passwords.",
        [F("api_key", "API key", secret=True)], 0, url="https://hudu.example.com", once=True),
}
