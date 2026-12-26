---
name: review-verdict
description: The typed JSON envelope a code-review round emits. Use when authoring or validating a review verdict, or when deciding whether a round is complete and free of blocking findings.
admission:
  prevents: Review results that live only in conversation — untyped and unauditable, so a reader cannot tell whether the verdict is stale, was posted by the reviewer it claims, or silently skipped a lens or an unresolved earlier finding.
  cost: Every review round must emit a JSON artifact and validate it against this schema before its result counts.
  remove_when: The merge-eligibility evaluator enforces this contract mechanically end to end, including the cross-artifact checks a person performs by hand today.
---

A review verdict is the machine-readable result of one code-review round, keyed to the git head
commit it reviewed: what was looked at, through which lenses, and what is still outstanding.

## Envelope

All fields are required except `halt`.

| Field | Type | Meaning |
| --- | --- | --- |
| `schema_version` | `"3"`, `"4"` | Version of this contract. |
| `artifact_class` | string | What was reviewed; selects the roster staffing draws from. |
| `round` | integer ≥ 1 | Which round this is for the claim. |
| `base_sha` | 40-hex | Commit the diff was taken against. |
| `head_sha` | 40-hex | Reviewed head. The verdict is valid only for this commit. |
| `claim_id` | non-blank string | The completion claim this round adjudicates. |
| `retained_categories` | array of strings | Carried forward from earlier rounds; empty asserts "nothing retained". |
| `staffing_record` | object | The staffing decision the round was dispatched from. |
| `lenses` | array | One entry per staffed lens, green ones included. At least one unless the round halted. |
| `prior_dispositions` | array | What happened to each earlier mechanical finding. Empty on round 1. |
| `verdict` | `"clean"`, `"findings"`, `"halted"` | Round-level result. |
| `findings` | array | Empty when `clean`, non-empty when `findings`, unconstrained on a halt. |
| `halt` | object | Present exactly when `verdict` is `"halted"`. |

Digests are `sha256:` plus 64 lowercase hex characters.

### Staffing record

`staffing_record` carries `digest`, the digest of the staffing record's raw bytes, plus an optional
non-blank `path` hint. A record edited afterwards no longer matches. Checking that record against
the class roster is the panel's job.

### Lens entry

Each entry carries `lens`, its own `verdict` of `clean` or `findings` — only the round halts, never
a single lens — and `vendor`, `transport` and `model`, recording what **actually** produced the
report, never what the lens registry declared. A lens reports exactly once; a second entry is
rejected (`duplicate-lens`).

An optional `substitution` appears only when a lens ran on something other than its declared entry,
holding `declared_transport`, `declared_model`, a mandatory non-blank `reason`, and
`transport_error`, the verbatim error the declared route returned.

**Vendor diversity is derived, never stored.** One distinct `vendor` across `lenses` means the panel
collapsed — a reader's observation, not a validation error.

### Finding

A finding carries an `id` unique within the artifact, its `lens`, a `type` of `mechanical` (blocks)
or `advisory` (never blocks; routes to the backlog), the `ac` it judges against, a `claim`, and
`evidence` such as `tests/test_parser.py::test_trailing fails at this head`. `evidence` is mandatory
and non-blank for `mechanical`, and optional for `advisory`.

Version 4 also requires three fields on every finding. None of them affects blocking.

| Field | Value | Written by |
| --- | --- | --- |
| `severity` | `breaks`, `misleads` or `polish`: the consequence of leaving it unfixed | the lens |
| `location` | `path` from the repository root, and `line` ≥ 1 unless it concerns the whole file | the lens |
| `provenance` | `introduced`, `pre-existing` or `undetermined`, judged against `base_sha` | the harvester |

`downgraded_from: "mechanical"` marks an advisory the harvester demoted because the lens called it
mechanical with no evidence. Only an advisory may carry it.

### Prior disposition

An entry carries `round`, the finding `id`, a `disposition`, and where required `evidence`,
`work_item` or `artifact`. `disposition` is `fixed`, `rebutted`, `advisory-deferred`, or
`transferred`.

`evidence` is required and non-blank for `rebutted`, and for `fixed` when `artifact_class` is
`typed-code`, where it names the test and the fails-without/passes-with observation, or a prose
fix carries `artifact`, the Markdown file the finding's location, claim or evidence names. Other
classes leave it optional on `fixed`.

`transferred` moves a pre-existing, non-blocking defect out of the campaign, and requires both
`evidence` stating why the criteria do not require this change to fix it, and `work_item`. Either
half alone lets a live defect leave unowned.

### Halt

`reason` selects the shape. A transport failure:

```json
{"reason": "transport-failure",
 "failures": [{"lens": "security", "transport": "openrouter", "error": "402 Insufficient credits"},
              {"lens": "security", "transport": "codex", "error": "401 Missing bearer auth"}],
 "abandoned_lenses": ["test-adequacy"]}
```

`failures` carries at least two entries — a dispatch died on its route and the failover died too —
each naming its `lens`, `transport` and the verbatim `error`. A failure a successful failover
recovered from belongs on that lens's `substitution` instead.

An upstream defect, where a finding indicts the criteria the round measures against:

```json
{"reason": "upstream-defect", "indicted_finding": "f3",
 "indicted_artifact": "docs/specs/parser-rewrite.md",
 "artifact_digest": "sha256:7e2b…", "abandoned_lenses": []}
```

No further round is run: each would measure against a ruler known to be bent. `artifact_digest` is
the digest of the indicted artifact's content at the halt. A resume recomputes it and is refused
when it is unchanged. This shape carries no `failures`.

`abandoned_lenses` is required on both shapes, even when empty, and names the staffed lenses the
round never dispatched.

A halted round's findings are real and still not a verdict on the change.

## Where a verdict is posted

Outside the reviewed branch: a submitted, comment-only pull request review by the reviewing
GitHub App, pinned to the reviewed head, inline comments only for the findings that name a line;
the App approves separately. Its body summarises the round above a collapsed `json` block: the
envelope is that block, verbatim, not the whole body. Any other identity's payload is not a
verdict, and one whose `head_sha` is not the current head is stale and treated as absent.

## When a round is complete

A `halted` verdict is incomplete by construction. Every other verdict must pass all five:

1. **Base sync** — `base_sha` equals the merge base of the branch and its target; a mismatch means
   the reviewer read an unsynced checkout.
2. **Retention declared** — `retained_categories` is explicitly present, empty or not.
3. **Live and authentic** — schema-valid, App-posted, `head_sha` equal to the current head.
4. **Lens coverage** — `lenses` covers exactly the staffed set in the referenced staffing record.
   Silence never counts as a clean lens; a lens that died and was never re-dispatched leaves the
   round incomplete.
5. **Ledger coverage** — `prior_dispositions` accounts for every `mechanical` finding from every
   prior round's posted verdict.

**Terminal-clean** = a complete, unhalted round carrying zero `mechanical` findings — `verdict`
`clean`, or `findings` that are all advisory.

`round_status` in `validate_verdict.py` decides both. Its caller supplies the current head, the
merge base, the pull request's other envelopes and any staffing record. Without one, it reports
lens coverage as not compared. The caller still checks App authorship and picks the round to judge.

## Validating

From this directory (without `uv`: `pip install jsonschema`, then run it under `python3`):

```bash
uv run validate_verdict.py path/to/verdict.json [--staffing path/to/staffing.json]
```

The staffing record may also be a second positional. Given one, the validator also checks its
digest against the verdict's, and lens coverage.

Stdout is JSON: `{"valid": true}` or `{"valid": false, "errors": [{"code", "path", "message"}, …]}`.
Error codes are `unreadable`, `invalid-json`, `schema`, `duplicate-finding-id`, `duplicate-lens`,
`staffing-digest-mismatch`, `lens-not-staffed`, and `staffing-coverage-gap`. Exit 0 valid,
1 invalid, 2 unreadable or unparseable. Output is deterministic.
