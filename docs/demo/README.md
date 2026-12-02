# Recorded demonstration

- `SolarPath_demo.mp4`: the explainer (1 min 59 s, 1920×1080, 30 fps), drawn frame by frame by
  `tools/build_explainer_video.py` from the one-picture
  summary in `docs/figures/`. It shows the problem, what SolarPath checks, both outcomes (Blocked with a fix list,
  Ready with a sealed report), the architecture, then the real fix list, an AI explanation draft, a source page, the
  sealed report and two results cards that say what each number means; numbers are read from `docs/evidence/`.
- `SolarPath_full_walkthrough.mp4`: the captioned walkthrough (8 min 46 s), recorded by `tools/record_demo.py --ai` in headless
  Chrome against a fresh throwaway workspace on 1 December 2026. Chapter cards explain each part; captions stay up long
  enough to read. It covers the normal path (DEMO-P01), the exception paths (DEMO-P05 missing evidence, DEMO-P09 and
  DEMO-P12 conflicts, a rejected upload, DEMO-P15 change after acceptance) and a live AI chapter: Google Gemini
  (`gemini-3.5-flash-lite`) reads an equipment summary into a new project (13 values, all Unreviewed, each cited to its
  page) and drafts an explanation of the P12 kW flag. It ends with the measured results, read from `docs/evidence/`.
- `screens/ai-*.png`: stills from the live Gemini chapter (settings on, Gemini's values, source check, AI draft).
- `screens/`: one screenshot per step, without captions. The final report's figures come from these.
- `sample_internal_report_DEMO-P01.pdf`: the internal report the reviewer exported during the recording.
- `trace_DEMO-P12.md`: the read-only readiness trace for the Assignment 2 walkthrough project.

All data is synthetic. With `--ffmpeg PATH` the recorder converts its WebM file to MP4 (H.264) so it plays in PowerPoint
and QuickTime. `--ai` reads the Gemini key from the clipboard, checks it, and never writes it anywhere. The numbered
screenshots used as report figures come from the earlier recording and were not replaced.
