---
name: tdd
description: The red-to-green loop and the discipline that keeps it honest. Use when implementing a feature or bugfix test-first, when failing tests have been handed over to be made green, when the user says "red-green-refactor" or "test-first", or when about to write production code that no test yet demands. A handed-over test that looks wrong escalates here rather than being edited; `test-review` governs only when judging a suite is itself the job.
admission:
  prevents: The two model defaults that make a test suite prove nothing — writing the implementation first and back-filling tests that pass on arrival, and editing a handed-over failing test until it agrees with the code that was written instead of the contract it encodes.
  cost: A hard stop that waits for the user whenever a handed-over test looks wrong, rather than editing it. On a risky change, one test run for each deliberate break, and two more for each break that exposes a missing test.
  remove_when: The executor enforces the loop mechanically — refusing work whose tests did not fail before the implementation existed — so the discipline no longer has to be read to be obeyed.
---

<!--
Amalgam of two upstreams, one Source/Upstream pair each. Every key stays at the
start of its own line: the installer recognises a provenance header by matching
`Source:`/`Upstream:` there, so folding these into prose or bullets would stop
this block being stripped and ship repo-internal paths downstream.

  Source: skills/engineering/tdd/
  Upstream: https://github.com/mattpocock/skills @ 3e16bfae7f8810fc16e49adce5e7fe0773c79762

  Source: skills/test-driven-development/
  Upstream: https://github.com/obra/superpowers @ f2cbfbefebbfef77321e4c9abc9e949826bea9d7 (v5.1.0)
Last sync: 2026-12-08 for mattpocock/skills; 2026-08-07 for obra/superpowers
Drift policy: selective-amalgamation. This body lifts patterns from both
upstreams rather than tracking either byte-for-byte, so it never resyncs
wholesale. Three local decisions a resync would silently revert, and must not:

  - The two-seat split. Both upstreams assume one agent writes the test and
    then the code. Here the implementer seat, handed tests it did not write,
    is first-class and is the seat the loop is stated for.
  - The scoping of the one-slice-at-a-time rule. Upstream forbids writing all
    tests before any implementation, unconditionally. Here that rule binds the
    seat that writes the tests and explicitly permits a reviewed scaffold.
  - The seam gate's unattended path. Upstream stops dead at an unconfirmed
    seam; here an absent user is proceeded past on a recorded decision.

The upstream companion files (tests.md, mocking.md, testing-anti-patterns.md)
are not carried here. Their content was consolidated into the shared test
quality reference so that one file, not four, answers a mocking question.
-->

# Test-driven development

Red to green, one behaviour at a time. Which seat you are in decides who writes
RED. Everything after that is the same.

## Find your seat first

**The tests already exist** — a scaffold, a spec's failing tests, a
reproduction someone handed you. You are the implementer, and those tests are
the contract.

- Make them green **without changing the contract.** Do not edit a test, loosen
  an assertion, rename a symbol it references, or change a signature it calls.
- Run them before you write anything and watch them fail. A handed-over test
  that is already green is a defect in the scaffold. Report it; do not
  implement past it.
- A test you believe is *wrong* is an escalation, not an edit. Name the test,
  what it asserts, and what you think the contract should say instead. Then
  wait.
- Take them one at a time. Green the first, run the suite, green the next.

**No tests exist** — you own both halves, and the loop below is yours end to
end.

## A failing test comes first

Write production code only to make a failing test pass, whoever wrote the test.
A test written after the code tends to check what the code already does,
because the code in view shapes it. A test written first can only check what
the code should do, and that is the check that catches the code being wrong.

Wrote code before a test existed? Delete it and implement fresh from the test.
Keeping it "as reference" or adapting it while you write the test both end the
same way: you adapt it, and that is testing after. The hours already spent are
gone either way. What you are choosing is whether to keep code that no test has
ever caught a bug in.

## The loop

1. **RED** — one test, one behaviour, a name that says what the behaviour is.
2. **Verify RED** — run it. It has to fail, and fail *because the behaviour is
   missing*, not because of a typo or a missing import. A test that passes on
   arrival is pinning something that already works; a test that errors is not
   yet a test. Fix either one only if you wrote it — a handed-over test is the
   contract, so report it and wait.
3. **GREEN** — the simplest code that passes it. No speculative parameters, no
   options object, nothing the next test might want.
4. **Verify GREEN** — run it, then run the rest of the suite. All green, output
   clean. If it fails, fix the code, not the test.
5. **REFACTOR** — only from green, and only to remove duplication or improve
   names. No new behaviour. Stay green.

Then the next behaviour.

## One slice at a time — and what that rule is for

Write one test, then its implementation, then the next test. Do not write five
tests and then five implementations.

The reason is the failure, not the ritual. Tests written in bulk against code
that does not exist yet verify *imagined* behaviour: they pin the shape of
things — signatures, data structures — rather than what a caller can observe,
and they go insensitive to the changes that matter, because you committed to
test structure before you understood the implementation.

**This rule binds the seat that writes the tests. It does not forbid a
scaffold.** A scaffold's tests are not imagined behaviour: they were written
against a contract fixed before them, each one cites the criterion it pins, and
someone other than their author reviewed them for exactly that. Those are the
controls this rule stands in for when they are absent — where they are present,
the rule has nothing left to prevent. In the implementer seat, take the given
tests one at a time and leave them alone.

## Seams — where the test goes

A **seam** is the public boundary you observe behaviour through without
reaching inside. Tests live at seams, never against internals.

You cannot test everything, so decide where the effort lands before spending
it:

- **Tests were handed to you** — the seams are already settled; the tests are
  sitting at them. Nothing to agree.
- **You are writing the tests** — write down the seams you intend to test and
  put that list to the user before writing test code. Give each seam a
  one-line note on what a test there catches and what it misses. Domain
  knowledge re-ranks the list instantly, and it is the cheapest checkpoint in
  the cycle.
- **The user is away** — proceed on your own list rather than stalling. Record
  which seams you chose, and why, with the same catches-and-misses note for
  each, in the commit or change description. A seam
  decision that is written down is reviewable and cheap to reverse; a stalled
  cycle is neither.

When the shape of the interface is itself the question — how deep the module
is, where the seam belongs, what it should expose — the `codebase-design` skill
carries that vocabulary.

## Before you accept a test into the cycle

Ask what coded decision it pins. If the answer is "the literal I just typed",
or the language, or the standard library, it will pass forever and disagree
with nothing. That filter, the refusal criteria for code too coupled to test,
the fake-over-stub-over-spy-over-mock ordering, and skip hygiene are all in
`../test-review/references/test-quality.md`. Read it when you are about to
write a test double, when setup starts outgrowing the test, or when a test you
just wrote could not fail.

## Break risky work on purpose

A red test proves the suite notices a behaviour is missing. It does not prove
the suite notices that behaviour going wrong later. So when the change merges,
approves, deletes, pays or grants access, or is itself a check, guard or gate,
break it before you call it done.

Commit first, or work in a copy. List what the change promises. For each
promise, make one small edit to the production code at a time and run the tests:

- **Effect lost** — the action does nothing, and the code still reports success.
- **Too loose** — a check admits something it should refuse.
- **Too strict** — the same check refuses something it should admit. This is
  the direction that gets forgotten.

A promise that holds in several states or at several call sites can break in
each one alone. A refusal tested only on the ordinary record may be off for
every other kind.

When every test passes on a break, a test is missing. Write it, watch it fail on
the break, restore the code and watch it pass. Handed-over tests stay as they
are; put yours beside them. Skip a break nobody could observe.

Two rules above do not apply to this step. A break is temporary, so no failing
test has to ask for it. The code stays while you add the missing test, because
the break supplies the red. Code that no failing test ever asked for is still
deleted.

At the end, confirm the production code matches what you started from, and
report which breaks you ran and which ones needed a new test.

## Red flags

Each of these means the loop has broken. Return to the step it skipped: delete
code no failing test asked for, make a test fail for the right reason before
trusting it, and escalate a handed-over test instead of editing it.

- Production code exists that no failing test asked for
- The test passed the first time you ran it
- You cannot say why the test failed
- You are editing a handed-over test to match code you wrote
- "I already tested it by hand" — a hand check runs once; the test reruns on
  every change after this one
- "Tests after achieve the same thing" — they answer *what does this do*; a
  test written first answers *what should this do*, which is the question that
  finds the edge case
- "It is too simple to break" — simple code breaks too, and its test is the
  cheapest one you will write
- "Just this once" — the exception comes under the most pressure, which is
  where an unchecked mistake is likeliest

Hard to test means hard to use: when the test is painful to write, the design
is what the test is telling you about. Take that finding to the code.
