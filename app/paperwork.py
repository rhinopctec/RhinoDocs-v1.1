"""Letters and forms for client onboarding and offboarding, filled in from what is documented.

Templates are Markdown with {{placeholders}}. A generated document is an ordinary document in the
client's organization, so it can be edited, shared in the portal, printed or saved as PDF.
Passwords are never filled in: {{credentials}} lists names and user names only.
"""
import re
from datetime import date

from sqlalchemy import select

from . import checklists, language, spanish
from .core import Document, Organization, Password, Record, RecordType, User, get_setting

COMPANY = {"name": "Company name", "address": "Address", "phone": "Support phone", "email": "Support email", "website": "Website"}

LOGO, COLOR = "/static/letterhead.png", "#ff7a00"
FROM_CLIENT = {"provider-authorization"}  # the client sends these, so they don't get our letterhead

PLACEHOLDERS = {
    "client": "Client name", "client_address": "First location's address", "contact": "Primary contact's name",
    "contact_title": "Primary contact's title", "contact_email": "Primary contact's email",
    "company": "Your company name", "company_address": "Your address", "company_phone": "Your support phone",
    "company_email": "Your support email", "company_website": "Your website",
    "lead": "Who leads the checklist", "lead_email": "Their email", "date": "Today's date", "target": "Go-live date or last day",
    "schedule": "Table: each phase and its dates", "tasks": "Table: every task", "done_tasks": "Table: finished tasks",
    "open_tasks": "Table: tasks still to do", "contacts": "Table: contacts", "locations": "Table: locations",
    "assets": "Table: active devices", "networks": "Table: networks", "internet": "Table: internet connections",
    "domains": "Table: domains", "applications": "Table: applications and licenses", "backups": "Table: backups",
    "vendors": "Table: vendors", "credentials": "Table: account names, without passwords",
}

DATED = "{{date}}\n\n"
ADDRESSEE = "{{contact}}  \n{{client}}  \n{{client_address}}\n\n"
SIGN_OFF = "\n\nSincerely,\n\n<br><br>\n\n{{lead}}  \n{{company}}  \n{{lead_email}}\n"


def signatures(*who):
    return "\n| Signed for | Name | Signature | Date |\n|---|---|---|---|\n" + "".join(f"| {w} | <br><br> | | |\n" for w in who)


BUILT_IN = {
    "welcome-letter": ("onboarding", "Welcome letter", DATED + ADDRESSEE + """# Welcome to {{company}}

Dear {{contact}},

Thank you for choosing {{company}} to look after IT for {{client}}. Our support for you starts on **{{target}}**.

{{lead}} is leading your onboarding and is your main contact until then.

## How to get support

- **Phone:** {{company_phone}}
- **Email:** {{company_email}}

Tell us who is affected, what they were doing, and how urgent it is. For anything that stops people working, call instead of emailing.

## What happens next

1. We gather details about your systems, users and vendors.
2. We set up monitoring, security and backup.
3. From {{target}}, your team contacts us for all IT support.
4. About 30 days later, we review how things are going with you.

We look forward to working with you.""" + SIGN_OFF),

    "onboarding-plan": ("onboarding", "Onboarding plan", """# Onboarding plan for {{client}}

Prepared by {{company}} on {{date}}

| | |
|---|---|
| **Go-live date** | {{target}} |
| **Led by** | {{lead}}, {{lead_email}} |
| **Client contact** | {{contact}}, {{contact_email}} |

## Timeline

{{schedule}}

## What we need from you

- Admin access to your current systems, or an introduction to your current IT provider
- A list of your users, with their job titles and email addresses
- Someone on site who can let us into the server room or network closet
- The names of the people who can approve changes and spending

## What to expect

- We install monitoring and security software on each computer. It runs in the background.
- Some passwords change on or around {{target}}. We tell you before anything that affects your users.
- If we find an urgent security problem, we call you the same day.
"""),

    "information-request": ("onboarding", "Information request form", """# Information request for {{client}}

Please fill this in and return it to {{lead_email}} before {{target}}. **Don't write passwords on this form.** We will agree on a secure way to share them.

## Company

| Question | Answer |
|---|---|
| Legal company name | |
| Office addresses | |
| Business hours | |
| After-hours contact and number | |
| Who can approve changes and spending | |
| Compliance rules that apply to you, if any | |

## People

| Name | Title | Email | Phone | Computer used |
|---|---|---|---|---|
| | | | | |
| | | | | |
| | | | | |

## Systems and vendors

| Item | Provider | Account number | Support phone |
|---|---|---|---|
| Internet | | | |
| Phones | | | |
| Email and Microsoft 365 | | | |
| Domain name | | | |
| Website | | | |
| Backup | | | |
| Main business software | | | |
| Printers and copiers | | | |

## Current IT provider

| Question | Answer |
|---|---|
| Company and contact name | |
| Phone and email | |
| Last day of their service | |

## Known problems

What should we know about, or fix first?

<br><br><br>
"""),

    "provider-authorization": ("onboarding", "Authorization letter to the previous provider", """{{client}}
{{client_address}}

{{date}}

# Authorization to release IT information

To our current IT provider,

{{client}} has appointed **{{company}}** to manage our IT from **{{target}}**. We authorize you to work with them and give them the following:

- Administrator accounts and passwords for our servers, network equipment, Microsoft 365 and other cloud services
- Access to our domain names, DNS and certificates
- Network diagrams, asset lists and other documentation about our systems
- License keys, warranty details and vendor account numbers
- Our backups, and how to restore them

Please send passwords only by a secure method agreed with {{company}}, and keep our services running until the handover is complete.

Their contact is {{lead}}, {{lead_email}}, {{company_phone}}.

This authorization is valid until we withdraw it in writing.
""" + signatures("{{client}}")),

    "onboarding-sign-off": ("onboarding", "Onboarding sign-off", """# Onboarding sign-off for {{client}}

{{company}} started supporting {{client}} on {{target}}. This document records what was completed as of {{date}}.

## Completed

{{done_tasks}}

## Still to do

{{open_tasks}}

By signing, both parties agree that this is an accurate record of the onboarding.
""" + signatures("{{client}}", "{{company}}")),

    "offboarding-letter": ("offboarding", "Offboarding confirmation letter", DATED + ADDRESSEE + """# Ending our services

Dear {{contact}},

This letter confirms that {{company}} will stop providing IT services to {{client}}. Our last day of service is **{{target}}**.

## What we will do

- Give you, or the provider you choose, your documentation and admin access before {{target}}
- Transfer domains, licenses and cloud services that belong to you
- Remove our accounts, monitoring, security and remote support software on the last day

## What we need from you

- The name and contact details of your new IT provider, in writing
- The person who is allowed to receive admin passwords
- Any equipment that belongs to us

## Important

After {{target}} we will no longer monitor, secure, update or back up your systems. Please make sure your new provider has replacements in place by then.

{{lead}} is your contact for the handover. Thank you for working with us.""" + SIGN_OFF),

    "handover": ("offboarding", "Handover document", """# IT handover for {{client}}

Prepared by {{company}} on {{date}}. Our last day of service is {{target}}.

This document contains details about your network. Share it only with people who need it. It contains no passwords: those are handed over separately, by a secure method.

## Contacts

{{contacts}}

## Locations

{{locations}}

## Devices

{{assets}}

## Networks

{{networks}}

## Internet connections

{{internet}}

## Domains

{{domains}}

## Applications and licenses

{{applications}}

## Backups

{{backups}}

## Vendors

{{vendors}}

## Accounts handed over separately

{{credentials}}

## Work still open

{{open_tasks}}
"""),

    "access-removal": ("offboarding", "Access removal record", """# Access removal record for {{client}}

Prepared by {{company}} on {{date}}. Our last day of service is {{target}}.

## Completed

{{done_tasks}}

## Still to do

{{open_tasks}}

Once everything above is complete, {{company}} no longer has access to the systems of {{client}}. We recommend that {{client}} also changes all admin passwords.
""" + signatures("{{company}}")),

    "offboarding-sign-off": ("offboarding", "Handover receipt and sign-off", """# Handover receipt for {{client}}

{{date}}

{{client}} confirms that it, or the provider it chose, has received the following from {{company}}:

| Item | Received (yes, no or not applicable) |
|---|---|
| Documentation of devices, networks and vendors | |
| Admin accounts and passwords, tested and working | |
| Domains, DNS and certificates | |
| Microsoft 365 and other cloud services | |
| Licenses and warranty details | |
| Backups, or agreement on how long they are kept | |
| Equipment and keys belonging to {{client}} | |

{{client}} understands that after {{target}}, {{company}} no longer monitors, secures, updates or backs up its systems.

**Exceptions or open items:**

<br><br><br>
""" + signatures("{{client}}", "{{company}}")),
}


def templates(db):
    """Built-in templates in the default language, with any changes and additions made here."""
    own = get_setting(db, "paperwork") or {}
    built_in = spanish.LETTERS if language.current(db) == "es" else BUILT_IN
    out = [{"slug": s, "kind": k, "name": n, "body": b, "builtin": True, "changed": False} for s, (k, n, b) in built_in.items() if s not in own]
    out += [{"slug": s, "builtin": s in BUILT_IN, "changed": s in BUILT_IN} | {x: t[x] for x in ("kind", "name", "body")} for s, t in own.items()]
    order = list(BUILT_IN)
    return sorted(out, key=lambda t: (t["kind"] != "onboarding", order.index(t["slug"]) if t["slug"] in order else 99, t["name"].lower()))


def unknown(body):
    return sorted({x for x in re.findall(r"\{\{\s*(.*?)\s*\}\}", body) if x not in PLACEHOLDERS})


def company(db):
    own = get_setting(db, "company") or {}
    if not own.get("name"):
        own["name"] = db.scalar(select(Organization.name).where(Organization.org_type == "Internal").order_by(Organization.id)) or ""
    return {k: own.get(k, "") for k in COMPANY}


def letterhead(db):
    """What goes at the top of a branded document. Always the current details, so a new logo reaches old documents too."""
    own = get_setting(db, "branding") or {}
    return company(db) | {"logo": own.get("logo") or LOGO, "color": own.get("color") or COLOR, "own_logo": bool(own.get("logo"))}



def _cell(v):
    """One line, with nothing that would end the table cell or start a tag."""
    return re.sub(r"\s+", " ", str(v if v not in (None, False) else "")).strip().replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;")


def _table(lang, head, rows):
    if not rows:
        return language.word(lang, "None recorded.")
    return "\n".join(["| " + " | ".join(language.word(lang, h) for h in head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(_cell, r)) + " |" for r in rows)])


def values(db, c):
    """Everything a template can use, for one checklist."""
    lang = language.current(db)

    def day(iso):
        return language.day(lang, date.fromisoformat(iso))

    def table(head, rows):
        return _table(lang, head, rows)

    org, tasks = db.get(Organization, c.org_id), checklists.tasks_of(db, c.id)
    slugs = {t.id: t.slug for t in db.scalars(select(RecordType))}
    recs = {}
    for r in db.scalars(select(Record).where(Record.org_id == c.org_id, Record.archived == False).order_by(Record.name)):  # noqa: E712
        recs.setdefault(slugs.get(r.type_id), []).append((r.name, r.data or {}))

    def rows(slug, *keys):
        return [[name, *(d.get(k) for k in keys)] for name, d in recs.get(slug, [])]

    contacts = recs.get("contact", [])
    who, info = next((x for x in contacts if x[1].get("primary")), contacts[0] if contacts else ("", {}))
    _, place = recs["location"][0] if recs.get("location") else ("", {})
    lead, firm = db.get(User, c.owner_id) if c.owner_id else None, company(db)
    phases = {}
    for t in tasks:
        phases.setdefault(t.section or language.word(lang, "Other tasks"), []).extend([t.due] if t.due else [])
    devices = [[n, d.get("kind"), " ".join(filter(None, [d.get("manufacturer"), d.get("model")])), d.get("serial"), d.get("ip"), d.get("os")]
               for n, d in recs.get("configuration", []) if d.get("status") != "Retired"]
    plain = {
        "client": org.name if org else "", "client_address": ", ".join(str(place[k]) for k in ("address", "city", "state", "postal") if place.get(k)),
        "contact": who, "contact_title": info.get("title"), "contact_email": info.get("email"),
        "company": firm["name"], "company_address": firm["address"], "company_phone": firm["phone"], "company_email": firm["email"],
        "company_website": firm["website"], "lead": (lead.name or lead.email) if lead else "", "lead_email": lead.email if lead else "",
        "date": day(date.today().isoformat()), "target": day(c.target)}
    finished = [t for t in tasks if t.state == "done"]
    return {k: _cell(v) for k, v in plain.items()}, {
        "schedule": table(["Phase", "From", "To"], [[n, day(min(d)) if d else "", day(max(d)) if d else ""] for n, d in phases.items()]),
        "tasks": table(["Task", "Due", "Status"], [[t.title, t.due, language.word(lang, {"open": "To do", "done": "Done", "skipped": "Not needed"}[t.state])] for t in tasks]),
        "done_tasks": table(["Task", "Completed", "By"], [[t.title, t.done_at.date().isoformat() if t.done_at else "", t.done_by] for t in finished]),
        "open_tasks": table(["Task", "Due"], [[t.title, t.due] for t in tasks if t.state == "open"]),
        "contacts": table(["Name", "Title", "Email", "Phone", "Mobile"], rows("contact", "title", "email", "phone", "mobile")),
        "locations": table(["Name", "Address", "City", "State", "Phone"], rows("location", "address", "city", "state", "phone")),
        "assets": table(["Name", "Type", "Model", "Serial number", "IP address", "Operating system"], devices),
        "networks": table(["Name", "Subnet", "VLAN", "Gateway", "DNS servers"], rows("network", "cidr", "vlan", "gateway", "dns")),
        "internet": table(["Name", "Provider", "Circuit or account", "Static IPs", "Support phone"], rows("internet", "isp", "circuit_id", "static_ips", "support_phone")),
        "domains": table(["Domain", "Registrar", "DNS host", "Expires"], rows("domain", "registrar", "dns_host", "expires")),
        "applications": table(["Name", "Vendor", "Licenses", "Renewal"], rows("application", "vendor", "seats", "license_expires")),
        "backups": table(["Name", "Product", "Schedule", "Target", "Retention"], rows("backup", "product", "schedule", "target", "retention")),
        "vendors": table(["Name", "Support phone", "Support email", "Account number"], rows("vendor", "support_phone", "support_email", "account_number")),
        "credentials": table(["Account", "User name", "Address"], [[p.name, p.username, p.url] for p in db.scalars(
            select(Password).where(Password.org_id == c.org_id).order_by(Password.name))])}


def generate(db, c, t):
    """Returns (Document, what was missing). Values are put in once, so text in a record can't act as a placeholder."""
    plain, tables = values(db, c)
    missing, lang = [], language.current(db)

    def put(m):
        k = m.group(1)
        if k in tables:
            return tables[k]
        if k in plain and plain[k]:
            return plain[k]
        label = language.message(lang, PLACEHOLDERS.get(k, k))
        if label not in missing:
            missing.append(label)
        return f"[{label}]"
    body = re.sub(r"\{\{\s*(.*?)\s*\}\}", put, t["body"])
    org = db.get(Organization, c.org_id)
    d = Document(org_id=c.org_id, title=f"{t['name']} - {org.name}"[:300], folder=checklists.folder(lang, c.kind), body=body)
    return d, missing
