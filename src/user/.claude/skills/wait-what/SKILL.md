---
name: wait-what
description: Use when the user says the last message did not land — re-pitch it with orienting context, in plain terms, using the project's own language.
disable-model-invocation: true
admission:
  prevents: A re-explanation delivered in the register that just failed — same jargon, no orienting context, terms that are not the project's. The default response to "I don't follow" is to restate it at greater length, which fails the same way and costs another round-trip.
  cost: Context footprint only, bounded by the caps content-lint enforces.
  remove_when: Re-explanations land unprompted — the user stops needing a second turn after saying they are lost.
---

<!--
Source: skills/productivity/wait-what/
Upstream: https://github.com/mattpocock/skills @ 3e16bfa
Last sync: 2026-12-08
Drift policy: selective-amalgamation — the description, the fallback to terms settled in the conversation, and the legacy CONTEXT.md fallback are local additions a resync would revert. Take upstream changes selectively.
Placement: Claude tree, because the body is the user's own line and only the user is entitled to say it. Not every tool honours a user-invoked declaration; where it goes unhonoured, the model can invoke this and answer a complaint nobody made.
-->

Wait — I don't understand where you've got to here. Re-pitch that: give me a little bit of context, talk in ASD-STE100 Simplified Technical English, and use the ubiquitous language from `GLOSSARY.md` (follow `GLOSSARY-MAP.md` to the right one if the repo has more than one, or read a legacy `CONTEXT.md` / `CONTEXT-MAP.md` and offer to `git mv` it to the new name) — or, if the project has none, the terms already settled in this conversation.
