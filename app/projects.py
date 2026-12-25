"""Client projects such as migrations and server replacements: tasks with owners and due dates, and reusable templates.

Templates use the same text as the onboarding checklists ("days | task | details"), but the days count
from the project's start date, so 7 is a week after it starts.
"""
import re
from datetime import date, timedelta

from sqlalchemy import select

from . import checklists, language, spanish
from .core import Checklist, ChecklistTask, Organization, Project, ProjectTask, User, get_setting

OPEN = ("planned", "active", "on_hold")
CLOSED = ("done", "cancelled")
MAX_TASKS = checklists.MAX_TASKS

BUILT_IN = {"microsoft-365-migration": ("Microsoft 365 migration", """# Plan
0 | Agree on the scope, dates and price | Mailboxes, shared mailboxes, calendars, files and devices
1 | List every mailbox, alias, group and its size
2 | Check that the client can sign in to the domain's DNS
3 | Choose the licenses and order them
5 | Tell users what will change and when

# Prepare
7 | Create the tenant and our admin accounts, with multi-factor sign-in
8 | Add and verify the domain | Don't change the mail records yet
9 | Create the users, groups and shared mailboxes
10 | Start the first copy of the mail
12 | Test with one or two users

# Cutover
14 | Lower the time to live of the mail records | Do this a day before you change them
15 | Point the mail records to Microsoft 365 | MX, SPF, DKIM, DMARC and autodiscover
15 | Copy the mail that arrived since the first copy
16 | Set up Outlook and phones for each user
16 | Test sending and receiving, inside and outside the company

# Close out
18 | Set up backup for Microsoft 365
20 | Turn on the agreed security settings
22 | Update the documentation, licenses and passwords
30 | Cancel the old mail service | Only after the client confirms nothing is missing
"""), "server-replacement": ("Server replacement", """# Plan
0 | List the old server's roles, shares, applications and scheduled jobs
1 | Check application support and licensing for the new operating system
2 | Agree on the hardware, the price and the maintenance window
3 | Order the server, licenses and warranty

# Build
14 | Rack the server and connect it to the battery backup
14 | Update the firmware and configure the disks
15 | Install the operating system, updates and security software
16 | Set up monitoring and backup
17 | Install the roles and applications

# Move
19 | Take a full backup of the old server and test a restore
20 | Copy the data for the first time
21 | Move the roles, shares and applications | In the agreed maintenance window
21 | Test sign-in, shared files, printing and each application with a user
22 | Fix what still points to the old server | Scripts, printers, scanners and shortcuts

# Close out
28 | Confirm that backups of the new server run and can be restored
35 | Turn off the old server | Keep it for the agreed time before erasing it
40 | Erase or recycle the old disks and keep the certificate
40 | Update the documentation, diagram and warranty date
"""), "firewall-network-upgrade": ("Firewall or network upgrade", """# Plan
0 | Document the current networks, rules, VPNs and port forwards
1 | Survey the site | Cabling, power, rack space and Wi-Fi coverage
3 | Design the new networks, addresses and Wi-Fi names
4 | Agree on the price and the maintenance window
5 | Order the equipment and licenses

# Prepare
12 | Update the firmware and configure the equipment before the visit
13 | Review the old rules and move only the ones still needed
14 | Export the old configuration, in case you need to go back

# Install
15 | Install the new equipment | In the agreed maintenance window
15 | Test internet, phones, printers, VPN and Wi-Fi in every area
15 | Label the cables and ports, and photograph the rack

# Close out
16 | Change the default passwords and store the new ones in the vault
17 | Add the equipment to monitoring
17 | Back up the new configuration
18 | Update the network documentation and diagram
22 | Check with the client that everything works
"""), "computer-refresh": ("Computer refresh", """# Plan
0 | List the computers to replace, with their user, age and warranty
2 | Ask each user which applications, printers and files they need
3 | Choose the models and get the client's approval
5 | Order the computers, docks and adapters

# Prepare
14 | Label the computers and add them to the documentation
15 | Install updates, security software, monitoring and the standard applications
16 | Agree on a time with each user

# Swap
18 | Move the user's files, browser favorites and signatures
18 | Test sign-in, email, printing and business applications with the user
19 | Collect the old computer and charger

# Close out
25 | Check with users for missing files or programs
30 | Erase the old disks | Wait until users confirm that nothing is missing
32 | Recycle or resell the old computers and keep the receipt
32 | Mark the old computers as retired
"""), "office-move": ("Office move", """# Plan
0 | Get the new address, moving date and floor plan
1 | Order internet for the new office | It can take weeks, so do this first
3 | Visit the new office | Cabling, power, cooling, rack space and phone signal
5 | Agree on who moves what, and who is there on moving day

# Prepare the new office
15 | Have the cabling installed and tested
30 | Confirm that the internet works
32 | Install the network equipment and Wi-Fi
35 | Tell the phone, alarm, printer and other vendors about the move

# Move
43 | Take a full backup and check it
44 | Photograph and label the equipment and cables
45 | Shut down, move and reconnect the servers and network
45 | Set up desks, printers and phones
45 | Test internet, phones, printing, shared files and VPN
46 | Be on site for the first working day

# Close out
50 | Cancel the internet and services at the old office
50 | Collect everything left at the old office
52 | Update the address, contacts, networks and diagram
""")}


def templates(db):
    """Built-in templates in the default language, with any changes and additions made here."""
    own = get_setting(db, "project_templates") or {}
    built_in = spanish.PROJECTS if language.current(db) == "es" else BUILT_IN
    out = [{"slug": s, "name": n, "text": t, "builtin": True, "changed": False} for s, (n, t) in built_in.items() if s not in own]
    out += [{"slug": s, "name": t["name"], "text": t["text"], "builtin": s in BUILT_IN, "changed": s in BUILT_IN} for s, t in own.items()]
    order = list(BUILT_IN)
    return sorted(out, key=lambda t: (order.index(t["slug"]) if t["slug"] in order else 99, t["name"].lower()))


def tasks_of(db, pid):
    return db.scalars(select(ProjectTask).where(ProjectTask.project_id == pid).order_by(ProjectTask.sort, ProjectTask.id)).all()


def fill(db, p, text):
    """Add a template's tasks. Without its own due date, the project is due when its last task is."""
    start, last = date.fromisoformat(p.start), ""
    for i, t in enumerate(checklists.parse(text)):
        due = (start + timedelta(days=t["days"])).isoformat() if t["days"] is not None else ""
        last = max(last, due)
        db.add(ProjectTask(project_id=p.id, section=t["section"], title=t["title"], detail=t["detail"], due=due, sort=(i + 1) * 10))
    p.due = p.due or last


def move(db, p, start):
    """Change the start date and move what's still to do by the same number of days."""
    delta = date.fromisoformat(start) - date.fromisoformat(p.start)
    for t in tasks_of(db, p.id):
        if t.state == "open" and t.due:
            t.due = (date.fromisoformat(t.due) + delta).isoformat()
    p.start = start


def as_template(p, tasks):
    """A project's tasks as template text. Notes, owners and what was done are left out."""
    start, sections = date.fromisoformat(p.start), {"": []}
    for t in tasks:
        days = (date.fromisoformat(t.due) - start).days if t.due else ""
        parts = [str(days) if days != "" and abs(days) < 1000 else "", t.title.replace("|", "/")]
        if t.detail:
            parts.append(re.sub(r"\s+", " ", t.detail))
        sections.setdefault(t.section, []).append(" | ".join(parts))
    return "\n\n".join("\n".join(([f"# {s}"] if s else []) + lines) for s, lines in sections.items() if lines)


def _past(day):
    return bool(day) and day < date.today().isoformat()


def running(p):
    """Late work only counts in projects that aren't closed or on hold."""
    return p.status in ("planned", "active")


def task_out(p, t):
    return checklists.task_out(t) | {"overdue": running(p) and checklists.is_overdue(t)}


def summary(db, p, org_name, tasks=None):
    tasks = tasks_of(db, p.id) if tasks is None else tasks
    todo = sorted((t for t in tasks if t.state == "open"), key=lambda t: (t.due or "9999", t.sort))
    return {"id": p.id, "org_id": p.org_id, "org_name": org_name, "name": p.name, "description": p.description, "status": p.status,
            "active": p.status in OPEN, "start": p.start, "due": p.due, "late": running(p) and _past(p.due), "owner_id": p.owner_id,
            "created": p.created.isoformat() + "Z", "created_by": p.created_by,
            "closed": p.closed.isoformat() + "Z" if p.closed else None, "closed_by": p.closed_by,
            "total": len(tasks), "done": len(tasks) - len(todo), "overdue": sum(map(checklists.is_overdue, todo)) if running(p) else 0,
            "next": {"title": todo[0].title, "due": todo[0].due} if todo else None}


def mine(db, uid):
    """Open tasks of one person, in projects and in onboarding and offboarding. A task without an owner belongs to whoever leads it."""
    orgs, out = {o.id: o.name for o in db.scalars(select(Organization))}, []
    for p in db.scalars(select(Project).where(Project.status.in_(("planned", "active")))):
        out += [task_out(p, t) | {"parent": "project", "parent_id": p.id, "parent_name": p.name, "org_name": orgs.get(p.org_id, "")}
                for t in tasks_of(db, p.id) if t.state == "open" and (t.owner_id or p.owner_id) == uid]
    for c, t in db.execute(select(Checklist, ChecklistTask).join(ChecklistTask, ChecklistTask.checklist_id == Checklist.id)
                           .where(Checklist.finished == None, ChecklistTask.state == "open")):  # noqa: E711
        if (t.owner_id or c.owner_id) == uid:
            out.append(checklists.task_out(t) | {"parent": c.kind, "parent_id": c.id, "parent_name": "", "org_name": orgs.get(c.org_id, "")})
    return sorted(out, key=lambda t: (t["due"] or "9999", t["org_name"].lower(), t["title"].lower()))


def overdue(db, orgs):
    """For alerts: (key, text) for each late project and task."""
    names = {u.id: u.name or u.email for u in db.scalars(select(User))}
    out, lang = [], language.current(db)

    def who(uid):
        return f" ({names[uid]})" if uid in names else ""
    for p in db.scalars(select(Project).where(Project.status.in_(("planned", "active"))).order_by(Project.due)):
        name = f"{orgs.get(p.org_id, '')}: {p.name}"
        if _past(p.due):
            out.append((f"project:{p.id}:{p.due}", f"{name} - {language.word(lang, 'was due to finish')} {p.due}{who(p.owner_id)}"))
        out += [(f"ptask:{t.id}:{t.due}", f"{name}: {t.title} - {language.word(lang, 'was due')} {t.due}{who(t.owner_id or p.owner_id)}")
                for t in tasks_of(db, p.id) if checklists.is_overdue(t)]
    return out


def drop(db, p):
    for t in tasks_of(db, p.id):
        db.delete(t)
    db.delete(p)
