# SolarPath

[![CI](https://github.com/tanviranjumjoarder/solarpath/actions/workflows/ci.yml/badge.svg)](https://github.com/tanviranjumjoarder/solarpath/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Checks a solar installer's papers before they go to FPL, so nothing is missing or contradictory.
A person always makes the final call.**

![SolarPath in one picture: the problem, what SolarPath checks, what happens when the papers are wrong or right, and how it is built](docs/figures/solarpath_explainer.svg)

## How it works, step by step

1. **Upload.** The coordinator uploads the five papers for one solar job: application, equipment summary, system sheet,
   permit record, handoff notes.
2. **Read.** SolarPath reads every value and remembers the page it came from.
3. **Check.** 14 written rules look for missing papers, wrong sums and values that disagree.
4. **Something wrong? Blocked.** The coordinator gets a fix list in plain words, with the page for each problem,
   and gives each item an owner and a due date.
5. **Fix it.** The coordinator asks the crew, the city or the homeowner. The new paper is checked again automatically.
6. **Everything agrees? A reviewer accepts.** SolarPath seals a report: every value, its page, every rule.
7. **Submit.** The coordinator sends the package to FPL. SolarPath never submits, signs or approves anything.

**AI is optional.** Gemini, Claude or an OpenAI-compatible model can help read unfamiliar layouts. It is off by
default so customer papers stay private, and anything it reads must be printed on the page it cites.

## Try it

```bash
make setup        # Python 3.12; installs pinned dependencies
make demo-setup   # six synthetic demo projects
make demo-run     # open http://127.0.0.1:8000/ui
make check        # lint + all tests
```

Sign-in names and passwords are in `var/demo/demo_users.txt`. Settings are environment variables listed in
[.env.example](.env.example); `SOLARPATH_AI=on` plus a provider key turns AI on. Windows, ports and every setting:
[full guide](docs/GUIDE.md).

## What the tests showed

- 366 of 369 values read correctly on six held-out test projects. No project was wrongly marked ready.
- Google Gemini, run live once: 284 of 369 values, none pointing to the wrong page.
- 421 automated tests pass. All test projects are synthetic.

## More

| | |
|---|---|
| Report (6 pages) | [SolarPath_Final_Solution_Design_Report.pdf](docs/report/out/SolarPath_Final_Solution_Design_Report.pdf) |
| 2-minute video | [SolarPath_demo.mp4](docs/demo/SolarPath_demo.mp4) (1 min 57 s) · [full 9-minute walkthrough](docs/demo/SolarPath_full_walkthrough.mp4) |
| Presentation | [pptx](docs/presentation/SolarPath_Final_Presentation.pptx) · [pdf](docs/presentation/SolarPath_Final_Presentation.pdf) |
| Setup, configuration, architecture, evidence | [docs/GUIDE.md](docs/GUIDE.md) · [supporting details](docs/report/out/SolarPath_Supporting_Details.pdf) |
| How the AI behaves and fails | [model card](docs/model_card.md) · [live Gemini results](docs/evidence/evaluation_B.md) |

CEN 4010 Principles of Software Engineering, Fall 2026, Dr Fernando Koch · Tanvir Anjum Joarder ·
[Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
