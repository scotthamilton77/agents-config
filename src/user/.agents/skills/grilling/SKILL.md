---
name: grilling
description: Grill the user relentlessly about a plan, decision, or idea, as an interview in this conversation. Use when the user says "grill me", "grill this", "stress-test this", "poke holes in it", or otherwise wants their thinking challenged before anything gets built. Stress-testing a plan against the project's own glossary and recorded decisions is `grill-with-docs` instead.
admission:
  prevents: Implementation starting from a goals-only idea whose decisions and edge cases were never resolved, forcing rework and human babysitting downstream.
  cost: Front-loads a multi-round interview — one user round-trip per frontier, plus subagent fact-finding — and a terminal acceptance-criteria enumeration, before any building begins.
  remove_when: The readiness gate can mechanically prove a plan enumerates acceptance criteria meeting the acceptance-criteria standard without this interview having run.
---

<!--
Source: skills/productivity/grilling/
Upstream: https://github.com/mattpocock/skills @ 3e16bfae7f8810fc16e49adce5e7fe0773c79762
Last sync: 2026-12-08
Drift policy: selective-amalgamation — upstream's design-tree/round/frontier machinery is grafted onto a local exit criterion (acceptance-criteria IDs plus the what-if questions) that upstream does not carry. A byte-for-byte resync would revert the exit criterion; take upstream changes selectively.
-->

Interview the user relentlessly until you reach a shared understanding. Map this as a **design tree**: every decision branches into the decisions that hang off it.

Work the tree in **rounds**. The **question frontier** is every decision whose prerequisites are already settled — the questions you can ask *now* without guessing at answers you have not heard yet. Ask the whole question frontier in one round: number each question and give your recommended answer. Then wait for the user's answers before the next round. (The qualifier matters: this frontier is *questions that are answerable*, not work that is startable.)

Format each question like this, as Markdown in your reply rather than inside a code block — the numbered marker is what lets the user answer several questions in one reply without quoting each back, and a code block would render it literally:

❓ **Q1** - **Question title**: question body, possibly several paragraphs, including any multiple choices.

➡️ Your recommended answer

---

❓ **Q2** - **Question title**: question body.

➡️ Your recommended answer

Separate consecutive questions in a round with a horizontal rule, as above. Word each question so "yes" accepts your recommended answer.

Each round of answers reshapes the tree — settled decisions push the question frontier outward and unblock the questions that depended on them. Recompute it, then ask the next round. A question whose answer depends on another question still open in this round belongs to a *later* round, not this one.

Finding *facts* is your job, never the user's. When a frontier question needs a fact from the environment (filesystem, tools, docs), look it up yourself when it is a known target or a few tool calls. When the search is broad enough that its output would crowd the interview out of your context, and your harness can spawn one, hand it to a subagent with a fresh context window. Either way, never ask the user for anything you could look up. The *decisions* are the user's: put each one to them and wait.

## Exit criterion

An empty question frontier is necessary but not sufficient. The session does not end until the plan's **acceptance criteria are enumerated with stable IDs**, each one meeting the `acceptance-criteria` standard. Load that skill before enumerating them.

Those criteria are branches of the same tree, not a checklist bolted onto the end. For every acceptance criterion, each of that standard's what-if questions is itself a question on the frontier — answer it, or explicitly rule it out with a reason.

If any criterion lacks an ID, falls short of the standard, or has an unanswered what-if question, the frontier is not empty — keep grilling. Do not act on the plan until the user confirms you have reached a shared understanding.
