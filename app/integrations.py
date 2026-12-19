"""Pull-sync from Snipe-IT and TacticalRMM into Configurations.

Records are matched in this order so both tools merge into ONE configuration per device:
  1. same source ID (snipeit_id / rmm_id)
  2. same serial number in the same organization
  3. same hostname/name in the same organization
Manually entered fields that the source does not provide are never overwritten.
"""
import os

import httpx
from sqlalchemy import select

from .core import Organization, Record, RecordType, utcnow


class IntegrationError(Exception):
    pass


def _cfg(prefix):
    return {
        "url": (os.getenv(f"{prefix}_URL") or "").rstrip("/"),
        "token": os.getenv(f"{prefix}_TOKEN") or os.getenv(f"{prefix}_API_KEY") or "",
        "verify": (os.getenv(f"{prefix}_VERIFY_TLS", "true").lower() != "false"),
        "default_org": os.getenv(f"{prefix}_DEFAULT_ORG", "Unassigned"),
    }


def status():
    s, t = _cfg("SNIPEIT"), _cfg("TRMM")
    return {"snipeit": {"configured": bool(s["url"] and s["token"]), "url": s["url"]},
            "tacticalrmm": {"configured": bool(t["url"] and t["token"]), "url": t["url"]}}


def _org(db, name, create, cache):
    name = (name or "").strip()
    if not name:
        return None
    if name.lower() in cache:
        return cache[name.lower()]
    o = db.scalar(select(Organization).where(Organization.name.ilike(name)))
    if not o and create:
        o = Organization(name=name, org_type="Client", description="Created by integration sync")
        db.add(o)
        db.flush()
    cache[name.lower()] = o
    return o


def _match(db, type_id, org_id, id_key, id_val, serial, name):
    recs = db.scalars(select(Record).where(Record.type_id == type_id)).all()
    for r in recs:
        if id_val and str((r.data or {}).get(id_key, "")) == str(id_val):
            return r
    for r in recs:
        if r.org_id != org_id:
            continue
        if serial and str((r.data or {}).get("serial", "")).lower() == serial.lower():
            return r
        if name and (r.name.lower() == name.lower() or str((r.data or {}).get("hostname", "")).lower() == name.lower()):
            return r
    return None


def _upsert(db, cfg_type, org, id_key, id_val, name, fields, source, user):
    r = _match(db, cfg_type.id, org.id, id_key, id_val, fields.get("serial", ""), name)
    fields = {k: v for k, v in fields.items() if v not in (None, "")}
    fields[id_key] = str(id_val)
    if r:
        data = dict(r.data or {})
        data.update(fields)
        r.data, r.updated, r.updated_by = data, utcnow(), f"{source} sync"
        return "updated"
    db.add(Record(org_id=org.id, type_id=cfg_type.id, name=name or f"{source}-{id_val}", data=fields,
                  source=source, updated_by=f"{source} sync"))
    return "created"


def _n(obj, key="name"):
    return (obj or {}).get(key, "") if isinstance(obj, dict) else ""


KIND_MAP = {"server": "Server", "workstation": "Workstation", "laptop": "Laptop", "desktop": "Workstation",
            "firewall": "Firewall", "switch": "Switch", "printer": "Printer", "access point": "Access Point"}


def _kind(text):
    t = (text or "").lower()
    for k, v in KIND_MAP.items():
        if k in t:
            return v
    return "Other"


def sync(db, name, create_orgs, user):
    cfg_type = db.scalar(select(RecordType).where(RecordType.slug == "configuration"))
    cache, stats = {}, {"created": 0, "updated": 0, "skipped": 0}
    if name == "snipeit":
        c = _cfg("SNIPEIT")
        if not (c["url"] and c["token"]):
            raise IntegrationError("Set SNIPEIT_URL and SNIPEIT_TOKEN in the container environment")
        headers = {"Authorization": f"Bearer {c['token']}", "Accept": "application/json"}
        offset, rows = 0, []
        with httpx.Client(verify=c["verify"], timeout=60) as h:
            while True:
                resp = h.get(f"{c['url']}/api/v1/hardware", params={"limit": 500, "offset": offset}, headers=headers)
                if resp.status_code != 200:
                    raise IntegrationError(f"Snipe-IT returned HTTP {resp.status_code}")
                j = resp.json()
                if j.get("status") == "error":
                    raise IntegrationError(f"Snipe-IT: {j.get('messages')}")
                rows += j.get("rows", [])
                offset += 500
                if offset >= int(j.get("total", 0)):
                    break
        for a in rows:
            org = _org(db, _n(a.get("company")) or c["default_org"], create_orgs, cache)
            if not org:
                stats["skipped"] += 1
                continue
            status_meta = _n(a.get("status_label"), "status_meta")
            fields = {
                "kind": _kind(_n(a.get("category"))),
                "status": {"deployed": "Active", "deployable": "In Stock", "pending": "In Repair", "archived": "Retired"}.get(status_meta, "Active"),
                "serial": a.get("serial") or "", "asset_tag": a.get("asset_tag") or "",
                "model": _n(a.get("model")), "manufacturer": _n(a.get("manufacturer")),
                "warranty_expires": _n(a.get("warranty_expires"), "date"),
                "purchase_date": _n(a.get("purchase_date"), "date"),
            }
            stats[_upsert(db, cfg_type, org, "snipeit_id", a["id"], a.get("name") or a.get("asset_tag"), fields, "snipeit", user)] += 1
    else:
        c = _cfg("TRMM")
        if not (c["url"] and c["token"]):
            raise IntegrationError("Set TRMM_URL (API URL, e.g. https://api.example.com) and TRMM_API_KEY")
        with httpx.Client(verify=c["verify"], timeout=60) as h:
            resp = h.get(f"{c['url']}/agents/", headers={"X-API-KEY": c["token"], "Accept": "application/json"})
        if resp.status_code != 200:
            raise IntegrationError(f"TacticalRMM returned HTTP {resp.status_code}")
        for a in resp.json():
            org = _org(db, a.get("client_name") or c["default_org"], create_orgs, cache)
            if not org:
                stats["skipped"] += 1
                continue
            ips = a.get("local_ips") or ""
            if isinstance(ips, list):
                ips = ", ".join(ips)
            fields = {
                "kind": "Server" if a.get("monitoring_type") == "server" else "Workstation",
                "status": "Active", "hostname": a.get("hostname", ""),
                "ip": ips.split(",")[0].strip() if ips else "",
                "os": a.get("operating_system", ""),
                "model": a.get("make_model", ""),
                "serial": (a.get("wmi_detail") or {}).get("serialnumber", "") if isinstance(a.get("wmi_detail"), dict) else "",
            }
            stats[_upsert(db, cfg_type, org, "rmm_id", a.get("agent_id"), a.get("hostname"), fields, "tacticalrmm", user)] += 1
    db.commit()
    return stats
