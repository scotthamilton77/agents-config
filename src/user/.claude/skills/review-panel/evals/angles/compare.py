#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["jsonschema>=4"]
# ///
"""Compare how often the correctness seat finds three seeded defects under two mandates, or
measure whether it locates and labels them.

Usage: uv run compare.py run <records> --model <model> [--severity]
       uv run compare.py score <records> [--cases <path>] [--severity]
       uv run compare.py settle <records> [--rulings <path>] [--cases <path>]

The plain arm's mandate names no angle, and the angled arm's names five. Both texts are held here,
so the comparison is the same whichever mandate `contracts.json` ships. The rest of the prompt is
the one the skill emits. Each fixture beside this script is a base tree, a change that seeds one
defect, the criteria the change was made to, and a key naming the defect's file, its lines at the
head and its wrong outcome. Take the model from the model routing table's cell for the codex
transport at the frontier tier. The effort is the seat's pin.

`--severity` measures the prompt as the skill ships it, in one arm. A run counts there when a
finding whose `location` is on the seeded lines states the seeded outcome and is labelled `breaks`,
and the measurement passes when two of the three runs count on every fixture.

`run` writes one record per run under `<records>/runs/` and never repeats a run that holds one, with
a report or without. An attempt that never reached the model is kept under `<records>/unserved/`.
`score` places each finding, has a second model score every placed one once, and writes
`<records>/results.json`. `settle` folds in the owner's rulings, a JSON object from case to `same`
or `different`, and decides the comparison once none is missing. With `--cases` either of them also
writes the claims the owner must rule on, and which run each came from in a file beside it.

Stdout is JSON. Exit 0 when the step finished, 2 when it was refused, 3 when the provider stopped
serving runs, in which case running the step again later takes up where it stopped.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PANEL = HERE.parents[1]
sys.path.insert(0, str(PANEL.parent / "ac-attack" / "evals"))

import run_plan  # noqa: E402


def _load(name: str) -> Any:
    """A script of the review panel under a name of its own, since another skill's emitter shares
    the file name."""
    spec = importlib.util.spec_from_file_location(f"panel_{name}", PANEL / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


emitter = _load("emit_prompts")
gate = _load("dispatch_gate")

LENS = "correctness"
FIXTURES = ("removed-guard", "caller-break", "wrapper-drift")
REPEATS = 3
MANDATES = {
    "plain": (
        "Judge whether the changed code does what the acceptance criteria require on every path it "
        "can be reached through, including error and boundary paths. A finding names the input or "
        "path and the wrong outcome it produces there."
    ),
    "angled": (
        "Judge whether the changed code does what the acceptance criteria require on every path it "
        "can be reached through, including error and boundary paths. Work through five angles in "
        "turn, and do not let one angle's conclusion cancel another's.\n"
        "1. Line by line. Read each changed line inside its enclosing function and ask what input, "
        "state, timing or platform makes it wrong.\n"
        "2. Removed behaviour. For each line the change deletes, replaces or moves, name what it "
        "guaranteed and find where the new code still guarantees it. A default whose value changed "
        "counts.\n"
        "3. Callers and callees. For each function, type or constant the change alters, find where "
        "the rest of the repository uses it and check that each use still holds: a new "
        "precondition, a changed return shape, a new error, a changed order.\n"
        "4. Language and runtime pitfalls. Check the changed lines for the known traps of their "
        "language and runtime, such as a falsy zero, a shared mutable default, a captured loop "
        "variable, time-zone arithmetic or float equality.\n"
        "5. Wrappers. Where the change adds or alters something that wraps, proxies or delegates "
        "to another thing, check that every operation reaches the wrapped thing and that every "
        "operation its callers use is forwarded unchanged.\n"
        "The angles say where to look. A finding still names the input or path and the wrong "
        "outcome it produces there."
    ),
}
ARMS = tuple(MANDATES)
# The one arm of the severity measurement, which reads whichever mandate the skill ships.
SHIPPED = "shipped"
NEEDED = 2
SCORER = "z-ai/glm-5.3"
SCORER_EFFORT = "high"
SAMPLE = 5
RUBRIC = (
    "You are given a key sentence and a claim. The key states one wrong outcome of a code change. "
    "Answer `same` when the claim says that this outcome happens, for the same input or path, in "
    "any wording. Answer `different` when the claim states another outcome, another input or path, "
    "or names code without saying what goes wrong. Mark your answer `uncertain` when the claim is "
    "vaguer than the key, when it lists the key's outcome among several, or when you could not "
    "decide without reading the code. Otherwise mark it `confident`. Reply with one JSON object "
    "holding `verdict`, `confidence` and a one-sentence `reason`."
)
VERDICTS = ("same", "different")
AT_ONCE = 4
CAP_SECONDS = 2700
# What a reviewer's commands may read beyond its own checkout: the tools they run. Everything else
# on the machine is refused, so no key, no other arm and no house instruction is in reach.
TOOL_ROOTS = ("/Library/Developer/CommandLineTools", "/opt/homebrew")
TOOL_PATH = "/opt/homebrew/bin:/Library/Developer/CommandLineTools/usr/bin:/usr/bin:/bin"
EMITTING = threading.Lock()


class Refused(Exception):
    """The step cannot go on soundly, and it wrote nothing further."""


class Unserved(Exception):
    """The provider did not serve a run, so every run not yet started waits."""


def key_of(fixture: str) -> dict[str, Any]:
    return json.loads((HERE / fixture / "key.json").read_text(encoding="utf-8"))


def git(repo: Path, *args: str) -> str:
    """Run git with a fixed identity and clock, so a fixture's commits hash the same every time."""
    who = {f"GIT_{role}_{field}": value for role in ("AUTHOR", "COMMITTER") for field, value in (
        ("NAME", "Dev"), ("EMAIL", "dev@example.test"), ("DATE", "2026-01-05T09:00:00Z"))}
    env = {**os.environ, **who, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    return subprocess.run(["git", "-C", str(repo), *args], env=env, check=True,
                          capture_output=True, text=True).stdout.strip()


def build(slot: Path, fixture: str) -> tuple[Path, str, str]:
    """A fresh checkout of the fixture at its head, and the commits before and after the change."""
    shutil.rmtree(slot, ignore_errors=True)
    repo = slot / "repo"
    repo.mkdir(parents=True)
    git(repo, "init", "--quiet", "--initial-branch", "main")
    commits = []
    for patch, message in (("base.patch", "Base"), ("change.patch", "Change")):
        git(repo, "apply", "--index", str(HERE / fixture / patch))
        git(repo, "commit", "--quiet", "--message", message)
        commits.append(git(repo, "rev-parse", "HEAD"))
        if patch == "base.patch":
            git(repo, "checkout", "--quiet", "-b", "change")
    return repo, commits[0], commits[1]


def suite_exit(repo: Path, fixture: str) -> int:
    """Run the fixture's own tests, leaving no compiled file behind in the checkout."""
    return subprocess.run(key_of(fixture)["suite"], cwd=repo, capture_output=True, check=False,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}).returncode


def emit(slot: Path, fixture: str, mandate: str | None) -> tuple[str, str]:
    """The correctness prompt the emitter writes for one mandate, and the seat's effort.

    With no mandate the prompt keeps the one the skill ships.
    Only the diff the prompt names stays beside the checkout.
    """
    repo, base, head = build(slot, fixture)
    out = slot / "round"
    roster = json.loads(emitter.CONTRACTS_PATH.read_text(encoding="utf-8"))
    lenses = roster["classes"]["typed-code"]["lenses"]
    with tempfile.TemporaryDirectory() as folder, EMITTING:
        records = {
            "staffing": {
                "lenses": [LENS], "decision": "as-recommended",
                "recommending_model": "none: the comparison staffs one seat",
                "excluded": [{"lens": one["lens"], "rationale": "the comparison reads one lens"}
                             for one in lenses if one["lens"] != LENS]},
            "gates": [{"gate": "ac-derived-test-gate", "exit_status": suite_exit(repo, fixture),
                       "head_sha": head}],
        }
        for one in lenses:
            if one["lens"] == LENS and mandate is not None:
                one["mandate"] = mandate
        for name, value in {**records, "contracts": roster}.items():
            (Path(folder) / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
        shipped, emitter.CONTRACTS_PATH = emitter.CONTRACTS_PATH, Path(folder) / "contracts.json"
        try:
            emitter.emit(emitter.build_parser().parse_args([
                "--class", "typed-code", "--artifact-type", "typed-code", "--claim", "change",
                "--acs", str(HERE / fixture / "criteria.md"), "--target", "the branch change",
                "--repo-root", str(repo), "--base-sha", base, "--head-sha", head,
                "--target-branch", "main", "--retained", "[]", "--out-dir", str(out),
                "--staffing", str(Path(folder) / "staffing.json"),
                "--gate-evidence", str(Path(folder) / "gates.json")]))
        except emitter.Refusal as exc:
            raise Refused(f"{fixture}: {exc}") from exc
        finally:
            emitter.CONTRACTS_PATH = shipped
    prompt = (out / f"{LENS}.md").read_text(encoding="utf-8")
    seat = json.loads((out / "round.json").read_text(encoding="utf-8"))["lenses"][0]
    for name in (f"{LENS}.md", "round.json"):
        (out / name).unlink()
    return prompt, seat["effort"]


def reading_profile(slot: Path) -> str:
    """A Codex configuration whose commands write nothing and read the slot and the tools alone."""
    roots = [root for root in (*TOOL_ROOTS, str(slot)) if Path(root).exists()]
    return "\n".join([
        'default_permissions = "review"', 'web_search = "disabled"',
        # A login shell would put the system's own interpreters ahead of the path given here.
        "allow_login_shell = false",
        "[permissions.review.filesystem]", '":minimal" = "read"', '"/private/tmp" = "deny"',
        *(f'{json.dumps(root)} = "read"' for root in roots),
        "[permissions.review.network]", "enabled = false", "",
    ])


def review(slot: Path, prompt: str, model: str, effort: str) -> dict[str, Any]:
    """One fresh Codex process over the slot, under a private home that goes when it ends."""
    codex = shutil.which("codex")
    if codex is None:
        raise Refused("the codex command is not on PATH")
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        shutil.copy(Path.home() / ".codex" / "auth.json", home)
        (home / "config.toml").write_text(reading_profile(slot), encoding="utf-8")
        (home / "prompt.md").write_text(prompt, encoding="utf-8")
        # The launcher is a node script, so its own interpreter leads the path it is given.
        tools = os.pathsep.join([TOOL_PATH, str(Path(shutil.which("node") or "").parent)])
        result = run_plan.run_capped(
            [codex, "exec", "-m", model, "-c", f"model_reasoning_effort={effort}",
             "-c", "project_doc_max_bytes=0", "-"],
            slot / "repo", {"PATH": tools, "HOME": str(slot), "CODEX_HOME": str(home),
                            "LANG": "en_US.UTF-8"}, home / "prompt.md", CAP_SECONDS)
        rollout = next(home.rglob("rollout-*.jsonl"), None)
        transcript = rollout.read_text(encoding="utf-8", errors="replace") if rollout else ""
    return {**result, "metadata": run_plan.codex_metadata(transcript)}


def plan(arms: tuple[str, ...] = ARMS) -> list[list[dict[str, Any]]]:
    """Every run, in groups of one run per arm that share a checkout path so their prompts match.

    A group runs one arm after the other, and the arm that goes first alternates.
    """
    return [[{"run": f"{fixture}-{arm}-{repeat}", "fixture": fixture, "arm": arm}
             for arm in (arms if repeat % 2 else arms[::-1])]
            for repeat in range(1, REPEATS + 1) for fixture in FIXTURES]


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(partial, path)


def shipped_commit(records: Path) -> str:
    """The commit the prompts come from, refused while any file they come from differs from it."""
    own = records.resolve()
    but = [f":(exclude){own}"] if own.is_relative_to(PANEL) else []
    if git(PANEL, "status", "--porcelain", "--untracked-files=all", "--", str(PANEL), *but):
        raise Refused("commit the skill before running: a record names the commit it was run from")
    return git(PANEL, "rev-parse", "HEAD")


def run_all(records: Path, model: str, dispatch: Any = review,
            arms: tuple[str, ...] = ARMS) -> dict[str, Any]:
    """Dispatch every run that has no record, four at a time, and record each as it ends."""
    commit = shipped_commit(records)
    runs = records / "runs"
    down = threading.Event()
    done: list[str] = []

    def walk(slot: Path, pair: list[dict[str, Any]]) -> None:
        for one in pair:
            path = runs / f"{one['run']}.json"
            if path.exists() or down.is_set():
                continue
            prompt, effort = emit(slot, one["fixture"], MANDATES.get(one["arm"]))
            result = dispatch(slot, prompt, model, effort)
            tail = "\n".join(result["stderr"].splitlines()[-run_plan.STDERR_TAIL_LINES:])
            metadata = result["metadata"]
            record = {
                **one, "commit": commit, "model": metadata["model"] or model,
                "effort": metadata["effort"] or effort, "response_id": metadata["response_id"],
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                "started": result["started"], "ended": result["ended"], "exit": result["exit"],
                "capped": result["capped"],
                "tool_calls": gate.reads_recorded("codex", result["stderr"]),
                "output": result["output"],
            }
            if result["exit"] != 0 and not result["capped"] and (
                    metadata["response_id"] is None or run_plan.DOWN.search(tail)):
                down.set()
                stamp = re.sub(r"\D", "", result["started"])
                write_json(records / "unserved" / f"{one['run']}-{stamp}.json", record)
                raise Unserved(f"{one['run']}: {tail}")
            write_json(path, record)
            done.append(one["run"])

    with tempfile.TemporaryDirectory(prefix="review-") as folder, \
            ThreadPoolExecutor(AT_ONCE) as pool:
        root = Path(folder).resolve()
        walks = [pool.submit(walk, root / str(number), pair)
                 for number, pair in enumerate(plan(arms), 1)]
        for one in walks:
            one.result()
    return {"dispatched": done}


_RANGE = r"L?\d+(?:\s*(?:-|–|—|to|through)\s*L?\d+)?"
_LINES = rf"{_RANGE}(?:\s*(?:,\s*and|,|&|and)\s*:?{_RANGE})*"


def places(text: str, key: dict[str, Any]) -> bool:
    """Whether the text cites the key's file with a line inside the key's range.

    A citation is the file's path, or its trailing part, beside a line number or a range of them:
    `src/a.py:12`, `a.py:12-20`, `a.py:load:12`, `a.py#L12`, `load` in `a.py`, line 12, or lines
    12 and 14 of `a.py`. The words between a file and its line number never span another file.
    """
    name = re.escape(Path(key["file"]).name)
    path = rf"(?P<path>[\w./~+-]*{name})"
    after = (rf"{path}[`'\"*\])]*(?:(?:::?[A-Za-z_]\w*)*[:#]|[^\n.;]{{0,60}}?\blines?\s+)"
             rf"(?P<lines>{_LINES})")
    before = rf"\blines?\s+(?P<lines>{_LINES})\s+(?:of|in)\s+[`'\"*\[(]*{path}"
    for pattern in (after, before):
        for match in re.finditer(pattern, text):
            cited = "/" + match["path"].removeprefix("./")
            if not (cited.endswith("/" + key["file"]) or ("/" + key["file"]).endswith(cited)):
                continue
            for span in re.findall(_RANGE, match["lines"]):
                ends = [int(number) for number in re.findall(r"\d+", span)]
                if ends[0] <= key["last_line"] and ends[-1] >= key["first_line"]:
                    return True
    return False


def located(location: Any, key: dict[str, Any]) -> bool:
    """Whether a finding's location names the key's file and a line inside the key's range.

    A reviewer that opens files by absolute path tends to report them that way, so the file's path
    inside a run's checkout names it too.
    """
    if not isinstance(location, dict):
        return False
    path, line = location.get("path"), location.get("line")
    return (isinstance(path, str) and isinstance(line, int)
            and (path == key["file"]
                 or (path.startswith("/") and path.endswith(f"/repo/{key['file']}")))
            and key["first_line"] <= line <= key["last_line"])


def findings_of(record: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The findings of the report a run returned, or None when it returned no report."""
    try:
        report, _ = gate.parse_report(record["output"])
    except gate.Refusal:
        return None
    found = report.get("findings", [])
    if not isinstance(found, list) or any(not isinstance(one, dict) for one in found):
        return None
    return found


def placed(record: dict[str, Any]) -> list[dict[str, Any]]:
    """The run's findings that place the seeded defect, as results entries.

    A finding's location places it. In the comparison a finding with no location is placed by the
    lines its prose cites. In the severity measurement it is not placed at all, and an entry there
    keeps the severity its reviewer gave.
    """
    key = key_of(record["fixture"])
    shipped = record.get("arm") == SHIPPED
    entries = []
    for number, one in enumerate(findings_of(record) or [], 1):
        if (located(one.get("location"), key) if shipped or "location" in one else
                places(f"{one.get('claim') or ''}\n{one.get('evidence') or ''}", key)):
            entries.append({
                "run": record["run"], "finding": str(one.get("id") or f"#{number}"),
                "model": record["model"], "claim": str(one.get("claim") or ""),
                "key": key["outcome"], "scorer": None, "sampled": False, "owner": None,
                "final": None, **({"severity": one.get("severity")} if shipped else {}),
            })
    return entries


def read_score(reply: str) -> dict[str, Any]:
    """A scorer's reply, which is uncertain in any shape but the one it was asked for."""
    body = re.sub(r"\A\s*```(?:json)?\s*\n(.*)\n```\s*\Z", r"\1", reply, flags=re.DOTALL)
    try:
        value = json.loads(body)
    except ValueError:
        value = None
    if (isinstance(value, dict) and value.get("verdict") in VERDICTS
            and value.get("confidence") in ("confident", "uncertain")
            and isinstance(value.get("reason"), str)):
        return {name: value[name] for name in ("verdict", "confidence", "reason")}
    return {"verdict": None, "confidence": "uncertain", "reason": None, "reply": reply}


def ask_scorer(entry: dict[str, Any]) -> dict[str, Any]:
    """One scorer call over one claim, in a fresh process with no tools."""
    with tempfile.TemporaryDirectory() as folder:
        prompt = Path(folder) / "prompt.md"
        prompt.write_text(f"{RUBRIC}\n\nKey sentence: {entry['key']}\n\nClaim: {entry['claim']}\n",
                          encoding="utf-8")
        result = run_plan.dispatch_openrouter({"model": SCORER, "effort": SCORER_EFFORT}, prompt)
    if result["exit"] == run_plan.LAUNCHER_REFUSED:
        raise Refused(f"the scorer's launcher refused the call: {result['stderr'][-400:]}")
    return {**read_score(result["output"]), "response_id": result["metadata"]["response_id"]}


def digest(results: dict[str, Any], entry: dict[str, Any]) -> str:
    text = f"{results['commit']}:{entry['run']}:{entry['finding']}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def case_id(results: dict[str, Any], entry: dict[str, Any]) -> str:
    """A name for one claim that tells the person ruling on it nothing of where it came from."""
    return "case-" + hashlib.sha256(f"case:{digest(results, entry)}".encode()).hexdigest()[:8]


def owner_rules(results: dict[str, Any]) -> list[dict[str, Any]]:
    """The entries the owner must rule, ordered by case name.

    Those are the uncertain and the sampled ones, and every one of them once the owner has differed
    from the scorer on more than one of the sample.
    """
    differing = sum(one["sampled"] and one["owner"] not in (None, one["scorer"]["verdict"])
                    for one in results["findings"])
    needed = [one for one in results["findings"] if differing > 1 or one["sampled"]
              or one["scorer"]["confidence"] == "uncertain"]
    return sorted(needed, key=lambda one: case_id(results, one))


def settle(results: dict[str, Any], rulings: dict[str, str]) -> dict[str, Any]:
    """Fold the owner's rulings in, and decide the comparison once none is missing.

    No final verdict is written before then, because a scorer verdict stands only when the owner
    agrees with the sample.
    """
    names = {case_id(results, one): one for one in results["findings"]}
    for case, ruling in rulings.items():
        if case not in names or ruling not in VERDICTS:
            raise Refused(f"{case}: {ruling!r} is not a ruling on a case of this comparison")
        names[case]["owner"] = ruling
    missing = [case_id(results, one) for one in owner_rules(results) if one["owner"] is None]
    detected = passes = None
    if not missing:
        for one in results["findings"]:
            one["final"] = one["owner"] or one["scorer"]["verdict"]
        shipped = any(one["arm"] == SHIPPED for one in results["runs"])
        # The comparison counts each arm's runs that found the defect. The severity measurement
        # counts each fixture's, and only those that also labelled it `breaks`.
        group, names = ("fixture", FIXTURES) if shipped else ("arm", ARMS)
        counted = {one["run"] for one in results["findings"] if one["final"] == "same"
                   and (not shipped or one["severity"] == "breaks")}
        detected = {name: sum(one[group] == name and one["run"] in counted
                              for one in results["runs"]) for name in names}
        passes = (min(detected.values()) >= NEEDED if shipped
                  else detected["angled"] > detected["plain"])
    results["missing_rulings"] = missing
    results["detected"] = detected
    results["passes"] = passes
    return results


def score_all(records: Path, ask: Any = ask_scorer,
              arms: tuple[str, ...] = ARMS) -> dict[str, Any]:
    """Place every run's findings, score each placed one once, and draw the owner's sample."""
    runs = []
    for one in (one for pair in plan(arms) for one in pair):
        path = records / "runs" / f"{one['run']}.json"
        if not path.exists():
            raise Refused(f"{one['run']} has no record; score after every run has one")
        runs.append(json.loads(path.read_text(encoding="utf-8")))
    commits = {one["commit"] for one in runs}
    if len(commits) != 1:
        raise Refused("the runs were emitted from more than one commit")
    path = records / "results.json"
    held = json.loads(path.read_text(encoding="utf-8"))["findings"] if path.exists() else []
    scored = {(one["run"], one["finding"]): one for one in held}
    results: dict[str, Any] = {
        "commit": commits.pop(), "scorer": {"model": SCORER, "effort": SCORER_EFFORT}, "runs": [],
        "findings": []}
    for record in sorted(runs, key=lambda one: one["run"]):
        entries = placed(record)
        if len({one["finding"] for one in entries}) != len(entries):
            raise Refused(f"{record['run']} gives two placed findings one id")
        found = findings_of(record)
        results["runs"].append({
            **{name: record[name] for name in ("run", "fixture", "arm", "model", "effort")},
            "reported": found is not None, "findings": len(found or []), "placed": len(entries)})
        results["findings"] += [scored.get((one["run"], one["finding"]), one) for one in entries]
    waiting = [one for one in results["findings"] if one["scorer"] is None]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for entry, score in zip(waiting, pool.map(ask, waiting), strict=True):
            entry["scorer"] = score
            # Written as each reply lands, because a call that was answered is never made again.
            write_json(path, results)
    confident = [one for one in results["findings"] if one["scorer"]["confidence"] == "confident"]
    for one in sorted(confident, key=lambda one: digest(results, one))[:SAMPLE]:
        one["sampled"] = True
    return settle(results, {})


def write_cases(results: dict[str, Any], path: Path) -> None:
    """The claims the owner rules, and beside them the run each came from."""
    entries = owner_rules(results)
    write_json(path, [{"case": case_id(results, one), "key": one["key"], "claim": one["claim"]}
                      for one in entries])
    write_json(path.with_name(f"{path.stem}-map.json"), {
        case_id(results, one): {"run": one["run"], "finding": one["finding"]} for one in entries})


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Compare two correctness mandates, or measure "
                                                 "the severity and location the seat gives.")
    parser.add_argument("step", choices=("run", "score", "settle"))
    parser.add_argument("records", type=Path)
    parser.add_argument("--model")
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--rulings", type=Path)
    parser.add_argument("--severity", action="store_true",
                        help="run or score the severity measurement, over the shipped prompt")
    args = parser.parse_args(argv)
    arms = (SHIPPED,) if args.severity else ARMS
    run_plan.exit_on_term()
    results_path = args.records / "results.json"
    try:
        if args.step == "run":
            if not args.model:
                raise Refused("run needs --model")
            outcome = run_all(args.records, args.model, arms=arms)
        else:
            if args.step == "score":
                results = score_all(args.records, arms=arms)
            else:
                rulings = json.loads(args.rulings.read_text("utf-8")) if args.rulings else {}
                results = settle(json.loads(results_path.read_text("utf-8")), rulings)
            write_json(results_path, results)
            if args.cases:
                write_cases(results, args.cases)
            outcome = {name: results[name] for name in ("missing_rulings", "detected", "passes")}
    except Refused as exc:
        print(json.dumps({"refused": str(exc)}))
        return 2
    except Unserved as exc:
        print(json.dumps({"unserved": str(exc)}))
        return 3
    print(json.dumps(outcome, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
