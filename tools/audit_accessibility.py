import json
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from solarpath.__main__ import seed
from solarpath.config import Settings
from solarpath.demo import load
from solarpath.web.app import create_app

root = Path.cwd()
out = root / "docs/evidence"
shots = out / "screenshots"
shots.mkdir(exist_ok=True)
settings = Settings(
    data_dir=Path(tempfile.mkdtemp(prefix="solarpath-final-a11y-")), secret_key="local-audit-only", run_worker=False
)
seed(settings)
load(settings)
passwords = {
    line.split(" ")[0]: line.split(": ", 1)[1]
    for line in (settings.data_dir / "demo_users.txt").read_text().splitlines()
}
app = create_app(settings)
sock = socket.socket()
sock.bind(("127.0.0.1", 0))
port = sock.getsockname()[1]
sock.close()
server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
thread = threading.Thread(target=server.run, daemon=True)
thread.start()
for _ in range(100):
    if server.started:
        break
    time.sleep(0.05)
base = f"http://127.0.0.1:{port}"
results = []
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for role, paths in [
            ("anonymous", ["/ui/login"]),
            ("coordinator1", ["/ui", "/ui/projects/new", "/ui/projects/1", "/ui/projects/2", "/ui/projects/3"]),
            ("reviewer1", ["/ui/projects/1"]),
            ("maintainer1", ["/ui/admin/rulepacks"]),
            ("admin1", ["/ui/admin/settings"]),
        ]:
            ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
            page = ctx.new_page()
            if role != "anonymous":
                page.goto(base + "/ui/login")
                page.locator("#username").fill(role)
                page.locator("#password").fill(passwords[role])
                page.locator("button[type=submit]").click()
                page.wait_for_url(lambda u: "/login" not in u)
            for path in paths:
                page.goto(base + path)
                page.add_script_tag(path=sys.argv[1])
                result = page.evaluate(
                    "async () => await axe.run(document, "
                    "{runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21aa']}})"
                )
                results.append(
                    {
                        "role": role,
                        "path": path,
                        "violations": [
                            {
                                "id": v["id"],
                                "impact": v["impact"],
                                "description": v["description"],
                                "nodes": [
                                    {
                                        "html": n["html"],
                                        "target": n["target"],
                                        "failureSummary": n.get("failureSummary"),
                                    }
                                    for n in v["nodes"]
                                ],
                            }
                            for v in result["violations"]
                        ],
                        "passes": len(result["passes"]),
                        "incomplete": len(result["incomplete"]),
                    }
                )
                if (role, path) in [
                    ("coordinator1", "/ui"),
                    ("coordinator1", "/ui/projects/2"),
                    ("reviewer1", "/ui/projects/1"),
                ]:
                    page.screenshot(
                        path=str(shots / (role + "-" + path.strip("/").replace("/", "-") + ".png")), full_page=False
                    )
            ctx.close()
        browser.close()
finally:
    server.should_exit = True
    thread.join(5)
(out / "final_accessibility.json").write_text(
    json.dumps(
        {
            "engine": "axe-core 4.10.3",
            "scope": "9 rendered pages, desktop Chrome, WCAG 2 A/AA and 2.1 AA rules; automated audit only",
            "results": results,
        },
        indent=2,
    )
)
print([(x["role"], x["path"], len(x["violations"])) for x in results])
