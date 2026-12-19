"""Turn off the authenticator for a user who is locked out.

Usage (inside the container):  python -m app.reset_authenticator user@example.com
"""
import sys

from sqlalchemy import select

from . import totp
from .core import Audit, SessionLocal, User


def main(email):
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == email.strip().lower()))
        if not u:
            sys.exit(f"No user with the email {email}")
        if not totp.remove(db, u.id):
            sys.exit(f"{u.email} has no authenticator set up")
        db.add(Audit(user="server console", action="authenticator_reset", kind="user", obj_id=u.id, detail=u.email, ip=""))
        db.commit()
        print(f"Authenticator turned off for {u.email}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
