#!/bin/sh
# Re-download the public sources used by RP-1.0 into sources_cache/ (git-ignored) and convert them to Markdown.
set -e
cd "$(dirname "$0")/.."
mkdir -p sources_cache/md && cd sources_cache
UA="Mozilla/5.0"
get(){ curl -sSL -A "$UA" --max-time 60 -o "$1" "$2"; }
get W01_fpl_netmetering.html "https://www.fpl.com/netmetering.html"
get W02_fpl_guidelines.html "https://www.fpl.com/clean-energy/net-metering/guidelines.html"
get W03_fpl_tier1.pdf "https://www.fpl.com/content/dam/fplgp/us/en/clean-energy/net-metering/pdfs/net-metering-tier1.pdf"
get W04_boca_solar_checklist.pdf "https://www.myboca.us/DocumentCenter/View/22473/Solar-Thermal---Photovoltaic-Checklist"
get W05_boca_pv_checklist.pdf "https://www.myboca.us/DocumentCenter/View/252/Photovoltaic-PDF-"
get W06_boca_permit_forms.html "https://www.myboca.us/245/Permit-Application-Forms"
get W07_doe_solarapp.html "https://www.energy.gov/cmei/systems/streamlining-solar-permitting-solarapp"
get W08_fac_25-6.065_text.doc "https://www.flrules.org/gateway/readFile.asp?sid=0&tid=5455200&type=1&file=25-6.065.doc"
for f in W01_fpl_netmetering W02_fpl_guidelines W06_boca_permit_forms W07_doe_solarapp; do markitdown $f.html > md/$f.md; done
for f in W03_fpl_tier1 W04_boca_solar_checklist W05_boca_pv_checklist; do markitdown $f.pdf > md/$f.md; done
markitdown W08_fac_25-6.065_text.doc > md/W08_rule_text.md
shasum -a 256 W0*
echo "Note: live pages change; hash mismatches against registers/source_register.yaml mean the source changed and RP-1.0 needs re-review."
