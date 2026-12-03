"""`python -m solarpath seed|run|demo|worklist|trace|backup|restore`.

`seed` (run on an empty database) gives each starter user a random password, written to demo_users.txt in the
data folder. `demo` is for reviewers trying the synthetic demo: every demo user gets the shared password
DEMO_PASSWORD (or SOLARPATH_DEMO_PASSWORD), so it is easy to sign in. Never use `demo` for real work."""
from __future__ import annotations

import argparse
import os
import secrets
from pathlib import Path

import uvicorn
from sqlalchemy import select

from .config import Settings
from .db import User
from .domain.users import create_user
from .security import hash_password
from .web.app import create_app

DEMO = {"coordinator1": "coordinator", "coordinator2": "coordinator", "reviewer1": "reviewer",
        "maintainer1": "maintainer", "admin1": "admin"}
# Demo only, synthetic data: one easy password for reviewers. A real installation uses `seed` or `run`.
DEMO_PASSWORD = "solarpath"


def seed(settings: Settings, password: str | None = None) -> None:
    """Create the starter users. With `password` (demo only) every demo user gets it, and existing demo users
    are reset to it, so `make demo-setup` always leaves the documented sign-ins working."""
    app = create_app(settings)
    with app.state.session_factory() as s:
        if password is None and s.scalar(select(User)) is not None:
            return
        lines = []
        for name, role in DEMO.items():
            pw = password or secrets.token_urlsafe(12)
            user = s.scalar(select(User).where(User.username == name))
            if user is None:
                create_user(s, name, pw, role)
            else:
                user.pw_hash = hash_password(pw)
            lines.append(f"{name} ({role}): {pw}")
        s.commit()
    path = settings.data_dir / "demo_users.txt"
    path.write_text("\n".join(lines) + "\n")
    path.chmod(0o600)
    print(f"Seeded {len(DEMO)} demo users. Passwords are in {path}")


def ai_check() -> None:
    """One real call to the extractor on one synthetic page, to prove the live API path works.
    May incur provider charges; run only with the owner's approval."""
    from .adapters.providers import selected
    from .domain.reader import ExtractRequest

    pdf = (Path(__file__).resolve().parents[2] / "data/runtime_inputs/P01/P01-HND-v1.pdf").read_bytes()
    settings = Settings()
    if not settings.ai_enabled:
        raise SystemExit("Enable SOLARPATH_AI=on and configure the selected provider key first")
    _, _, _, (extractor, _, _) = selected(settings.ai_provider)
    ext = extractor(model=settings.ai_model or None)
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


def trace(settings: Settings, username: str, project: str | None, out: str | None) -> None:
    """Print why a project is or is not ready, rule by rule, with page citations. Read-only."""
    from .db import Membership, Project
    from .domain import access
    from .domain.trace import readiness_trace, to_markdown

    if not project:
        raise SystemExit("trace needs a project, e.g. python -m solarpath trace DEMO-P05")
    settings.run_worker = False
    app = create_app(settings)
    with app.state.session_factory() as s:
        user = s.scalar(select(User).where(User.username == username))
        if user is None:
            raise SystemExit(f"no user {username}")
        p = s.scalar(select(Project).join(Membership).where(
            Project.installer_project_id == project, Membership.user_id == user.id).order_by(Project.id))
        if p is None:
            raise SystemExit(f"{username} has no project {project}")
        try:
            text = to_markdown(readiness_trace(s, user, p))
        except access.Denied:
            raise SystemExit(f"{username} may not read readiness for {project}") from None
    if out:
        Path(out).write_text(text)
        print(f"Trace written to {out}")
    else:
        print(text)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="solarpath")
    ap.add_argument("cmd", choices=["seed", "run", "backup", "restore", "demo", "ai-check", "worklist", "trace"])
    ap.add_argument("path", nargs="?", help="backup folder for backup and restore; project ID for trace")
    ap.add_argument("--host", default=None)
    ap.add_argument("--port", type=int, default=None, help="run: port (default 8000 or SOLARPATH_PORT)")
    ap.add_argument("--out", default=None, help="trace: also save the Markdown trace to this file")
    ap.add_argument("--user", default="coordinator1", help="worklist/trace: whose projects to read")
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
    elif args.cmd == "trace":
        trace(settings, args.user, args.path or args.project, args.out)
    elif args.cmd == "demo":
        from .demo import load

        seed(settings, os.environ.get("SOLARPATH_DEMO_PASSWORD") or DEMO_PASSWORD)
        print(f"Demo projects loaded: {load(settings)}")
    else:
        seed(settings)
        port = args.port or settings.port
        print(f"SolarPath is running at http://{args.host or settings.host}:{port}/ui (Ctrl+C to stop)")
        uvicorn.run(create_app(settings), host=args.host or settings.host, port=port)


if __name__ == "__main__":
    main()
