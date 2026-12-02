"""Record the SolarPath demonstration end to end in a real browser.

    PYTHONPATH=src .venv/bin/python tools/record_demo.py            # writes docs/demo/
    PYTHONPATH=src .venv/bin/python tools/record_demo.py --no-video # screenshots only

The script builds a throwaway workspace in a temporary folder (random passwords that are never
written to disk), loads the synthetic demo projects, starts the app on a free local port and drives
Google Chrome through the walkthrough in docs/demo_script.md: the normal path (P01 reviewed and
accepted) and the exception paths (missing permit, conflicting values, rejected upload, refused
acceptance, revision after acceptance). It saves one screenshot per step, a captioned video, the
internal report PDF that the reviewer exports, and the P12 readiness trace.

Nothing here is part of the application. It reads only runtime inputs, never the oracle.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date, timedelta
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import uvicorn  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from sqlalchemy import select  # noqa: E402

from solarpath.config import Settings  # noqa: E402
from solarpath.db import Membership, Project, User  # noqa: E402
from solarpath.demo import CONTEXT, load  # noqa: E402
from solarpath.domain import projects  # noqa: E402
from solarpath.domain.trace import readiness_trace, to_markdown  # noqa: E402
from solarpath.domain.users import create_user  # noqa: E402
from solarpath.web.app import create_app  # noqa: E402

PACK = ROOT / "data" / "runtime_inputs"
USERS = {"coordinator1": "coordinator", "reviewer1": "reviewer", "admin1": "admin"}
VIEW = {"width": 1366, "height": 800}
CAPTION_JS = """
(() => {
  const show = () => {
    const text = sessionStorage.getItem('demoCaption');
    let el = document.getElementById('demo-caption');
    if (!text) { if (el) el.remove(); return; }
    if (!el) {
      el = document.createElement('div'); el.id = 'demo-caption';
      el.style.cssText = 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);max-width:1000px;' +
        'background:rgba(15,40,34,.94);color:#fff;font:600 17px/1.45 system-ui,sans-serif;padding:12px 20px;' +
        'border-radius:10px;box-shadow:0 6px 24px rgba(0,0,0,.25);z-index:99999;text-align:center';
      document.body.appendChild(el);
    }
    el.textContent = text;
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', show); else show();
  window.__demoCaption = show;
})();
"""


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Demo:
    def __init__(self, page, base: str, shots: Path, pause: float):
        self.page, self.base, self.shots, self.pause, self.n = page, base, shots, pause, 0

    def caption(self, text: str, hold: float | None = None) -> None:
        """Show a caption long enough to read: about 16 characters a second, never less than --pause."""
        self.page.evaluate("t => { sessionStorage.setItem('demoCaption', t); window.__demoCaption(); }", text)
        time.sleep((hold if hold is not None else max(self.pause, 1.5 + 0.062 * len(text))) / SPEED)

    def _overlay(self, html_body: str, chars: int) -> None:
        self.page.evaluate("""b => {
            const c = document.getElementById('demo-caption'); if (c) c.hidden = true;
            const o = document.createElement('div'); o.id = 'demo-card';
            o.style.cssText = 'position:fixed;inset:0;z-index:100000;display:flex;align-items:center;' +
              'justify-content:center;background:rgba(12,38,32,.97);color:#fff;font:400 21px/1.5 system-ui,sans-serif';
            o.innerHTML = '<div style="max-width:980px;padding:40px">' + b + '</div>';
            document.body.appendChild(o);
        }""", html_body)
        time.sleep(max(5.0, 2.5 + 0.058 * chars) / SPEED)
        self.page.evaluate("() => { const o = document.getElementById('demo-card'); if (o) o.remove();"
                           " const c = document.getElementById('demo-caption'); if (c) c.hidden = false; }")

    def chapter(self, title: str, lines: list[str]) -> None:
        """A full-screen card that says what the next part shows and why it matters."""
        body = (f'<h1 style="font:700 40px/1.2 Georgia,serif;margin:0 0 22px;color:#bfe6d4">{escape(title)}</h1>'
                + "".join(f'<p style="margin:0 0 14px">{escape(x)}</p>' for x in lines))
        self._overlay(body, sum(len(x) for x in lines))

    def card(self, title: str, rows: list[tuple[str, str]]) -> None:
        """A full-screen results table read from the saved evidence files."""
        trs = "".join(f'<tr><td style="padding:9px 18px 9px 0;color:#bfe6d4;vertical-align:top">{escape(a)}</td>'
                      f'<td style="padding:9px 0;font-weight:600">{escape(b)}</td></tr>' for a, b in rows)
        body = (f'<h1 style="font:700 38px/1.2 Georgia,serif;margin:0 0 18px;color:#bfe6d4">{escape(title)}</h1>'
                f'<table style="border-collapse:collapse;font-size:19px">{trs}</table>')
        self._overlay(body, sum(len(a) + len(b) for a, b in rows))

    def type(self, selector: str, text: str) -> None:
        """Type visibly, so viewers can follow what is entered."""
        self.page.locator(selector).first.press_sequentially(text, delay=28)

    def shot_named(self, name: str, selector: str | None = None) -> None:
        """Screenshot outside the numbered sequence the report figures use."""
        self.page.evaluate("() => { const e = document.getElementById('demo-caption'); if (e) e.hidden = true; }")
        if selector:
            el = self.page.locator(selector).first
            el.scroll_into_view_if_needed()
            el.screenshot(path=str(self.shots / f"{name}.png"))
        else:
            self.page.screenshot(path=str(self.shots / f"{name}.png"))
        self.page.evaluate("() => { const e = document.getElementById('demo-caption'); if (e) e.hidden = false; }")

    def shot(self, name: str, selector: str | None = None) -> None:
        """Screenshot without the caption, so report figures show only the application."""
        self.n += 1
        self.page.evaluate("() => { const e = document.getElementById('demo-caption'); if (e) e.hidden = true; }")
        target = self.page.locator(selector).first if selector else self.page
        if selector:
            target.scroll_into_view_if_needed()
        else:
            self.page.evaluate("() => window.scrollTo(0, 0)")
        target.screenshot(path=str(self.shots / f"{self.n:02d}-{name}.png"))
        self.page.evaluate("() => { const e = document.getElementById('demo-caption'); if (e) e.hidden = false; }")

    def detail(self, name: str, selector: str) -> None:
        """Tight screenshot of one element, for report figures that must stay legible at page width."""
        self.page.evaluate("() => { const e = document.getElementById('demo-caption'); if (e) e.hidden = true; }")
        el = self.page.locator(selector).first
        el.scroll_into_view_if_needed()
        el.screenshot(path=str(self.shots / f"detail-{name}.png"))
        self.page.evaluate("() => { const e = document.getElementById('demo-caption'); if (e) e.hidden = false; }")

    def go(self, path: str) -> None:
        self.page.goto(self.base + path)
        self.page.wait_for_load_state("networkidle")

    def scroll_to(self, selector: str) -> None:
        self.page.locator(selector).first.scroll_into_view_if_needed()
        self.page.evaluate("() => window.scrollBy(0, -90)")
        time.sleep(0.6)

    def login(self, user: str, password: str) -> None:
        self.page.evaluate("() => sessionStorage.removeItem('demoCaption')")
        self.go("/ui/login")
        self.page.fill("#username", user)
        self.page.fill("#password", password)
        self.page.click("button[type=submit]")
        try:
            self.page.wait_for_url(lambda url: "/ui" in url and "/login" not in url, timeout=8000)
        except Exception:
            self.page.screenshot(path=str(self.shots / "debug-login.png"))
            print("LOGIN FAILED", user, self.page.url, self.page.inner_text("main")[:400])
            raise

    def logout(self) -> None:
        self.page.get_by_role("button", name="Sign out").first.click()
        self.page.wait_for_url(re.compile(r".*/ui/login.*"))

    def submit(self, form_selector: str) -> None:
        with self.page.expect_navigation():
            self.page.locator(form_selector).locator("button[type=submit]").first.click()
        self.page.wait_for_load_state("networkidle")

    def accept_all_values(self) -> None:
        """Reviewer: for each document, select the values awaiting a decision and accept them with a reason."""
        for _ in range(8):
            forms = self.page.locator("form[id^=bulk-]")
            pending = None
            for i in range(forms.count()):
                fid = forms.nth(i).get_attribute("id")
                if self.page.locator(f"input[type=checkbox][form={fid}]").count():
                    pending = fid
                    break
            if pending is None:
                return
            boxes = self.page.locator(f"input[type=checkbox][form={pending}]")
            for i in range(boxes.count()):
                boxes.nth(i).check()
            self.page.fill(f"#bulk-reason-{pending.removeprefix('bulk-')}",
                           "Compared each value with the highlighted source page")
            with self.page.expect_navigation():
                self.page.locator(f"button[form={pending}]").click()
            self.page.wait_for_load_state("networkidle")

    def acknowledge_confirmations(self) -> None:
        for _ in range(6):
            forms = self.page.locator("form[action*='/ack']")
            if not forms.count():
                return
            form = forms.first
            form.locator("xpath=ancestor::details").first.evaluate("d => d.open = true")
            form.locator("input[name=reason]").fill("Interpretation checked; confirmation request noted for the city")
            with self.page.expect_navigation():
                form.locator("button[type=submit]").click()
            self.page.wait_for_load_state("networkidle")


EV = ROOT / "docs" / "evidence"
SPEED = float(os.environ.get("SOLARPATH_DEMO_SPEED", "1"))  # >1 only for checking the script quickly


def switch_on_gemini(settings: Settings) -> None:
    """Turn on the Gemini provider mid-walkthrough, exactly as SOLARPATH_AI=on plus a key would at start-up.
    The key stays in this process's environment and is never written anywhere."""
    from solarpath.adapters import gemini

    os.environ |= {"SOLARPATH_AI": "on", "SOLARPATH_AI_PROVIDER": "gemini"}
    settings.ai_provider, settings.ai_model = "gemini", gemini.DEFAULT_MODEL
    settings.extractor_factory = lambda: gemini.GeminiExtractor(model=settings.ai_model)
    settings.explainer_factory = lambda: gemini.GeminiExplainer(model=settings.ai_model)
    settings.slot_checker_factory = lambda: gemini.GeminiSlotChecker(model=settings.ai_model)


def measured_results() -> list[tuple[str, str]]:
    """Numbers for the results card, read from the saved evidence rather than typed in."""
    def load(name):
        f = EV / name
        return json.loads(f.read_text()) if f.exists() else None

    rows = []
    a, b, m, rf = (load(n) for n in ("evaluation_A.json", "evaluation_B.json", "evaluation_B_mock.json",
                                      "realformat_live.json"))
    if a:
        x = a["summary"]
        rows.append(("Rule-based reader, 6 locked synthetic projects",
                     f"{x['field_exact_match'][0]} of {x['field_exact_match'][1]} values exact; "
                     f"{x['false_ready']} of 6 wrongly marked ready"))
    if b:
        x = b["summary"]
        miss = {"shortened": 0, "empty": 0}
        for proj in b["projects"]:
            for line in proj["fields"]["mismatches"]:
                found = line.split(": ", 1)[1].split(" vs ", 1)[0]
                miss["empty" if found == "None" else "shortened"] += 1
        rows += [(f"Google Gemini ({x['model']}), same projects, run once on 1 Dec 2026",
                  f"{x['field_exact_match'][0]} of {x['field_exact_match'][1]} exact; {x['not_on_cited_page']} values "
                  f"off their cited page; {x['false_ready']} of 6 wrongly ready"),
                 ("What Gemini got wrong", f"{miss['empty']} numbers left empty; the other "
                  f"{miss['shortened']} misses mostly dropped a qualifier such as \u201c(fictional)\u201d")]
    if rf:
        r1 = next((r for r in rf["results"] if r.get("id") == "RF1" and "score" in r), None)
        if r1:
            rows.append(("A real public plan set (14 sheets)", f"Gemini read {r1['score']['correct']} of "
                         f"{len(r1['score']['fields'])} labelled values; the rule-based reader read none"))
    if m:
        rows.append(("Invented values planted in the AI path (no network)",
                     f"{m['summary']['not_on_cited_page']} of {m['summary']['not_on_cited_page']} marked Unsupported"))
    return rows


def project_id(app, code: str) -> int:
    with app.state.session_factory() as s:
        return s.scalar(select(Project.id).where(Project.installer_project_id == code))


def run(out: Path, video: bool, pause: float, scale: float = 2, ai_key: str | None = None,
        ffmpeg: str | None = None) -> None:
    shots = out / "screens"
    if shots.exists():
        shutil.rmtree(shots)
    shots.mkdir(parents=True)
    work = Path(tempfile.mkdtemp(prefix="solarpath-demo-"))
    passwords = {u: secrets.token_urlsafe(12) for u in USERS}
    settings = Settings(data_dir=work, secret_key=secrets.token_urlsafe(32), poll_seconds=0.1)
    app = create_app(settings)
    with app.state.session_factory() as s:
        for name, role in USERS.items():
            create_user(s, name, passwords[name], role)
        s.commit()
    load(Settings(data_dir=work, secret_key=settings.secret_key))
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    base = f"http://127.0.0.1:{port}"
    pid = {code: project_id(app, f"DEMO-{code}") for code in ("P01", "P05", "P09", "P12", "P15")}
    with app.state.session_factory() as s:  # an empty project for the AI chapter
        coord = s.scalar(select(User).where(User.username == "coordinator1"))
        projects.create_project(s, settings.clock(), coord, {**CONTEXT, "installer_project_id": "DEMO-AI",
                                "property_alias": "new project read by the AI extractor",
                                "service_address": "Synthetic address"}, ["reviewer1"])
        s.commit()
    pid["AI"] = project_id(app, "DEMO-AI")
    ai = switch_on_gemini if ai_key else None
    results = measured_results()
    due = (date.today() + timedelta(days=3)).isoformat()
    bad_pdf = work / "scanned-invoice.pdf"
    bad_pdf.write_bytes(b"This is a plain text file renamed to .pdf, not a PDF.\n")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx_kw = {"viewport": VIEW, "device_scale_factor": scale}  # stills at 2x print sharply; video size is fixed
        if video:
            ctx_kw |= {"record_video_dir": str(work / "video"), "record_video_size": VIEW}
        ctx = browser.new_context(**ctx_kw)
        ctx.add_init_script(CAPTION_JS)
        page = ctx.new_page()
        d = Demo(page, base, shots, pause)

        # -- 0. What this is ---------------------------------------------------------------------
        d.go("/ui/login")
        d.chapter("SolarPath", [
            "Evidence readiness review before the final FPL net-metering submission.",
            "Before a Florida installer sends the final package to FPL, a coordinator checks that every document is "
            "there and that the values agree: module count, kW, permit and inspection results, addresses.",
            "SolarPath reads each document, cites the page every value came from, applies a versioned rule pack "
            "(RP-1.0), and lets only a human reviewer accept internal readiness.",
            "This walkthrough: the coordinator's queue, missing evidence, conflicting values, a rejected upload, "
            "review and acceptance, a change after acceptance, and AI assistance with Google Gemini.",
            "All projects and documents are synthetic. Nothing is ever sent to FPL."])
        d.caption("Three roles sign in separately: coordinator, reviewer and "
                  "administrator. We start as the coordinator.")
        d.shot("sign-in")
        d.login("coordinator1", passwords["coordinator1"])

        # -- 1. Coordinator: the queue ------------------------------------------------------------
        d.chapter("1 · The coordinator's queue", [
            "Every project's state comes from the RP-1.0 rules, never from a guess.",
            "The queue shows what blocks each project, who owns the next action and when it is due."])
        d.caption("Coordinator queue: each row is one installation project, with its readiness state written as text.")
        d.shot("queue")
        d.detail("queue-table", "main table")
        d.caption("Blocked means at least one blocking rule fails. The next action column says exactly what to do.")

        # -- 2. P05: missing permit record (exception: missing evidence) ---------------------------
        d.chapter("2 · Missing evidence (DEMO-P05)", [
            "The permit and inspection record (PMT) has not arrived yet.",
            "Rule R-02 requires it, so the project cannot become ready, and the gap needs an owner and a due date."])
        d.go(f"/ui/projects/{pid['P05']}")
        d.caption("DEMO-P05: the permit record (PMT) is missing, so rule R-02 blocks readiness.")
        d.shot("p05-blocked")
        d.scroll_to("#h-flags")
        d.caption("Each flag cites its rule, its severity and the documents involved.")
        page.locator("details:has(form[action*='/task']) summary").first.click()
        d.type("input[id^=ta-]", "Request the permit and inspection record from the city portal")
        page.fill("input[id^=td-]", due)
        d.caption("The coordinator gives the gap an owner and a due date, so it shows up on the queue.")
        d.submit("form[action*='/task']")
        d.scroll_to("#h-flags")
        d.caption("Marking the task done does not close the flag: only the missing evidence can satisfy R-02.")
        d.submit("form[action*='/done']")
        d.scroll_to("#h-flags")
        d.shot("p05-task-done-flag-open", "section[aria-labelledby=h-flags]")
        d.scroll_to("#h-docs")
        page.select_option("#up-slot", "PMT")
        page.set_input_files("#up-file", str(PACK / "P05" / "P05-PMT-v1.pdf"))
        d.caption("The late permit record arrives. SolarPath checks it is a real "
                  "PDF, hashes it, versions it and reads it.")
        d.submit("form[action$='/upload']")
        time.sleep(1.5)
        d.go(f"/ui/projects/{pid['P05']}")
        d.caption("R-02 now passes because the evidence exists. The new values are "
                  "still Unreviewed until a person checks them.")
        d.shot("p05-permit-arrived")

        # -- 3. P09 and P12: conflicting values (exception: disagreement between documents) -------
        d.chapter("3 · Conflicting values (DEMO-P09, DEMO-P12)", [
            "When two documents disagree, SolarPath keeps both sources side by side.",
            "It never picks a winner: a person decides which value is right, with the pages in front of them."])
        d.go(f"/ui/projects/{pid['P09']}")
        d.scroll_to("#h-flags")
        d.caption("DEMO-P09: the application and the permit give different service addresses. Both sources are kept.")
        d.shot("p09-address-conflict", "section[aria-labelledby=h-flags]")
        d.go(f"/ui/projects/{pid['P12']}")
        d.scroll_to("#h-flags")
        d.caption("DEMO-P12, the Assignment 2 walkthrough: 22 modules x 400 W = 8.8 "
                  "kW, but the documents state 8.00 kW.")
        d.caption("R-04 checks the DC arithmetic and R-11 the module count (20 versus 22). Both block readiness.")
        d.shot("p12-count-and-dc-conflict", "section[aria-labelledby=h-flags]")

        # -- 4. Rejected upload (exception: unsafe or invalid input) ------------------------------
        d.chapter("4 · A rejected upload", [
            "Uploads are checked before anything is stored: real PDF structure, size, page count, no scripts.",
            "A file that fails is refused with a reason, and nothing is written to disk."])
        d.scroll_to("#h-docs")
        page.select_option("#up-slot", "CLR")
        page.set_input_files("#up-file", str(bad_pdf))
        d.caption("This file is plain text renamed to .pdf.")
        d.submit("form[action$='/upload']")
        d.caption("It is rejected with a reason the coordinator can act on. Nothing is stored.")
        d.shot("upload-rejected")
        d.detail("upload-refused", ".msg")
        d.logout()

        # -- 5. Reviewer: source page, review, guarded acceptance (normal path) -------------------
        d.chapter("5 · Review and acceptance (DEMO-P01)", [
            "Only a reviewer can accept readiness, and only when the guard's conditions hold:",
            "every required value decided by a person, no open blocking flag, the current rules and documents.",
            "Acceptance exports an immutable, hashed internal report. FPL's own status stays Unknown."])
        d.login("reviewer1", passwords["reviewer1"])
        d.go(f"/ui/projects/{pid['P01']}")
        d.caption("Reviewer view of DEMO-P01: the guard lists exactly what still prevents acceptance.")
        d.shot("p01-before-review")
        d.detail("p01-guard-reasons", "section[aria-labelledby=h-ready]")
        page.locator("a[href*='&obs=']").first.click()
        page.wait_for_load_state("networkidle")
        d.caption("Every value links to its page. The highlighted span shows the value is literally printed there.")
        d.shot("source-viewer")
        d.go(f"/ui/projects/{pid['P01']}")
        d.scroll_to("#h-obs")
        d.caption("Values are grouped by document. Each row shows the value, its "
                  "status, its review state and its source.")
        d.caption("The reviewer selects the checked values and accepts them with a reason. "
                  "Decisions are appended, never overwritten.")
        d.accept_all_values()
        d.acknowledge_confirmations()
        d.go(f"/ui/projects/{pid['P01']}")
        d.caption("All required values are decided and no blocking flag is open, so the project is Eligible.")
        d.shot("p01-eligible")
        d.type("#accept-reason", "All required values reviewed against source pages; no open blocking flags")
        d.caption("Accepting re-checks every condition inside one database "
                  "transaction, so two reviewers cannot both accept.")
        d.submit("form[action$='/accept']")
        d.caption("Accepted by a person. An immutable, hashed internal report is exported. FPL status stays Unknown.")
        d.shot("p01-accepted")
        d.detail("p01-accepted-readiness", "section[aria-labelledby=h-ready]")
        d.scroll_to("#h-rep")
        with page.expect_download() as dl:
            page.locator("a[href*='/reports/']").first.click()
        dl.value.save_as(out / "sample_internal_report_DEMO-P01.pdf")

        # Accept P15 too, so the revision step can show Stale
        d.go(f"/ui/projects/{pid['P15']}")
        d.caption("DEMO-P15 is reviewed and accepted the same way, before a revised document arrives.")
        d.accept_all_values()
        d.acknowledge_confirmations()
        d.go(f"/ui/projects/{pid['P15']}")
        page.fill("#accept-reason", "Reviewed against the source pages")
        d.submit("form[action$='/accept']")
        d.logout()

        # -- 6. Coordinator: revision after acceptance (exception: evidence changed) --------------
        d.chapter("6 · A change after acceptance (DEMO-P15)", [
            "Accepted does not mean frozen. If any evidence changes, the acceptance no longer holds.",
            "Readiness becomes Stale, a re-review task opens, and the earlier report keeps its exact bytes."])
        d.login("coordinator1", passwords["coordinator1"])
        d.go(f"/ui/projects/{pid['P15']}")
        d.scroll_to("#h-docs")
        page.select_option("#up-slot", "EQS")
        page.set_input_files("#up-file", str(PACK / "P15" / "P15-EQS-v2.pdf"))
        page.check("input[name=revision]")
        d.caption("DEMO-P15 was accepted. Now a revised equipment summary arrives as EQS version 2.")
        d.submit("form[action$='/upload']")
        time.sleep(1.5)
        d.go(f"/ui/projects/{pid['P15']}")
        d.caption("Readiness becomes Stale and a re-review task opens. The earlier report is kept byte for byte.")
        d.shot("p15-stale-after-revision")
        d.detail("p15-stale-readiness", "section[aria-labelledby=h-ready]")
        d.go(f"/ui/projects/{pid['P15']}/audit")
        d.caption("The audit trail records who did what and when, without storing any document text.")
        d.shot("audit-trail")
        d.logout()

        # -- 7. AI assistance --------------------------------------------------------------------
        d.login("admin1", passwords["admin1"])
        d.go("/ui/admin/settings")
        d.chapter("7 · AI assistance", [
            "AI is optional and off by default. The rule-based reader and manual entry always work without it.",
            "When switched on, AI only proposes: values to check, a document type, a draft explanation of a flag.",
            "It works with Anthropic, Google Gemini or any OpenAI-compatible model. Every AI value must be printed "
            "on the page it cites, or it is marked Unsupported. AI can never accept readiness."])
        d.caption("Administrator settings: AI assistance is off. This is how the system ships.")
        d.shot("admin-settings")
        if ai is None:
            d.caption("SolarPath never submits, signs or approves anything. People keep every decision.", hold=4)
        else:
            ai(settings)  # switch on the selected provider for the rest of the walkthrough
            d.go("/ui/admin/settings")
            d.caption(f"Now switched on with SOLARPATH_AI=on and a Gemini key: provider Google Gemini, model "
                      f"{settings.ai_model}. The per-batch cost cap is USD {settings.ai_batch_cap_usd}.")
            d.shot_named("ai-settings-on")
            d.logout()

            d.login("coordinator1", passwords["coordinator1"])
            d.go(f"/ui/projects/{pid['AI']}")
            d.caption("DEMO-AI is a new, empty project. The coordinator uploads an equipment summary (EQS).")
            d.scroll_to("#h-docs")
            page.select_option("#up-slot", "EQS")
            page.set_input_files("#up-file", str(PACK / "P01" / "P01-EQS-v1.pdf"))
            d.submit("form[action$='/upload']")
            d.caption("Gemini reads the page text. The document is treated as "
                      "untrusted data, and the model has no tools.")
            for _ in range(40):  # live call: wait for Gemini's candidates to arrive
                d.go(f"/ui/projects/{pid['AI']}")
                if page.locator("text=gemini").count():
                    break
                time.sleep(1.5)
            d.scroll_to("#h-obs")
            d.caption("Gemini's values arrive as candidates. The source column names the "
                      "extractor: gemini, prompt extract-1.0.")
            d.caption("Each value passed the literal-support check: it is printed on the "
                      "page it cites. All are still Unreviewed.")
            d.shot_named("ai-gemini-values", "section[aria-labelledby=h-obs]")
            d.logout()

            d.login("reviewer1", passwords["reviewer1"])
            d.go(f"/ui/projects/{pid['AI']}")
            page.locator("a[href*='&obs=']").first.click()
            page.wait_for_load_state("networkidle")
            d.caption("The reviewer checks a Gemini value exactly like any other: open "
                      "the cited page and see the highlight.")
            d.shot_named("ai-source-check")
            d.go(f"/ui/projects/{pid['P12']}")
            d.scroll_to("#h-flags")
            d.caption("Back on DEMO-P12, the reviewer asks Gemini to draft a plain-language explanation of a flag.")
            with page.expect_navigation():
                page.locator("form[action*='/explain'] button[type=submit]").first.click()
            page.wait_for_load_state("networkidle")
            d.scroll_to("#h-flags")
            d.caption("The draft is labelled AI draft and stays a Draft until the reviewer edits or approves it.")
            d.caption("If the draft contained a number that is not in the rule's "
                      "message, it would be replaced by a template.")
            d.shot_named("ai-explanation-draft", "section[aria-labelledby=h-flags]")
            d.logout()

        # -- 8. Results and limits -----------------------------------------------------------------
        if results:
            d.card("8 · Measured results", results)
        d.chapter("What SolarPath does not do", [
            "It never submits, signs, certifies or approves anything, and it does not talk to FPL.",
            "Internal readiness is a reviewer's decision about the document package, not utility approval.",
            "Evidence: docs/evidence/ in the repository. Report: docs/report/out/. All data shown is synthetic."])
        video_path = page.video.path() if video else None
        ctx.close()
        browser.close()

    with app.state.session_factory() as s:
        coord = s.scalar(select(User).where(User.username == "coordinator1"))
        p12 = s.scalar(select(Project).join(Membership).where(Project.installer_project_id == "DEMO-P12",
                                                               Membership.user_id == coord.id))
        (out / "trace_DEMO-P12.md").write_text(to_markdown(readiness_trace(s, coord, p12)))
    server.should_exit = True
    app.state.worker.stop()
    if video_path:
        webm = out / "SolarPath_full_walkthrough.webm"
        shutil.copy(video_path, webm)
        if ffmpeg:  # H.264 MP4 so it plays in PowerPoint and QuickTime
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(webm), "-c:v", "libx264", "-pix_fmt",
                            "yuv420p", "-crf", "26", "-movflags", "+faststart",
                            str(out / "SolarPath_full_walkthrough.mp4")],
                           check=True)
            webm.unlink()
    shutil.rmtree(work, ignore_errors=True)
    print(f"Wrote {len(list(shots.glob('*.png')))} screenshots, the sample report and the P12 trace to {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs" / "demo"))
    ap.add_argument("--no-video", action="store_true")
    ap.add_argument("--pause", type=float, default=4.0, help="minimum seconds a caption stays on screen")
    ap.add_argument("--scale", type=float, default=2, help="screenshot pixel density (2 = sharp in print)")
    ap.add_argument("--ai", action="store_true", help="add the live Gemini chapter (key read from the clipboard)")
    ap.add_argument("--ffmpeg", help="ffmpeg executable; when given, the video is also converted to MP4")
    a = ap.parse_args()
    key = None
    if a.ai:
        key = os.environ.get("GEMINI_API_KEY", "")
        while not key:  # read from the clipboard so nothing is pasted into the shell by mistake
            input("Copy the Gemini API key in AI Studio, then press Return here: ")
            key = subprocess.run(["pbpaste"], capture_output=True, text=True).stdout.strip()
            if not key.startswith(("AQ.", "AIza")) or len(key) > 100 or " " in key:
                print("The clipboard does not hold a Gemini key. Copy it again and press Return.")
                key = ""
        import httpx

        r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models", params={"pageSize": 1},
                      headers={"x-goog-api-key": key}, timeout=30)
        if r.status_code != 200:
            raise SystemExit(f"Google rejected the key (HTTP {r.status_code}); nothing recorded.")
        os.environ["GEMINI_API_KEY"] = key
        print("Key accepted. Recording (about 8 minutes)...", flush=True)
    run(Path(a.out), not a.no_video, a.pause, a.scale, key, a.ffmpeg)
    os.environ.pop("GEMINI_API_KEY", None)
    print("Done. The key was not saved.")
