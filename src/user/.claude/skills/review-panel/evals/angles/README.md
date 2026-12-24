# Five bug-hunting angles, compared with the plain mandate

The correctness seat of a review panel is given a mandate, a paragraph that says what to judge. This
folder tests whether a mandate that also lists five places to look finds more seeded bugs than the
plain one. The five are each changed line, removed behaviour, callers and callees, language pitfalls,
and wrappers.

## Result

The comparison ended level. The reviewer found the seeded bug in nine of nine runs under the plain
mandate and in nine of nine under the angled one.

Both arms were at the ceiling, so this result neither supports nor refutes the angles. The rule set
before the runs was that the angled mandate ships only if it finds more, so the skill ships the plain
mandate. Telling the two apart would take bugs that the plain mandate sometimes misses.

Every run used `gpt-6.1-sol` at high effort. There are three fixtures, and each arm read each of them
three times. `mandate-comparison/runs/` holds what each run returned. `mandate-comparison/results.json`
holds which findings were counted, who judged them, and the verdict.

## How a run is counted

A run finds the bug when one of its findings cites the seeded lines and describes the seeded wrong
outcome. A second model judges the description. The owner rules on every judgement that model was
unsure of and on a sample of the rest, and the owner's ruling wins.

## Running it again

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
