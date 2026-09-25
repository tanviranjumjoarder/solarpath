#!/bin/sh
# Re-run every executed check and store machine-readable results that the report reads.
set -e
cd "$(dirname "$0")/.."
. .venv/bin/activate
python data/generator/gen.py --out data
python tools/gen_models.py
python -m pytest tests/dataset -q --junitxml=docs/evidence/EV-01_02_dataset.xml
python -m pytest tests/registers -q --junitxml=docs/evidence/EV-03_04_05_registers.xml
{
  echo "run_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "python: $(python --version 2>&1)"
  echo "platform: $(uname -sm)"
  echo "plantuml: $(plantuml -version 2>/dev/null | head -1)"
  echo "reportlab: $(python -c 'import reportlab;print(reportlab.Version)')"
  echo "pdfplumber: $(python -c 'import pdfplumber;print(pdfplumber.__version__)')"
} > docs/evidence/environment.txt
cat docs/evidence/environment.txt
