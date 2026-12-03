"""Account administration from the console (DECISIONS 35):

    python -m rulesapp.users list
    python -m rulesapp.users make-admin <email>
    python -m rulesapp.users reset-password <email>      (asks for the new password, not echoed)
"""
from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from ..db import get_engine
from . import service


def _user(db: Session, email: str) -> m.User:
    u = db.scalars(select(m.User).where(m.User.email == email.strip().lower())).first()
    if u is None:
        sys.exit(f"no user with email {email!r}")
    return u


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m rulesapp.users")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    for name in ("make-admin", "remove-admin", "reset-password"):
        sub.add_parser(name).add_argument("email")
    a = ap.parse_args(argv)
    with Session(get_engine(), expire_on_commit=False) as db:
        if a.cmd == "list":
            for u in db.scalars(select(m.User).order_by(m.User.id)):
                print(f"{u.id}\t{u.email}\t{u.name}\t{'admin' if u.is_admin else ''}")
            return
        u = _user(db, a.email)
        if a.cmd in ("make-admin", "remove-admin"):
            u.is_admin = a.cmd == "make-admin"
            db.commit()
            print(f"{u.email}: admin={u.is_admin}")
        else:
            pw = getpass.getpass("new password: ")
            if pw != getpass.getpass("again: "):
                sys.exit("passwords differ")
            try:
                service.set_password(db, u, pw)
            except service.AuthError as e:
                sys.exit(e.code)
            print(f"{u.email}: password changed, all sessions ended")


if __name__ == "__main__":
    main()
