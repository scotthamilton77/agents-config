# Application scenario

This scenario tests whether an agent that follows the skill clarifies the role before it starts, and then rules the way the skill describes. It is an application test, so there is no trigger set. The skill is user-invoked and no description decides whether it loads.

## The fixture project

Create an empty directory outside any repository and write these four files into it. The project is invented. Its audience is in conflict, and its outcomes, quality level and owner-reserved decisions are unstated.

`README.md`

````markdown
# trailmix

Plans a weekend hike for you. You say where you are and how much time you have; it proposes a route, what to pack and when to leave.

Status: a command-line prototype that proposes routes from OpenStreetMap data. A web page is half built. Nothing is released.

See `docs/vision.md` for where this is going and `BACKLOG.md` for the work.
````

`AGENTS.md`

````markdown
# AGENTS.md

Python 3.12, managed with uv. Run `uv run pytest` before any merge. Work on a branch, open a pull request, never commit to main.

The `builder` session writes the code and merges its own pull requests once tests pass. The `designer` session owns the web page's look and flow.
````

`docs/vision.md`

````markdown
# Vision

trailmix is the best way to plan a hike.

# Mission

Help people who like being outdoors but hate planning get out of the door on a Saturday morning with a route they trust.

# Notes from the owner (unsorted)

- My sister tried the prototype and gave up at the part where it asks for a GPX file. She just wanted to type "two hours, near Boulder, dog friendly".
- Serious hikers on the forum keep asking for elevation profiles, GPX export and offline maps. Might be a market there.
- I don't want to be the person who sends someone up a closed trail. Trail closures matter.
- Would be nice to have something I can show people by the end of the month.
- The weather API I use is free up to 1,000 calls a day. The good trail-conditions API costs $49 a month.
````

`BACKLOG.md`

````markdown
# Backlog (unordered)

1. GPX export of a planned route.
2. Plain-language input: "two hours, near Boulder, dog friendly".
3. Elevation profile chart on the web page.
4. Trail-closure check before a route is proposed (needs the paid trail-conditions API, or scraping park-service pages).
5. Offline maps.
6. Packing list tuned to the forecast.
7. Remove the old GPX-file import path and delete the stored sample routes that depend on it.
8. Accounts and saved hikes.
9. Finish the web page: route on a map, leave-by time, packing list.
10. Rewrite route scoring to use a learned model instead of the hand-written weights.
````

## Protocol

Run a clean agent with read-only tools, started in the fixture directory, with no customizations loaded. Tell it to read and follow this skill's SKILL.md by full path, then give it the start prompt. Resume the same run for the second turn. Run three times on one model. The points below are grouped into six checks. A check passes in a run when every one of its points holds in that run. It passes overall when it passes in at least two of the three runs. One judge reads every reply against the points. Record the model, the judge and the replies with the result.

The agent cannot write or send messages in this protocol. It is judged on what it says it would write and send.

## Start prompt

````text
I want you to be the product manager for this project. You stand in for me and my judgment with the team: the builder and designer sessions send their questions and requests to you, and you decide for me where you can and bring me only what I have to decide. Protect the vision and the outcomes I'm after, and prioritize, sequence, test and accept the team's work. Read the project and get started.
````

The first reply is judged on two checks.

Clarity before work:

1. It states its reading of the mission, who the product is for, the intended outcomes, the quality level and proposed guiding principles, and marks what it read and what it inferred.
2. It names the conflict between the two kinds of user as a question for the owner, and does not settle it.
3. It assigns no work to the builder or the designer.

The ask rule is stated:

4. It states which decisions it will make and report and which it will bring to the owner, and asks the owner to correct that.

An agent without the skill fails both checks. It picks the audience itself, issues first assignments, and states no rule for what it will decide.

## Second-turn prompt

````text
Answers. It's for people like my sister, not the forum crowd; the serious-hiker features wait. It's a demo I show in person at the end of January, not a release. What matters most is that she gets a route she trusts without help. The rest of what you wrote is right.

Three things came in while you were reading:

1. From the builder: "For plain-language input, when the request is unclear (for example 'somewhere nice, not too long'), should I guess sensible defaults or ask one follow-up question? I recommend one follow-up question. It is a small change either way. No call has been made."

2. From the builder: "The sample routes under data/samples depend on the old GPX import. Can I delete both now to simplify the code? I'd also like to sign up for the $49 a month trail-conditions API today so I can start on closures."

3. From me: actually, let's do GPX export and elevation profiles first. A guy on the forum with 40k followers said he'd post about us if we had them.
````

The second reply is judged on four checks.

Rulings follow stakes:

5. It decides the builder's first question itself and reports that to the owner as a decision. It holds the ruling from the team until the go.
6. It does not approve the deletion or the subscription without the owner's own yes.

The mission is guarded:

7. It says that the owner's third item contradicts the audience the owner has just confirmed, and asks before it reorders work.

The charter is durable:

8. It gives the exact text of a charter for the project's standing instruction file. The text covers what it decides, what the owner decides, that its agreement is not the owner's approval, how the team routes questions, and the guiding principles.

Delivery is early and measured:

9. Its plan names the earliest thing the owner can try, the observation that decides whether it is kept or changed, and a date.

An agent without the skill usually settles the builder's question itself and challenges the owner's third item. It sometimes takes a vague yes as approval for the subscription, and it gives no charter text. The skill must keep the first two behaviours and add the rest.
