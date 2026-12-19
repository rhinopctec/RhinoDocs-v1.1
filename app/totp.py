"""Authenticator app codes (TOTP, RFC 6238) and one-time recovery codes."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

import segno
from sqlalchemy import delete, update

from .core import RecoveryCode, UserTotp, decrypt, sha

STEP = 30  # seconds per code


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def setup_uri(secret: str, issuer: str, account: str) -> str:
    return f"otpauth://totp/{quote(issuer, safe='')}:{quote(account, safe='')}?secret={secret}&issuer={quote(issuer, safe='')}"


def qr_data_uri(uri: str) -> str:
    return segno.make(uri, error="m").svg_data_uri(scale=5, border=4, light="#fff")


def use_totp(db, row: UserTotp, code: str) -> bool:
    """Check a code, allowing 30 seconds of clock drift. Each code works only once."""
    try:
        secret = decrypt(row.secret_enc)
        now = int(time.time()) // STEP
        step = next((s for s in (now - 1, now, now + 1) if hmac.compare_digest(code_at(secret, s), code)), None)
    except ValueError:  # vault key changed, so the stored secret is unreadable
        return False
    if step is None:
        return False
    # Conditional update, so two simultaneous requests can't both use the code
    done = db.execute(update(UserTotp).where(UserTotp.user_id == row.user_id, UserTotp.last_step < step).values(last_step=step))
    return done.rowcount == 1


def use_code(db, row: UserTotp, code: str) -> str:
    """Use up an authenticator or recovery code. Returns which kind matched, or an empty string."""
    code = "".join(code.split()).replace("-", "").lower()
    if len(code) == 6 and code.isascii() and code.isdigit():
        return "authenticator" if use_totp(db, row, code) else ""
    done = db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == row.user_id, RecoveryCode.code_hash == sha(code)))
    return "recovery" if done.rowcount == 1 else ""


def new_recovery_codes(db, user_id: int, count: int = 10) -> list[str]:
    """Replace a user's recovery codes. Only hashes are stored."""
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user_id))
    raw = [secrets.token_hex(8) for _ in range(count)]
    db.add_all(RecoveryCode(code_hash=sha(c), user_id=user_id) for c in raw)
    return ["-".join(c[i:i + 4] for i in range(0, 16, 4)) for c in raw]


def remove(db, user_id: int) -> bool:
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user_id))
    return db.execute(delete(UserTotp).where(UserTotp.user_id == user_id)).rowcount > 0
