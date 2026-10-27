# Increment retrospectives (Scrum-inspired, one author)

## Increment A (27 Oct 2026)
- Went well: writing the 44 tests first exposed the CLR slot and a project-state bug before anything was demoed. The route-matrix test (QT-02) failed when I added the jobs route without covering it, which is what it is for.
- Went badly: while restoring the repo I overwrote 17 baseline-2.1 working files with the committed baseline-2.2 versions without first making the backup I intended (the backup command failed silently). The old content is still in `superseded/v2.1_SolarPath_Supporting_Package_FINAL.zip` and `solarpath 2/`. Rule for next time: check every backup step before the destructive one.
- Known gaps (Medium): no login rate limit; blob is written before the DB commit (an orphan file is possible if the commit fails); upload race is mapped to HTTP 409 but not race-tested; HTML screens are not built (JSON API only).
