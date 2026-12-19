"""What a client sees in the portal, and the network diagram.

The portal is built from a short list of things that may be shown, never by hiding things from the full data.
Passwords, notes, tags, quick notes, tickets and the knowledge base are never included.
"""
from sqlalchemy import select

from .core import (Attachment, ClientAccess, Document, ExternalLink, Organization, Record, RecordType, Relation,
                   SharedDocument, get_setting)

DEFAULT_TYPES = ["configuration", "contact", "location", "network", "internet", "domain", "ssl", "application"]
# For technicians only, even when the asset type is shown. Long text fields are always left out too.
INTERNAL_FIELDS = {"rmm_id", "snipeit_id", "teamviewer_id", "anydesk_id", "anyviewer_id", "mgmt_url", "admin_url"}
DIAGRAM_TYPES = ("internet", "network", "configuration")


def shown_slugs(db):
    return (get_setting(db, "portal") or {}).get("types", DEFAULT_TYPES)


def shown_fields(t):
    return [f for f in t.fields if f["type"] != "textarea" and f["key"] not in INTERNAL_FIELDS]


def org_for(db, user):
    """The one organization a client user belongs to."""
    row = db.get(ClientAccess, user.id)
    return row.org_id if row else None


def file_org(db, f):
    """Which organization a file belongs to, through the item it is attached to."""
    if f.kind == "org":
        return f.obj_id
    parent = db.get({"record": Record, "document": Document}[f.kind], f.obj_id)
    return parent.org_id if parent else None


def org_files(db, oid):
    ids = {"record": select(Record.id).where(Record.org_id == oid), "document": select(Document.id).where(Document.org_id == oid),
           "org": select(Organization.id).where(Organization.id == oid)}
    out = []
    for kind, stmt in ids.items():
        out += db.scalars(select(Attachment).where(Attachment.kind == kind, Attachment.obj_id.in_(stmt)))
    return sorted(out, key=lambda f: f.name.lower())


def _visible(db, oid):
    types = [t for t in db.scalars(select(RecordType).order_by(RecordType.sort, RecordType.name)) if t.slug in shown_slugs(db)]
    recs = db.scalars(select(Record).where(Record.org_id == oid, Record.archived.is_(False),
                                           Record.type_id.in_([t.id for t in types])).order_by(Record.name)).all()
    return types, recs


def shared_document(db, oid, did):
    d = db.get(Document, did)
    return d if d and d.org_id == oid and db.get(SharedDocument, did) else None


def overview(db, org):
    types, recs = _visible(db, org.id)
    by_id, names = {t.id: t for t in types}, {str(r.id): r.name for r in recs}
    records = []
    for r in recs:
        data = {}
        for f in shown_fields(by_id[r.type_id]):
            v = (r.data or {}).get(f["key"])
            if f["type"] == "ref":
                v = names.get(str(v))  # nothing about items the client can't open
            if v not in (None, ""):
                data[f["key"]] = v
        records.append({"id": r.id, "type": by_id[r.type_id].slug, "name": r.name, "data": data})
    docs = db.scalars(select(Document).join(SharedDocument, SharedDocument.document_id == Document.id)
                      .where(Document.org_id == org.id).order_by(Document.title))
    return {
        "org": {"id": org.id, "name": org.name},
        "types": [{"slug": t.slug, "name": t.name, "icon": t.icon,
                   "fields": [{k: f.get(k) for k in ("key", "label", "list", "expiry")} | {"type": "text" if f["type"] == "ref" else f["type"]}
                              for f in shown_fields(t)]} for t in types],
        "records": records,
        "documents": [{"id": d.id, "title": d.title, "updated": d.updated.isoformat() + "Z"} for d in docs],
        "files": [{"id": f.id, "name": f.name, "size": f.size, "mime": f.mime, "kind": f.kind, "obj_id": f.obj_id,
                   "created": f.created.isoformat() + "Z"} for f in org_files(db, org.id) if f.shared],
    }


def diagram(db, oid, client=False):
    """Items and the links between them. A client gets only what the portal shows, without status or notes."""
    types = {t.id: t for t in db.scalars(select(RecordType))}
    if client:
        recs = {r.id: r for r in _visible(db, oid)[1]}
    else:
        recs = {r.id: r for r in db.scalars(select(Record).where(Record.org_id == oid, Record.archived.is_(False)))}
    edges = {}
    for r in db.scalars(select(Relation).where(Relation.a_kind == "record", Relation.b_kind == "record")):
        if r.a_id in recs and r.b_id in recs and r.a_id != r.b_id:
            edges.setdefault((min(r.a_id, r.b_id), max(r.a_id, r.b_id)), "" if client else r.note)
    for r in recs.values():
        for f in types[r.type_id].fields:
            to = str((r.data or {}).get(f["key"]) or "")
            # Links to people and places would join everything to everything
            if f["type"] == "ref" and f.get("ref") not in ("location", "contact") and to.isdigit() and int(to) in recs and int(to) != r.id:
                edges.setdefault((min(r.id, int(to)), max(r.id, int(to))), f["label"])
    used = {i for pair in edges for i in pair}
    state = {}
    if not client:
        rank = {"": 0, "off": 1, "ok": 2, "warn": 3, "bad": 4}
        for x in db.scalars(select(ExternalLink).where(ExternalLink.kind == "record", ExternalLink.obj_id.in_(list(recs)))):
            if rank.get(x.state, 0) > rank.get(state.get(x.obj_id, ""), 0):
                state[x.obj_id] = x.state
    nodes = []
    for r in recs.values():
        t = types[r.type_id]
        if r.id in used or t.slug in DIAGRAM_TYPES:
            d = r.data or {}
            nodes.append({"id": r.id, "name": r.name, "type": t.slug, "icon": t.icon, "kind": d.get("kind") or t.name,
                          "sub": str(d.get("ip") or d.get("cidr") or d.get("isp") or ""), "state": state.get(r.id, "")})
    return {"nodes": sorted(nodes, key=lambda n: n["name"].lower()), "edges": [{"a": a, "b": b, "note": n} for (a, b), n in edges.items()]}
