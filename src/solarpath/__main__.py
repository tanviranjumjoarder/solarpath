"""`python -m solarpath seed|run`. Demo passwords are random and written to var/demo_users.txt (git-ignored)."""
from __future__ import annotations

import argparse
import secrets
from pathlib import Path

import uvicorn
from sqlalchemy import select

from .config import Settings
from .db import User
from .domain.users import create_user
from .web.app import create_app

DEMO = {"coordinator1": "coordinator", "coordinator2": "coordinator", "reviewer1": "reviewer",
        "maintainer1": "maintainer", "admin1": "admin"}


def seed(settings: Settings) -> None:
    app = create_app(settings)
    with app.state.session_factory() as s:
        if s.scalar(select(User)) is not None:
            return
        lines = []
        for name, role in DEMO.items():
            pw = secrets.token_urlsafe(12)
            create_user(s, name, pw, role)
            lines.append(f"{name} ({role}): {pw}")
        s.commit()
    path = settings.data_dir / "demo_users.txt"
    path.write_text("\n".join(lines) + "\n")
    path.chmod(0o600)
    print(f"Seeded {len(DEMO)} demo users. Passwords are in {path}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="solarpath")
    ap.add_argument("cmd", choices=["seed", "run", "backup", "restore"])
    ap.add_argument("path", nargs="?", help="backup folder for backup and restore")
    ap.add_argument("--host", default=None)
    args = ap.parse_args(argv)
    settings = Settings()
    if not settings.secret_key:
        key_file = settings.data_dir / "secret_key"
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        if not key_file.exists():
            key_file.write_text(secrets.token_urlsafe(32))
            key_file.chmod(0o600)
        settings.secret_key = key_file.read_text().strip()
    if args.cmd in ("backup", "restore"):
        from . import backup as bk

        if not args.path:
            ap.error("a folder is required")
        print(getattr(bk, args.cmd)(settings, Path(args.path)))
    elif args.cmd == "seed":
        seed(settings)
    else:
        seed(settings)
        uvicorn.run(create_app(settings), host=args.host or settings.host, port=settings.port)


if __name__ == "__main__":
    main()
