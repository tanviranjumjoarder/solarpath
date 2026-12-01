#!/bin/sh
# Download the public real-format documents used by tools/evaluate_realformat.py into realformat_cache/ (git-ignored).
# They are published by their owners; they are read for testing only and never committed or redistributed.
set -e
cd "$(dirname "$0")/.."
UA="Mozilla/5.0"
get(){ mkdir -p "realformat_cache/$1"; curl -sSL -A "$UA" --max-time 120 -o "realformat_cache/$1/$2" "$3"; }
get RF1 unbound_plan_set.pdf "https://resources.unboundsolar.com/hubfs/Permit%20Plan/unbound-solar-permit-plan-example,%202021-05-17.pdf"
get RF2 seattle_one_line.pdf "https://www.seattle.gov/documents/departments/citylight/solar_one_line_example.pdf"
get RF3 fpl_tier1_agreement.pdf "https://www.fpl.com/content/dam/fplgp/us/en/clean-energy/net-metering/pdfs/net-metering-tier1.pdf"
shasum -a 256 realformat_cache/*/*.pdf
echo "Hashes that differ from data/realformat/labels.json mean the published file changed; re-label before comparing."
