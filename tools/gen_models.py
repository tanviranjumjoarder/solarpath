#!/usr/bin/env python3
"""Generate the data-bound diagrams OBJ-01 and COM-01 from the P12 oracle and manifest.

Binding these snapshots to the generated data keeps the object diagram, the
communication diagram and the synthetic documents consistent by construction.
"""
import csv
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"


def main() -> None:
    o = json.loads((ROOT / "data/oracle/P12.json").read_text())
    man = {r["doc_id"]: r for r in csv.DictReader((ROOT / "data/manifest.csv").open())}
    g = o["gold_record"]
    eqs = o["documents"]["P12-EQS-v1"]["fields"]
    sld = o["documents"]["P12-SLD-v1"]["fields"]
    n_eqs, n_sld = eqs["module_count"]["normalized"], sld["module_count"]["normalized"]
    w = int(g["module_w"])
    dc_calc_sld = Decimal(n_sld * w) / 1000
    stated = sld["dc_kw_stated"]["raw"]
    def h(d):
        return man[d]["sha256"][:12]
    obj = f"""@startuml OBJ-01
!include theme.puml
!pragma layout smetana
title OBJ-01  Object snapshot: project P12 after extraction, before review (values from the synthetic pack)
left to right direction
object "p12 : Project" as P {{
  projectId = "{g['project_id']}"
  state = Blocked
  checkpoint = "CP-FINAL"
}}
object "ctx : ProjectContext" as C {{
  jurisdiction = "{g['jurisdiction']}"
  utility = "FPL"
  storage = false
}}
object "eqsV1 : DocumentVersion" as E {{
  documentId = "P12-EQS"
  versionNo = 1
  sha256 = "{h('P12-EQS-v1')}..."
}}
object "sldV1 : DocumentVersion" as S {{
  documentId = "P12-SLD"
  versionNo = 1
  sha256 = "{h('P12-SLD-v1')}..."
}}
object "o1 : Observation" as O1 {{
  field = "module_count"
  rawText = "{eqs['module_count']['raw']}"
  normalized = {n_eqs}
  valueStatus = Present
  reviewStatus = Unreviewed
  page = 1
}}
object "o2 : Observation" as O2 {{
  field = "module_count"
  rawText = "{sld['module_count']['raw']}"
  normalized = {n_sld}
  valueStatus = Present
  reviewStatus = Unreviewed
  page = 1
}}
object "o3 : Observation" as O3 {{
  field = "dc_kw_stated"
  rawText = "{stated}"
  normalized = {sld['dc_kw_stated']['normalized']}
  valueStatus = Present
  page = 1
}}
object "r11 : Rule" as R11 {{
  ruleId = "R-11"
  kind = design
  severity = Blocking
}}
object "r04 : Rule" as R04 {{
  ruleId = "R-04"
  kind = design
  severity = Blocking
}}
object "f1 : Flag" as F1 <<exception>> {{
  field = "module_count"
  state = Open
  detail = "{n_eqs} (EQS) vs {n_sld} (SLD)"
}}
object "f2 : Flag" as F2 <<exception>> {{
  field = "dc_kw_stated"
  state = Open
  detail = "{n_sld} x {w} W = {dc_calc_sld} kW, stated {stated}"
}}
object "t1 : Task" as T1 {{
  nextAction = "Confirm installed module count"
  owner = "Field crew lead"
  state = Open
}}
object "rp : RulePack" as RP {{
  version = "RP-1.0"
  status = Active
}}
P *-- C
P *-- E
P *-- S
E --> O1 : produced
S --> O2 : produced
S --> O3 : produced
F1 --> O1 : cites
F1 --> O2 : cites
F2 --> O2 : cites
F2 --> O3 : cites
F1 --> R11 : raisedBy
F2 --> R04 : raisedBy
RP *-- R11
RP *-- R04
F1 -- T1
note bottom of F1
  No winner is chosen: both observations and
  their pages stay visible until the reviewer
  decides with a source (FR-13, FR-14).
end note
@enduml
"""
    com = f"""@startuml COM-01
!include theme.puml
!pragma layout smetana
title COM-01  Communication diagram: raising and resolving the P12 module-count conflict
note as N
  Communication diagram drawn with PlantUML object notation.
  Links carry numbered messages; numbering gives the order.
end note
object ":Workflow Orchestrator" as WO
object ":GenAI Extraction Service" as GX <<ai>>
object ":Validation" as VAL
object ":Rule Engine" as RE
object ":Task + Queue Service" as TQ
object ":Review Service" as RV <<human>>
object ":Readiness Guard" as RG <<guard>>
WO --> GX : "1: extract(P12-EQS-v1)\\n2: extract(P12-SLD-v1)"
WO --> VAL : "3: validate(candidates)\\n4: literalSupport(page 1)"
WO --> RE : "5: evaluate(P12)"
RE --> TQ : "6: flag R-11 ({n_eqs} vs {n_sld})\\n7: flag R-04 ({dc_calc_sld} kW vs {stated})"
TQ --> TQ : "8: assign(Field crew lead, due date)"
RV --> RE : "9: upload P12-SLD-v2 ({n_eqs} modules)\\n10: decide(o2, Corrected, source=SLD-v2 p.1)\\n11: re-evaluate"
RE --> TQ : "12: close flags when rules pass"
RV --> RG : "13: acceptReadiness(expected versions)"
@enduml
"""
    (MODELS / "OBJ-01_p12_snapshot.puml").write_text(obj)
    (MODELS / "COM-01_p12_conflict.puml").write_text(com)
    print("OBJ-01, COM-01 written")


if __name__ == "__main__":
    main()
