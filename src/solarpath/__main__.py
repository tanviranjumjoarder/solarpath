"""`python -m solarpath seed|run|demo|worklist|backup|restore`.

Demo passwords are random and written to var/demo_users.txt (git-ignored)."""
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


def ai_check() -> None:
    """One real call to the extractor on one synthetic page, to prove the live API path works.
    Spends real money (about one cent); only run with the owner's approval."""
    from .adapters import claude
    from .domain.reader import ExtractRequest

    pdf = (Path(__file__).resolve().parents[2] / "data/runtime_inputs/P01/P01-HND-v1.pdf").read_bytes()
    ext = claude.ClaudeExtractor()
    out = ext.extract(ExtractRequest(pdf, "HND", "check", "check", "check"))
    call = ext.last_call
    print(f"model={call.model} served_by={call.served_by} outcome={call.outcome} tokens={call.input_tokens}/"
          f"{call.output_tokens} cost_usd={call.cost_usd}")
    obs = out["observations"]
    print(f"observations returned: {len(obs) if isinstance(obs, list) else 'malformed'}")


def worklist(settings: Settings, username: str, owner: str | None, project: str | None) -> None:
    """Print a user's open tasks, soonest due first, then the warnings. Read-only."""
    from .domain import review

    settings.run_worker = False
    app = create_app(settings)
    with app.state.session_factory() as s:
        user = s.scalar(select(User).where(User.username == username))
        if user is None:
            raise SystemExit(f"no user {username}")
        out = review.worklist(s, settings.clock(), user, owner=owner, project=project)
    print(f"Work list for {username} ({len(out['tasks'])} open tasks)")
    for r in out["tasks"]:
        late = "  OVERDUE" if r["overdue"] else ""
        print(f"  {r['due']}  {r['project']:<12} #{r['task_id']:<3} {r['owner']:<13} {r['action'][:50]}{late}")
    if not out["tasks"]:
        print("  (no open tasks)")
    print(f"Warnings ({len(out['warnings'])})")
    for w in out["warnings"]:
        print(f"  WARNING: {w}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="solarpath")
    ap.add_argument("cmd", choices=["seed", "run", "backup", "restore", "demo", "ai-check", "worklist"])
    ap.add_argument("path", nargs="?", help="backup folder for backup and restore")
    ap.add_argument("--host", default=None)
    ap.add_argument("--user", default="coordinator1", help="worklist: whose projects to read")
    ap.add_argument("--owner", default=None, help="worklist: only this task owner")
    ap.add_argument("--project", default=None, help="worklist: only this installer project ID")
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
    elif args.cmd == "ai-check":
        ai_check()
    elif args.cmd == "worklist":
        worklist(settings, args.user, args.owner, args.project)
    elif args.cmd == "demo":
        from .demo import load

        seed(settings)
        print(f"Demo projects loaded: {load(settings)}")
    else:
        seed(settings)
        uvicorn.run(create_app(settings), host=args.host or settings.host, port=settings.port)


if __name__ == "__main__":
    main()
