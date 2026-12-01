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
import re
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import uvicorn  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from sqlalchemy import select  # noqa: E402

from solarpath.config import Settings  # noqa: E402
from solarpath.db import Membership, Project, User  # noqa: E402
from solarpath.demo import load  # noqa: E402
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
        self.page.evaluate("t => { sessionStorage.setItem('demoCaption', t); window.__demoCaption(); }", text)
        time.sleep(self.pause if hold is None else hold)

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


def project_id(app, code: str) -> int:
    with app.state.session_factory() as s:
        return s.scalar(select(Project.id).where(Project.installer_project_id == code))


def run(out: Path, video: bool, pause: float, scale: float = 2) -> None:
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

        # -- 1. Coordinator: the queue ------------------------------------------------------------
        d.go("/ui/login")
        d.caption("SolarPath: evidence review before the final FPL net-metering submission. All data is synthetic.")
        d.shot("sign-in")
        d.login("coordinator1", passwords["coordinator1"])
        d.caption("Coordinator queue: every project's state comes from the RP-1.0 rules, shown as text.")
        d.shot("queue")
        d.detail("queue-table", "main table")

        # -- 2. P05: missing permit record (exception: missing evidence) ---------------------------
        d.go(f"/ui/projects/{pid['P05']}")
        d.caption("DEMO-P05: the permit record (PMT) is missing, so rule R-02 blocks readiness.")
        d.shot("p05-blocked")
        d.scroll_to("#h-flags")
        page.locator("details:has(form[action*='/task']) summary").first.click()
        page.fill("input[id^=ta-]", "Request the permit and inspection record from the city portal")
        page.fill("input[id^=td-]", due)
        d.caption("The coordinator gives the gap an owner and a due date.")
        d.submit("form[action*='/task']")
        d.scroll_to("#h-flags")
        d.caption("Closing the task alone does not close the flag: only the evidence can satisfy R-02.")
        d.submit("form[action*='/done']")
        d.scroll_to("#h-flags")
        d.shot("p05-task-done-flag-open", "section[aria-labelledby=h-flags]")
        d.scroll_to("#h-docs")
        page.select_option("#up-slot", "PMT")
        page.set_input_files("#up-file", str(PACK / "P05" / "P05-PMT-v1.pdf"))
        d.caption("The late permit record arrives. It is validated, hashed, versioned and read.")
        d.submit("form[action$='/upload']")
        time.sleep(1.5)
        d.go(f"/ui/projects/{pid['P05']}")
        d.caption("R-02 now passes because the evidence exists. The 46 new values still need a reviewer.")
        d.shot("p05-permit-arrived")

        # -- 3. P09 and P12: conflicting values (exception: disagreement between documents) -------
        d.go(f"/ui/projects/{pid['P09']}")
        d.scroll_to("#h-flags")
        d.caption("DEMO-P09: two documents give different service addresses. Both sources are kept; no winner.")
        d.shot("p09-address-conflict", "section[aria-labelledby=h-flags]")
        d.go(f"/ui/projects/{pid['P12']}")
        d.scroll_to("#h-flags")
        d.caption("DEMO-P12 (Assignment 2 walkthrough): 22 x 400 W = 8.8 kW, yet 8.00 kW is stated; 20 vs 22 modules.")
        d.shot("p12-count-and-dc-conflict", "section[aria-labelledby=h-flags]")

        # -- 4. Rejected upload (exception: unsafe or invalid input) ------------------------------
        d.scroll_to("#h-docs")
        page.select_option("#up-slot", "CLR")
        page.set_input_files("#up-file", str(bad_pdf))
        d.caption("Exception path: a file that is not a real PDF is rejected with a reason. Nothing is stored.")
        d.submit("form[action$='/upload']")
        d.shot("upload-rejected")
        d.detail("upload-refused", ".msg")
        d.logout()

        # -- 5. Reviewer: source page, review, guarded acceptance (normal path) -------------------
        d.login("reviewer1", passwords["reviewer1"])
        d.go(f"/ui/projects/{pid['P01']}")
        d.caption("Reviewer, DEMO-P01: the guard lists exactly what still prevents acceptance.")
        d.shot("p01-before-review")
        d.detail("p01-guard-reasons", "section[aria-labelledby=h-ready]")
        page.locator("a[href*='&obs=']").first.click()
        page.wait_for_load_state("networkidle")
        d.caption("Every value links to its page. The highlighted span proves the value is literally there.")
        d.shot("source-viewer")
        d.go(f"/ui/projects/{pid['P01']}")
        d.scroll_to("#h-obs")
        d.caption("The reviewer accepts the checked values with a reason. Decisions are appended, never overwritten.")
        d.accept_all_values()
        d.acknowledge_confirmations()
        d.go(f"/ui/projects/{pid['P01']}")
        d.caption("All required values are decided and no blocking flag is open: the project is Eligible.")
        d.shot("p01-eligible")
        page.fill("#accept-reason", "All required values reviewed against source pages; no open blocking flags")
        d.caption("Accepting re-checks every condition inside one database transaction.")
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
        d.caption("DEMO-P15 is reviewed and accepted the same way, before its revision arrives.", hold=1.2)
        d.accept_all_values()
        d.acknowledge_confirmations()
        d.go(f"/ui/projects/{pid['P15']}")
        page.fill("#accept-reason", "Reviewed against the source pages")
        d.submit("form[action$='/accept']")
        d.logout()

        # -- 6. Coordinator: revision after acceptance (exception: evidence changed) --------------
        d.login("coordinator1", passwords["coordinator1"])
        d.go(f"/ui/projects/{pid['P15']}")
        d.scroll_to("#h-docs")
        page.select_option("#up-slot", "EQS")
        page.set_input_files("#up-file", str(PACK / "P15" / "P15-EQS-v2.pdf"))
        page.check("input[name=revision]")
        d.caption("DEMO-P15 was accepted. Now a revised equipment summary arrives as EQS v2.")
        d.submit("form[action$='/upload']")
        time.sleep(1.5)
        d.go(f"/ui/projects/{pid['P15']}")
        d.caption("Readiness becomes Stale, a re-review task opens, and the earlier report keeps its exact bytes.")
        d.shot("p15-stale-after-revision")
        d.detail("p15-stale-readiness", "section[aria-labelledby=h-ready]")
        d.go(f"/ui/projects/{pid['P15']}/audit")
        d.caption("The audit trail records who did what and when, without any document text.")
        d.shot("audit-trail")
        d.logout()

        # -- 7. Administrator: AI off by default --------------------------------------------------
        d.login("admin1", passwords["admin1"])
        d.go("/ui/admin/settings")
        d.caption("AI assistance is off by default. The deterministic reader and manual entry always work.")
        d.shot("admin-settings")
        d.caption("SolarPath never submits, signs or approves anything. People keep every decision.", hold=3)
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
        shutil.copy(video_path, out / "SolarPath_demo.webm")  # convert to MP4 for slides; see docs/demo/README.md
    shutil.rmtree(work, ignore_errors=True)
    print(f"Wrote {len(list(shots.glob('*.png')))} screenshots, the sample report and the P12 trace to {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs" / "demo"))
    ap.add_argument("--no-video", action="store_true")
    ap.add_argument("--pause", type=float, default=2.6, help="seconds each caption stays on screen")
    ap.add_argument("--scale", type=float, default=2, help="screenshot pixel density (2 = sharp in print)")
    a = ap.parse_args()
    run(Path(a.out), not a.no_video, a.pause, a.scale)
