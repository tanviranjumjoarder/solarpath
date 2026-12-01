"""Runtime settings. Secrets come from the environment (.env), never from code."""
from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("SOLARPATH_DATA_DIR", "var")))
    secret_key: str = field(default_factory=lambda: os.environ.get("SOLARPATH_SECRET_KEY", ""))
    host: str = "127.0.0.1"  # NFR-02: loopback only unless explicitly overridden
    port: int = field(default_factory=lambda: int(os.environ.get("SOLARPATH_PORT", "8000")))
    clock: Callable[[], datetime] = utc_now  # injected so tests control time
    max_bytes: int = 10 * 1024 * 1024
    max_pages: int = 20
    run_worker: bool = True  # background extraction thread; tests drive the worker directly
    lease_seconds: int = 60
    max_attempts: int = 2  # NFR-09
    poll_seconds: float = 0.5
    ai_provider: str = field(default_factory=lambda: os.environ.get("SOLARPATH_AI_PROVIDER", "anthropic"))
    ai_model: str = field(default_factory=lambda: os.environ.get("SOLARPATH_AI_MODEL", ""))
    ai_batch_cap_usd: str = "2.00"  # NFR-12
    slot_checker_factory: Callable[[], object] | None = None
    explainer_factory: Callable[[], object] | None = None  # AI explanation drafts: off unless provided
    extractor_factory: Callable[[], object] | None = None  # default: DeterministicReader

    def __post_init__(self):
        self.data_dir = Path(self.data_dir)

    @property
    def ai_enabled(self) -> bool:
        if os.environ.get("SOLARPATH_AI", "off") != "on":
            return False
        from .adapters.providers import selected

        _, key, _, _ = selected(self.ai_provider)
        return bool(os.environ.get(key))

    @property
    def db_path(self) -> Path:
        return self.data_dir / "solarpath.db"

    @property
    def blob_dir(self) -> Path:
        return self.data_dir / "blobs"
