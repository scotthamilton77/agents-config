# Two measurements of the correctness seat on three seeded bugs

The correctness seat of a review panel is given a mandate, a paragraph that says what to judge. This
folder holds two measurements of that seat. Both use the same three fixtures, and each fixture seeds
one bug.

## First measurement: five bug-hunting angles, compared with the plain mandate

It tests whether a mandate that also lists five places to look finds more seeded bugs than the plain
one. The five are each changed line, removed behaviour, callers and callees, language pitfalls, and
wrappers.

The comparison ended level. The reviewer found the seeded bug in nine of nine runs under the plain
mandate and in nine of nine under the angled one.

Both arms were at the ceiling, so this result neither supports nor refutes the angles. The rule set
before the runs was that the angled mandate ships only if it finds more, so the skill ships the plain
mandate. Telling the two apart would take bugs that the plain mandate sometimes misses.

Every run used `gpt-6.1-sol` at high effort. There are three fixtures, and each arm read each of them
three times. `mandate-comparison/runs/` holds what each run returned. `mandate-comparison/results.json`
holds which findings were counted, who judged them, and the verdict.

## Second measurement: severity and location

Every lens prompt asks the reviewer to label each finding `breaks`, `misleads` or `polish`, and to
give the file and line the defect is on. This measurement tests whether the correctness seat does
both for the seeded bugs, under the mandate the skill ships. All three bugs are ones a reviewer
should label `breaks`.

A run counts when one finding locates the bug on the seeded lines, describes the seeded wrong
outcome and is labelled `breaks`. There are three runs of each fixture. The rule set before the runs
is that at least two of the three must count on every fixture, or the severity and location request
does not ship.

The measurement passed. All three runs counted on every fixture.

The result covers the top level alone. The reviewer labelled every finding in these runs `breaks`,
the seeded bugs and the rest alike, so it does not show that the reviewer tells the three levels
apart. That would take fixtures whose bugs belong at the lower levels.

Every run used `gpt-6.1-sol` at high effort. `severity-and-location/` holds the runs and the
judgements in the same layout as `mandate-comparison/`.

## How a run is counted

A run finds the bug when one of its findings is on the seeded lines and describes the seeded wrong
outcome. A finding is on those lines when its `location` names one of them. The prompts of the first
measurement asked for no location, so there a finding is on the lines its text cites. A second model
judges the description. The owner rules on every judgement that model was unsure of and on a sample
of the rest, and the owner's ruling wins.

## Running them again

`compare.py` holds both mandates, so it repeats the comparison whichever one the skill ships. It
needs a signed-in Codex CLI for the reviewer and an OpenRouter key for the second model. Commit any
change to the skill first, because each run records the commit it came from. Then run these from this
folder, with a new folder for the records:

```bash
uv run compare.py run RECORDS --model gpt-6.1-sol
uv run compare.py score RECORDS --cases cases.json
uv run compare.py settle RECORDS --rulings rulings.json
```

The first step makes 18 reviewer runs, four at a time. The second writes the claims the owner must
rule on to `cases.json`. The third reads the rulings, a JSON object from each case name to `same` or
`different`, and prints how many runs found the bug in each arm. If it prints missing rulings, run it
again with `--cases` to get those claims too. `uv run compare.py --help` lists the options.

For the second measurement, add `--severity` to the first two steps. It makes nine runs, and the
third step then prints how many of each fixture's three runs count.
