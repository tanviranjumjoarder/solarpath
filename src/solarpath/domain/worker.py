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
from . import aicalls, audit, documents, extraction, pagetext, review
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
        # Read, then extract with no transaction open (a provider call can take 30 s), then write.
        with self.factory() as s:
            job = s.get(Job, job_id)
            doc = s.get(DocumentVersion, job.document_id)
            raw = documents.blob_path(self.settings, doc.project_id, doc.sha256).read_bytes()
            attempts, doc_id, project_id, slot = job.attempts, doc.id, doc.project_id, doc.slot
        extractor = self._extractor()
        run_id = f"job{job_id}-a{attempts}"
        if getattr(extractor, "uses_ai", False):
            with self.factory() as s:
                capped = aicalls.cap_reached(s, project_id, self.settings.clock(), self.settings.ai_batch_cap_usd)
            if capped:  # NFR-12: no new call at the cap; the job fails visibly and manual entry stays open
                with self.factory() as s:
                    job, doc = s.get(Job, job_id), s.get(DocumentVersion, doc_id)
                    job.attempts = self.settings.max_attempts
                    self._attempt_failed(s, job, doc, "cost cap reached")
                return
        req = ExtractRequest(raw, slot, str(project_id), str(doc_id), run_id)
        outcome, payload, errors = "ok", None, []
        try:
            payload = extractor.extract(req)
            errors = extraction.schema_errors(payload)
            if errors:
                outcome = "quarantine"
        except (extraction.ProviderTimeout, extraction.ProviderError) as e:
            outcome, errors = "failed", [type(e).__name__]
        with self.factory() as s:
            job, doc = s.get(Job, job_id), s.get(DocumentVersion, doc_id)
            aicalls.record(s, self.settings.clock(), project_id, getattr(extractor, "last_call", None),
                           review.active_pack_id(s), document_id=doc_id, document_sha256=doc.sha256,
                           attempt=attempts)
            self._check_slot(s, doc, raw)
            if outcome == "failed":
                self._attempt_failed(s, job, doc, errors[0])
            elif outcome == "quarantine":
                self._quarantine(s, job, doc, payload, errors)
            else:
                self._ingest(s, job, doc, extractor, run_id, payload, raw)

    def _check_slot(self, s: Session, doc: DocumentVersion, raw: bytes) -> None:
        """Does the document look like the slot it was uploaded to? Advisory only; a person decides."""
        from .reader import slot_from_title

        guess, by = slot_from_title("\n".join(pagetext.page_texts(raw))), "rule"
        checker = self.settings.slot_checker_factory() if self.settings.slot_checker_factory else None
        if guess == "UNKNOWN" and checker is not None:
            if not aicalls.cap_reached(s, doc.project_id, self.settings.clock(), self.settings.ai_batch_cap_usd):
                try:
                    guess, _ = checker.suggest(raw)
                    by = "ai"
                except (extraction.ProviderError, extraction.ProviderTimeout):
                    pass
                aicalls.record(s, self.settings.clock(), doc.project_id, getattr(checker, "last_call", None),
                               review.active_pack_id(s), document_id=doc.id, document_sha256=doc.sha256)
        doc.suggested_slot, doc.suggested_by = guess, by

    def _attempt_failed(self, s: Session, job: Job, doc: DocumentVersion, why: str) -> None:
        job.error, job.lease_until = why, None
        if job.attempts < self.settings.max_attempts:
            job.state = "Queued"
        else:
            job.state, doc.state = "Failed", "Failed"  # manual review is offered, not forced
        s.flush()
        review.reevaluate(s, self.settings.clock(), doc.project_id)
        audit.record(s, self.settings.clock(), "system", "job.run", "retry" if job.state == "Queued" else "failed",
                     project_id=doc.project_id, affected={"job_id": job.id, "document_id": doc.id},
                     reason=why)
        s.commit()

    def _quarantine(self, s: Session, job: Job, doc: DocumentVersion, payload, errors: list[str]) -> None:
        s.add(Quarantine(job_id=job.id, payload_sha256=extraction.payload_sha(payload), errors=errors))
        job.state, job.quarantined, job.error, job.lease_until = "Failed", True, "Output failed the schema check", None
        doc.state = "Failed"
        s.flush()
        review.reevaluate(s, self.settings.clock(), doc.project_id)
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
        review.scan_document(s, self.settings, doc)
        job.state, job.error, job.lease_until = "Succeeded", "", None
        doc.state = "UnderReview"
        audit.record(s, self.settings.clock(), "system", "job.run", "ok", project_id=doc.project_id,
                     affected={"job_id": job.id, "document_id": doc.id, "observations": len(rows)})
        s.flush()
        review.reevaluate(s, self.settings.clock(), doc.project_id)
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
                self.recover_expired()  # a job whose worker died mid-run comes back after its lease expires
                self.run_pending()
            except Exception:  # keep the worker alive; the job stays Processing and its lease expires
                continue
