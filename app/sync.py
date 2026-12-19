"""Runs integrations: turns what a service returns into records, and keeps the schedule.

Rules: nothing is ever deleted here, and a field someone edited by hand is never overwritten.
"""
import ipaddress
import json
import logging
import re
import threading
from datetime import timedelta
from types import SimpleNamespace

import httpx
from sqlalchemy import delete, select

from . import alerts, connectors, integrations
from .core import (Audit, Connection, Document, ExternalLink, Organization, Password, Record, RecordType,
                   SessionLocal, Ticket, decrypt, encrypt, get_setting, put_setting, utcnow)

log = logging.getLogger("uvicorn.error")
_lock = threading.Lock()  # one sync at a time, so two never create the same record
running: set[str] = set()
JUNK_SERIALS = {"", "0", "none", "n/a", "unknown", "default string", "to be filled by o.e.m.", "system serial number",
                "not specified", "not applicable"}


# --------------------------------------------------------------------------- matching
def _norm(v):
    return str(v or "").strip().lower()


def _is_ip(v):
    try:
        ipaddress.ip_address(v)
        return True
    except ValueError:
        return False


class Index:
    """Finds the existing record for an incoming item by serial number, email, name or address."""
    def __init__(self, records):
        self.maps = {"serial": {}, "email": {}, "name": {}, "short": {}, "ip": {}}
        for r in records:
            self.add(r)

    def _put(self, m, key, r):
        if key and r not in self.maps[m].setdefault(key, []):
            self.maps[m][key].append(r)

    def add(self, r):
        d = r.data or {}
        if _norm(d.get("serial")) not in JUNK_SERIALS:
            self._put("serial", _norm(d["serial"]), r)
        self._put("email", _norm(d.get("email")), r)
        self._put("ip", _norm(d.get("ip")), r)
        for n in {_norm(r.name), _norm(d.get("hostname"))} - {""}:
            self._put("name", n, r)
            if "." in n and not _is_ip(n):
                self._put("short", n.split(".")[0], r)

    def _names(self, n):
        n = _norm(n)
        found = list(self.maps["name"].get(n, []))
        if not found and n and not _is_ip(n):
            if "." not in n:
                found = self.maps["short"].get(n, [])
            elif n.split(".")[0] != "www":
                found = self.maps["name"].get(n.split(".")[0], [])
        return found

    def find(self, it, org_id, claimed):
        f = it["fields"]
        tries = [self.maps["serial"].get(_norm(f.get("serial")), []) if _norm(f.get("serial")) not in JUNK_SERIALS else [],
                 self.maps["email"].get(_norm(f.get("email")), [])]
        tries += [self._names(n) for n in [it["name"], f.get("hostname"), *it["hosts"]] if n]
        if not it["create"]:  # addresses repeat between clients and devices, so only use them to attach a status
            tries += [self.maps["ip"].get(_norm(ip), []) for ip in it["ips"] if ip]
        for found in tries:
            found = [r for r in found if r.id not in claimed and (org_id is None or r.org_id == org_id)]
            if len(found) == 1 or (found and org_id is not None and it["create"]):
                return found[0]
        return None


def _org(db, cache, name, create):
    key = _norm(name)
    if not key:
        return None
    if key not in cache and create:
        o = Organization(name=name.strip()[:200], org_type="Client", description="Created by integration sync")
        db.add(o)
        db.flush()
        cache[key] = o.id
    return cache.get(key)


def _custom_type(db, types, name, fields):
    slug = "custom_" + (re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "imported")[:50]
    t = types.get(slug)
    if not t:
        t = RecordType(slug=slug, name=name[:100], icon="box", fields=[], builtin=False, sort=100)
        db.add(t)
        types[slug] = t
    have = {f["key"] for f in t.fields or []}
    extra = [{"key": k, "label": lbl, "type": "textarea", "options": [], "ref": "", "required": False, "expiry": False, "list": False}
             for k, lbl in fields if k not in have]
    if extra:
        t.fields = [*(t.fields or []), *extra]
    db.flush()
    return t


def apply(db, conn, res):
    """Write a connectors.Result to the database."""
    stats = {"created": 0, "updated": 0, "matched": 0, "skipped": 0}
    now, source = utcnow(), conn.kind
    orgs = {_norm(o.name): o.id for o in db.scalars(select(Organization))}
    types = {t.slug: t for t in db.scalars(select(RecordType))}
    links = {(x.kind, x.ext_id): x for x in db.scalars(select(ExternalLink).where(ExternalLink.connection_id == conn.id))}
    claimed = {x.obj_id for x in links.values() if x.kind == "record" and x.obj_id}
    seen, indexes = set(), {}

    def org_for(name):
        return conn.org_id or _org(db, orgs, name, conn.create_orgs)

    def link_for(kind, ext):
        ext = str(ext)[:300]
        seen.add((kind, ext))
        return links.get((kind, ext))

    def new_link(kind, ext, obj_id):
        x = ExternalLink(connection_id=conn.id, kind=kind, ext_id=str(ext)[:300], obj_id=obj_id, synced={})
        db.add(x)
        links[(kind, x.ext_id)] = x
        return x

    for o in res.orgs:
        oid = org_for(o["name"])
        row = db.get(Organization, oid) if oid and not conn.org_id else None
        for k in ("description", "quick_notes"):
            if row and o.get(k) and getattr(row, k) in ("", "Created by integration sync"):
                setattr(row, k, o[k])

    for it in res.items:
        it["create"] = conn.create_items
        if it["type"].startswith("custom:"):
            t = _custom_type(db, types, it["type"][7:], it["labels"])
        else:
            t = types[it["type"]]
        link = link_for("record", it["ext"])
        if link and link.obj_id is None:
            stats["skipped"] += 1  # deleted here on purpose
            continue
        r = db.get(Record, link.obj_id) if link else None
        fields = {k: v for k, v in it["fields"].items() if v not in (None, "")}
        is_new = False
        if not r:
            org_id = org_for(it["org"])
            if t.slug not in indexes:
                indexes[t.slug] = Index(db.scalars(select(Record).where(Record.type_id == t.id, Record.archived == False)))  # noqa: E712
            if org_id or not conn.create_items:
                r = indexes[t.slug].find(it, org_id, claimed if conn.create_items else set())
            if not r:
                if not (conn.create_items and org_id):
                    stats["skipped"] += 1
                    continue
                r = Record(org_id=org_id, type_id=t.id, name=(it["name"] or str(it["ext"]))[:300], data={}, source=source,
                           updated_by=f"{source} sync")
                db.add(r)
                db.flush()
                is_new = True
            claimed.add(r.id)
            if link:
                link.obj_id = r.id
            else:
                link = new_link("record", it["ext"], r.id)
        data, synced = dict(r.data or {}), dict(link.synced or {})
        changed = False
        for k, v in fields.items():
            if data.get(k) in (None, "") or (k in synced and data.get(k) == synced[k]):
                changed |= data.get(k) != v
                data[k] = synced[k] = v
        if changed:
            r.data, r.updated, r.updated_by = data, now, f"{source} sync"
        if is_new:
            indexes[t.slug].add(r)
        link.synced, link.state, link.detail = synced, it["state"], it["detail"][:300]
        link.url, link.seen = it["url"][:500], now
        stats["created" if is_new else "updated" if changed else "matched"] += 1

    for p in res.passwords:
        if link_for("password", p["ext"]):
            stats["skipped"] += 1
            continue
        org_id = org_for(p["org"]) or _org(db, orgs, "Unassigned", True)
        row = Password(org_id=org_id, name=(p["name"] or "Unnamed")[:300], category=(p.get("category") or "Imported")[:100],
                       username=(p.get("username") or "")[:300], secret_enc=encrypt(p.get("password") or ""),
                       url=(p.get("url") or "")[:500], notes_enc=encrypt(p.get("notes") or ""), updated_by=f"{source} import")
        db.add(row)
        db.flush()
        new_link("password", p["ext"], row.id)
        stats["created"] += 1
    for d in res.documents:
        if link_for("document", d["ext"]):
            stats["skipped"] += 1
            continue
        row = Document(org_id=org_for(d["org"]), title=(d["title"] or "Untitled")[:300], folder=(d.get("folder") or "Imported")[:200],
                       body=d.get("body") or "", updated_by=f"{source} import")
        db.add(row)
        db.flush()
        new_link("document", d["ext"], row.id)
        stats["created"] += 1

    if res.tickets is not None:
        db.execute(delete(Ticket).where(Ticket.connection_id == conn.id))
        stats["tickets"] = 0
        for t in res.tickets:
            org_id = conn.org_id or _org(db, orgs, t["org"], False)
            if org_id:
                db.add(Ticket(connection_id=conn.id, org_id=org_id, number=str(t["number"])[:60], title=(t["title"] or "")[:300],
                              state=(t["state"] or "")[:60], priority=(t["priority"] or "")[:60], url=t["url"][:500], updated=(t["updated"] or "")[:40]))
                stats["tickets"] += 1
            else:
                stats["skipped"] += 1
    if not res.warnings:
        for key, x in links.items():
            if key not in seen and key[0] == "record":
                x.state, x.detail = "", "Not found in the last sync"
    if res.warnings:
        stats["warnings"] = [w[:200] for w in res.warnings[:5]]
    return stats


# --------------------------------------------------------------------------- running
def settings_of(conn):
    try:
        hidden = json.loads(decrypt(conn.secrets_enc))
    except ValueError:
        raise connectors.ConnectorError("The vault key changed, so the saved key can't be read. Edit this integration and enter it again.")
    return (conn.settings or {}) | hidden


def _explain(e):
    if isinstance(e, (connectors.ConnectorError, integrations.IntegrationError)):
        return str(e)[:500]
    if isinstance(e, httpx.TimeoutException):
        return "The service took too long to answer."
    if isinstance(e, httpx.ConnectError):
        return ("The service's certificate isn't trusted. Fix it, or turn off certificate checking for this integration."
                if "certificate" in str(e).lower() else "Could not connect. Check the address and that this server can reach it.")
    if isinstance(e, httpx.HTTPError):
        return f"Connection problem ({type(e).__name__})."
    log.exception("Integration sync failed")
    return f"The service's answer wasn't in the expected format ({type(e).__name__}). Details are in the app log."


def run(conn_id, user="schedule"):
    with _lock, SessionLocal() as db:
        c = db.get(Connection, conn_id)
        if not c:
            return
        c.last_run = utcnow()
        db.commit()
        try:
            res = connectors.CATALOG[c.kind]["pull"](settings_of(c))
            stats = apply(db, c, res)
            c.last_ok, c.last_result, c.last_error, c.failing_since = utcnow(), stats, "", None
            if user != "schedule" or stats["created"]:
                db.add(Audit(user=user, action="sync", kind=c.kind, obj_id=c.id, detail=f"{c.name}: {json.dumps(stats)}"[:500]))
            db.commit()
        except Exception as e:  # noqa: BLE001 - one broken service must not stop the others
            db.rollback()
            c = db.get(Connection, conn_id)
            c.last_error = _explain(e)
            if not c.failing_since:
                c.failing_since = utcnow()
                db.add(Audit(user=user, action="sync_failed", kind=c.kind, obj_id=c.id, detail=f"{c.name}: {c.last_error}"[:500]))
            db.commit()


def run_env(name, user="schedule", create_orgs=None):
    """Snipe-IT and TacticalRMM, which are set up in .env."""
    with _lock, SessionLocal() as db:
        cfg = get_setting(db, "env_sync") or {}
        st = cfg.get(name) or {}
        st["last_run"] = utcnow().isoformat()
        error, result = "", None
        try:
            result = integrations.sync(db, name, cfg.get("create_orgs", True) if create_orgs is None else create_orgs, user)
            st |= {"last_ok": utcnow().isoformat(), "result": result, "error": "", "failing_since": ""}
            if user != "schedule" or result["created"]:
                db.add(Audit(user=user, action="sync", kind=name, detail=json.dumps(result)[:500]))
        except Exception as e:  # noqa: BLE001
            db.rollback()
            error = _explain(e)
            st |= {"error": error, "failing_since": st.get("failing_since") or utcnow().isoformat()}
        cfg = get_setting(db, "env_sync") or {}
        cfg[name] = st
        put_setting(db, "env_sync", cfg)
        db.commit()
        if error:
            raise integrations.IntegrationError(error)
        return result


def start(conn_id, user):
    """Run in the background. Returns False if it is already running."""
    key = str(conn_id)
    if key in running:
        return False
    running.add(key)

    def job():
        try:
            run(conn_id, user)
        finally:
            running.discard(key)
    threading.Thread(target=job, daemon=True).start()
    return True


def forget(db, conn):
    """Remove an integration. Records it created stay."""
    db.execute(delete(ExternalLink).where(ExternalLink.connection_id == conn.id))
    db.execute(delete(Ticket).where(Ticket.connection_id == conn.id))
    db.delete(conn)


def import_passwords(db, res, fallback):
    """A password file. Collections named like an organization go there, the rest go to the fallback."""
    known = {_norm(o.name) for o in db.scalars(select(Organization))}
    for p in res.passwords:
        if _norm(p["org"]) not in known:
            p["org"] = fallback.name
    file = SimpleNamespace(id=0, kind="vaultwarden", org_id=None, create_orgs=False, create_items=False)
    with _lock:
        stats = apply(db, file, res)
        db.commit()
    return stats


def _due(last, minutes):
    return minutes > 0 and (last is None or last + timedelta(minutes=minutes) <= utcnow())


def _tick():
    with SessionLocal() as db:
        due = [c.id for c in db.scalars(select(Connection)) if _due(c.last_run, c.interval)]
        env = get_setting(db, "env_sync") or {}
        status = integrations.status()
        cutoff = (utcnow() - timedelta(minutes=env.get("interval") or 0)).isoformat()
        due_env = [k for k in status if env.get("interval") and status[k]["configured"] and (env.get(k) or {}).get("last_run", "") <= cutoff]
    for cid in due:
        if str(cid) not in running:
            running.add(str(cid))
            try:
                run(cid)
            finally:
                running.discard(str(cid))
    for k in due_env:
        try:
            run_env(k)
        except integrations.IntegrationError:
            pass  # saved with the status
    with SessionLocal() as db:
        alerts.tick(db)


def scheduler(stop: threading.Event):
    while not stop.wait(15):
        try:
            _tick()
        except Exception:  # noqa: BLE001 - keep the schedule alive
            log.exception("Scheduler problem")


def start_scheduler():
    stop = threading.Event()
    threading.Thread(target=scheduler, args=(stop,), daemon=True, name="scheduler").start()
    return stop
