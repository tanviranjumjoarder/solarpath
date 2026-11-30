# Recorded demonstration

- `SolarPath_demo.mp4`: the captioned walkthrough (1 min 51 s), recorded by `tools/record_demo.py` in headless Chrome
  against a fresh throwaway workspace. It covers the normal path (DEMO-P01) and the exception paths (DEMO-P05 missing
  evidence, DEMO-P09 and DEMO-P12 conflicts, a rejected upload, DEMO-P15 change after acceptance).
- `screens/`: one screenshot per step, without captions. The final report's figures come from these.
- `sample_internal_report_DEMO-P01.pdf`: the internal report the reviewer exported during the recording.
- `trace_DEMO-P12.md`: the read-only readiness trace for the Assignment 2 walkthrough project.

All data is synthetic. The recorder writes a WebM file; it was converted to MP4 (H.264) so it plays in PowerPoint and
QuickTime, for example with `ffmpeg -i SolarPath_demo.webm -c:v libx264 -pix_fmt yuv420p -crf 30 SolarPath_demo.mp4`.
