# AI class-model draft from the requirements alone (CodePath AI110 Week 3 method)

**What was done (29 Oct 2026):** a fresh AI agent (Claude Code general-purpose agent, no project rules) was told to read only `registers/requirements.yaml` and propose a UML class model. It was not allowed to open `models/`, `src/`, `docs/` or the README. Its answer is compared below with the final class models CLS-01 and CLS-02 (`models/CLS-01_domain.puml`, `models/CLS-02_domain_coordination.puml`). This repeats the ByteBites exercise: see what an unconstrained draft adds, then decide what to keep. The CLS models were made earlier (baseline 2.x). This draft is a check on them, not their origin.

## Size

| | Classes and enums |
|---|---|
| AI draft (requirements only) | 33 (incl. 2 enums and 1 interface) |
| Final CLS-01 + CLS-02 | 21 (19 classes, 2 enums) |

## What the draft added, and the decision

| Draft class | In the final design | Decision and reason |
|---|---|---|
| UploadValidator, RuleEngine, PowerCalculator, ReadinessGuard, EscalationQueue, ChangeImpactService, AccessControl | Functions in `domain/` (`pdfcheck.check`, `rules.evaluate`, `units`, `review.guard_reasons`, `review.escalations`, `review.reevaluate`, `access.authorize`) | **Rejected as classes.** They hold no state; the class model shows things that are stored. Their behaviour is shown in the sequence diagrams SQ-01 to SQ-05. |
| Extractor interface + DeterministicReader + GenAIExtractor | `domain/reader`, `adapters/claude.py` (not in CLS) | **Kept out of CLS.** They are components, shown in CMP-01 and PKG-01. |
| SourceRef (page and span as a class) | Attributes on Observation and ReviewDecision | **Rejected.** A separate class adds a join for two fields. |
| QuarantinedOutput | Observation / job state | **Rejected.** Quarantine is a state, not a thing kept separately. |
| FlagExplanation | `ExplanationDraft` table in `db.py`, not drawn in CLS-02 | **Accepted as a gap.** The table exists in code but not in the model. Recorded as CR-005 in `docs/change_log.md`, together with FlagAck. |
| Role enumeration | Role is a string on Membership/User | **Kept as is.** The four role names are listed in UC-01 and the access matrix. |
| ProjectMembership | Membership | Same idea, other name. |
| FollowUpTask | Task | Same idea, other name. |

## What the draft got right without help

Append-only ReviewDecision, an immutable DocumentVersion chain with `supersedes`, a flag that closes only by re-evaluation (never by a task), interpretation rules limited to NeedsConfirmation, and ExternalMilestone needing a source document. The requirements register is detailed enough that the draft added **no out-of-scope concepts** (no payment, notifications or user profiles). That is unlike ByteBites, where a short spec led the AI to add three unrequested classes.

## What the draft got wrong or guessed

- It guessed the project states (only Collecting and Stale are named in the register). SM-01 has the real list.
- It made Flag-to-Rule `0..1` because it thought conflict flags have no rule; in RP-1.0, conflicts are rule R-11, so every flag has one rule.
- It put the acknowledgement reason on Flag as one attribute. The code keeps an append-only `FlagAck` record (`db.py`) so each acknowledgement has its actor and time. CLS-02 does not draw FlagAck either, so this is the second model gap the draft exposed.

## Lesson

A detailed requirements register keeps an AI draft in scope. The draft still turned every verb into a class. The author's job was to keep the class model for stored things and put behaviour in sequence diagrams and functions.

<details><summary>The AI draft, verbatim (Mermaid)</summary>

```mermaid
classDiagram
  class User { +userId; +name }
  class ProjectMembership { +role: Role }
  class Role { <<enumeration>> Coordinator; Reviewer; RuleMaintainer; Administrator }
  class Project { +projectId; +installerProjectId; +propertyAlias; +state: ProjectState; +filter(criteria)$ }
  class ProjectContext { +serviceAddress; +jurisdiction; +utility; +program; +systemType; +storageFlag; +checkpoint; +isComplete() bool }
  class Document { +documentId; +slot; +currentVersion() DocumentVersion }
  class DocumentVersion { +versionNo; +originalFilename; +uploader; +receivedAtUtc; +sha256; +sizeBytes; +pageCount; +processingState }
  class UploadValidator { +validate(file) Result }
  class ExtractionJob { +jobId; +idempotencyKey; +state: JobState; +attempts; +leaseUntil; +retry(); +resume() }
  class ExtractionRun { +extractorType; +extractorVersion; +promptVersion; +modelVersion; +schemaVersion; +tokens; +costUsd; +outcome }
  class Extractor { <<interface>> +extract(text, schema) JSON }
  class DeterministicReader
  class GenAIExtractor { +costCapUsd = 2.00; +timeoutS = 30 }
  class QuarantinedOutput { +rawOutput; +reason }
  class Observation { +field; +rawText; +valueStatus: ValueStatus; +normalizedValue; +unit; +reviewState; +checkLiteralSupport() }
  class SourceRef { +page; +spanStart; +spanEnd }
  class ValueStatus { <<enumeration>> Present; Missing; Unreadable; Ambiguous; Unsupported; IncompatibleUnit }
  class ReviewDecision { +action: Accept|Reject|Correct|ManualEntry; +value; +reason; +actor; +atUtc }
  class PowerCalculator { +toKw(raw)$; +arrayDcKw(count, watts)$; +grossPowerRating(dc)$ }
  class RulePack { +version; +status: Proposed|Active|Retired; +context; +proposedBy; +approvedBy; +changeRecord; +activate(admin) }
  class Rule { +ruleId; +severity; +citedSource; +applicability; +isInterpretation }
  class RuleEngine { +selectPack(ctx) RulePack; +evaluate(project) Flag[]; +compareAcrossDocuments(project) Flag[] }
  class Flag { +kind: Check|Conflict; +severity: Blocking|NeedsConfirmation|Unresolved|OutOfScope; +field; +state: Open|Closed; +ackReason }
  class FlagExplanation { +text; +origin: AIDraft|Template; +approvedBy }
  class FollowUpTask { +nextAction; +dueDate; +state: Open|Done; +isOverdue(clock) bool }
  class EscalationQueue { +unassignedFlags(); +overdueTasks(clock) }
  class ReadinessGuard { +accept(reviewer, expectedVersions) ReadinessDecision }
  class ReadinessDecision { +reviewer; +atUtc; +status: Accepted|Stale; +reasons }
  class ReviewReport { +pdfBytes; +sha256; +status: Current|Superseded; +label }
  class ExternalMilestone { +type; +status; +date }
  class ChangeImpactService { +onChange(trigger) }
  class AccessControl { +authorize(user, project, action) }
  class AuditEvent { +actor; +atUtc; +action; +affectedIds; +versions; +reason; +outcome }

  User "1" -- "0..*" ProjectMembership
  Project "1" *-- "1..*" ProjectMembership
  ProjectMembership --> Role
  Project "1" *-- "1" ProjectContext
  Project "1" *-- "0..*" Document
  Document "1" *-- "1..*" DocumentVersion
  DocumentVersion "0..1" --> "0..1" DocumentVersion : supersedes
  DocumentVersion "1" -- "0..*" ExtractionJob
  ExtractionJob "1" --> "0..*" ExtractionRun
  ExtractionRun --> Extractor : uses
  Extractor <|.. DeterministicReader
  Extractor <|.. GenAIExtractor
  ExtractionRun "1" *-- "0..*" Observation
  ExtractionRun "1" -- "0..1" QuarantinedOutput
  Observation "1" --> "0..1" SourceRef : cites
  SourceRef "0..*" --> "1" DocumentVersion
  Observation --> ValueStatus
  Observation "1" *-- "0..*" ReviewDecision : append-only
  ReviewDecision "0..*" --> "1" SourceRef : supporting source
  RulePack "1" *-- "1..*" Rule
  RuleEngine ..> RulePack
  RuleEngine ..> PowerCalculator
  Project "1" *-- "0..*" Flag
  Flag "0..*" --> "0..1" Rule
  Flag "0..*" --> "1..*" Observation : sources
  Flag "1" -- "0..1" FlagExplanation
  Flag "1" -- "0..*" FollowUpTask
  FollowUpTask "0..*" --> "0..1" User : owner
  EscalationQueue ..> Flag
  EscalationQueue ..> FollowUpTask
  Project "1" *-- "0..*" ReadinessDecision
  ReadinessGuard ..> ReadinessDecision : creates
  ReadinessDecision "0..*" --> "1..*" DocumentVersion : expected versions
  ReadinessDecision "0..*" --> "1" RulePack
  ReadinessDecision "1" -- "0..1" ReviewReport
  Project "1" *-- "0..*" ExternalMilestone
  ExternalMilestone "0..*" --> "1" DocumentVersion : source
  ChangeImpactService ..> ReadinessDecision : marks Stale
  ChangeImpactService ..> FollowUpTask : re-review task
  AuditEvent "0..*" --> "1" User : actor
  AuditEvent "0..*" --> "0..1" Project
  AccessControl ..> ProjectMembership
  AccessControl ..> AuditEvent : denied
```

</details>
