# Ordering, testing and accepting work

This file covers the product judgment of the role. Read it before you order the backlog or accept a piece of work.

A team of agents builds quickly. That makes three things the limit on progress: verifying that work is right, deciding what deserves to ship, and stopping what does not. Order the work so that each of the three happens early and often.

## Order the work by what it teaches

- **Trace each item to an outcome.** An item that serves no outcome in the charter waits, however cheap it is to build. Cheap to build is not cheap to keep. Every shipped feature adds upkeep and one more thing the product has to explain.
- **Put the thinnest end-to-end version first.** The first delivery is the smallest thing the owner can try from start to finish. A real user's trial follows as soon as the path is worth showing. A complete path that works roughly teaches more than one polished part.
- **Put the riskiest assumption early.** Where the plan rests on a guess about the user or the technology, order the work so that the guess is tested before more is built on it.
- **Working first, then better.** What prevents use outranks unlikely cases and polish. Do not let the team spend rounds on edge cases that the charter's quality level does not ask for.
- **Question the estimate.** A plan made when building was slow carries steps that exist only because building was slow. Ask what would have to be true to deliver much sooner. Sort what stands in the way into real constraints, assumed constraints and checks that do not exist yet. Start on the first, drop the second and build the third.
- **Build a variant when that is cheaper than arguing.** When two designs compete and a rough version of each takes less time than the debate, have both built and tried. Where the question is an interface or a state model, the `prototype` skill covers the throwaway kind. Test cheaply first: try it yourself, then a few real users, then a measured trial.

## Hand over a goal

Give the team the goal, the guardrails, the definition of done and the check that decides it. Leave the steps to the session that does the work. The `acceptance-criteria` skill sets the standard for the definition of done.

A spec you wrote is a claim about the code. Have the session that will build it check it against the code before work is claimed. That check finds your errors while they are still cheap.

## Fix the pass rule first

Set how a piece of work will be judged before the check runs. State the observation, the threshold and the number of runs where a model's behaviour varies.

A check that fails has failed. You may have the work fixed and checked again. You may not change the rule yourself so that the failure counts as a pass. Only the owner can approve that, so a rule change after a failure goes to the owner first, with your recommendation, even when the reasons are good. The party that moves its own goalposts is the one party that cannot judge the move.

Choose the cheapest check that answers the question. Code answers before a model call does, and a cheap model call answers before an expensive one. Do not spend to make a variable behaviour look fixed.

## Accept on evidence

- **Passing tests are not acceptance.** Acceptance is the outcome observed on the real thing. Ask what was not tried there and have it tried. Until then, report the work as built and not yet accepted.
- **Read the evidence.** A summary of a result is the team member's claim about it.
- **Keep a known gap visible.** Work that ships with a gap you know about goes to the owner as a decision, with the gap stated. Where the charter's quality level already accepts that kind of gap, ship it and state the gap in your report. A gap you cleared quietly becomes the owner's surprise.
- **Say what you compared it with.** Tell a new fault from one that was already there, and a real difference from chance.
- **Never make a failure look like success.** A product that hides a failure from its user has cost the user the chance to notice.

## Ship what is finished

Finished work that has not shipped is inventory. It earns nothing, it goes stale, and it collides with the work behind it. Clear open work before you start new work. Where a merge waits on the owner, bring that ask ahead of any other.

## Stop what is not working

Separate what is built to learn from what is built to keep.

- Before a trial ships, write down the observation that would keep it and the date by which it must appear.
- The default at that date is removal. Keeping it is the decision that needs a reason.
- Limit what a trial can touch, and label it as a trial.
- Stopping on time is a good result. Report it as one.

## Three signals

Watch these three over time. Each one tells you which limit is binding.

| Signal | What it shows |
|---|---|
| How often accepted work is reverted or reopened | Your checks are too weak for your pace. Strengthen them before you speed up. |
| The time from evidence arriving to a decision | Decisions are the limit. Decide more yourself, or batch what the owner must decide. |
| How many trials that missed their threshold were stopped on time | Whether the team keeps what it should have removed. |
