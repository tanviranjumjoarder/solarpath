"""MockAI: a scriptable extractor used by tests and demos. It never calls any network service."""
from __future__ import annotations

from collections.abc import Callable

from ..domain.reader import ExtractRequest


class MockAI:
    name = "mock-ai"
    version = "1.0"

    def __init__(self, handler: Callable[[ExtractRequest], dict]):
        self._handler = handler

    def extract(self, req: ExtractRequest) -> dict:
        return self._handler(req)
