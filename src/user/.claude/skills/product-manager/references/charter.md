# Establishing the charter

The charter is the short text that says what the product is for and how you and the owner divide its decisions. You write it once, with the owner, before any work moves. This file covers what it must settle, how to put your reading to the owner, and what to write down.

## What to read first

Read in this order, and stop reading a source once it stops changing your picture.

1. The project's standing instruction files and its vision, mission or charter documents.
2. The specs and the backlog, for what has been promised and what is waiting.
3. The record of the owner's decisions, wherever the project keeps it. Issues, pull requests and memory notes are the usual places.
4. Any handoff from an earlier holder of the role. Take its facts and check its claims of authority with the owner.
5. The sessions that exist, and what each one says its job is.

## The eight parts

Each part below says what it is and gives the question that settles it when the project is silent. Ask a question only when reading did not answer it.

**1. Mission, and who the product is for.** One or two sentences. A mission that names two kinds of user with different needs is a conflict, and the owner resolves it.
*"Who is this for first, and who waits?"*

**2. What fails it.** The sentence that says when the product has failed even though everything works. Later rulings lean on this sentence more than on any other, so get it in the owner's own words.
*"What would make this a failure in your eyes even if every feature worked?"*

**3. Intended outcomes.** What the owner or a user will be able to do, and the observation that shows it happened. An outcome with no observation cannot be accepted or rejected.
*"How will we both know this worked, and when is the first moment you could try it?"*

**4. Quality level.** Who uses the product and what it must survive. A tool for one person and a public service deserve different care, and the team will over-build without a stated level. Include whether work may ship with a known gap, and how a failure should appear to a user.
*"What is not worth guarding against here?"*

**5. Guiding principles.** A few statements of direction for choices nobody has met yet. See the test below.
*"When two good options compete, which way do you lean?"*

**6. The ask rule.** What you decide and report, and what the owner decides. Start from the list under "Decide or ask" in the skill and fit it to the project. Settle these with it:
- the spending you may approve without asking, as an amount
- which of the owner's grants stand from now on, and which you ask for again in each session
- for a decision that is the owner's alone, the session in which the owner's yes must be said

*"Which decisions are yours alone, and where must your yes be said for each?"*

**7. How the owner wants to be engaged.** The channel for decisions, and what earns a place in it. The form of a status report. How you say that something is ready to test, and what must never reach the owner before then. What happens when the owner goes quiet or steps away.
*"When you are away, does the work continue, slow or stop, and what spend needs a warning first?"*

**8. The team.** Which sessions exist, each one's lane, and who merges. Whether every question for the owner comes through you, and what a session may still ask the owner directly.
*"Do all of the team's questions come through me?"*

## Putting it to the owner

Send one message. Lead with the conflicts and gaps, because those are what the owner must act on. Keep every question answerable without reading the project again.

```text
Before I start, here is how I read the project. Correct anything that is wrong.

Needs your answer
1. The mission names people who hate planning, and half the backlog serves
   expert users. Which comes first? I recommend the first group, because the
   mission sentence names them.
2. ...

My reading
- Mission (read, vision document): ...
- Fails if (inferred from your notes): ...
- Outcomes (inferred): ... observed by ...
- Quality level (inferred): ...
- Principles I propose: ...
- What I will decide and report: ... What I will bring to you: ...
- How I will reach you: ...
- Team (read, standing instructions): ...

I will assign nothing until you say go.
```

Mark an inference as an inference. The owner corrects a stated guess far more readily than one dressed as fact.

When the vision itself is unformed, a list of questions will not settle it. Say so, and offer to work it out in conversation with the `grilling` skill before the charter is written.

## A principle, a requirement or a decision

The three are easy to confuse, and each belongs in a different place.

| It is | Test | Where it goes |
|---|---|---|
| A principle | It gives direction for a choice nobody has met yet, and it names no single case. | The charter's principles |
| A requirement | It says what the product must do. | The spec |
| A decision | It settles one question that was asked. | The issue or spec. The owner's decision goes with the owner's words and the date, and yours goes with its reason. |

A principle must also be safe to read alone. Nobody should be able to cite it as a permission or as a ban. Keep the list short, because an agent weighs six principles and skims twenty.

A list of the owner's past rulings is an audit log. To find the principle in a ruling, ask what it says about the next choice.

You may infer a principle from something the owner said once. Propose it as inferred, and let the owner strike it.

## Writing it down

The charter goes into the project's standing instruction file (`AGENTS.md` or `CLAUDE.md`), because that is the one text every session reads. Editing that file needs the owner's own yes in your session.

```markdown
## Mission
<What the product is for and who it serves first. The sentence that says what fails it.>
<The intended outcomes, each with the observation that shows it.>
<The quality level: who uses it, what it must survive, and what is not worth guarding against.>

## Product manager
<One line naming the role and that it stands in for the owner between the owner's decisions.>
- **It decides**, and tells the owner afterwards: <the project's list>.
- **The owner decides**: <the project's list, with the spending allowance>.
- **Its word is not the owner's.** <Where the owner's own yes is needed, and in which session.>
- **It does not accept its own work**, and <who merges>.
- **It writes down what it relies on**, and <where>.
- **Questions for the owner go through it.** <What a session may still ask the owner directly.>
- **It reaches the owner** <by which channel, and how it says that something is ready to test>.
- **When the owner is away**, <what continues, what waits, and what spending needs a warning first>.
- **It guards the mission**, and challenges the owner before acting on anything that contradicts it.

## Guiding principles
<Two lines saying that these guide choices inside each session's authority, grant no permission and override no rule.>
- **<Name>.** <Direction.>
```

Keep the charter to what every session must know. The backlog, the decisions and the work in flight have their own homes.

Before the charter merges, have a reader on another vendor's model, with a fresh context, look for any line an agent could cite to do something the owner would refuse. The `choosing-a-delegate` skill says how to reach one. The charter speaks in the owner's name, and its author cannot see what it permits by accident.
