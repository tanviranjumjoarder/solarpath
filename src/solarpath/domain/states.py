"""State-transition tables as declared in the models SM-01 and SM-02 (conformance tests compare them)."""
from __future__ import annotations

PROJECT_TRANSITIONS = {
    ("Collecting", "Processing"), ("Collecting", "Collecting"), ("Processing", "UnderReview"),
    ("UnderReview", "OutOfScope"), ("UnderReview", "Blocked"), ("Blocked", "UnderReview"),
    ("UnderReview", "UnderReview"), ("UnderReview", "Eligible"), ("Eligible", "UnderReview"),
    ("Eligible", "Accepted"), ("Eligible", "Eligible"), ("Accepted", "Stale"), ("Stale", "UnderReview"),
    ("OutOfScope", "Collecting"),
}
PROJECT_STATES = {s for edge in PROJECT_TRANSITIONS for s in edge}

DOCUMENT_TRANSITIONS = {
    ("Received", "Rejected"), ("Received", "Registered"), ("Registered", "Queued"), ("Queued", "Processing"),
    ("Processing", "Extracted"), ("Processing", "Processing"), ("Processing", "Failed"),
    ("Processing", "Recoverable"), ("Recoverable", "Processing"), ("Failed", "ManualReview"),
    ("Extracted", "UnderReview"), ("ManualReview", "UnderReview"), ("UnderReview", "Reviewed"),
    ("Reviewed", "UnderReview"), ("Registered", "Superseded"), ("UnderReview", "Superseded"),
    ("Reviewed", "Superseded"),
}


def reachable(a: str, b: str) -> bool:
    """True if SM-01 has a path from a to b (one evaluation may pass through several states)."""
    seen, todo = {a}, [a]
    while todo:
        cur = todo.pop()
        if cur == b:
            return True
        for x, y in PROJECT_TRANSITIONS:
            if x == cur and y not in seen:
                seen.add(y)
                todo.append(y)
    return a == b
