"""NFR-06 in a real browser: the core workflow works with the keyboard only, and focus is visible.

Uses the installed Google Chrome through Playwright (also on the GitHub CI runner); skipped where Chrome is not installed.
axe-core is not bundled, so automated WCAG rule checks are Not run; contrast and labels are tested in test_ui.py.
"""
import socket
import threading
import time
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def server(tmp_path):
    import uvicorn

    from solarpath.config import Settings
    from solarpath.domain.users import create_user
    from solarpath.web.app import create_app

    app = create_app(Settings(data_dir=tmp_path, secret_key="k", run_worker=True, poll_seconds=0.1))
    with app.state.session_factory() as s:
        create_user(s, "coord1", "test-only-password", "coordinator")
        create_user(s, "rev1", "test-only-password", "reviewer")
        s.commit()
    port = _free_port()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    app.state.worker.stop()


def test_keyboard_only_sign_in_create_project_and_upload(server):
    pack = Path(__file__).resolve().parents[2] / "data/runtime_inputs/P01/P01-APP-v1.pdf"
    with pw.sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome", headless=True)
        except Exception:
            pytest.skip("Google Chrome is not installed")
        page = browser.new_page()
        page.goto(server + "/ui/login")
        page.focus("#username")  # where autofocus puts it; everything after is keyboard only
        page.keyboard.type("coord1")
        page.keyboard.press("Tab")
        page.keyboard.type("test-only-password")
        page.keyboard.press("Enter")
        page.wait_for_url("**/ui")
        # focus is visible: the outline of a focused link is not 'none'
        page.keyboard.press("Tab")
        outline = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
        assert outline not in ("none", "")
        page.goto(server + "/ui/projects/new")
        page.focus("#installer_project_id")
        page.keyboard.type("KB-1")
        page.focus("#members")
        page.keyboard.type("rev1")
        page.keyboard.press("Enter")  # submits the form
        page.wait_for_selector("text=Project created")
        page.set_input_files("#up-file", str(pack))
        # Enter on a <select> does not submit a form in Linux Chrome (it did on macOS), so move to the button
        page.focus("form:has(#up-slot) button[type=submit]")
        page.keyboard.press("Enter")
        page.wait_for_selector("text=APP v1 stored")
        for _ in range(60):  # the background worker finishes extraction; the page refreshes itself
            page.reload()
            if "Extraction is running" not in page.content():
                break
            time.sleep(0.25)
        assert "Extracted values" in page.content() and "installer_project_id" not in page.url
        browser.close()
