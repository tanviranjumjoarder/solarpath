# SolarPath

[![CI](https://github.com/tanviranjumjoarder/solarpath/actions/workflows/ci.yml/badge.svg)](https://github.com/tanviranjumjoarder/solarpath/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Checks a solar installer's papers before they go to FPL, so nothing is missing or contradictory.
A person always makes the final call.**

**Who it is for: installers.** Most homeowners do not know their system's module count, ratings or inverter
output, so the installer prepares the FPL papers for them. SolarPath is intended to be used inside the installer's
office: a coordinator uploads the papers and fixes problems, and a second staff member, the reviewer, accepts the
package. The homeowner, crew and city do not log in.

**Why it saves time:** today a package with a gap is submitted, waits for FPL's decision and comes back. It is
corrected, resubmitted and waits for a new review from the beginning, while the homeowner cannot switch the system on.
SolarPath is designed to find these gaps before submission. This could reduce avoidable review rounds for the
homeowner and repeat work for FPL; the time saved is not yet measured.

![SolarPath in one picture: the problem, what SolarPath checks, what happens when the papers are wrong or right, and how it is built](docs/figures/solarpath_explainer.svg)

![The story: today a missing permit or a wrong sum sends the application back and the homeowner waits; with SolarPath, step by step: the homeowner wants solar, the installer’s office coordinator gathers the papers and uploads them to SolarPath, SolarPath reads every value with its page and checks 14 rules, a fix list handles anything wrong, a reviewer accepts, and the installer’s office coordinator submits to FPL; steps 3 to 7 happen inside SolarPath, steps 1, 2 and 8 outside it](docs/figures/story_flow.png)

## How it works, step by step

1. **Upload.** The coordinator uploads the five papers for one solar job: application, equipment summary, system sheet,
   permit record, handoff notes.
2. **Read.** SolarPath reads every value and remembers the page it came from.
3. **Check.** 14 written rules look for missing papers, wrong sums and values that disagree.
4. **Something wrong? Blocked.** The coordinator gets a fix list in plain words, with the page for each problem,
   and gives each item an owner and a due date.
5. **Fix it.** The coordinator asks the crew, the city or the homeowner. The new paper is checked again automatically.
6. **Everything agrees? A reviewer accepts.** SolarPath seals a report: every value, its page, every rule.
7. **Submit (outside the app).** The coordinator sends the package to FPL through FPL's own process, and FPL
   decides. SolarPath never submits, signs or approves anything.

**AI is optional.** Gemini, Claude or an OpenAI-compatible model can help read unfamiliar layouts. It is off by
default so customer papers stay private, and anything it reads must be printed on the page it cites.

## Try it

**Online, nothing to install:** [![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/tanviranjumjoarder/solarpath?quickstart=1)

The codespace sets everything up, loads six demo projects and starts the app. Which role does what, and a 5-minute
path: [DEMO_ONLINE.md](docs/DEMO_ONLINE.md).

**Demo sign-ins** (synthetic data only): `coordinator1`, `coordinator2`, `reviewer1`, `maintainer1`, `admin1`.
Every demo user's password is `solarpath`, so reviewers can switch roles easily. This shared password is set only by
`make demo-setup`; a normal `make run` creates random passwords, and a real installation must use its own accounts.

**On your own computer:**

```bash
git clone https://github.com/tanviranjumjoarder/solarpath.git && cd solarpath
make setup        # needs Python 3.12 and make; installs pinned dependencies
make demo-setup   # six synthetic demo projects
make demo-run     # open http://127.0.0.1:8000/ui
make check        # lint + all tests
```

Sign in with the demo users above (password `solarpath`; `make demo-logins` lists them). Settings are environment variables listed in
[.env.example](.env.example); `SOLARPATH_AI=on` plus a provider key turns AI on. Windows, ports and every setting:
[full guide](docs/GUIDE.md).

**Data.** Use only the synthetic projects in `data/`. Do not upload real customer papers or commit keys.

## What the tests showed, and why it matters

- **Rules, 366 of 369 values right** on six test projects held back from tuning. Near-perfect on layouts it knows.
- **Google Gemini, 284 of 369**, run live once on the same projects. Most misses were trimmed words such as
  "(fictional)"; 20 numbers came back empty. Less exact than the rules here, which is one reason AI is off by default.
- **But on a real public plan set** Gemini read 7 of 8 values and the rules read none. That is why AI is offered.
- **Safety held with a real model.** No Gemini value pointed to the wrong page, and no project was wrongly marked
  ready, even with a simulated reviewer who accepted everything.
- **425 automated tests pass**, and CI also builds the Docker image and runs the demo inside it.

## Limits

- All test projects are synthetic, from one generator; real installer accuracy is not yet known.
- No Florida installer has used it yet. No production login.

## More

| | |
|---|---|
| Report (Word, cover + 6 pages) | [SolarPath_Final_Report.pdf](docs/report/out/SolarPath_Final_Report.pdf) · [docx](docs/report/out/SolarPath_Final_Report.docx) · [web-style version, 8 pages](docs/report/out/SolarPath_Final_Solution_Design_Report.pdf) |
| 2-minute video | [SolarPath_demo.mp4](https://github.com/tanviranjumjoarder/solarpath/raw/main/docs/demo/SolarPath_demo.mp4) (1 min 59 s, 1080p) · [full 9-minute walkthrough](https://github.com/tanviranjumjoarder/solarpath/raw/main/docs/demo/SolarPath_full_walkthrough.mp4) |
| Presentation | [pptx](docs/presentation/SolarPath_Final_Presentation.pptx) · [pdf](docs/presentation/SolarPath_Final_Presentation.pdf) |
| Setup, configuration, architecture, evidence | [docs/GUIDE.md](docs/GUIDE.md) · [supporting details](docs/report/out/SolarPath_Supporting_Details.pdf) |
| How the AI behaves and fails | [model card](docs/model_card.md) · [live Gemini results](docs/evidence/evaluation_B.md) |

CEN 5035-001 / CEN 4010-001: Software Engineering (CRN 18075), Fall 2026, Dr Fernando Koch · Tanvir Anjum Joarder ·
[Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
