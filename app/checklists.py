"""Client onboarding and offboarding checklists.

A template is plain text so an admin can edit it in one box. Lines starting with # are sections, the
rest are tasks: "days | task | details". Days count from the go-live date or the last day of service,
so -7 is a week before. Leave the days empty for a task without a due date.
"""
import re
from datetime import date, timedelta

from sqlalchemy import select

from . import language, spanish
from .core import (Checklist, ChecklistTask, ClientAccess, Connection, Document, Password, SharedDocument,
                   User, get_setting)

KINDS = {"onboarding": "Onboarding", "offboarding": "Offboarding"}
MAX_TASKS = 300

BUILT_IN = {"onboarding": """# Agreement and kickoff
-21 | Get the signed service agreement | Attach it under Files
-21 | Set up billing and the recurring invoice
-20 | Agree on the go-live date and a main contact at the client
-20 | Request admin access and documentation from the previous IT provider
-14 | Hold the kickoff call | Cover how to request support, response times and who can approve spending

# Discovery and documentation
-14 | Add locations and contacts | Include VIPs, approvers and an after-hours contact
-10 | Inventory servers, workstations, printers and network gear
-10 | Document the internet connection, firewall and networks
-10 | Record domains, DNS host, certificates and their renewal dates
-10 | List business applications, licenses and vendor support numbers
-7 | Photograph the rack and network closet | Attach the photos under Files
-7 | Write the quick notes | After-hours number, alarm codes and known quirks

# Access and security
-7 | Store every admin password in the vault
-5 | Create our own named admin accounts | Don't share the client's accounts
-5 | Turn on multi-factor sign-in for all admin accounts
-3 | Review who has admin rights and remote access, and remove what isn't needed
0 | Change the passwords the previous provider knew | Firewall, Wi-Fi, Microsoft 365, domain admin, registrar
0 | Remove the previous provider's accounts, remote access and agents

# Tools and backup
-3 | Install the monitoring and remote support agents
-3 | Install security software on every device
-3 | Set up patching
-2 | Check that backups run, with a copy offsite
0 | Connect this client's services | Administration, Integrations

# Go-live
0 | Tell all users how to get support
1 | Confirm tickets and alerts reach the right people
7 | Test a restore from backup
14 | Send the client a list of risks and recommended fixes
30 | Hold a 30-day review with the client
""", "offboarding": """# Notice and planning
-30 | Get the cancellation in writing and confirm the last day | Attach it under Files
-30 | Check the agreement for notice period, final fees and who owns the equipment
-28 | Get the new provider's contact from the client, in writing
-21 | Agree on what is handed over, and when
-14 | List the licenses and services billed through us, and decide which move or end

# Handover
-14 | Bring the documentation up to date
-7 | Export the handbook for the client | It lists user names but no passwords
-7 | Hand over admin passwords by a secure method | Never by plain email. Send them only to the approved contact
-7 | Transfer domains, DNS and certificates to the client's own accounts
-7 | Transfer Microsoft 365 and other cloud tenants | Remove our partner relationship on the last day
-5 | Hold a handover call with the new provider
-3 | Take a final backup and confirm who keeps it

# Last day
0 | Confirm the client has working admin access without us | Do this before removing ours
0 | Remove our admin accounts, VPN access and multi-factor devices
0 | Remove monitoring, remote support and security agents
0 | Stop backup jobs | Agree on how long existing backups are kept
0 | Remove our firewall rules, API keys and app registrations
0 | Remove this client's integrations | Administration, Integrations
0 | Turn off the client's portal accounts | Administration, Users

# Close out
0 | Close or hand over open tickets
3 | Return or collect equipment and keys
7 | Cancel vendor licenses and services billed through us
7 | Send the final invoice and stop recurring billing
14 | Get written confirmation that the handover is complete
30 | Delete the data we no longer need to keep | Follow the agreement and any legal retention period
"""}


def parse(text):
    """Template text to [{section, title, detail, days}]. Raises ValueError with the line number."""
    out, section = [], ""
    for n, line in enumerate((text or "").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            section = line.lstrip("#").strip()[:200]
            continue
        parts = [p.strip() for p in line.split("|", 2)]
        if len(parts) == 1:
            parts = ["", parts[0]]
        days, title, detail = parts[0], parts[1], parts[2] if len(parts) > 2 else ""
        if not re.fullmatch(r"([+-]?\d{1,3})?", days):
            raise ValueError(f"Line {n}: start with a number of days, such as -7, or leave it empty before the first |")
        if not title:
            raise ValueError(f"Line {n}: the task has no name")
        out.append({"section": section, "title": title[:300], "detail": detail[:1000], "days": int(days) if days else None})
    if not out:
        raise ValueError("Add at least one task")
    if len(out) > MAX_TASKS:
        raise ValueError(f"A checklist can have up to {MAX_TASKS} tasks")
    return out


def built_in(db, kind):
    return (spanish.CHECKLISTS if language.current(db) == "es" else BUILT_IN)[kind]


def template(db, kind):
    return (get_setting(db, "checklist_templates") or {}).get(kind) or built_in(db, kind)


def folder(lang, kind):
    """The folder for generated documents."""
    return (spanish.KINDS if lang == "es" else KINDS)[kind]


def tasks_of(db, cid):
    return db.scalars(select(ChecklistTask).where(ChecklistTask.checklist_id == cid).order_by(ChecklistTask.sort, ChecklistTask.id)).all()


def fill(db, c):
    start = date.fromisoformat(c.target)
    for i, t in enumerate(parse(template(db, c.kind))):
        due = (start + timedelta(days=t["days"])).isoformat() if t["days"] is not None else ""
        db.add(ChecklistTask(checklist_id=c.id, section=t["section"], title=t["title"], detail=t["detail"], due=due, sort=(i + 1) * 10))


def move(db, c, target):
    """Change the main date and move what's still to do by the same number of days."""
    delta = date.fromisoformat(target) - date.fromisoformat(c.target)
    for t in tasks_of(db, c.id):
        if t.state == "open" and t.due:
            t.due = (date.fromisoformat(t.due) + delta).isoformat()
    c.target = target


def is_overdue(t):
    return t.state == "open" and bool(t.due) and t.due < date.today().isoformat()


def task_out(t):
    return {"id": t.id, "section": t.section, "title": t.title, "detail": t.detail, "due": t.due, "state": t.state, "note": t.note,
            "owner_id": t.owner_id, "done_at": t.done_at.isoformat() + "Z" if t.done_at else None, "done_by": t.done_by, "overdue": is_overdue(t)}


def summary(db, c, org_name, tasks=None):
    tasks = tasks_of(db, c.id) if tasks is None else tasks
    todo = sorted((t for t in tasks if t.state == "open"), key=lambda t: (t.due or "9999", t.sort))
    return {"id": c.id, "kind": c.kind, "org_id": c.org_id, "org_name": org_name, "target": c.target, "owner_id": c.owner_id,
            "active": c.finished is None, "created": c.created.isoformat() + "Z", "created_by": c.created_by,
            "finished": c.finished.isoformat() + "Z" if c.finished else None, "finished_by": c.finished_by,
            "total": len(tasks), "done": len(tasks) - len(todo), "overdue": sum(map(is_overdue, todo)),
            "next": {"title": todo[0].title, "due": todo[0].due} if todo else None}


def still_open(db, org_id):
    """What an offboarded client could still reach, or we still hold."""
    portal_users = db.scalars(select(User.email).join(ClientAccess, ClientAccess.user_id == User.id)
                              .where(ClientAccess.org_id == org_id, User.active == True, User.role == "client")).all()  # noqa: E712
    return {"portal_users": list(portal_users),
            "integrations": list(db.scalars(select(Connection.name).where(Connection.org_id == org_id))),
            "shared_documents": len(db.scalars(select(Document.id).join(SharedDocument, SharedDocument.document_id == Document.id)
                                               .where(Document.org_id == org_id)).all()),
            "passwords": len(db.scalars(select(Password.id).where(Password.org_id == org_id)).all())}


def overdue(db, orgs):
    """For alerts: (key, text) for each overdue task."""
    names = {u.id: u.name or u.email for u in db.scalars(select(User))}
    out, lang = [], language.current(db)
    for c in db.scalars(select(Checklist).where(Checklist.finished == None)):  # noqa: E711
        for t in tasks_of(db, c.id):
            if is_overdue(t):
                who = names.get(t.owner_id or c.owner_id)
                out.append((f"task:{t.id}:{t.due}", f"{orgs.get(c.org_id, '')} {language.word(lang, c.kind)}: {t.title} - {language.word(lang, 'was due')} {t.due}" + (f" ({who})" if who else "")))
    return out


def drop(db, c):
    for t in tasks_of(db, c.id):
        db.delete(t)
    db.delete(c)
