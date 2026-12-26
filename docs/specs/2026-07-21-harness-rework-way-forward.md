# Harness Rework — Way Forward

**Date:** 2026-07-21
**Status:** Agreed in dialog (Scott + Fable 5), pending Scott's review of this document
**Companions**, all in the `scotthamilton77/agents-config-ARCHIVE` repository: `SAVEPOINTS/2026-07-20-harness-findings-handoff.md` (diagnosis), `SAVEPOINTS/2026-07-20-pr-baseline.md` (outcome baseline), `SAVEPOINTS/LEFT-OFF-NOTES.md` (raw audit verdicts). The three claims from the diagnosis that this charter's decisions rest on are stated directly in the root `AGENTS.md`, so reaching for the archive is only necessary for the underlying evidence.

This spec records the decisions from the way-forward dialog that followed the
harness self-obstruction findings. It is the charter (parent doc) for the
rework: child specs are written per slice as each is picked up. All eight open
questions from the findings handoff are resolved here.

The one-sentence version: **the harness of tomorrow replaces prose machinery
with contracts and code, admits nothing without justification, and terminates
every loop — including its own construction.**

---

## 1. Decisions

### Contracts and specs

**D1 — Spec falsifiability contract.** Every spec carries enumerated
acceptance criteria, each falsifiable by a stated check. Change obligations
normally admit a failing test before implementation. Preservation guarantees,
live observation windows, and human acceptance use their defined verification
contracts instead of requiring an artificial red test.
What-if questions are asked of each AC during authoring: what if it fails,
what if the input is empty or at a limit, what if a dependency is missing,
what if it runs twice or concurrently, what if it runs again with nothing
changed. The questions grow from escaped defects: every defect that leaks
downstream is traced to its missing-AC class and added as a question.

**D2 — Decomposition shape.** One spec carries an ordered slice list. Each
slice is the smallest change that discharges a defined set of ACs and is
separately mergeable; each slice carries its own ACs and is the unit a
scaffold picks up. Size tripwire (initial, tunable): a spec exceeding 400
lines or 8 slices splits into a parent doc + child specs. Decomposition is the
spec author's deliverable — a spec is not ready until it is decomposed.

**D3 — AC-attack review at the readiness gate.** A foreign (non-Anthropic)
model attacks the AC set before implementation: "name behaviors that satisfy
these ACs while still being wrong." Findings arrive as objections: the AC
concerned, the rule it breaks, and a failing scenario stated as a testable
claim about inputs/states, never as a bare concern. The attacker holds less
context than the author, so the author answers each accepted objection with an
AC of their own; each objection is accepted or rejected as out-of-scope, and
the round terminates.
Enforcement of D1–D3 is author-side (the brainstorming replacement's output
contract; the goals-only escape is deleted) plus a mechanical lint at the gate
(AC-section presence and per-slice AC coverage).

### Plan and execution

**D4 — Scaffold-as-plan.** The prose plan document is deleted as an artifact
class (`writing-plans` dies, unreformed). A frontier model materializes the
plan in the repo: compilable stubs + failing tests translating the slice's
ACs, plus a short dispatch brief (ordering, constraints, worktree-absolute
paths). The executor's job is "make these tests green without changing the
contract."

- **Contract-only rule:** scaffold tests may reference only names in the
  spec's contract (public signatures, CLI verbs, routes, UI affordances).
  Lintable; this is the white-box defense.
- **AC↔test bijection:** ACs carry IDs; tests cite them. Coverage of the AC
  set is checked by script, not judgment.
- **Separation:** the scaffold writer is a fresh-context agent receiving the
  spec only — never the spec-writing session. A foreign model reviews the
  scaffold (bijection, contract-only, what-if questions answered). The spec author
  adjudicates disputes only.
- **Prose deliverables** (skills, docs, config) often cannot scaffold as red
  tests: the dispatch brief names the mechanical checks that gate completion;
  material commitments that require human acceptance use a planned check,
  while other non-mechanical findings ride as advisory review.

*Amended 2026-09-26 (D1, D4 and D8):* every material commitment needs an
explicit verification method, pass/fail rule, and acceptance authority.
Mechanical verification remains the default. Where the outcome requires human
participation or judgment, the contract defines the observation protocol or
assessment standard and names the evaluator before implementation. Completion
at the declared acceptance boundary waits for that check's recorded result.
Checking that an authorized decision was recorded does not mechanize the
judgment itself. Automatable change obligations normally admit failing tests;
preservation guarantees and live observation windows use their defined checks.
Human acceptance uses this bounded exception. Ordinary advisory findings remain
non-blocking under D8. A terminal-clean review does not discharge a pending
human acceptance check. Cost or difficulty never makes a material commitment
optional; changing the commitment requires an authorized scope amendment.
The quality standard specifies this contract in
`docs/specs/2026-09-18-acceptance-criteria-quality.md`.

**D5 — Foreign eyes sit in review seats, not authoring seats.** Authoring
quality dominates in the writer seat (fresh-context Anthropic frontier);
cross-vendor diversity pays where blind spots correlate — AC-attack, scaffold
review, PR verdict.

*Amended 2026-10-11:* as one bounded exception, ruled on
`agents-config-9k9.486` (the decision item for this seat), the `change-record`
skill's rewrite pass seats a foreign model to propose prose replacements that
the Anthropic author accepts, prunes or corrects, and the author's review of
each replacement is the control.

*Amended 2026-12-26:* the rewrite pass seats Fable, an Anthropic model, in place
of the foreign one, so it is no longer an exception to the writer seat above. The
author's review of each replacement is still the control.

**D6 — Plan mode is the default for design sessions.** It is an
interaction guardrail (read-only, converge-before-acting, explicit approval)
at zero context cost. The spec contract defines what the session must produce.

### Review and merge

**D7 — Reviews are self-managed invocations.** Triggered when an artifact
claims readiness — never on every push. Class-specific review contracts (typed
code vs spec vs skill prose). Reviewer prompts carry the contract (artifact
class, ACs to judge against), never the house rulebook — external reviewers'
value is fresh context. Reviewers are instructed to ignore in-repo
intentionality claims; verdicts judge against ACs. Re-review triggers only on
claimed-fix pushes.

**D8 — Verdict artifact schema = Mechanical/Advisory** (adopting the
CONTEXT.md design). Mechanical findings block and must carry a mechanical
artifact (failing test, lint output, broken link). Advisory findings route to
the backlog, never block, and are never re-litigated in the fix loop. Review
exits when a complete round produces zero mechanical findings.

*Amended 2026-09-26:* a terminal-clean review verdict does not discharge a
pending human acceptance check under the D4 amendment.

**D9 — The PR is a thin merge vehicle.** Merge eligibility = CI green +
verdict artifact + approval. PR comments cease to be a review medium; a human
comment on a PR is by definition an intervention and routes to escalation. All
machine-posted comments and approvals use the bot App identity, never Scott's
auth. The merge gate requires the verdict artifact — broken review machinery
blocks merges rather than silently passing them.

*Amended 2026-08-09:* the two clauses end on different termini. PR comment
threads remain a review medium until the replacement review path ships;
machine-posted replies keep authenticating as Scott's identity, not the bot
App identity, until the separate App-identity write path ships — its own
scope, filed and in progress as `agents-config-9k9.42`
(`docs/specs/2026-07-25-agent-comment-authorship.md`), which the replacement
review path does not itself close. Both are an accepted, recorded interim
cost, not the target state. This interim settles only where a reply is read,
not what one means: a reply rendering under Scott's identity is still never
evidence of merge authorization, and D9's merge-eligibility clause — CI
green, verdict artifact, approval — is unchanged. While clause (b) holds,
AC7's bot-identity precondition is unmet for every PR, so the AC9 termination
window does not open until the App-identity write path ships.

*Amended 2026-12-26:* the verdict artifact no longer gates the `change-record`
skill's `merge` command. A pull request with no clean panel round at its head
merges with a warning that states the review state. The owner's merge instruction
decides how much review a change needs. Green CI and an approving review stay
required, and `merge` still refuses a record whose review results are out of date.

**D10 — Non-merging PRs park; the machine disengages.** Closed = merged, no
exceptions (dependents key off merge). A work item whose PR won't merge enters
a parked state with a typed reason:

- *Machine-actionable* (CI failure, merge conflict): bounded budget — 2 CI-fix
  attempts, 1 rebase attempt (initial, tunable) — then park with the log.
- *Human-required* (ruleset demands human approval, bot declines, budget
  exhausted): park immediately, zero attempts.

Human verbs on a parked item: re-dispatch (cause fixed), abandon (PR closed,
item back to ready), or recut (PR closed, fresh implementation from current
main — often cheaper than grooming a stale branch). A read-only staleness
report lists parked items and reasons — it reports, never acts. Staleness
visibility (initial 7 days, configurable): parked items past the threshold
are surfaced at the start of any open-new-work interaction — reviewing stuck
work is the price of pulling new work. The machine never acts on a parked
item of its own accord; there is no automatic TTL action.

*Amended 2026-08-09:* the park-reason vocabulary spans two axes, and every
typed park sits on exactly one. The *failure* axis is the PR-bound set above,
mirrored member for member by the `work` facade. The *scheduling* axis —
`discovered-work`, `later-wave`, `deferred` — records a sequencing decision
about work that never failed and may never have had a PR; it is native to the
grind runtime, and the facade carries no reason for it. Machine-actionable
versus human-required stays a statement about a park's cause, spent before the
park: it is not a second axis, neither axis grants an exit, and every parked
item is walked back by a human verb.

### Platform

**D11 — workcli first; the harness never speaks bd.** The future harness
addresses the tracker exclusively through the `work` facade. Scope to the
pipeline's verb set — mint, ready, claim, park(reason), re-dispatch, abandon,
close-on-merge, dependency edges, containment — with atomicity at the facade
layer (close + close-walk + note is one verb). The Backend seam is the
portability guarantee; one working backend (beads) ships it. GH-issues/Jira
adapters are later work admitted separately. This deletes the bd instruction
surface (plugin rules, quirk lore, multi-call choreography) from agent reach.

**D12 — Tracker reset.** Full export of the current beads DB as a dated,
committed reference; the old DB is archived, not destroyed (close notes and
deferred PDLC scenarios retain harvest value). A new, empty DB holds the new
roadmap; only work admitted under the new bar enters, via `work` verbs
wherever the facade can express the operation — any gap found is a contract
gap found early.

**D13 — prgroom is carved, not finished.** Retain (~15–20%): `gh`/`git`
clients, config, error taxonomy, escalation typing. Delete with their tests:
reply, poll, wait, snapshot, legacy export, and the in-package fix-dispatch
machinery (fixing is the work-loop's job). Never build `verify`/`sweep` —
scaffold red tests superseded them. Add thin: verdict harvester (parse
invoked-review output into the verdict artifact) and merge-eligibility
evaluation. Absorb `abn9.8.33` (classic commit-status), `abn9.8.49` (5xx ≠
auth failure), `j8pdq` (pagination) — all three archive-era, resolvable in the
private archive repository and not through `work`. Delete the skills
`wait-for-pr-comments`, `reply-and-resolve-pr-threads`, `monitor-pr`, and the
contradictory completion-gate text. The audits' "finish verify and cut over"
verdict predates the review-medium decision and is superseded.

**D14 — Grind runtime re-aimed.** The event-sourced grind runtime — `wgclw.30`,
an archive-era ID that resolves in the private archive repository and not
through `work` — is the one live M0 workstream pointed at the future: it
becomes the executor loop of the new pipeline (dispatch scaffold→green workers,
bounded budgets, typed park reasons), not an upgrade to the `orchestrated-grind`
skill. Its fit is verified against its spec before slice scoping (open
verification V1).

**D15 — Config homes.** Installer deploys to the standard homes only
(`~/.claude`, `~/.codex`, `~/.gemini`, `~/.config/opencode`), exactly one
target per tool, with deploy receipts and prune-on-install. `home2` keeps
only its hand-managed `settings.json` (dual-subscription isolation needs
nothing more).

### Surface and admission

**D16 — Admission bar and budget.** The always-on instruction surface
(everything loading before the user types) is capped at **10k tokens**,
enforced mechanically by the installer at deploy time. Skill bodies load on
invoke and are capped at **2k tokens** each — a skill needing more delegates
to code. Every deployed rule/skill/command carries an admission record: what
it is worth, what it costs, and what observation would remove it. Worth is
stated one of two ways and a record carries exactly one — `prevents` (the
failure it stops) or `provides` (the capability it supplies). The assistive
case is first-class: a repeatable procedure earns admission on its own terms,
and forcing it into failure language produces a fiction rather than a
justification. Nothing enters by default or nostalgia.

*Amended 2026-08-09:* the skill-body cap is two tiers, not one — **2k tokens**
for a model-invoked body, **5k** for a user-invoked one. A model-invoked body
loads on the model's own judgement, mid-task, against whatever the context is
already carrying, which is what the tighter number prices; a user-invoked body
is reached only when the user names it, a cost asked for at a moment chosen for
it. The raised ceiling is relief for a body already split down to its residue,
never permission to leave one whole.

*Amended 2026-08-23:* "everything loading before the user types" binds the
**installer-deployed surface only** — the always-on content this repo ships.
A host project's own AGENTS.md, rules, and skills load beside the deployed
surface and cannot be predicted or budgeted from here; they are outside the
cap's scope, each project's own responsibility. `content-lint` measuring only
the staged tree is therefore the intended enforcement, not a gap.

**D17 — User-scoped AGENTS.md is zero-based.** A line earns always-on status
only if all four hold: universal across projects; not model-default behavior;
not owned by pipeline code/contract; fits the ~800-token sub-budget.
Survivors from the old template: the L0–L3 laws, the decision matrix
(compressed), git-safety hard lines, state-the-decision-not-history. The
"every correction mints a rule" hook (`self-improving-agent`) is deleted —
corrections land in memory and become rules only through the admission bar.
Draft in Appendix A. The DYNAMIC-INCLUDE assembly machinery is reassessed
once content shrinks below what justifies it.

**D18 — Skills strategy: import shapes, own contracts, admit per-item.**
Never adopt a set wholesale. Initial admissions from Pocock (each with a
graft): `grilling` (+AC/what-if exit criterion) as the brainstorming core;
`to-spec` (+AC section and slice list as output contract); `to-tickets`
(aimed at `work` verbs); `tdd` (executor-side); `code-review`'s two-axis
shape (pattern feeds the verdict design, not adopted as a skill);
`writing-great-skills` + the user-invoked/model-invoked axis as catalog
design rules. Skipped, re-admissible later: `ask-matt` (a catalog small
enough to need no router is the goal), `wayfinder` (autopsy scheduled when
the parent-spec path is designed), `triage`,
`improve-codebase-architecture`. This discharges `wgclw.24`/`.25`
(archive-era, resolvable in the private archive repository and not through
`work`).

*Amended 2026-08-07:* `wayfinder` is admitted, user-invoked, with its tracker
model rewritten onto `work` verbs and its setup command removed. The autopsy
this decision deferred is superseded by that port: the objection was its
tracker binding, and the binding is now the facade. Its open mechanical
questions — the label scheme, the absence of a mechanical completion condition
for a map, and whether a map is the retired prose-plan class under a new name —
are carried by `agents-config-9k9.157`, not by this list.

*Amended 2026-08-09:* `improve-codebase-architecture` is admitted,
user-invoked, in the Claude tree, with its grafts: the house `codebase-design`
vocabulary in place of its own terms, a survey bounded at five candidates each
carrying a recommendation strength, and a `grilling` loop over the one the user
picks. The Claude-only placement is a condition of the admission rather than a
convenience — an invocation writes an HTML report and opens it in the user's
viewer before anything is asked, and only a host honouring
`disable-model-invocation` can withhold that.

### Measurement and sequencing

**D19 — Instruments.** Bot App identity separates human from machine PR
comments (the interventions-per-PR proxy). Pre-PR cycle time is measured from
work-item timestamps (claim → PR-open). Size distributions (spec lines, slice
counts, PR diff lines) are tracked as erosion tripwires — watched, never
targeted. PR diff tripwire (initial, tunable): > 800 changed lines excluding
mechanical churn requires an explicit override.

*Amended 2026-08-09:* the separation is target state, not current fact — D9's
2026-08-09 interim keeps non-verdict machine comments rendering under Scott's
identity until the App-identity write path ships (`agents-config-9k9.42`), a
later and separate terminus than D9's review-medium clause. Post-S6,
App-posted verdict comments are already separable; what the
interventions-per-PR proxy lacks until then is a reliable authorship signal
on the owner-credentialed remainder.

**D20 — Roadmap disposition.** M0 closes as superseded, not finished — its
live surface almost entirely hardens machinery this spec deletes. M3 pauses
until the minimal readiness gate (D1–D3) exists. The WIP cap of 2 is honored.
A new milestone — **Harness rework** — carries this spec as its charter and
the ACs below as its acceptance section; the D13/D14/D18 keepers migrate into
it with admission records.

---

## 2. Acceptance criteria

ACs carry IDs; slice work cites them.

### Structural (checkable at any time)

- **AC1** Installed always-on surface ≤ 10k tokens; the installer fails a
  deploy that exceeds it.
- **AC2** A deploy-time audit finds zero pairs of deployed artifacts asserting
  conflicting facts about the live workflow.
- **AC3** 100% of deployed rules/skills/commands carry a complete admission
  record.
- **AC4** A new spec without an AC section and per-slice ACs fails the spec
  lint.
- **AC5** `wait-for-pr-comments`, `reply-and-resolve-pr-threads`,
  `monitor-pr`, `writing-plans`, and the prgroom deleted modules are absent
  from `src/` and from every deploy target; no deployed text references them.

*Amended 2026-08-09 (AC5):* the surface AC5 binds is the repo-owned one —
`src/`, and everything this repo deploys — not everything a session can see.
Marketplace plugins install outside that surface and the admission gate has no
reach over them: the `superpowers` plugin ships a `writing-plans` skill, so the
retired artifact class can reach a session by a route the gate never sees. That
exposure is a known gap outside AC5's jurisdiction rather than a breach of it.

*Amended 2026-08-11 (AC4):* the unit a slice cites is the AC **or the
Decision** it discharges. Both are contracts the slice can be held to, which is
all the criterion asks for — a slice naming neither has no termination
condition, and the founding slice list in §3 is minted by Decisions throughout.
The spec lint reads both, and an ID the spec never states discharges nothing.

### Outcome (against the 2026-07-20 baseline, over the termination window)

- **AC6** Config-prose PRs converge like typed code: median bot-review rounds
  ≤ 1 and median fix-commits-after-first-review ≤ 1 (baseline: 2 and 2;
  typed-package baseline: 1 and 0).
- **AC7** Every PR in the window has machine comments/approvals under the bot
  identity and human comments separable — the interventions-per-PR instrument
  reports a number.
- **AC8** Pre-PR cycle time (claim → PR-open) is reported for every work item
  in the window.

### Termination

- **AC9** When AC1–AC5 hold and **10 consecutive PRs** flow through the new
  pipeline meeting AC6–AC8, the Harness-rework milestone closes and harness
  work loses its standing track — it competes in the normal backlog
  thereafter.

Outcome ACs are trend evidence over the window, not per-PR gates — the PR
stream is low-n and per-PR gating invites Goodharting.

---

## 3. Ordered slice list

Each slice gets its own child spec (with per-slice ACs) when picked up;
ordering is by dependency. S0 is immediate and hand-deployed; S2/S3/S4 can
run in parallel after S1.

- **S0 — User AGENTS.md zero-base.** Write Appendix A into `src/` as the new
  user-global source and hand-copy it into the standard homes now — no
  installer dependency; the installer learns to reproduce and enforce it in
  S3. Every session of the rework itself runs on the zero-based core from
  day one. (D17)
- **S1 — Tracker reset.** Export + archive the old DB; open the new DB; mint
  the Harness-rework milestone carrying this spec; re-mint the D13/D14/D18
  keepers with admission records. (Discharges D12, part of D20.)
- **S2 — workcli completion.** Gap-audit implemented verbs against the D11
  pipeline set (V2), then close the gap; atomic composite verbs; park/reason
  semantics. (D11)
- **S3 — Installer.** Single-home deploy + receipts + prune; surface-budget
  enforcement (AC1); admission-record schema + check (AC3); reproduces the
  S0 hand-deploy. (D15, D16)
- **S4 — Instruction-surface teardown.** Delete the INSTRUCTIONS.md mountain
  (survivors already extracted in S0) and its per-tool assembly; reassess
  DYNAMIC-INCLUDE once content shrinks below what justifies it. (D17)
- **S5 — Spec contract.** Admit + graft `grilling`/`to-spec`; what-if
  questions; spec lint (AC4); delete the old brainstorming skill's goals-only
  path by deleting the skill. (D1, D2, D18)
- **S6 — Review contracts.** Verdict schema (D8); class-specific review
  contracts; AC-attack contract (D3); self-managed invocation + bot identity
  (D7, D9, AC7).
- **S7 — Scaffold pipeline.** Scaffold discipline + dispatch-brief format;
  contract-only lint; AC↔test bijection check; scaffold-review contract.
  (D4, D5)
- **S8 — prgroom carve.** Delete + retain per D13; verdict harvester;
  merge-eligibility evaluation; absorb the three foundation bugs. (D13, AC5)
- **S9 — Executor loop.** Re-aim the grind runtime as the pipeline executor
  (post-V1); park/escalate wiring through `work` verbs; staleness report.
  Re-evaluate the beads-installed git hooks once the loop owns explicit
  `work sync` call sites — retire them if redundant. (D10, D14)
- **S10 — Instruments.** Pre-PR cycle-time reporting (AC8); size-distribution
  tracking; the interventions number (AC7); the config-prose convergence
  comparison against the typed-package baseline (AC6). (D19)
- **Close-out:** the AC9 observation window, then milestone close.

### Open verifications (first task of their slice)

- **V1** (before S9): read the grind-runtime spec/code; confirm the
  executor-loop fit claimed in D14, or re-scope S9.
- **V2** (S2 first task): inventory workcli's implemented verbs against the
  D11 set; the July 4 contract spec predates this rework and is audited, not
  assumed.
- **V3** (S1 first task): confirm bd export/import + dolt archive mechanics
  preserve close notes and dependency edges in the frozen reference.

---

## Appendix A — Draft user-scoped AGENTS.md (zero-based)

~450 tokens. Every line passed the D17 admission test.

```markdown
# AGENTS.md

<laws>
Precedence: L0 > L1 > L2 > L3. Surface conflicts; never silently resolve them.
- L0 Codebase: refuse changes that cause architectural drift, duplication, or design violations
- L1 Safety: no vulnerabilities or bugs; challenge incorrect assumptions about the code — don't just agree
- L2 Obey: follow instructions unless L0/L1 is violated — then propose alternatives
- L3 Clarity: readable, testable, consistent code
</laws>

<decisions>
Facing an unknown, classify then act:
- Verifiable fact → verify it yourself (code, docs, git, tests). Never ask.
- In-scope choice, or an architectural question with a clear best option → decide and proceed. Never ask for validation.
- Genuinely balanced architectural trade-off, or the option space needs human context → escalate, with your ranking.
- Instructions conflict beyond what L0–L3 precedence resolves → escalate, surfacing both sides.
Narrow "when in doubt, do the safe thing" rules (merge authorization, destructive git) override this matrix on their domain.
</decisions>

<hard-lines>
- No hard resets, force pushes, amends, or `git clean -fd` without explicit approval.
- Creating a PR is not authorization to merge. Absent an explicit instruction or a configured rule-based policy, do not merge.
- Before deleting or overwriting work you didn't create, look at it; surface contradictions instead of proceeding.
</hard-lines>

<conventions>
- Minimal, surgical edits: touch only what the task requires; nothing speculative.
- Artifacts state the current decision, not its history — git is the changelog.
- If the repo has a GLOSSARY.md glossary (or a legacy CONTEXT.md), use its terminology.
</conventions>
```
