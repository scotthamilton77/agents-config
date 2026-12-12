---
name: domain-modeling
description: Build and sharpen a project's domain model. Use when the user wants to pin down domain terminology or a ubiquitous language, record an architectural decision, write or edit a GLOSSARY.md or an ADR, or when another skill needs to maintain the domain model.
admission:
  provides: The mechanics of maintaining a domain model during a design session — where the glossary and decision records live in single- and multi-context repos, how to challenge a stated term against the recorded one, and the three-part test a decision must pass before it earns an ADR — reachable by every skill that designs, rather than only by the one session that used to inline them.
  cost: A glossary and decision records created in the user's own repository, which they maintain from then on.
  remove_when: Only one skill still invokes it, at which point the content folds back into that caller.
---

<!--
Source: skills/engineering/domain-modeling/
Upstream: https://github.com/mattpocock/skills @ 3e16bfa
Last sync: 2026-12-08
Drift policy: local-fork — GLOSSARY-FORMAT.md carries local additions, do not re-sync it
Note: the pin covers body bytes only; front matter is house-authored. This header and
the admission record are stripped at deploy. Ported at this pin: the GLOSSARY.md /
GLOSSARY-MAP.md rename (CONTEXT-FORMAT.md became GLOSSARY-FORMAT.md), and the ADR
"When a decision changes" section with the Status field dropped. Not ported: em-dash
removal, the bounded-context link, and bolding terms inside definitions. Local
additions in SKILL.md and GLOSSARY-FORMAT.md: the legacy CONTEXT.md / CONTEXT-MAP.md
fallback with its rename offer. ADR-FORMAT.md differs from the pin only in punctuation.

GLOSSARY-FORMAT.md diverges from the pinned file. Local passages, verified by diffing
against the pinned commit: in the Structure example, the `## Relationships`,
`## Example dialogue` and `## Flagged ambiguities` blocks and the term-description
placeholder; in Rules, the `Flag conflicts explicitly`, `Show relationships` and
`Write an example dialogue` entries, plus local rewordings of `Be opinionated` and
`Keep definitions tight`; and the legacy-name paragraph closing the
`Single vs multi-context repos` section. Upstream's `Bold other glossary terms inside a
definition` rule and its bolded example definitions are not taken. Everything else
reproduces the pin apart from punctuation. A blind resync would revert the local passages.
-->

# Domain Modeling

Actively build and sharpen the project's domain model as you design. This is the *active* discipline — challenging terms, inventing edge-case scenarios, and writing the glossary and decisions down the moment they crystallise. (Merely *reading* `GLOSSARY.md` for vocabulary is not this skill — that's a one-line habit any skill can do. This skill is for when you're changing the model, not just consuming it.)

## File structure

Most repos have a single context:

```
/
├── GLOSSARY.md
├── docs/
│   └── adr/
│       ├── 0001-event-sourced-orders.md
│       └── 0002-postgres-for-write-model.md
└── src/
```

If a `GLOSSARY-MAP.md` exists at the root, the repo has multiple contexts. The map points to where each one lives:

```
/
├── GLOSSARY-MAP.md
├── docs/
│   └── adr/                          ← system-wide decisions
├── src/
│   ├── ordering/
│   │   ├── GLOSSARY.md
│   │   └── docs/adr/                 ← context-specific decisions
│   └── billing/
│       ├── GLOSSARY.md
│       └── docs/adr/
```

Create files lazily — only when you have something to write. If no `GLOSSARY.md` exists, create one when the first term is resolved. If the repo has only a legacy `CONTEXT.md` or `CONTEXT-MAP.md`, use it and offer the user a `git mv` to the new name; never create a new `CONTEXT.md`. If no `docs/adr/` exists, create it when the first ADR is needed.

## During the session

### Challenge against the glossary

When the user uses a term that conflicts with the existing language in `GLOSSARY.md`, call it out immediately. "Your glossary defines 'cancellation' as X, but you seem to mean Y — which is it?"

### Sharpen fuzzy language

When the user uses vague or overloaded terms, propose a precise canonical term. "You're saying 'account' — do you mean the Customer or the User? Those are different things."

### Discuss concrete scenarios

When domain relationships are being discussed, stress-test them with specific scenarios. Invent scenarios that probe edge cases and force the user to be precise about the boundaries between concepts.

### Cross-reference with code

When the user states how something works, check whether the code agrees. If you find a contradiction, surface it: "Your code cancels entire Orders, but you just said partial cancellation is possible — which is right?"

### Update GLOSSARY.md inline

When a term is resolved, update `GLOSSARY.md` right there. Don't batch these up — capture them as they happen. Use the format in [GLOSSARY-FORMAT.md](./GLOSSARY-FORMAT.md).

`GLOSSARY.md` should be totally devoid of implementation details. Do not treat `GLOSSARY.md` as a spec, a scratch pad, or a repository for implementation decisions. It is a glossary and nothing else.

### Offer ADRs sparingly

Only offer to create an ADR when all three are true:

1. **Hard to reverse** — the cost of changing your mind later is meaningful
2. **Surprising without context** — a future reader will wonder "why did they do it this way?"
3. **The result of a real trade-off** — there were genuine alternatives and you picked one for specific reasons

If any of the three is missing, skip the ADR. Use the format in [ADR-FORMAT.md](./ADR-FORMAT.md).
