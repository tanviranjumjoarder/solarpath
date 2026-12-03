# Try SolarPath online (GitHub Codespaces)

All data in this demo is synthetic. SolarPath never submits anything to FPL.

## Start it

1. Open the repository on GitHub and click **Open in GitHub Codespaces** in the README (or **Code → Codespaces →
   Create codespace on main**). You need a GitHub account; GitHub's free monthly allowance covers this demo.
2. Wait about 2 to 3 minutes. The codespace installs the app, loads six demo projects and starts SolarPath in the
   background. If VS Code asks **"Do you trust the authors of the files in this folder?"**, either answer is fine; you
   need **Trust Folder & Continue** only to use the terminal.
3. Open the **Ports** tab (next to Terminal), find port 8000 ("SolarPath demo") and click the globe icon. A browser tab
   may also open by itself.
4. Sign in with any user below. **The password for every demo user is `solarpath`.**

If port 8000 is missing or the page does not load, open a terminal and run `make demo-start`, wait ten seconds and try
again. The log is in `/tmp/solarpath.log`.

The shared password exists only to make reviewing easy. It applies to the synthetic demo set up by `make demo-setup`;
a normal `make run` creates random passwords, and a real installation would use its own accounts.

## Who to sign in as

| Sign-in (password `solarpath`) | Role | What this person can do |
|---|---|---|
| `coordinator1` | Coordinator (installer staff) | Upload papers, see flags, give each problem an owner and a due date, record the FPL milestone. Cannot accept a package. |
| `coordinator2` | Coordinator | A second coordinator with no demo projects, to show that people see only their own projects. |
| `reviewer1` | Reviewer (a second installer staff member) | Check each value against its page, decide values, acknowledge flags and accept readiness. |
| `maintainer1` | Rule maintainer | Propose rule-pack changes. Cannot activate them. |
| `admin1` | Administrator | Settings (AI is off) and activating a reviewed rule pack. |

Sign out (top right) before switching to another person.

## What to try (about 5 minutes)

| Who | Where | What you should see |
|---|---|---|
| coordinator1 | The queue | Six projects; each state comes from the rules. |
| coordinator1 | DEMO-P05 | Blocked: the permit record is missing (rule R-02). Add a task with an owner and a due date. |
| coordinator1 | DEMO-P09, DEMO-P12 | Conflicts kept with both sources: two addresses (P09); 22 × 400 W = 8.8 kW against 8.00 kW, and 20 vs 22 modules (P12). |
| coordinator1 | DEMO-P01 | Try to accept: there is no way to, because only a reviewer accepts. |
| reviewer1 | DEMO-P01 | Click a value's page link: the value is highlighted on its page. Accept the values with a reason, then accept readiness. |
| reviewer1 | DEMO-P01 → Reports | The sealed internal report; FPL status stays "Unknown". |
| coordinator1 | DEMO-P05 | Optional: upload `data/runtime_inputs/P05/P05-PMT-v1.pdf` to slot PMT and watch R-02 pass. In a codespace, first download the file: right-click it in the Explorer and choose **Download**. |
| admin1 | Settings | AI is off; the rule-based reader works without any key. |

The full script, with what to say at each step, is in [demo_script.md](demo_script.md). The same walkthrough is
recorded in [SolarPath_full_walkthrough.mp4](https://github.com/tanviranjumjoarder/solarpath/raw/main/docs/demo/SolarPath_full_walkthrough.mp4).

## Notes

- The app listens only inside the codespace (127.0.0.1). GitHub forwards port 8000 privately to your browser, so
  nobody else can reach it unless you change the port's visibility.
- Your progress is kept while the codespace exists. Delete the codespace from github.com/codespaces when you are
  done.
- To run it on your own computer instead, follow "Try it" in the [README](../README.md).
