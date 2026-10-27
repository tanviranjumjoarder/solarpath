"""Job queue and worker (FR-20). State lives in the DB so an interrupted job can be resumed.

Queued -> Processing -> Succeeded | Failed; a job whose lease expires becomes Recoverable and is
resumed under the same job ID. At most `max_attempts` provider attempts per job (NFR-09).
"""
from __future__ import annotations

import threading
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ..config import Settings
from ..db import DocumentVersion, Job, Observation, Quarantine
from . import audit, documents, extraction, pagetext
from .reader import DeterministicReader, ExtractRequest

EXPLAIN_CAP = 300


class Worker:
    def __init__(self, factory: sessionmaker, settings: Settings):
        self.factory, self.settings = factory, settings
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _extractor(self):
        return (self.settings.extractor_factory or DeterministicReader)()

    # ------------------------------------------------------------ queue
    def claim_next(self) -> int | None:
        now = self.settings.clock()
        with self.factory() as s:
            while True:
                job = s.scalar(select(Job).where(Job.state.in_(("Queued", "Recoverable"))).order_by(Job.id).limit(1))
                if job is None:
                    return None
                won = s.execute(update(Job).where(Job.id == job.id, Job.state == job.state).values(
                    state="Processing", attempts=Job.attempts + 1,
                    lease_until=(now + timedelta(seconds=self.settings.lease_seconds)).isoformat()))
                s.commit()
                if won.rowcount:
                    return job.id

    def recover_expired(self) -> int:
        now = self.settings.clock().isoformat()
        with self.factory() as s:
            res = s.execute(update(Job).where(Job.state == "Processing", Job.lease_until < now)
                            .values(state="Recoverable", lease_until=None))
            s.commit()
            return res.rowcount

    def run_pending(self) -> int:
        n = 0
        while (job_id := self.claim_next()) is not None:
            self.run_job(job_id)
            n += 1
        return n

    # ------------------------------------------------------------ one job
    def run_job(self, job_id: int) -> None:
        with self.factory() as s:
            job = s.get(Job, job_id)
            doc = s.get(DocumentVersion, job.document_id)
            raw = documents.blob_path(self.settings, doc.project_id, doc.sha256).read_bytes()
            extractor = self._extractor()
            run_id = f"job{job.id}-a{job.attempts}"
            req = ExtractRequest(raw, doc.slot, str(doc.project_id), str(doc.id), run_id)
            try:
                payload = extractor.extract(req)
            except (extraction.ProviderTimeout, extraction.ProviderError) as e:
                self._attempt_failed(s, job, doc, f"{type(e).__name__}")
                return
            errors = extraction.schema_errors(payload)
            if errors:
                self._quarantine(s, job, doc, payload, errors)
                return
            self._ingest(s, job, doc, extractor, run_id, payload, raw)

    def _attempt_failed(self, s: Session, job: Job, doc: DocumentVersion, why: str) -> None:
        job.error, job.lease_until = why, None
        if job.attempts < self.settings.max_attempts:
            job.state = "Queued"
        else:
            job.state, doc.state = "Failed", "Failed"  # manual review is offered, not forced
        audit.record(s, self.settings.clock(), "system", "job.run", "retry" if job.state == "Queued" else "failed",
                     project_id=doc.project_id, affected={"job_id": job.id, "document_id": doc.id},
                     reason=why)
        s.commit()

    def _quarantine(self, s: Session, job: Job, doc: DocumentVersion, payload, errors: list[str]) -> None:
        s.add(Quarantine(job_id=job.id, payload_sha256=extraction.payload_sha(payload), errors=errors))
        job.state, job.quarantined, job.error, job.lease_until = "Failed", True, "Output failed the schema check", None
        doc.state = "Failed"
        audit.record(s, self.settings.clock(), "system", "job.run", "quarantined", project_id=doc.project_id,
                     affected={"job_id": job.id, "document_id": doc.id}, reason="schema check failed")
        s.commit()

    def _ingest(self, s: Session, job: Job, doc: DocumentVersion, extractor, run_id: str, payload: dict,
                raw: bytes) -> None:
        texts = pagetext.page_texts(raw)
        used: set[tuple[int, int, int]] = set()
        seen = set()
        rows = []
        for o in payload["observations"]:
            if o["field"] in seen:  # one candidate per field per run
                continue
            seen.add(o["field"])
            sup = extraction.literal_support(texts, o, used)
            claimed = o["value_status"]
            status = claimed if sup.ok else "Unsupported"
            norm, unit_status, status = extraction.normalize(o["field"], o["raw_text"], status)
            rows.append(Observation(
                project_id=doc.project_id, document_id=doc.id, job_id=job.id, run_id=run_id,
                extractor=extractor.name, extractor_version=extractor.version, field=o["field"],
                raw_text=o["raw_text"], claimed_status=claimed, value_status=status, page=o["source"]["page"],
                char_start=sup.start, char_end=sup.end,
                literal_support=(sup.ok if o["raw_text"] else None), normalized=norm, unit_status=unit_status,
                explanation=(o.get("explanation") or "")[:EXPLAIN_CAP]))
        s.add_all(rows)  # one transaction: all candidates or none
        job.state, job.error, job.lease_until = "Succeeded", "", None
        doc.state = "UnderReview"
        audit.record(s, self.settings.clock(), "system", "job.run", "ok", project_id=doc.project_id,
                     affected={"job_id": job.id, "document_id": doc.id, "observations": len(rows)})
        s.commit()

    # ------------------------------------------------------------ background thread
    def start(self) -> None:
        self.recover_expired()
        self._thread = threading.Thread(target=self._loop, name="solarpath-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.settings.poll_seconds):
            try:
                self.run_pending()
            except Exception:  # keep the worker alive; the job stays Processing and its lease expires
                continue
