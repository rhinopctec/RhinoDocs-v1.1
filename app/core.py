"""RhinoDocs core: configuration, database models, and security helpers."""
import base64
import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import (JSON, Boolean, DateTime, ForeignKey, Integer, String, Text,
                        UniqueConstraint, create_engine)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

# --------------------------------------------------------------------------- config
DATA_DIR = os.getenv("RHINODOCS_DATA_DIR", "/data")
os.makedirs(DATA_DIR, exist_ok=True)
FILES_DIR = os.path.join(DATA_DIR, "files")
MAX_UPLOAD_MB = int(os.getenv("RHINODOCS_MAX_UPLOAD_MB", "25"))
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR}/rhinodocs.db")
SESSION_HOURS = int(os.getenv("RHINODOCS_SESSION_HOURS", "12"))
COOKIE_SECURE = os.getenv("RHINODOCS_COOKIE_SECURE", "false").lower() == "true"
STALE_DOC_DAYS = int(os.getenv("RHINODOCS_STALE_DOC_DAYS", "180"))
EXPIRY_WARN_DAYS = int(os.getenv("RHINODOCS_EXPIRY_WARN_DAYS", "60"))
APP_NAME = os.getenv("RHINODOCS_BRAND", "RhinoDocs")


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _load_secret() -> bytes:
    """Vault key: env var wins; otherwise generated once and kept in the data volume."""
    env = os.getenv("RHINODOCS_SECRET_KEY")
    if env:
        return env.encode()
    path = os.path.join(DATA_DIR, ".secret_key")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_urlsafe(48))
        os.chmod(path, 0o600)
    with open(path) as f:
        return f.read().strip().encode()


_FERNET = Fernet(base64.urlsafe_b64encode(hashlib.sha256(_load_secret()).digest()))


def encrypt(plain: str) -> str:
    return _FERNET.encrypt((plain or "").encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _FERNET.decrypt(token.encode()).decode()
    except InvalidToken:
        return "!! cannot decrypt - RHINODOCS_SECRET_KEY changed !!"


def get_setting(db, key: str, default=None):
    row = db.get(Setting, key)
    if not row:
        return default
    try:
        return json.loads(decrypt(row.value_enc))
    except ValueError:  # vault key changed
        return default


def put_setting(db, key: str, value):
    enc = encrypt(json.dumps(value))
    row = db.get(Setting, key)
    if row:
        row.value_enc = enc
    else:
        db.add(Setting(key=key, value_enc=enc))


def hash_pw(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(12)).decode()


def check_pw(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


# --------------------------------------------------------------------------- database
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    pw_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="editor")  # admin | editor | viewer | client
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_login: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SessionToken(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires: Mapped[datetime] = mapped_column(DateTime)


class UserTotp(Base):
    """Authenticator app for a user. Kept in its own table so existing databases need no migration."""
    __tablename__ = "user_totp"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    secret_enc: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)  # False until the first code is confirmed
    last_step: Mapped[int] = mapped_column(Integer, default=0)  # last time step used, so codes cannot be replayed
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RecoveryCode(Base):
    __tablename__ = "recovery_codes"
    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class SsoIdentity(Base):
    """Ties an account to one person at the single sign-on provider."""
    __tablename__ = "sso_identities"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)  # hash of issuer and user ID there
    user_id: Mapped[int] = mapped_column(Integer, index=True)


class ClientAccess(Base):
    """The one organization a user with the client role can see."""
    __tablename__ = "client_access"
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    org_id: Mapped[int] = mapped_column(Integer, index=True)


class SharedDocument(Base):
    """Documents an editor has chosen to show in the client portal."""
    __tablename__ = "shared_documents"
    document_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)


class BrandedDocument(Base):
    """Documents shown and printed with the company letterhead."""
    __tablename__ = "branded_documents"
    document_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)


class Attachment(Base):
    """A file in FILES_DIR, attached to a record, document or organization."""
    __tablename__ = "attachments"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # record | document | org
    obj_id: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(200))
    stored: Mapped[str] = mapped_column(String(64), unique=True)  # random name on disk
    mime: Mapped[str] = mapped_column(String(60), default="")  # set only for images and PDFs that open in the browser
    size: Mapped[int] = mapped_column(Integer, default=0)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)  # shown in the client portal
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    created_by: Mapped[str] = mapped_column(String(200), default="")


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_used: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    short_name: Mapped[str] = mapped_column(String(40), default="")
    org_type: Mapped[str] = mapped_column(String(40), default="Client")
    status: Mapped[str] = mapped_column(String(40), default="Active")
    description: Mapped[str] = mapped_column(Text, default="")
    quick_notes: Mapped[str] = mapped_column(Text, default="")
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class RecordType(Base):
    """Asset types. Built-ins are seeded; admins can add custom ones (flexible assets)."""
    __tablename__ = "record_types"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    icon: Mapped[str] = mapped_column(String(10), default="box")
    fields: Mapped[list] = mapped_column(JSON, default=list)
    builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    sort: Mapped[int] = mapped_column(Integer, default=100)


class Record(Base):
    __tablename__ = "records"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    type_id: Mapped[int] = mapped_column(ForeignKey("record_types.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(300), index=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    tags: Mapped[str] = mapped_column(String(500), default="")
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(40), default="manual")  # manual | snipeit | tacticalrmm | api
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    updated_by: Mapped[str] = mapped_column(String(200), default="")


class Password(Base):
    __tablename__ = "passwords"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(100), default="General")
    username: Mapped[str] = mapped_column(String(300), default="")
    secret_enc: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(500), default="")
    notes_enc: Mapped[str] = mapped_column(Text, default="")
    rotate_days: Mapped[int] = mapped_column(Integer, default=0)  # 0 = no rotation policy
    rotated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    updated_by: Mapped[str] = mapped_column(String(200), default="")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(300))
    folder: Mapped[str] = mapped_column(String(200), default="General")
    body: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(String(500), default="")
    review_days: Mapped[int] = mapped_column(Integer, default=0)  # 0 = use global stale threshold
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    reviewed: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_by: Mapped[str] = mapped_column(String(200), default="")


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    author: Mapped[str] = mapped_column(String(200), default="")


class Relation(Base):
    """Links any two objects: record, password, document, organization."""
    __tablename__ = "relations"
    id: Mapped[int] = mapped_column(primary_key=True)
    a_kind: Mapped[str] = mapped_column(String(20))
    a_id: Mapped[int] = mapped_column(Integer, index=True)
    b_kind: Mapped[str] = mapped_column(String(20))
    b_id: Mapped[int] = mapped_column(Integer, index=True)
    note: Mapped[str] = mapped_column(String(300), default="")


class Setting(Base):
    """Small app settings. Values are JSON, encrypted because some hold passwords or webhook addresses."""
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value_enc: Mapped[str] = mapped_column(Text)


class Connection(Base):
    """One connected service. The same kind can be added many times, e.g. one Proxmox per client."""
    __tablename__ = "connections"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    org_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None = match organizations by name
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    secrets_enc: Mapped[str] = mapped_column(Text)
    interval: Mapped[int] = mapped_column(Integer, default=0)  # minutes between syncs, 0 = only when asked
    create_orgs: Mapped[bool] = mapped_column(Boolean, default=False)
    create_items: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_ok: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_result: Mapped[dict] = mapped_column(JSON, default=dict)
    last_error: Mapped[str] = mapped_column(String(500), default="")
    failing_since: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ExternalLink(Base):
    """Ties something in a connected service to a record, password or document here."""
    __tablename__ = "external_links"
    __table_args__ = (UniqueConstraint("connection_id", "kind", "ext_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    connection_id: Mapped[int] = mapped_column(Integer, index=True)  # 0 = imported from a file
    kind: Mapped[str] = mapped_column(String(20))  # record | password | document
    ext_id: Mapped[str] = mapped_column(String(300))
    obj_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)  # None = deleted here, do not bring back
    synced: Mapped[dict] = mapped_column(JSON, default=dict)  # values last written, so edits made here are kept
    state: Mapped[str] = mapped_column(String(10), default="")  # ok | warn | bad | off | empty for unknown
    detail: Mapped[str] = mapped_column(String(300), default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Ticket(Base):
    """Open tickets, replaced on every sync."""
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(primary_key=True)
    connection_id: Mapped[int] = mapped_column(Integer, index=True)
    org_id: Mapped[int] = mapped_column(Integer, index=True)
    number: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(300))
    state: Mapped[str] = mapped_column(String(60), default="")
    priority: Mapped[str] = mapped_column(String(60), default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    updated: Mapped[str] = mapped_column(String(40), default="")


class Checklist(Base):
    """Onboarding or offboarding of one client."""
    __tablename__ = "checklists"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(20))  # onboarding | offboarding
    target: Mapped[str] = mapped_column(String(10))  # go-live date or last day, YYYY-MM-DD
    owner_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # who leads it
    prev_status: Mapped[str] = mapped_column(String(40), default="Active")  # the organization's status before this started
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    created_by: Mapped[str] = mapped_column(String(200), default="")
    finished: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_by: Mapped[str] = mapped_column(String(200), default="")


class TaskColumns:
    """What a task has, in a checklist or a project."""
    id: Mapped[int] = mapped_column(primary_key=True)
    section: Mapped[str] = mapped_column(String(200), default="")
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    due: Mapped[str] = mapped_column(String(10), default="")  # YYYY-MM-DD, or empty
    owner_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # empty = whoever leads it
    state: Mapped[str] = mapped_column(String(10), default="open")  # open | done | skipped
    sort: Mapped[int] = mapped_column(Integer, default=0)
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    done_by: Mapped[str] = mapped_column(String(200), default="")


class ChecklistTask(TaskColumns, Base):
    __tablename__ = "checklist_tasks"
    checklist_id: Mapped[int] = mapped_column(Integer, index=True)


class Project(Base):
    """A job for one client, such as a migration."""
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="active")  # planned | active | on_hold | done | cancelled
    start: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    due: Mapped[str] = mapped_column(String(10), default="")  # YYYY-MM-DD, or empty
    owner_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # who leads it
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    created_by: Mapped[str] = mapped_column(String(200), default="")
    closed: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_by: Mapped[str] = mapped_column(String(200), default="")


class ProjectTask(TaskColumns, Base):
    __tablename__ = "project_tasks"
    project_id: Mapped[int] = mapped_column(Integer, index=True)


class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    user: Mapped[str] = mapped_column(String(200), default="")
    action: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(40), default="")
    obj_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    org_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[str] = mapped_column(String(500), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def session_expiry():
    return utcnow() + timedelta(hours=SESSION_HOURS)
