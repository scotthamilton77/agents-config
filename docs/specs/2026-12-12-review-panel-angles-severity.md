# Review-panel findings: hunting angles, severity, location and provenance

**Date:** 2026-12-12. **Status:** Draft. Child spec of the harness-rework charter, `docs/specs/2026-07-21-harness-rework-way-forward.md`. It works inside charter decisions D5 and D7 (reviewers hold fresh context and carry no house rulebook), D8 (mechanical findings block and advisory findings never do) and D16 (every artifact carries a removal condition). Its criteria are attacked before any slice is claimed, and the attack record sits beside this file.
**Work item:** `agents-config-9k9.17.41` (this spec task), filed under `agents-config-9k9.17` (charter slice S6, the review contracts).
**Supersedes in part:** `docs/specs/2026-08-20-review-panel-iteration-strategy.md`. Its criterion PANEL-B6 says a pre-existing blocking finding is not transferable, and ANG-D5 here replaces that clause. Its criterion PANEL-B7 has the trend analyst read the severity direction, and ANG-D4 here gives that reading to code.
**Evidence:** a reverse-engineering dossier of the `/code-review` skill bundled in the Claude Code CLI, version 2.1.337, and a factual profile of the review panel as it stands. Both are untracked session scratch, so this spec restates every fact it relies on.

## 1. Problem

The review panel's correctness reviewer works from two sentences. They tell it to judge the changed code against the criteria on every reachable path. They do not say how to look. Three classes of defect are therefore found only when the reviewer happens to look the right way: behaviour that a deletion removed, a caller the change did not touch and now breaks, and a wrapper that drops or alters what it wraps.

A finding says neither where it is nor how much it matters. The verdict schema gives a finding an id, a lens, a type, a criterion, a claim and optional evidence. Its location sits somewhere in the prose. Three consumers pay for that.

- `place_anchor` in prgroom's `post-verdict` searches the evidence and the claim for a `path:line` pattern to place an inline comment. A finding that words its location any other way gets no comment at its line.
- `emit_fix_dispatch.py` prints the claim and the evidence, and the fixer finds the line again.
- `load_checkpoints` in `emit_prompts.py` refuses a checkpoint record that asserts no severity trend, although no finding carries a severity. The trend analyst therefore asserts a trend that no recorded data supports, and the rule that "severity rising while count falls forbids continuation" runs on that assertion.

A defect that predates the change blocks exactly like one the change wrote. `build_ledger` in `emit_prompts.py` refuses the `transferred` disposition for any mechanical finding, with the code `untransferable-blocking`. The author can fix the old defect inside this change or rebut a finding that is true. Deferring it is not meant to end a campaign, and ANG-D5 closes the gap through which it can. One recent round spent 15 blocking findings on contradictions that predated the change under review. The iteration-strategy spec assigns a blame split to the assembler, and that split was never built. `assemble_verdict.py` makes no git call, so the provenance basis of a transfer is whatever the fixer writes.

The `/code-review` skill bundled in the Claude Code CLI has a technique for each gap. It hunts along named angles, its findings carry a file, a line and a severity, and it labels defects that predate the change. It cannot sit on the panel itself, for the reasons in section 3. This spec borrows the technique and leaves the tool.

## 2. Scope

In scope: the wording of the correctness lens's mandate in `src/user/.claude/skills/review-panel/contracts.json`; three new fields on a finding in the `review-verdict` envelope, and the envelope's version; the text every lens prompt carries about those fields, with one example per severity level for each lens; the harvester setting provenance from git blame; the rule for which findings may leave a campaign as `transferred`, and the refusal of a deferral on a blocking finding; the emitter deriving the checkpoint trend from stored verdicts; the fix dispatch and prgroom's `post-verdict` reading the new fields; and a decision on `/code-review`'s verification vote.

Out of scope: running `/code-review` as a panel seat; one model call per angle, a cap on findings, or semantic deduplication across lenses; any change to another lens's mandate beyond its severity examples; a check that the cited line's text matches a quotation, and line ranges in a location; and the `change-record` skill's campaign table showing severity or provenance.

### 2.1 Terms

- **Lens, seat, round, campaign.** A lens is one review mandate, such as correctness or security. A seat is a lens's place in a round: its transport, its tier and its scope. A round is one fan-out of one model call per staffed lens. A campaign is every round run on one completion claim.
- **Verdict envelope, finding, type.** The envelope is the JSON result of one round, in the `review-verdict` skill's schema. A finding is one defect a lens reported. Its `type` is `mechanical`, which blocks and needs evidence anyone can re-observe, or `advisory`, which never blocks.
- **Disposition, ledger.** A disposition is what the author did with an earlier finding: `fixed`, `rebutted`, `advisory-deferred` or `transferred`. The ledger is the list of dispositions the next round carries, so that no lens re-raises a settled finding.
- **Emitter, harvester.** The emitter is `emit_prompts.py`, which writes each lens's prompt and refuses an unsound round. The harvester is `assemble_verdict.py`, which builds the envelope from the lens reports. The skill's own text also calls it the assembler.
- **Checkpoint, trend analyst, sweep.** A checkpoint is due after every second consecutive round that is not clean. A top-tier model, the trend analyst, reads the campaign and rules whether it continues, and the emitter refuses the next round without the checkpoint's record. The sweep is the one whole-artifact round that closes a campaign that reached zero blocking findings through delta rounds. This spec uses the word only in that sense.
- **The change, base, head.** The change is the difference between the round's `base_sha`, which is the merge base with the target branch, and its `head_sha`, which is the reviewed commit.

## 3. Claude Code's built-in `/code-review`

`/code-review` in this spec is the review skill bundled in the Claude Code CLI. It is not a skill in this repository, and it is not one from a third-party skill collection. The facts here come from the prompt text inside the 2.1.337 binary. The skill cannot be a panel seat, for three reasons. Its reviewers inherit the session's own model, so it adds no vendor diversity. One of its angles reads `CLAUDE.md` and reports rule violations, which D5 and D7 forbid a reviewer to carry. By default it stops at a cap of 4 to 15 findings, set by effort level, and the panel's termination contract under D8 needs each lens to report every violation it can find.

Three of its techniques bear on the decisions below. It hunts along named angles, with one finder subagent per angle where it fans out, and for several model families it runs the same angles in one context with no subagent. After the finders, one verifier per candidate votes CONFIRMED, PLAUSIBLE or REFUTED, and one more finder then looks only for defects the verified list lacks, which this spec calls the gap pass. Each finding carries `file`, an optional `line`, and a severity of `important`, `pre_existing` or `nit`. ANG-D6, ANG-D7 and ANG-D1 say what the panel takes from each.

## 4. Decisions

### ANG-D1. Severity is one scale of three levels, defined by consequence and shared by every lens

Every lens labels each finding `breaks`, `misleads` or `polish`, by the consequence of leaving it unfixed. Section 5.3 gives the three definitions in the words every prompt carries. Those words live once, in the emitter. Each lens's entry in `contracts.json` adds one example per level from its own domain, so the scale is shared and its calibration is local.

Two alternatives are rejected. `/code-review`'s own set puts consequence and origin in one field, so a serious defect that predates the change has no label, and ANG-D2 gives origin its own field. Per-lens scales break the trend. A campaign's trend adds findings across lenses, and if `breaks` from the security lens and `breaks` from the documentation lens meant different things, their sum would mean nothing.

The cost is about 350 tokens in each prompt for the rubric, the examples and the location rule together. The scale is reconsidered if criterion ANG-P4 fails, because that failure says a frontier seat does not apply the definitions.

### ANG-D2. Provenance is a separate field, and the harvester sets it from git blame

The harvester labels each finding `introduced`, `pre-existing` or `undetermined`. It runs git blame at the reviewed head over the finding's location and compares the result with the round's `base_sha`. Section 5.5 gives the rule. The lens supplies the location, and the harvester alone decides the provenance. A provenance value a lens writes is discarded. `undetermined` is for the finding blame cannot place: a whole-file location on a file the change modified, a location the repository cannot resolve, or an old line whose finding also cites, as `path:line`, a line the change wrote. Such a finding stays in the campaign, which is the safe direction.

Two alternatives are rejected. A lens that asserts provenance reports from a model what the repository can state exactly, and a transfer would rest on that report unchecked. A fixer who asserts it in the disposition's evidence is the party the transfer benefits, and that is the state today. The cost is that the harvester now reads the repository. `assemble_verdict.py` needs `--repo-root` whenever a report carries a finding, and it makes a few git calls per finding.

### ANG-D3. The mechanical and advisory split stays the only blocking signal

Severity never blocks and never unblocks. Provenance never changes a finding's type. A mechanical `polish` finding still blocks, and an advisory `breaks` finding still does not. Neither `is_clean_round` in the emitter nor `round_status` in `validate_verdict.py` reads severity or provenance.

### ANG-D4. The emitter computes the trend, and the analyst no longer asserts it

The emitter derives a count trend and a severity trend from the stored verdicts whenever a checkpoint is due. A checkpoint record no longer carries a `trend` member, and the emitter does not read one. The rule that severity rising while count falls forbids the continue verdict, `continue-2-with-staffing-advice`, runs on the derived values. Section 5.6 gives the derivation. Two choices in it matter. It counts only mechanical findings whose provenance is not `pre-existing`. It calls severity rising when the later round's worst level is above the earlier round's, and never when the earlier round has no countable finding.

The derivation leaves out advisory findings because the checkpoint cadence already reads blocking findings only. It leaves out pre-existing findings because they say nothing about whether the change is converging. Without that exclusion, one old defect found in a late full read would end a campaign that ANG-D5 lets continue.

Comparing the counts level by level is rejected as the meaning of "rising". Under it, a delta round that turns up a second `misleads` finding while ten `polish` findings closed reads as rising severity with falling count. The rule would then stop a converging campaign and call the human. The worst-level comparison fires only when a worse kind of defect appears late. The emitter's own refusal text names that shape as the deepest defect surfacing last. The analyst still sees the per-level counts and may terminate on them.

### ANG-D5. A pre-existing finding blocks until it is settled, and a transfer settles it

A finding is transferable exactly when its recorded provenance is `pre-existing`, whether it is mechanical or advisory. A transferred mechanical finding counts as settled, so it no longer holds back the sweep. The blocking rule does not change. A pre-existing mechanical finding still leaves its round not clean, and the campaign cannot end until the ledger settles it. A deferral settles nothing, so the emitter refuses `advisory-deferred` on a mechanical finding. `round_status` takes any disposition as the account of an earlier finding, and without the refusal a deferred blocking finding would stop blocking once a later round came back clean.

| Where | `introduced` or `undetermined` | `pre-existing` |
| --- | --- | --- |
| Blocking, by `is_clean_round` and `round_status` | by type | by type, the same |
| Dispositions that settle a mechanical finding | `fixed`, `rebutted` | `fixed`, `rebutted`, `transferred` |
| The sweep gate, `check_sweep_due`, which reads mechanical findings only | answered by `fixed` or `rebutted` | also answered by `transferred` |
| The trend of ANG-D4 | counted | not counted |
| The fix dispatch | the blocking section, ordered by severity | its own section, which says to transfer the finding unless the criteria require this change to fix it |

A transfer still carries `evidence` and `work_item`, and the disposition's shape does not change. The meaning of the evidence does. The harvester's recorded provenance is now the basis that the defect predates the change. The evidence states why the criteria do not require this change to fix it. One work item may carry many findings, so the 15 contradictions of section 1 leave as 15 ledger entries naming one item.

A campaign whose remaining findings were all transferred ends through a staffed sweep. The sweep's envelope carries each transfer in its `prior_dispositions`, and with no new blocking finding it is terminal-clean. The `change-record` skill reads the terminal commit and the transfers from that envelope, and its merge refuses a campaign that names no terminal commit. A zero-seat sweep posts no envelope, so it is no exit for such a campaign. The exit costs at least one frontier read.

Demoting a pre-existing finding to advisory at assembly is rejected. Three things break under it. Blame over a lens-written line is a heuristic, and a demotion would turn one mislocated line into a regression that stops blocking with no act anyone recorded. An advisory needs no disposition, so the defect would leave the campaign with no work item. Provenance would also become a second blocking signal under another name, against ANG-D3. A severity limit on transfers is rejected for the same reason, because refusing to transfer a `breaks` finding would let severity block.

No code checks the reason a transfer gives. A pre-existing line that the criteria do require this change to fix can be transferred wrongly. The human who instructs the merge is the audit, because the change record's campaign table lists every transferred finding as Deferred, with its reason. The table does not print the work item, which the record's own JSON carries. The rule is reconsidered if a merged change is later found to have transferred a defect its own criteria covered.

### ANG-D6. Five angles enter the correctness mandate, worked in one call

The correctness lens's mandate names five angles: line by line, removed behaviour, callers and callees, language and runtime pitfalls, and wrappers. Section 5.1 gives the wording. The mandate tells the reviewer to work them in turn inside its one call. The table places every `/code-review` angle.

| `/code-review` angle | Here | Lens that owns it |
| --- | --- | --- |
| Line-by-line scan, cross-file callers, wrapper and proxy | adopted as angles 1, 3 and 5 | correctness |
| Removed behaviour | adopted as angle 2, which also takes moved code and changed defaults from the gap pass. A deleted test that covered a real case stays out of it | correctness, and test-adequacy keeps the deleted test |
| Language pitfalls | adopted as angle 4, without the injection example | correctness, and security keeps injection |
| Gap pass | not adopted as an angle | the panel's own sweep |
| Reuse, simplification, efficiency | excluded | simplification-efficiency, unchanged |
| Conventions from `CLAUDE.md` | excluded | no lens, because D7 keeps house rules out of every prompt |
| Altitude, which asks whether a fix addresses the root cause | excluded, because it has no criterion to check against | no lens. A symptom patch that leaves a reachable wrong outcome is already a correctness finding |

The angles are mandate text. They name no file, rule or convention of any repository, so the fresh-context rule of D5 and D7 holds. They say where to look. The bar for a finding stays where it is, so a finding still names the input or path and the wrong outcome.

Two alternatives are rejected. One call per angle would buy five frontier calls where the panel buys one, and five reports on one diff need a semantic deduplication step that the panel deliberately lacks. `/code-review` itself runs these angles inline for strong models. The gap pass as a sixth angle fails differently. Its value comes from a fresh reviewer holding the verified list, and an instruction to look again inside the same context has no such independence. The panel already buys an independent whole-artifact read, the sweep.

The cost is about 280 tokens added to one prompt per round. Criterion ANG-A2 measures whether the angles earn it, and section 8 states what removes them.

### ANG-D7. The panel adopts no verification vote

No verifier call is added, and no vote field enters the envelope. `/code-review`'s verifier votes CONFIRMED when it can name the input that triggers the defect and quote the line, PLAUSIBLE when the mechanism is real and the trigger is uncertain, and REFUTED when the claim is factually wrong or guarded elsewhere. All three already exist in the panel's vocabulary. CONFIRMED is a `mechanical` finding, whose evidence anyone can re-observe. PLAUSIBLE is an `advisory` finding, including one the harvester demoted for lacking evidence. REFUTED is the `rebutted` disposition, which requires evidence. A vote would be a second copy of an adjudication the envelope already records.

The difference a verifier would make is who refutes. Today the fixer refutes, with evidence, and every rebuttal reaches the human in the ledger. A verifier would refute before the fixer reads the finding. A wrong REFUTED vote then unblocks a true finding with no act by the author, which is the dangerous direction.

Its cost, were it adopted as a separate call, is one of two shapes. `/code-review` runs one verifier per candidate, so a round with 15 mechanical findings would buy 15 calls. A batched verifier is one call per round that has findings. Either must run after every lens has reported, on a vendor other than the finding's lens, at frontier tier to overrule a frontier lens. The batched shape adds one frontier call and one lens's latency to every findings round, about a fifth more calls on a five-lens typed-code round. It also adds a new seat type to the dispatch gate, the pins and the failover rules.

Folding the vote into the harvester's evidence downgrade is rejected too. The harvester can check that evidence is present. It cannot check that evidence is true without becoming the reviewer. No observation shows false mechanical findings to be a cost driver. The question reopens when the stored verdicts show the fixer doing a verifier's work: more than one mechanical finding in three ends `rebutted` across ten consecutive typed-code campaigns.

### ANG-D8. The envelope moves to version 4, and a version 3 envelope stays readable

`verdict.schema.json` stays one file and accepts `schema_version` "3" or "4". The three new fields are declared on a finding, and one conditional requires them when the version is "4". The harvester writes version 4 only. The prior-disposition shape does not change. Only the description of `transferred` changes, to the meaning ANG-D5 gives its evidence. Section 5.2 gives the fields and section 5.7 lists what each consumer changes.

A hard cut to version 4 alone is rejected. The `change-record` skill's `campaign` generator validates every envelope posted on a pull request with the `review-verdict` validator and skips the ones it rejects. Under a hard cut every round posted before the change would drop out of its campaign table. That skill's own suite would fail too, because its captured fixture of pull request 843 holds eight version 3 envelopes. The comparison that section 8's removal condition asks for also needs the old rounds readable.

A campaign does not straddle the two versions. The emitter refuses a version 3 verdict as a prior round, because the transfer rule and the trend both read fields a version 3 finding lacks. A campaign in flight when version 4 deploys starts again as a new claim at round 1 and loses its ledger. The owner runs the installer, so the owner chooses a moment between campaigns. Reading version 3 rounds inside a version 4 campaign is rejected. It needs a second transfer rule and an "unknown" trend, both kept for a transition that lasts days.

## 5. Design

### 5.1 The correctness mandate

Today the mandate reads: "Judge whether the changed code does what the acceptance criteria require on every path it can be reached through, including error and boundary paths. A finding names the input or path and the wrong outcome it produces there." It becomes:

```text
Judge whether the changed code does what the acceptance criteria require on every path it can be reached through, including error and boundary paths. Work through five angles in turn, and do not let one angle's conclusion cancel another's.
1. Line by line. Read each changed line inside its enclosing function and ask what input, state, timing or platform makes it wrong.
2. Removed behaviour. For each line the change deletes, replaces or moves, name what it guaranteed and find where the new code still guarantees it. A default whose value changed counts.
3. Callers and callees. For each function, type or constant the change alters, find where the rest of the repository uses it and check that each use still holds: a new precondition, a changed return shape, a new error, a changed order.
4. Language and runtime pitfalls. Check the changed lines for the known traps of their language and runtime, such as a falsy zero, a shared mutable default, a captured loop variable, time-zone arithmetic or float equality.
5. Wrappers. Where the change adds or alters something that wraps, proxies or delegates to another thing, check that every operation reaches the wrapped thing and that every operation its callers use is forwarded unchanged.
The angles say where to look. A finding still names the input or path and the wrong outcome it produces there.
```

The mandate is one string in `contracts.json`, so the edit needs no change to the emitter. On a delta round the emitter's scope rule still limits what the lens judges to the change since it last looked. Reading a caller under angle 3 is reading evidence about that change, so the scope rule's text stays as it is.

### 5.2 The finding in version 4

A version 4 finding keeps `id`, `lens`, `type`, `ac`, `claim`, `evidence` and `downgraded_from`, and requires three more fields. The table sets them beside `type`, because each of the four answers a separate question.

| Field | Question it answers | Shape | Written by | Read by |
| --- | --- | --- | --- | --- |
| `type` | Can anyone re-observe the evidence? | `mechanical` or `advisory`, unchanged | the lens, and the harvester demotes an unevidenced `mechanical` | blocking |
| `severity` | What happens if the finding is left? | `breaks`, `misleads` or `polish` | the lens | ordering and the trend |
| `location` | Where is the defect? | an object holding `path` and an optional `line` | the lens | provenance, the fix dispatch, the inline comment, the prose-fix exemption |
| `provenance` | Did this change write it? | `introduced`, `pre-existing` or `undetermined` | the harvester | which dispositions settle it, and the trend |

`path` is a non-blank string, relative to the repository root as git names the file. `line` is an integer of 1 or more, the line in that file at the reviewed head, and it is absent for a whole-file finding. `location` admits no other key. A finding has one location. A defect that spans files names the line a fixer changes first, and its evidence names the others.

### 5.3 The severity rubric and the examples

Every prompt carries the text below in its completion contract, followed by its own lens's three examples. The examples come from a `severity_examples` object on each lens entry in `contracts.json`, with the keys `breaks`, `misleads` and `polish`. `validate_contracts` refuses a contracts file in which any lens lacks a non-blank example for any level.

```text
`severity` says what happens if the finding is left as it is. Every lens on the panel uses the same three levels.
- `breaks`: following the artifact as written gives a wrong result, a failure, data loss or a security exposure. In prose, a person or agent who follows it does the wrong thing.
- `misleads`: it works, and a reader or caller is likely to misuse it or be misled.
- `polish`: wording, style or consistency, with no effect on behaviour.
Choose the level by the consequence you can name. How sure you are is what `type` records. Severity orders findings. It never decides whether one blocks.
```

| Lens | `breaks` | `misleads` | `polish` |
| --- | --- | --- | --- |
| correctness | an empty list reaches `max()` and the call raises | a function returns seconds under a name that says milliseconds, and its one caller converts correctly today | an error message names the wrong argument |
| security | an unauthenticated request reaches the delete handler | a helper named `sanitize` escapes quotes only, so its next caller will trust it with shell input | a log line calls an API key a password |
| test-adequacy | a test asserts on its own mock's return value, so it passes with the behaviour deleted | a test named for the empty-input case feeds it one item | an assertion message names the wrong field |
| simplification-efficiency | the loop re-reads the file for every row, so the input size the criteria name does not finish | a flag is accepted and read nowhere, so a caller believes it changes something | a three-line helper has one call site |
| documentation-quality | a docstring tells the caller to pass a path, and the function takes an open handle | a comment explains a branch by an incident the reader was not present for | a docstring repeats the function's name as its first sentence |
| interface-quality | a signature returns a bare list where the criteria need "none found" told apart from "not searched" | `limit` counts bytes in one function and rows in its sibling | two sibling signatures order the same parameters differently |
| contract-only-boundary | a stub carries the retry loop, so its failing test passes before anything is implemented | a stub returns a realistic constant that reads as the decided default | a stub's comment restates its signature |
| pinning-adequacy | the criteria enumerate a timeout decision and no failing test pins it | a test named for the timeout decision fails on an unrelated import error | two failing tests pin one decision with the same input |
| internal-consistency-decidability | one section says the job retries three times and a criterion says it never retries | a rule is stated once with its exception and once without | a cited section number is stale and the heading it means is still unambiguous |
| ac-testability | a criterion says large inputs are handled well, and no test can fail on it | a criterion's boundary reads two ways, so two honest tests disagree at the limit | a criterion states its check twice in different words |
| completeness-vs-scope | the scope promises a migration path and nothing specifies one | the scope names a consumer the body never mentions again | the scope list and the section order differ in sequence only |
| architectural-fit | the design writes a file another component owns and overwrites on every run | the design names its new module after an existing one with a different job | a diagram labels a component differently from the surrounding documents |
| clarity-standalone-concision | a step says to run the usual gate, and an outside reader cannot tell which command that is | an identifier is used before its definition, and its plain reading is wrong | a paragraph states one rule three times |
| internal-consistency | one section tells the agent to stage by path and another tells it to stage everything | a term means the branch in one section and the pull request in another | a list is numbered in one place and bulleted where it is restated |
| global-consistency | the document tells the agent to run a command the project's own instructions forbid | the document restates another file's rule with one condition missing | the document capitalises a project term differently from the glossary |
| standalone-read | an instruction cites a path that does not exist where the text is deployed | a rule is justified by an incident the deployed reader was not present for | an abbreviation is expanded on its second use |

### 5.4 The location rule

Every prompt carries this text beside the rubric.

```text
`location` says where the defect is. `path` is relative to the repository root. `line` is the 1-based line in that file at the reviewed head. Name the line a fixer changes first. When a line this change added or modified produces the defect, or causes it somewhere else, name that line and cite the other place in the evidence as `path:line`. Name a line this change did not touch only when the defect would still be there with the change reverted. For something that is missing, name the changed line it belongs beside. Leave `line` out in two cases only. The defect belongs to the file as a whole, or this change deleted the file that causes it, and `path` then names the deleted file.
```

The two sentences about changed and untouched lines carry the design. A caller that the change broke sits on a line the change never touched. Blame over that line would call the defect pre-existing, and ANG-D5 would then let a regression leave the campaign. The rule therefore locates such a finding at the changed line that causes it. The test a lens applies is whether the defect would exist with the change reverted. A lens can still name the caller. The last row of section 5.5's table covers the usual shape of that mistake, where the evidence cites the changed line as `path:line`.

### 5.5 How the harvester sets provenance

The harvester sets provenance from the repository, at the round's `head_sha`, against the round's `base_sha`. That base is the campaign's merge base with the target branch on every round. A delta round narrows what a lens judges through its `delta_base_sha`, and the harvester never blames against that commit, so a line the campaign's first round reviewed is still `introduced` in a later one. The first seven rows read the finding's location, and the first of them that fits decides. Rows two to six fit only a file in the head's tree. The last row reads the `path:line` citations in the finding's claim and evidence, which is the spelling the location rule asks for. The harvester reads no other spelling, so a place cited another way leaves the location's provenance as it is.

| Location | What the repository says | Provenance |
| --- | --- | --- |
| any | the change deleted the file | `introduced` |
| path and line | blame attributes the line to a commit that is not an ancestor of the base | `introduced` |
| path and line | blame attributes the line to the base or to one of its ancestors | `pre-existing` |
| path only | the change added the file | `introduced` |
| path only | the change does not touch the file | `pre-existing` |
| path only | the change modified or renamed the file | `undetermined` |
| any other | no row above fits, as when the path is in neither the head's tree nor the change, the line is past the end of the file, or the path names no file blame can annotate, such as a directory or a submodule entry | `undetermined` |
| a `pre-existing` row above | the finding's claim or evidence cites a `path:line` that exists at the head and that blame attributes to a commit that is not an ancestor of the base | `undetermined` |

The harvester refuses a malformed report and records an unverifiable one. A finding is malformed when it has no severity, a severity outside the set, no location, a location with no path or a blank one, or a line that is not a whole number of 1 or more. It refuses assembly as `bad-report`, as a finding with a malformed id does today. A well-formed location that the repository cannot resolve is the table's `any other` row. The finding keeps its location as written, and the harvester's summary names it under `unresolved_locations`. A wrong line number therefore costs no second dispatch. A wrong line that still resolves gives the provenance of a neighbouring line. A quotation check would catch it and is not built. It is added when a campaign records a provenance that its author disputes because the line was wrong.

Two details keep a sound report from failing. An absolute path under the repository root is recorded relative to it, because a reviewer that reads files by absolute path tends to report them that way. The harvester also writes only the fields the schema defines. Today `collect` copies every key a lens writes into the envelope, and the schema forbids unknown keys on a finding, so one volunteered `file` key refuses the whole round as `invalid-envelope`.

### 5.6 The derived trend

When a checkpoint is due after round N, rounds N-1 and N are both not clean. Those two rounds are the checkpoint's window. The emitter derives the trend from their verdicts alone.

1. For each round, take the mechanical findings whose provenance is not `pre-existing`. Count them at each severity level. The worst level is the highest level with a count above zero, in the order `polish`, `misleads`, `breaks`. A round with no such finding has no worst level, which ranks below `polish`.
2. The count trend compares the two totals, and the severity trend compares the two worst levels. Each is `rising` when the later value is larger, `falling` when it is smaller and `flat` when they are equal. One exception applies. When the earlier round has no worst level, the severity trend is `flat`, because an empty baseline gives severity nothing to rise from.

Each row below gives the counts as `breaks`, `misleads`, `polish`. A round shown as 0, 0, 0 is not clean only because it holds pre-existing mechanical findings, and the last row's later round holds its one `polish` finding and nothing else. A halted round holds whatever findings its lenses reported before it stopped, and the derivation reads them as they are.

| Earlier round | Later round | Count | Severity | Continue verdict |
| --- | --- | --- | --- | --- |
| 0, 2, 10 | 1, 0, 0 | falling | rising | refused |
| 1, 0, 19 | 5, 0, 0 | falling | flat | allowed |
| 0, 1, 10 | 0, 2, 0 | falling | flat | allowed |
| 0, 3, 0 | 1, 3, 4 | rising | rising | allowed |
| 2, 0, 0 | 0, 0, 0 | falling | falling | allowed |
| 0, 0, 0 | 0, 0, 1 | rising | flat | allowed |

The emitter records the trend on the checkpoint's entry in `round.json`, under a `trend` key beside `after_round` and `verdict`. For the table's second row the value is `{"rounds": [1, 2], "count": "falling", "severity": "flat", "earlier": {"breaks": 1, "misleads": 0, "polish": 19}, "later": {"breaks": 5, "misleads": 0, "polish": 0}}`.

The analyst needs the trend before it rules. When a checkpoint is due and no record is supplied, the emitter already refuses with `missing-checkpoint`. That refusal now carries the same `trend` object. The invoker hands it to the analyst, records the analyst's verdict and emits again. `harvest.md` states this order, and its description of the checkpoint record drops the trend. The refusal for a continue verdict over rising severity and falling count keeps its code, `bad-checkpoint`. The check moves from `load_checkpoints`, which sees only the records, to `check_checkpoints`, which also sees the verdicts.

### 5.7 What each consumer changes

| Consumer | Change |
| --- | --- |
| `review-verdict/verdict.schema.json` | version enumeration, three finding fields, one conditional, the `transferred` description |
| `review-panel/contracts.json` | the correctness mandate, and `severity_examples` on all 16 lenses |
| `review-panel/emit_prompts.py` | `validate_contracts`, `render_prompt`, `load_prior_verdicts`, `build_ledger`, `check_sweep_due`, `load_checkpoints`, `check_checkpoints`. `located_in_prose` also reads `location`. It decides the prose-fix exemption, under which the fix of a typed-code mechanical finding located in a Markdown file names no test |
| `review-panel/assemble_verdict.py` | `collect` checks and trims each finding, a new provenance step reads git, the envelope's version, `--repo-root` |
| `review-panel/emit_fix_dispatch.py` | `partition`, `_finding_block`, `render`, whose opening sentence stops offering a deferral for a blocking finding |
| The two `SKILL.md` bodies and `harvest.md` | `review-verdict/SKILL.md` states the three fields and the transfer rule. `review-panel/SKILL.md` changes its transfer sentence, its disposition list for a mechanical finding, its settled set for the sweep and its envelope version. The bodies measure 1,999 and 2,000 tokens against a cap of 2,000, so every added sentence replaces one. `harvest.md` has no cap, and it takes `--repo-root` and the checkpoint record |
| prgroom `lifecycle/post_verdict.py` | `place_anchor` reads `location` first and keeps its prose search as the fallback. The collapsed finding record under each comment already prints every field, so severity and provenance appear there with no change to the renderer |
| No change | `review-verdict/validate_verdict.py`, because `round_status` and `validate_document` read the schema file. `review-panel/dispatch_gate.py`, because `ingest` recovers a report's outer shape and the per-finding checks sit in the harvester, beside the id check already there. The `change-record` skill, whose `campaign` generator keeps reading both versions through the validator |

## 6. Slices and acceptance criteria

Seven slices, each one pull request. Suite criteria run under `content-tests`, which discovers each script's test file beside it, except slice G, whose suite runs under `make ci-prgroom`. Each criterion states the obligation, then its check.

Two criteria rest on recorded model runs, ANG-A2 and ANG-P4. Both use the same three fixtures, kept under the skill's `evals/angles/` directory. Each fixture is a base tree and a change, stored as two patch files, with a criteria file and a key. The key gives the seeded defect's file, its line range at the head, and its wrong outcome in one sentence. A finding detects the seeded defect when it places the defect in that file within that range and its claim states that wrong outcome. The place is the finding's `location`. Slice A's prompts ask for no location, so there a finding places the defect when its claim or evidence cites that file with a line inside that range. Placement is a mechanical check, and a run with no placed finding is a miss that nobody rules on. A finding that names the defect's function and states some other outcome detects nothing. Every run is a fresh process on the correctness seat's pin for a whole-artifact read: the `codex` transport at the `frontier` tier, with the effort and tool grant `contracts.json` pins for that seat and the model the routing table gives it. A run that returns no report counts as a miss and is not retried. The fixtures seed one defect each:

- `removed-guard`: the change rewrites a function and drops an input check the base enforced.
- `caller-break`: the change alters a function's return shape, and a caller in a file the change does not touch still relies on the old shape. The key's file and lines are the changed function, as section 5.4's rule requires.
- `wrapper-drift`: the change adds a wrapper that forwards one method to the wrapped object and resolves another through a module-level registry.

A second model scores whether a placed finding's claim states the key's outcome, and the owner rules on the cases it is unsure of and on a sample of the rest. The scorer is `z-ai/glm-5.3` through OpenRouter, and it scores only a run that another vendor's model produced. Each results file records the model every run used, and the owner rules every placed finding of a run that used a `z-ai` model. The scorer runs only over these recorded runs and is no part of a review round. Each placed finding of a run it scores gets one call, a fresh process with no tools, and the call is never repeated. Its prompt holds the rubric, the key's sentence and the claim. It does not say which mandate produced the claim, and it holds no fixture code and no rule of this repository. The rubric is this text, used verbatim: "You are given a key sentence and a claim. The key states one wrong outcome of a code change. Answer `same` when the claim says that this outcome happens, for the same input or path, in any wording. Answer `different` when the claim states another outcome, another input or path, or names code without saying what goes wrong. Mark your answer `uncertain` when the claim is vaguer than the key, when it lists the key's outcome among several, or when you could not decide without reading the code. Otherwise mark it `confident`. Reply with one JSON object holding `verdict`, `confidence` and a one-sentence `reason`." A reply in any other shape, or no reply, counts as uncertain. The owner rules every uncertain case and five confident ones, or all of them when there are fewer than five. The five are fixed before any ruling. They are the confident verdicts with the lowest SHA-256 hex digest of the UTF-8 string `<commit>:<run>:<finding id>`, where the commit is the full hash the prompts were emitted from and the run is the run's identifier exactly as the results file records it. The owner rules `same` or `different` by the same rubric, from the claim and the key's sentence alone, before seeing the scorer's verdict. The final verdict is the owner's ruling where there is one and the scorer's otherwise. When the owner's ruling differs from the scorer's on more than one of the five, no scorer verdict stands in that results file, and the owner rules every placed finding. Each results file names that commit and the scorer's model. It holds one entry for each placed finding: its run, that run's model, its claim, the key's sentence, the scorer's verdict, confidence and reason where it scored the finding, whether it was sampled, the owner's ruling where there is one, and the final verdict.

The five what-if questions are answered as follows. Failure: each slice names its refusals, and a refusal writes nothing. Empty or at a limit: a clean round (ANG-H7), a window whose earlier round has no countable finding (ANG-C1), the first and last line of a file and one past it (ANG-H2, ANG-H4), a location with no line (ANG-H3). A missing dependency: an unreadable repository (ANG-H7), a path blame cannot annotate (ANG-H4) and a run that returns nothing. Twice, and again with nothing changed: the emitter and the harvester are functions of their inputs, and ANG-H2 asserts a second run gives the same bytes and ANG-C1 the same trend. Concurrent runs do not apply, because one round directory has one invoker.

### Slice A: the angled correctness mandate

- **ANG-A1** A correctness prompt emitted for a typed-code round states the five angles of section 5.1 in their order and ends its mandate with the sentence that a finding still names the input or path and the wrong outcome, and no prompt of any other lens in any class contains an angle's sentence. Check: suite, one emitted round per class, every prompt read.
- **ANG-A2** On the three fixtures, the correctness seat detects more seeded defects under the angled mandate than under the plain mandate of section 5.1. Check: three runs per fixture per arm, 18 in all. Each run's prompt is the one `emit_prompts.py` writes for the correctness lens over the fixture, and the plain arm's prompt differs only in its mandate paragraph. A run counts when its report holds a placed finding whose final verdict is `same`, under the placement and scoring rules above. The criterion is decided once the owner has ruled every case those rules send to the owner, the placed findings of a run on the scorer's vendor included. It passes when the angled arm's count is strictly greater than the plain arm's. The 18 captured outputs and a results file are kept under `evals/angles/`. When the criterion fails, the mandate edit does not merge and the record goes to the owner.

### Slice V: the version 4 envelope

- **ANG-V1** A version 4 envelope validates when each finding carries a `severity` from the three levels, a `location` with a non-blank `path` and either no `line` or an integer `line` of 1 or more, and a `provenance` from the three values. It fails with a schema error naming the field when a finding lacks any of the three, holds a value outside a set, has a `location` with no `path` or a blank one, has a `line` of 0 or a non-integer `line`, has a `location` with any other key, or carries a key that section 5.2 does not name. Check: suite, one case each, the last with a `verification_vote` key.
- **ANG-V2** Every version 3 envelope that validated before this slice validates after it. Check: the `review-verdict` suite's version 3 cases pass unedited, and the `change-record` skill's campaign suite passes with no edit to it or to its fixtures.
- **ANG-V3** An envelope whose `schema_version` is neither "3" nor "4" fails with a schema error at `/schema_version`. Check: suite, the values "2" and "5".
- **ANG-V4** For a version 4 envelope, `round_status` reads neither severity nor provenance. A complete round whose one finding is mechanical, `polish` and `pre-existing` is not terminal-clean. A complete round whose findings are all advisory and `breaks` is terminal-clean. Check: suite, the two cases.
- **ANG-V5** The `review-verdict` skill's body names `severity`, `location` and `provenance`, gives each its values and says who writes it, and stays within the skill-body cap. Check: a suite assertion on the Finding section, and `make content-lint` exits 0.

### Slice P: the prompts ask for severity and location

- **ANG-P1** Every emitted prompt carries the rubric of section 5.3 and the location rule of section 5.4, byte-identical across lenses, classes and full, delta and sweep rounds, and its completion contract shows `severity` and `location` on a finding. Check: suite, one round of each kind per class.
- **ANG-P2** Each prompt carries its own lens's three severity examples and no other lens's. Check: suite, every prompt of one round per class.
- **ANG-P3** A contracts file in which any lens has no `severity_examples`, lacks one of the three levels or holds a blank example is refused as `bad-lens-contract` before any prompt is written, naming the lens and the level. Check: suite, one case each.
- **ANG-P4** Given this slice's prompt over each fixture, the correctness seat's report holds a finding that detects the seeded defect by its `location` and is labelled `breaks`, in at least two of three runs on every fixture. Check: nine runs, each report read as `dispatch_gate.py ingest` recovers it. A finding detects under the placement and scoring rules above, with this slice's own results file and sample. The criterion is decided once the owner has ruled every case those rules send to the owner, the placed findings of a run on the scorer's vendor included. A run whose detecting finding carries another severity, or that holds no detecting finding, is a miss. The nine captured outputs and the results file are kept under `evals/angles/`. When the criterion fails, the slice does not merge and the record goes to the owner.
- **ANG-P5** On a typed-code round, a `fixed` disposition on a mechanical finding, with evidence that names no test and a Markdown file as its `artifact`, is admitted when the cited finding's `location` has that file as its `path`, whatever the finding's claim and evidence say. It is admitted, as it is today, when the claim or evidence names the file and the location does not. It is still refused as `unsupported-fix` when none of the three names the file. Check: suite, the three cases.

### Slice H: the harvester checks findings and records provenance

- **ANG-H1** An assembled envelope has `schema_version` "4", and each finding carries the severity and the location its lens reported. A report holding a finding with no severity, a severity outside the three levels, no location, a location with no path or a blank one, or a line that is not a whole number of 1 or more refuses assembly as `bad-report`, naming the lens and the finding, and writes no verdict. Check: suite, one refusal case each and one assembling case.
- **ANG-H2** A finding whose location names a line that exists at the head gets `introduced` when blame at the head attributes that line to a commit that is not an ancestor of the round's `base_sha`, and `pre-existing` otherwise unless ANG-H9 applies, on a delta round as on a full one. Check: suite over a temporary repository holding a base commit, a change commit and a later fix commit, assembling a round whose lens is on delta scope from the change commit. The cases are a line the change wrote, a line the fix wrote, an untouched line, and the first and last lines of a file. A second assembly over the same inputs writes a byte-identical envelope.
- **ANG-H3** A finding whose location names a file at the head and no line gets `introduced` when the change added the file, `pre-existing` when the change does not touch it, unless ANG-H9 applies, and `undetermined` when the change modified or renamed it. A finding located in a file the change deleted gets `introduced`, with or without a line. Check: suite, one case each.
- **ANG-H4** A finding whose location neither ANG-H2 nor ANG-H3 places gets `undetermined`. It assembles with its location as the lens wrote it, and the harvester's stdout names it under `unresolved_locations`. Check: suite, a path in neither the head's tree nor the change, a line one past the last line of a file at the head, and a line in a path that names a directory.
- **ANG-H5** A location given as an absolute path under the repository root is recorded as the path relative to that root, and its provenance is decided from that relative path. Check: suite, one case.
- **ANG-H6** A finding in the envelope, and its location, hold only the fields the schema defines. A `provenance` value the lens wrote is replaced by the harvester's own, and any other key the lens added is left out. Check: suite, a report claiming `pre-existing` on a line the change wrote and carrying an extra `file` key.
- **ANG-H7** Assembly of a round with at least one finding is refused as `unreadable-repository`, writing nothing, when `--repo-root` is absent, is not a git repository, or does not hold the round's base or head commit. A round whose every report is clean assembles without `--repo-root`. Check: suite, the three refusals and the clean round.
- **ANG-H8** Emission of a round is refused as `bad-prior-verdict`, naming the version, when any prior verdict it is given has `schema_version` "3". Check: suite, one case, and one case with every prior at version 4 that emits.
- **ANG-H9** A finding whose location section 5.5's table reads as `pre-existing` gets `undetermined` when its claim or evidence cites a `path:line` at the head that blame attributes to a commit that is not an ancestor of the round's `base_sha`, and stays `pre-existing` when every `path:line` it cites predates the base. Check: suite over ANG-H2's repository, a finding located on an untouched caller line whose evidence cites a line the change wrote, and the same finding citing only untouched lines.
- **ANG-H10** A mechanical finding that carries evidence is mechanical in the assembled envelope, whatever provenance the harvester records for it. Check: suite, ANG-H2's untouched-line case reported as mechanical with evidence, which assembles as mechanical and `pre-existing` with no `downgraded_from`.

### Slice T: a pre-existing finding can leave the campaign

- **ANG-T1** Emission admits a `transferred` disposition exactly when the finding it cites is in an earlier verdict of the claim with provenance `pre-existing`, whatever that finding's type. A transfer that cites a finding whose provenance is `introduced` or `undetermined`, or a finding no earlier verdict holds, refuses emission as `untransferable-provenance`, naming the finding, and writes nothing. A transfer with no evidence or no work item is still refused as `unsupported-transfer`. Check: suite, a mechanical and an advisory pre-existing finding admitted, and one refusal case each.
- **ANG-T2** A `--sweep` round is due when every mechanical finding of the latest round is settled as `fixed`, `rebutted` or `transferred`, and stays refused as `sweep-not-due` while any of them has no disposition. An advisory finding never holds the sweep, whatever its disposition. Check: suite, one mechanical finding per settling disposition, the undispositioned case, and a round that is due with a transferred mechanical finding beside an `advisory-deferred` advisory one.
- **ANG-T3** The fix dispatch states each finding's location and severity, and lists the blocking findings whose provenance is not `pre-existing` ordered `breaks`, `misleads`, `polish`, with ties in the verdict's order. Check: suite, a verdict whose findings arrive in the reverse order.
- **ANG-T4** The fix dispatch lists the mechanical findings whose provenance is `pre-existing` under their own heading and nowhere else. That section says each is transferred to a work item unless the criteria require this change to fix it. A verdict whose only mechanical findings are pre-existing still emits a dispatch. Check: suite, a mixed verdict and a verdict with only pre-existing findings.
- **ANG-T5** The `review-panel` skill body and the `review-verdict` skill body each state that a pre-existing finding is transferable whether or not it blocks, neither says a blocking finding cannot be transferred or can be deferred, and both stay within the skill-body cap. Check: a suite assertion on both bodies, and `make content-lint` exits 0.
- **ANG-T6** A campaign whose mechanical findings were all transferred ends terminal-clean through its sweep. A clean sweep envelope whose `prior_dispositions` transfer every mechanical finding of the earlier round is complete and terminal-clean under `round_status`, and it is not complete with one of those transfers left out. Check: `review-verdict` suite, the two cases, with the earlier round's envelope supplied.
- **ANG-T7** Emission of any round, a sweep included, refuses an `advisory-deferred` disposition on a mechanical finding as `undeferrable-blocking`, naming the finding, and writes nothing. The same disposition on an advisory finding is admitted. Check: suite, a mechanical finding deferred on a delta round and on a sweep that follows a later clean round, and the advisory case.
- **ANG-T8** The fix dispatch offers no deferral for a blocking finding. Its text before the advisory section names `fixed` and `rebutted` as the dispositions that close one and does not mention deferring. Check: suite, the dispatch of a verdict that holds a mechanical finding and an advisory one.

### Slice C: the emitter derives the trend

- **ANG-C1** For a checkpoint due after round N, the emitter derives the trend of section 5.6 from the verdicts of rounds N-1 and N alone and records it on that checkpoint's entry in `round.json`. Check: suite, each row of section 5.6's table, the last of which gives the earlier round no countable finding. Further cases add a pre-existing mechanical finding and an advisory `breaks` finding to the later round and assert the trend is unchanged, and use a window that holds a halted round. A second emission over the same verdicts records the same trend.
- **ANG-C2** Emission is refused as `bad-checkpoint` when the derived severity is rising, the derived count is falling and the checkpoint record's verdict is `continue-2-with-staffing-advice`. The same record over a window with any other derived trend is consumed. Check: suite, the first row of the table and two of the others.
- **ANG-C3** A trend that a checkpoint record asserts has no effect. A record with no `trend` member is consumed. A record that asserts falling severity over a window whose derived trend is rising severity and falling count is still refused when it carries the continue verdict. Check: suite, the two cases.
- **ANG-C4** When a checkpoint is due and no record is supplied, the `missing-checkpoint` refusal carries the derived trend for that checkpoint, in the shape `round.json` records. Check: suite, one case compared with the entry a later successful emission writes.

### Slice G: prgroom places a finding from its location

- **ANG-G1** A finding whose `location` names a line inside a diff hunk gets its inline comment on that line, whatever its claim and evidence say. A finding whose location has no line, or names a line outside every hunk, is placed by today's prose search, which takes the first `path:line` in its evidence, and then in its claim, that lands inside a diff hunk. It lands in the body alone when none does. A version 3 finding, which has no `location`, is placed as today. Check: suite, one case each, including a finding whose prose names a different line from its location and one whose first citation lands outside every hunk.

## 7. Order, and what the owner vets

| Slice | Needs | The owner vets |
| --- | --- | --- |
| A | nothing | the mandate text in `contracts.json` against section 5.1, and the comparison's results file, where the owner rules the uncertain and the sampled verdicts |
| V | nothing | the schema diff and the skill's Finding section |
| P | V, and the fixtures A adds | one emitted prompt, the 16 rows of examples in `contracts.json` against section 5.3, and the rulings in ANG-P4's results file |
| G | V | one posted verdict on a real pull request, with a comment at a finding's line. The slice bumps prgroom's release, which obliges the owner to reinstall the CLI before the next review round |
| H | V and P | one assembled envelope from a real round, read beside `git blame` for two of its findings |
| T | H | one fix dispatch holding a pre-existing finding, and the two skill sentences on transfers |
| C | H | the trend object in one `round.json`, checked by hand against that campaign's two verdicts |

P and H should reach users in one installer run. A tree that holds P without H is sound, but a malformed location there refuses assembly as `invalid-envelope`, which names no lens. H turns that refusal into `bad-report`, naming the lens and the finding.

## 8. Admission record

**Prevents.** Correctness-lens recall resting on one unstructured mandate, so that removed behaviour, unchanged callers and wrapper drift are found only by luck. Findings without a location or a severity, which leave trend checkpoints guessing and make the fix dispatch re-locate every finding. The owner's provenance decision adds a third failure, a campaign that can only fix or falsely rebut a defect that predates its change.

**Cost.** This spec. No round gains a model call. Each prompt grows by about 350 tokens, and the correctness prompt by about 280 more. Assembly needs the repository and a few git calls per finding. The envelope gains three required fields, and three scripts, the schema, the contracts file and one package change to read or write them. Slices A and P spend 27 recorded frontier runs once, and one scorer call for each placed finding of a run from another vendor's model. Slice G needs a prgroom release and a reinstall by the owner. A campaign in flight when version 4 deploys starts again at round 1.

**Remove if.** A measured comparison shows the angled mandate finds no more confirmed correctness findings than the plain mandate. ANG-A2 is that comparison at adoption, and its fixtures stay in the tree so it can be run again. The stored envelopes of both versions allow the same comparison across real campaigns. The fields are also removed if the verdict harvester of charter slice S8 (the prgroom carve) supplies severity and location from its own analysis. The scorer of section 6 is removed, and the owner rules every placed finding again, if a measured run shows it differing from the owner on more than one sampled verdict in five.

## 9. Work breakdown

```toml work-breakdown
[[item]]
key = "correctness-angles"
noun = "feat"
priority = "P2"
title = "The correctness lens hunts along five named angles"
acceptance = "ANG-A1 and ANG-A2 of docs/specs/2026-12-12-review-panel-angles-severity.md hold: the correctness prompt carries the five angles and no other lens's prompt does, and the recorded 18-run comparison on the three seeded fixtures shows the angled mandate detecting strictly more seeded defects than the plain mandate."
description = "Slice A of the spec. Edits the correctness mandate in review-panel's contracts.json and adds the three fixtures and the recorded runs under the skill's evals/angles directory. No dependency. If the comparison fails, the mandate edit does not merge and the record goes to the owner. Admission record: the spec's section 8."
[[item]]
key = "verdict-schema-v4"
noun = "feat"
priority = "P2"
title = "The verdict envelope carries severity, location and provenance at version 4"
acceptance = "ANG-V1 to ANG-V5 of docs/specs/2026-12-12-review-panel-angles-severity.md hold: a version 4 envelope requires the three fields on every finding and admits no key the spec does not name, every version 3 envelope still validates, any other version is refused, round_status reads neither severity nor provenance, and the review-verdict skill body states the fields within its cap."
description = "Slice V of the spec. Changes review-verdict's verdict.schema.json, its suite and its SKILL.md, whose body is at the 2,000-token cap, so added text replaces text. No dependency. Admission record: the spec's section 8."
[[item]]
key = "prompt-severity-location"
noun = "feat"
priority = "P2"
title = "Every lens prompt asks for a severity and a location under one shared rubric"
acceptance = "ANG-P1 to ANG-P5 of docs/specs/2026-12-12-review-panel-angles-severity.md hold: every prompt carries the same rubric and location rule and its own lens's three examples, a contracts file missing an example is refused, a prose fix is admitted when the finding's location names the Markdown file, and in the recorded nine runs the correctness seat labels and locates each seeded defect as its key states in at least two of three runs per fixture."
description = "Slice P of the spec. Changes review-panel's emit_prompts.py and contracts.json. Depends on verdict-schema-v4 and on the fixtures correctness-angles adds. Reaches users in the same installer run as harvester-provenance. Admission record: the spec's section 8."
[[item]]
key = "harvester-provenance"
noun = "feat"
priority = "P2"
title = "The harvester checks each finding's fields and records its provenance from git blame"
acceptance = "ANG-H1 to ANG-H10 of docs/specs/2026-12-12-review-panel-angles-severity.md hold: assembled envelopes are version 4, a malformed finding refuses assembly, provenance follows the spec's table for line, path-only, deleted-file and unresolvable locations and for a finding that cites a changed line, an evidenced mechanical finding keeps its type whatever its provenance, lens-written provenance and unknown keys never reach the envelope, an unreadable repository refuses assembly, and the emitter refuses a version 3 prior verdict."
description = "Slice H of the spec. Changes review-panel's assemble_verdict.py, one check in emit_prompts.py, and harvest.md. Depends on verdict-schema-v4 and prompt-severity-location. Admission record: the spec's section 8."
[[item]]
key = "transfer-pre-existing"
noun = "feat"
priority = "P2"
title = "A pre-existing finding can leave a campaign as transferred, blocking or not"
acceptance = "ANG-T1 to ANG-T8 of docs/specs/2026-12-12-review-panel-angles-severity.md hold: a transfer is admitted exactly for a finding recorded as pre-existing, a deferral on a mechanical finding is refused, a transferred mechanical finding no longer holds back the sweep, a clean sweep after a round settled that way is terminal-clean, the fix dispatch states location and severity, lists pre-existing findings in their own section and offers no deferral for a blocking finding, and both skill bodies state the rule within their caps."
description = "Slice T of the spec. Changes review-panel's emit_prompts.py and emit_fix_dispatch.py and the transfer and deferral sentences of the two skill bodies, both at the 2,000-token cap, and adds two cases to review-verdict's suite. Depends on harvester-provenance. Admission record: the spec's section 8."
[[item]]
key = "derived-trend"
noun = "feat"
priority = "P2"
title = "The emitter derives the checkpoint trend from the stored verdicts"
acceptance = "ANG-C1 to ANG-C4 of docs/specs/2026-12-12-review-panel-angles-severity.md hold: the trend is derived from the two rounds of a checkpoint's window and recorded in round.json, the continue verdict is refused on rising severity with falling count as derived, a trend the record asserts has no effect, and the missing-checkpoint refusal carries the derived trend."
description = "Slice C of the spec. Changes review-panel's emit_prompts.py and the checkpoint section of harvest.md. Depends on harvester-provenance. Admission record: the spec's section 8."
[[item]]
key = "prgroom-location-anchor"
noun = "feat"
priority = "P3"
title = "prgroom post-verdict places a finding's inline comment from its location field"
acceptance = "ANG-G1 of docs/specs/2026-12-12-review-panel-angles-severity.md holds: a finding's inline comment lands on its location's line when the diff holds that line, and a finding with no usable location, a version 3 finding included, is placed by the prose search as today."
description = "Slice G of the spec. Changes packages/prgroom's lifecycle/post_verdict.py and bumps the package release, so the owner reinstalls the CLI before the next review round. Depends on verdict-schema-v4. Admission record: the spec's section 8."
```
