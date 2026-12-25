"""Expiry and problem alerts by email, Microsoft Teams and Slack.

Each item is announced once per stage (first notice, 14 days, 7 days, 1 day, expired), so a daily
check does not repeat yesterday's message.
"""
import smtplib
import ssl
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from sqlalchemy import select

from . import checklists, language, projects
from .core import (APP_NAME, EXPIRY_WARN_DAYS, Connection, ExternalLink, Organization, Password, Record,
                   RecordType, get_setting, put_setting, utcnow)

DEFAULTS = {
    "enabled": False, "days": 30, "hour": 8, "timezone": "UTC", "weekly": False, "app_url": "",
    "expirations": True, "rotations": True, "sync_failures": True, "backups": True, "checklists": True, "projects": True,
    "email_to": "", "email_from": "", "smtp_host": "", "smtp_port": 587, "smtp_security": "starttls",
    "smtp_user": "", "smtp_password": "", "teams_url": "", "slack_url": "",
}
SECRETS = ("smtp_password", "teams_url", "slack_url")


def config(db):
    return DEFAULTS | (get_setting(db, "alerts") or {})


def zone(name):
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return None


def expirations(db, org_id=None, days=EXPIRY_WARN_DAYS):
    types = {t.id: t for t in db.scalars(select(RecordType))}
    orgs = {o.id: o for o in db.scalars(select(Organization))}
    today = date.today()
    stmt = select(Record).where(Record.archived == False)  # noqa: E712
    if org_id:
        stmt = stmt.where(Record.org_id == org_id)
    out = []
    for r in db.scalars(stmt):
        t = types.get(r.type_id)
        for f in (t.fields if t else []):
            if f.get("expiry") and (r.data or {}).get(f["key"]):
                try:
                    d = date.fromisoformat(str(r.data[f["key"]])[:10])
                except ValueError:
                    continue
                left = (d - today).days
                if left <= days:
                    out.append({"record_id": r.id, "name": r.name, "type": t.name, "icon": t.icon, "field": f["label"],
                                "date": d.isoformat(), "days_left": left, "org_id": r.org_id,
                                "org_name": orgs[r.org_id].name if r.org_id in orgs else ""})
    return sorted(out, key=lambda x: x["days_left"])


def _stage(left):
    return "expired" if left < 0 else next((str(n) for n in (1, 7, 14) if left <= n), "first")


def collect(db, cfg):
    """Everything worth mentioning now: (section, key, stage, text)."""
    out, lang = [], language.current(db)

    def say(text, *values):
        return language.word(lang, text, *values)
    orgs = {o.id: o.name for o in db.scalars(select(Organization))}
    if cfg["expirations"]:
        for e in expirations(db, days=int(cfg["days"])):
            n = e["days_left"]
            when = (say("expires today") if n == 0 else say("expires in 1 day") if n == 1 else say("expired 1 day ago") if n == -1
                    else say("expires in {0} days", n) if n > 0 else say("expired {0} days ago", -n))
            out.append((say("Expiring"), f"exp:{e['record_id']}:{e['field']}:{e['date']}", _stage(n),
                        f"{e['org_name']}: {e['name']} - {language.field(lang, e['field'])}{':' if lang == 'es' else ''} {when} ({e['date']})"))
    if cfg["rotations"]:
        for p in db.scalars(select(Password).where(Password.rotate_days > 0)):
            due = (p.rotated_at + timedelta(days=p.rotate_days)).date()
            if due < date.today():
                out.append((say("Passwords due for rotation"), f"pw:{p.id}:{due}", "due", f"{orgs.get(p.org_id, '')}: {p.name} - {say('due')} {due}"))
    conns = {c.id: c for c in db.scalars(select(Connection))}
    if cfg["sync_failures"]:
        for c in conns.values():
            if c.failing_since:
                out.append((say("Integrations not syncing"), f"sync:{c.id}:{c.failing_since.isoformat()}", "failing", f"{c.name} - {language.message(lang, c.last_error)}"))
        env = get_setting(db, "env_sync") or {}
        for k, name in (("snipeit", "Snipe-IT"), ("tacticalrmm", "TacticalRMM")):
            s = env.get(k) or {}
            if s.get("error"):
                out.append((say("Integrations not syncing"), f"sync:{k}:{s.get('failing_since')}", "failing", f"{name} - {language.message(lang, s['error'])}"))
    if cfg["backups"]:
        backup = db.scalar(select(RecordType.id).where(RecordType.slug == "backup"))
        for link, r in db.execute(select(ExternalLink, Record).join(Record, Record.id == ExternalLink.obj_id)
                                  .where(ExternalLink.kind == "record", ExternalLink.state == "bad", Record.type_id == backup)):
            out.append((say("Backup problems"), f"bak:{link.id}", "bad", f"{orgs.get(r.org_id, '')}: {r.name} - {language.message(lang, link.detail)}"))
    if cfg["checklists"]:
        out += [(say("Onboarding and offboarding"), key, "overdue", text) for key, text in checklists.overdue(db, orgs)]
    if cfg["projects"]:
        out += [(say("Projects"), key, "overdue", text) for key, text in projects.overdue(db, orgs)]
    return out


def _text(items, cfg, title, lang):
    lines, section = [title, ""], None
    for s, _, _, text in items[:100]:
        if s != section:
            lines += ([""] if section else []) + [s]
            section = s
        lines.append(f"- {text}")
    if len(items) > 100:
        lines += ["", language.word(lang, "And {0} more.", len(items) - 100)]
    if cfg["app_url"]:
        lines += ["", f"{language.word(lang, 'Open')} {APP_NAME}: {cfg['app_url']}"]
    return "\n".join(lines)


def _email(cfg, subject, text):
    m = EmailMessage()
    m["Subject"], m["From"] = subject, cfg["email_from"] or cfg["smtp_user"]
    to = [a.strip() for a in cfg["email_to"].replace(";", ",").split(",") if a.strip()]
    m["To"] = ", ".join(to)
    m.set_content(text)
    ctx = ssl.create_default_context()
    if cfg["smtp_security"] == "ssl":
        server = smtplib.SMTP_SSL(cfg["smtp_host"], int(cfg["smtp_port"]), timeout=20, context=ctx)
    else:
        server = smtplib.SMTP(cfg["smtp_host"], int(cfg["smtp_port"]), timeout=20)
    with server as s:
        if cfg["smtp_security"] == "starttls":
            s.starttls(context=ctx)
        if cfg["smtp_user"]:
            s.login(cfg["smtp_user"], cfg["smtp_password"])
        s.send_message(m)


def _hook(url, payload):
    r = httpx.post(url, json=payload, timeout=20)
    if r.status_code >= 300:
        raise ValueError(f"returned HTTP {r.status_code}")


def _teams(cfg, subject, text):
    body = [{"type": "TextBlock", "text": line, "wrap": True, "spacing": "Small"} for line in text.split("\n") if line]
    body[0] |= {"weight": "Bolder", "size": "Medium"}
    _hook(cfg["teams_url"], {"type": "message", "attachments": [{
        "contentType": "application/vnd.microsoft.card.adaptive", "contentUrl": None,
        "content": {"$schema": "http://adaptivecards.io/schemas/adaptive-card.json", "type": "AdaptiveCard",
                    "version": "1.4", "msteams": {"width": "Full"}, "body": body}}]})


def _slack(cfg, subject, text):
    _hook(cfg["slack_url"], {"text": text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")})


def channels(cfg):
    out = []
    if cfg["smtp_host"] and cfg["email_to"]:
        out.append(("Email", _email))
    if cfg["teams_url"]:
        out.append(("Teams", _teams))
    if cfg["slack_url"]:
        out.append(("Slack", _slack))
    return out


def send(cfg, subject, text):
    """Returns {channel: error or ''}."""
    res = {}
    for name, fn in channels(cfg):
        try:
            fn(cfg, subject, text)
            res[name] = ""
        except smtplib.SMTPAuthenticationError:
            res[name] = "The mail server refused the user name or password."
        except httpx.HTTPError as e:  # its message can include the webhook address
            res[name] = f"Could not reach the webhook ({type(e).__name__})."
        except (OSError, ValueError, smtplib.SMTPException) as e:
            res[name] = str(e)[:200] or type(e).__name__
    return res


def tick(db):
    """Called every few seconds by the scheduler. Sends at most one message a day."""
    cfg = config(db)
    if not cfg["enabled"] or not channels(cfg):
        return
    st = get_setting(db, "alert_state") or {}
    now = datetime.now(zone(cfg["timezone"]) or ZoneInfo("UTC"))
    today = now.date().isoformat()
    if now.hour < int(cfg["hour"]) or st.get("day") == today or (st.get("retry") or "") > utcnow().isoformat():
        return
    items = collect(db, cfg)
    known = st.get("items") or {}
    weekly = cfg["weekly"] and now.weekday() == 0
    new = items if weekly else [i for i in items if known.get(i[1]) != i[2]]
    if new:
        n, lang = len(new), language.current(db)
        about = (language.word(lang, "weekly summary") if weekly else language.word(lang, "1 item needs attention") if n == 1
                 else language.word(lang, "{0} items need attention", n))
        subject = f"{APP_NAME}: {about}"
        res = send(cfg, subject, _text(new, cfg, subject, lang))
        st["errors"] = {k: v for k, v in res.items() if v}
        if all(res.values()):  # nothing got through, so try again in an hour
            st["retry"] = (utcnow() + timedelta(hours=1)).isoformat()
            put_setting(db, "alert_state", st)
            db.commit()
            return
        st["sent"] = utcnow().isoformat()
    put_setting(db, "alert_state", st | {"day": today, "retry": "", "items": {k: stage for _, k, stage, _ in items}})
    db.commit()
