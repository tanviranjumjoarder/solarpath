from pathlib import Path
import csv,json,xml.etree.ElementTree as ET
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph,Table,TableStyle
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/report/out/SolarPath_Final_Solution_Design_Report.pdf'
OUT.parent.mkdir(parents=True,exist_ok=True)
c=canvas.Canvas(str(OUT),pagesize=(612,792));c.setTitle('SolarPath - Final Solution Design Report');c.setAuthor('Tanvir Anjum Joarder')
INK='#172D2A';GREEN='#17614F';MUTED='#53635F';PALE='#EDF5F1';LINE='#D7E3DC'
styles={k:ParagraphStyle(k,fontName='Helvetica',fontSize=size,leading=lead,textColor=HexColor(INK)) for k,size,lead in [('body',10,14),('small',8.3,11),('table',8,10.5)]}
y=0;page=0

def para(text,kind='body',gap=9,x=48,width=516):
 global y
 p=Paragraph(text,styles[kind]);_,h=p.wrap(width,700);p.drawOn(c,x,y-h);y-=h+gap

def heading(text):
 global y
 c.setFillColor(HexColor(GREEN));c.setFont('Helvetica-Bold',13);c.drawString(48,y-14,text);y-=27

def start(title,sub):
 global y,page
 page+=1;c.setFillColor(HexColor(GREEN));c.rect(0,780,612,12,fill=1,stroke=0)
 c.setFillColor(HexColor(INK));c.setFont('Helvetica-Bold',10);c.drawString(48,761,'Tanvir Anjum Joarder');c.setFont('Helvetica',9);c.drawRightString(564,761,'Z23981706')
 c.setFillColor(HexColor(MUTED));c.setFont('Helvetica',9);c.drawString(48,745,'Software Engineering | CEN5035 / CEN4010 | Fall 2026')
 c.setFillColor(HexColor(GREEN));c.setFont('Helvetica-Bold',8);c.drawString(48,723,'SOLARPATH / FINAL SOLUTION DESIGN REPORT')
 c.setFillColor(HexColor(INK));c.setFont('Helvetica-Bold',23);c.drawString(48,695,title)
 c.setFillColor(HexColor(MUTED));c.setFont('Helvetica',9);c.drawString(48,676,sub)
 c.setStrokeColor(HexColor(LINE));c.line(48,662,564,662);c.line(48,42,564,42)
 c.setFont('Helvetica',8);c.drawString(48,27,'Local educational prototype | Synthetic demonstration data');c.drawRightString(564,27,f'{page} / 12');y=645

def end():
 assert y>=52,(page,y)
 c.showPage()

def table(rows,widths):
 global y
 data=[[Paragraph(str(v),styles['table']) for v in row] for row in rows]
 t=Table(data,colWidths=widths,hAlign='LEFT');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),HexColor(PALE)),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,0),1,HexColor(GREEN)),('LINEBELOW',(0,1),(-1,-1),.4,HexColor(LINE)),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]));_,h=t.wrap(516,700);t.drawOn(c,48,y-h);y-=h+13

def box(x,top,w,h,title,detail):
 c.setFillColor(HexColor(PALE));c.setStrokeColor(HexColor(LINE));c.roundRect(x,top-h,w,h,7,fill=1,stroke=1)
 p=Paragraph('<b>'+title+'</b><br/>'+detail,styles['body']);_,ph=p.wrap(w-22,h);p.drawOn(c,x+11,top-12-ph)

def arrow(x1,y1,x2,y2):
 import math
 c.setStrokeColor(HexColor(GREEN));c.setFillColor(HexColor(GREEN));c.setLineWidth(1.2);c.line(x1,y1,x2,y2);a=math.atan2(y2-y1,x2-x1);p=c.beginPath();p.moveTo(x2,y2);p.lineTo(x2-6*math.cos(a-.5),y2-6*math.sin(a-.5));p.lineTo(x2-6*math.cos(a+.5),y2-6*math.sin(a+.5));p.close();c.drawPath(p,fill=1,stroke=0)

start('SolarPath','Evidence Readiness Review for Residential Solar Interconnection')
heading('What the project delivers')
para('SolarPath is a working local web application for reviewing a solar project document package before an external submission. It helps a coordinator collect evidence, find missing or inconsistent details, assign follow-up work and obtain a human review. The output is an internal report tied to the exact document versions and decisions used.')
para('The demonstrated scope is the existing RP-1.0 baseline for a residential rooftop PV scenario in Boca Raton and the FPL context. A deterministic reader supports the local demo. Optional AI adapters can propose candidates and explanations, but their provider controls have been exercised with a fake client only. Reviewers retain authority over acceptance.')
heading('Submission contents')
table([['Deliverable','Where to find it'],['Running prototype','src/solarpath/, tests/, synthetic data/ and README.md'],['Design and traceability','This report, models/, registers/ and docs/traceability.csv'],['Presentation and demonstration','docs/presentation/ and docs/demo_script.md'],['Verification and development record','docs/evidence/, decisions, change log and AI interaction log']],[160,356])
heading('Implementation status')
para('The bounded local workflow is implemented and tested. This final report separates executed checks from historical evidence and future improvements. It also reconciles the proposed changes in the corrected Assignment 2 appendix with the implemented baseline; those proposals are not silently treated as completed features.')
para('<b>Repository:</b> <link href="https://github.com/tanviranjumjoarder/solarpath">https://github.com/tanviranjumjoarder/solarpath</link><br/><b>Local access:</b> http://127.0.0.1:8000/ui<br/><b>Start:</b> make setup, make demo-setup, make demo-run',gap=0)
end()

start('Problem, people and scope','A focused workflow with a clear decision boundary')
heading('The task SolarPath supports')
para('A coordinator compares several documents for the same project. A missing permit record, a different service address or revised equipment details can leave the package incomplete. SolarPath organizes the evidence and makes unresolved items visible before the reviewer accepts internal readiness. Reduced review time is a project goal, not a measured result.')
table([['Person','Need and responsibility'],['Coordinator','Create projects, upload documents, resolve missing evidence, assign tasks and record sourced external milestones.'],['Reviewer','Inspect source pages, review candidate values, acknowledge interpretation questions and decide internal readiness.'],['Rule maintainer / administrator','Propose and independently activate rule packs. The administrator also manages settings, deletion and backup guidance.'],['Instructor / future user','Reproduce the demo, inspect the evidence and understand the limitations.']],[150,366])
heading('Inside the prototype')
para('Five main evidence slots are APP (application), EQS (equipment), SLD (system information), PMT (permit/inspection) and HND (handoff notes). CLR supports clarification correspondence. The application retains document versions, candidate values, review decisions, findings, tasks, reports and audit events.')
heading('Outside the prototype')
para('SolarPath does not submit applications, sign forms, collect payments, certify engineering work or grant city/FPL approval. Storage systems and other utility contexts are outside the chosen baseline. Internal readiness leaves external status fields separate.')
para('Stakeholder demand in the earlier baseline rests on an author-reported discovery call and the documented scenario. This submission does not claim an independent user trial or attach private correspondence.',kind='small')
end()

short=['Project context and members','Project/role access checks','Safe PDF intake','Immutable document metadata','Project-scoped duplicate detection','Append-only document revisions','Schema-checked candidates','Literal page/span support','Explicit unknown value states','Power units and calculations','Context and active rule selection','Missing/failed rule findings','Cross-document conflicts','Human review with reasons','Re-check findings after changes','Owned tasks and escalation','Atomic readiness guard','Immutable internal report','Stale after relevant changes','Bounded jobs and recovery','Content-free audit trail','Separate external milestones','Independent rule activation','Authorized project queue','Reviewed explanation drafts']
rows=list(csv.DictReader((ROOT/'docs/traceability.csv').open()))
for startidx,endidx,title in [(0,13,'Requirements: evidence intake'),(13,25,'Requirements: review and output')]:
 start(title,'Every functional requirement maps to implementation and executable verification')
 para('These rows describe the implemented RP-1.0 baseline. The full requirement text and exact file paths are in docs/traceability.csv and registers/requirements.yaml.',kind='small')
 t=[['ID / capability','Domain module','Verification in tests/app/']]
 for i in range(startidx,endidx):
  row=rows[i];t.append([row['Requirement']+'<br/>'+short[i],Path(row['Implementation']).name,Path(row['Verification']).name])
 table(t,[235,115,166])
 para('The test mapping identifies the relevant test module; the fresh JUnit report records executed cases. Passing tests support this bounded implementation, not universal regulatory correctness.',kind='small')
 end()

start('Architecture and interfaces','A modular local application with human review at the boundary')
box(48,640,516,55,'People and interfaces','Browser workspace and JSON API use the same domain services.')
box(48,557,516,65,'Domain services and job worker','Authorization, document intake, rules, tasks, review guard, reports and audit.')
arrow(306,585,306,557)
box(48,460,245,75,'Evidence storage','SQLite records and immutable PDF files under the configured data directory.')
box(319,460,245,75,'Document processing','Deterministic reader by default. Optional provider adapters propose candidates.')
arrow(170,492,170,460);arrow(440,492,440,460)
y=365
heading('Why this architecture fits')
para('The project follows Document Intelligence with Case and Workflow elements: documents become candidate facts, human decisions and an accountable report. A modular monolith keeps deployment manageable for a one-machine course prototype. SQLite serializes write transactions, trading throughput for simpler consistency.')
para('Web handlers enforce session and request concerns and call domain services. A layer test prevents domain imports of web or provider adapters. The domain directly imports mapped database models; this is the declared DV-01 deviation from the earlier package diagram, not a hidden dependency.')
heading('Interface behavior')
para('The API exposes projects, documents, observations, decisions, tasks, readiness, reports and rule packs. Authentication and project membership checks precede protected access. Invalid uploads/forms return errors; stale expected versions refuse acceptance. UI forms retain user entries where supported and show a next action.')
para('Implementation: web/app.py, web/ui.py, domain/ and db.py. Decisions: ADR-01 to ADR-09 in docs/decisions.md.',kind='small')
end()

start('The review workflow','The system shows the evidence; the reviewer decides')
items=[('1. Collect','Create context and upload PDFs.'),('2. Extract','Read candidates with page references.'),('3. Check','Find missing evidence and conflicts.'),('4. Resolve','Review sources and assign follow-up.'),('5. Accept','Guard re-checks versions and blockers.'),('6. Preserve','Save a report and re-review revisions.')]
for i,(title,detail) in enumerate(items):
 pos=[0,1,3,2,4,5][i];x=48+(pos%2)*270;t=640-(pos//2)*95;box(x,t,246,70,title,detail)
arrow(294,605,318,605);arrow(441,570,441,545);arrow(318,510,294,510);arrow(171,475,171,450);arrow(294,415,318,415)
y=350
heading('Normal path')
para('For a complete synthetic package, the reviewer follows the source links, reviews required observations and requests acceptance. The guard checks the current document set and rule pack in the same transaction. The report records the reviewer, evidence, limitations and external statuses separately.')
heading('Exception paths')
para('<b>Missing or conflicting evidence:</b> the package stays blocked or under review. A task records the next action; closing it alone does not clear a finding.<br/><b>Unsupported candidate:</b> retain it for inspection but exclude it from accepted rule facts.<br/><b>Interrupted extraction:</b> recover the existing job or offer manual review after bounded failure.<br/><b>Later revision:</b> mark readiness stale, retain old report bytes and create re-review work.')
para('The baseline permits acknowledged NeedsConfirmation interpretation items in an internal report. This is a scoped design choice and differs from the proposed RP-1.1 mandatory-check treatment.',kind='small')
end()

start('Information and change history','Keep original evidence separate from later interpretation')
box(48,640,246,70,'Project and members','Context and permitted roles define the case boundary.')
box(318,640,246,70,'DocumentVersion','Hash, slot, version and supersedes link identify immutable bytes.')
arrow(294,605,318,605)
box(318,540,246,75,'Observation and decisions','Candidates retain source pages. Review decisions append reasons and corrections.')
box(48,540,246,75,'Flag and follow-up','Findings link to rules and sources. Tasks track work. FlagAck records acknowledgement.')
arrow(441,570,441,540);arrow(318,502,294,502)
box(48,435,516,65,'ReadinessDecision, ReportSnapshot and ExplanationDraft','The guard records a decision. The report freezes its evidence. An explanation enters the report only after approval.')
arrow(171,465,171,435)
y=348
heading('Version and transaction rules')
para('Stored document bytes never change. A revision adds a new version and preserves prior reviews. A later extraction cannot overwrite an existing human decision. SQLite BEGIN IMMEDIATE transactions serialize writes, including competing readiness requests. Tests exercise the two-reviewer race and byte-identical historical reports.')
heading('Model alignment completed')
para('CLS-02 now includes ExplanationDraft and FlagAck with their links to flags and projects. Its PlantUML source and SVG/PNG exports were regenerated for this submission. The source model is conceptual; the database code remains the exact persistence schema.')
para('Detailed models: models/CLS-01_domain.puml, models/CLS-02_domain_coordination.puml, SM-01 project readiness and SM-02 extraction jobs. The diagram register explains the question and requirements behind each figure.',kind='small')
end()

start('AI assistance and control','Candidate outputs remain subject to deterministic and human checks')
heading('Optional AI inside the application')
table([['Capability','Input and control','Demonstrated status'],['Candidate extraction','One document, allowed fields, schema and literal-support checks; every candidate starts unreviewed.','Fake-provider tests; no live accuracy claim.'],['Slot suggestion','Document text treated as untrusted. A suggestion cannot grant readiness.','Fake-provider tests and deterministic fallback.'],['Flag explanation','Rule text and cited values only; reject unsupported additions and require reviewer approval.','Template path and fake-provider tests.']],[120,250,146])
para('AI is off by default and requires both the explicit switch and provider credential. Calls have bounded retries, a recorded provenance row and a budget mechanism. Unknown configured prices prevent calls. The bundled provider model names, SDK request shape and historical price assumptions require verification before any live deployment.')
heading('AI-assisted development')
para('AI assistants helped propose implementation slices, tests, diagrams and documentation. The project records material interactions, rejected alternatives and bug fixes. Examples include rejecting an over-expanded class-model draft, retaining the bounded domain model, and adding a boundary regression after a planted fault escaped earlier tests.')
heading('Human authority and data')
para('The reviewer decides whether evidence is acceptable. A different administrator activates a proposed rule pack. Neither an AI draft nor a closed task can replace those decisions. Bundled inputs are synthetic; credentials and local database contents are excluded from the ZIP.')
para('Evidence: tests/app/test_agents.py, tests/app/test_evolution.py, docs/ai_log.md, docs/ai_interactions.md and docs/ai_class_model_draft.md.',kind='small')
end()

start('Verification and observed results','Fresh execution is separated from earlier evaluation evidence')
j=ET.parse(ROOT/'docs/evidence/final_junit.xml').getroot();suites=list(j.iter('testsuite'));total=sum(int(x.get('tests','0')) for x in suites);skips=sum(int(x.get('skipped','0')) for x in suites);errors=sum(int(x.get('errors','0'))+int(x.get('failures','0')) for x in suites);passed=total-skips-errors
assert errors==0,(passed,skips,errors)
log=(ROOT/'docs/evidence/final_check.log').read_text();import re
coverage=re.search(r'Total coverage: ([\d.]+)%',log).group(1)
a=json.loads((ROOT/'docs/evidence/final_accessibility.json').read_text());viol=sum(len(x['violations']) for x in a['results'])
table([['Check','Result','Interpretation'],['Fresh dependency installation','Succeeded in a new Python 3.12 environment','The supplied requirements installed without reusing the old app environment.'],['Full test suite',f'{passed} passed; {skips} skipped; {errors} failed/errors','Single final run, including the Chrome keyboard workflow. Source-cache checks skipped.'],['Domain coverage',coverage+'%','Coverage gate: 80%. Coverage does not prove correctness.'],['Automated accessibility',f'{len(a["results"])} page states; {viol} violations','axe-core 4.10.3, desktop Chrome, selected WCAG A/AA rules. Manual testing remains necessary.'],['Class model','SVG and PNG regenerated','Both previously missing classes included.']],[140,170,206])
heading('Earlier locked-set evaluation')
para('The recorded Condition A evaluation covered six synthetic projects: 366/369 legible values matched (99.2%), one expected flag was missed and one false flag occurred. None of the six projects produced a false-ready outcome. These results are retained unchanged; the final work did not tune rules on that locked set.')
para('The earlier planted-bug check caught 12/12 deliberate faults. This is historical evidence rather than a newly executed mutation run. All evaluation inputs come from one synthetic generator, so real-document generalization and user time savings remain unmeasured.')
para('Fresh logs: docs/evidence/final_check.log and final_junit.xml. Page-level audit: final_accessibility.json. Historical results: evaluation.md and planted_bugs.md.',kind='small')
end()

start('Planned versus implemented','Changes from the earlier design are visible and traceable')
para('The corrected Assignment 2 appendix explicitly proposed RP-1.1 changes. The final prototype retains RP-1.0 as its tested baseline. The following differences prevent a design proposal from being mistaken for observed behavior.')
table([['Earlier proposal or concern','Final implementation / decision'],['R-06 service-rating and inspection interpretation','RP-1.0 uses NeedsConfirmation for interpretation rules. RP-1.1 authoritative service-rating and mechanical-inspection requirements are deferred; internal reports do not establish regulatory compliance.'],['Uniform expected-revision API contract','Readiness guards compare expected document/rule versions. A uniform project-revision token across every write is not implemented.'],['Bounding-box evidence for manual scan transcription','Manual entry and cited page evidence exist. Bounding-box scan evidence is deferred.'],['Slot-specific duplicate association','The implemented baseline deduplicates by project hash. The stronger cross-slot association proposal is deferred.'],['Crash recovery and retention additions','Job recovery, backup/restore and administrator deletion are tested. Crash-proof blob registration and deletion across every external/downloaded backup are not claimed.'],['Model/code mismatch','FlagAck and ExplanationDraft added to CLS-02 and re-rendered. The domain-to-database dependency remains a documented deviation.'],['Demonstration data safety','Repeatable setup preserves existing projects. Separate demo commands replace the old destructive reset instruction.']],[210,306])
para('These decisions preserve a bounded demonstration and disclose the work needed before real installer use. RP-1.1 requires a reviewed rule release, updated development fixtures and new acceptance evidence, not a silent change to the locked evaluation.',kind='small')
end()

start('Run and demonstrate','A reviewer can reproduce the prototype without a paid API')
heading('Local setup')
para('Use Python 3.12. From the extracted SolarPath folder, run <b>make setup</b>, then <b>make demo-setup</b>, then <b>make demo-run</b>. Open http://127.0.0.1:8000/ui. Read generated accounts from var/demo/demo_users.txt. Stop an existing server on port 8000 first. The README includes commands without make.')
para('The demo uses var/demo; the normal workspace uses var. Repeating setup preserves the five projects and their review work. For a fresh rehearsal use a new data directory rather than deleting current work.')
heading('Demonstration route')
table([['Step','Show and explain'],['1. Coordinator queue','Find five synthetic projects. Explain status, filters and next action.'],['2. DEMO-P05','Missing permit evidence blocks readiness. Assign follow-up and show why closing the task does not satisfy the rule.'],['3. DEMO-P09','Conflicting addresses link to both sources; the system does not choose a winner.'],['4. DEMO-P01 as reviewer','Follow a page link, review required values, accept readiness and download the internal report.'],['5. DEMO-P15 revision','After acceptance, upload the revised equipment document. Show stale status and the preserved earlier report.'],['6. Explain boundaries','AI remains off; external approvals are separate. Use evidence files to discuss errors and limitations.']],[140,376])
heading('Reproduce verification')
para('Run <b>make check</b> for lint, tests and coverage. Chrome is required for the browser test. The source-cache checks skip when retrieved public sources are absent. The supplied Dockerfile includes demo inputs but Docker execution was not verified here.')
para('Screenshots in docs/evidence/screenshots/ show the actual local synthetic workspace. The presentation includes speaking notes and the repository URL.',kind='small')
end()

start('Limits, references and handover','A complete course package with an explicit boundary')
heading('What remains outside the verified result')
para('Live provider behavior, real installer documents, user usability studies, production security and Docker execution remain unverified. The axe audit covers selected desktop page states only. The local default has no production login-rate-limiting or managed hosting configuration. The historical source register is not a claim that current regulations have been revalidated.')
heading('Next development steps')
para('Prioritize the RP-1.1 rule and contract review before real use. Gather authorized diverse documents and user feedback. Verify the provider model/price/API contract before enabling paid calls. Extend accessibility checks to mobile, alternate themes and assistive-technology use. Add production authentication and operations only if deployment becomes part of the scope.')
heading('References and evidence trail')
para('<b>Requirements and sources:</b> registers/requirements.yaml; registers/source_register.yaml; registers/rule_pack/RP-1.0.yaml. These retain the original source locators and baseline quotations.<br/><b>Course brief:</b> CEN4010 - Final Project, supplied by the author. The package addresses the report, repository, running prototype and presentation deliverables.<br/><b>Prior design:</b> Assignment 1 report retained in docs/report/out; corrected Assignment 2 retained in docs/background. Its proposed changes are reconciled on page 10.<br/><b>Architecture:</b> models/diagrams.yaml, UML sources and docs/decisions.md.<br/><b>Evidence:</b> final validation log/JUnit, accessibility JSON, historical evaluation and planted-bug results.<br/><b>Process:</b> docs/change_log.md, bug_log.md, ai_log.md, ai_interactions.md and retrospective.md.')
heading('Submission and repository handover')
para('The ZIP contains the source, synthetic data, tests, reports, diagrams, presentation and reproduction instructions. It excludes private runtime data and credentials. README.md is the entry point. Review the work and rehearse the demonstration in your own words before submitting. Confirm GitHub access and CI after publishing the final local changes.')
para('<b>GitHub:</b> <link href="https://github.com/tanviranjumjoarder/solarpath">https://github.com/tanviranjumjoarder/solarpath</link><br/>Repository guidance: LICENSE, CONTRIBUTING.md, SECURITY.md and docs/FINAL_SUBMISSION.md.',kind='small')
end();c.save();print(OUT)
