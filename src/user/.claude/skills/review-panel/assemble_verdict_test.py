#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["jsonschema>=4", "pytest>=8"]
# ///
"""Tests for the review-panel round assembler.

The rounds under test are emitted by the real prompt emitter and claimed through
the real dispatch gate, so the metadata and the attempt ledger the assembler reads
are the ones those scripts actually write.

Run: uv run assemble_verdict_test.py
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
ASSEMBLER_PATH = HERE / "assemble_verdict.py"
EMITTER_PATH = HERE / "emit_prompts.py"
GATE_PATH = HERE / "dispatch_gate.py"
CONTRACTS_PATH = HERE / "contracts.json"
# Source-tree-only paths to the real verdict skill, for exercising strict validation
# explicitly. The assembler itself never assumes this layout — see SCHEMA_CANDIDATES
# in assemble_verdict.py.
REVIEW_VERDICT = (
    HERE / ".." / ".." / ".." / ".agents" / "skills" / "review-verdict"
).resolve()
REVIEW_VERDICT_SCHEMA = REVIEW_VERDICT / "verdict.schema.json"
VALIDATOR = REVIEW_VERDICT / "validate_verdict.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


assembler = _load(ASSEMBLER_PATH, "assemble_verdict")
emitter = _load(EMITTER_PATH, "emit_prompts")
gate = _load(GATE_PATH, "dispatch_gate")

CONTRACTS = json.loads(CONTRACTS_PATH.read_text(encoding="utf-8"))
LENSES = [lens["lens"] for lens in CONTRACTS["classes"]["typed-code"]["lenses"]]
# What each lens actually ran on this round. Two vendors, so a collapse onto one is a
# visible change rather than the fixture's own shape.
ROUTES = {
    "correctness": ("openai", "codex", "gpt-5.6-sol"),
    "security": ("moonshotai", "openrouter", "moonshotai/kimi-k2.7-code"),
    "test-adequacy": ("openai", "codex", "gpt-5.6-sol"),
    "simplification-efficiency": ("moonshotai", "openrouter", "moonshotai/kimi-k2.7-code"),
    "documentation-quality": ("openai", "codex", "gpt-5.6-sol"),
}


def run_json(main: Any, argv: list[str]) -> tuple[int, dict]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = main(argv)
    return code, json.loads(buffer.getvalue())


def mechanical(finding_id: str, lens: str, **overrides: Any) -> dict:
    finding = {
        "id": finding_id, "lens": lens, "type": "mechanical", "ac": "C1",
        "claim": f"{finding_id}: the reader drops the trailing record",
        "evidence": f"tests/test_reader.py::test_{finding_id.lower()} fails at head",
        "severity": "breaks", "location": {"path": "a.txt", "line": 1},
    }
    finding.update(overrides)
    return finding


def advisory(finding_id: str, lens: str, **overrides: Any) -> dict:
    finding = {
        "id": finding_id, "lens": lens, "type": "advisory", "ac": "C2",
        "claim": f"{finding_id}: the temp path is world-readable",
        "severity": "misleads", "location": {"path": "a.txt", "line": 1},
    }
    finding.update(overrides)
    return finding


# What the change under review starts from. The change rewrites, adds, deletes and renames
# some of these files and leaves the others alone, so one repository holds every provenance.
BASE_FILES = {
    "a.txt": "one\n",
    "reader.txt": "open\nread\nparse\nclose\nend\n",
    "old reader.txt": "open\nread\nparse\n",
    "caller.txt": "load\ncall the reader\nprint\n",
    "gone.txt": "removed by the change\n",
    "before.txt": "moved\nwithout\nan\nedit\n",
    "docs/guide.md": "Read the guide.\n",
}


class Round:
    """One emitted, claimed round, ready to be assembled."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace
        self.repo = workspace / "repo"
        self.repo.mkdir(parents=True)
        self.git("init", "-b", "main")
        self.git("config", "user.email", "panel@example.test")
        self.git("config", "user.name", "Panel Test")
        (self.repo / "docs").mkdir()
        for name, text in BASE_FILES.items():
            (self.repo / name).write_text(text, encoding="utf-8")
        self.base = self.commit("one")
        self.git("checkout", "-b", "feature")
        (self.repo / "a.txt").write_text("two\n", encoding="utf-8")
        (self.repo / "reader.txt").write_text(
            "open\nread\nparse strictly\nclose\nfinish\n", encoding="utf-8")
        (self.repo / "new näme.txt").write_text("added by the change\n", encoding="utf-8")
        (self.repo / "gone.txt").unlink()
        (self.repo / "before.txt").rename(self.repo / "after.txt")
        # A submodule entry: the tree names a commit where a file would name its content. Its
        # directory has to exist, or the next `git add` stages the entry's removal.
        (self.repo / "vendored").mkdir()
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.base},vendored")
        self.head = self.commit("two")
        self.staffing = workspace / "staffing.json"
        self.staffing.write_text(json.dumps({
            "lenses": list(LENSES), "excluded": [],
            "recommending_model": "moonshotai/kimi-k2.7-code",
            "decision": "as-recommended", "force_full": False,
        }), encoding="utf-8")
        self.acs = workspace / "criteria.md"
        self.acs.write_text("- C1: the reader returns every record.\n", encoding="utf-8")
        self.dir = self.emit(1, workspace / "round-1")
        self.claim_all(self.dir)

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(self.repo), *args], capture_output=True, text=True, check=True,
        ).stdout.strip()

    def commit(self, message: str) -> str:
        self.git("add", ".")
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def emit(self, number: int, out_dir: Path, *extra: str) -> Path:
        gates = self.workspace / f"gates-{number}.json"
        gates.write_text(json.dumps(
            [{"gate": "ac-derived-test-gate", "exit_status": 0, "head_sha": self.head}],
        ), encoding="utf-8")
        code, answer = run_json(emitter.main, [
            "--class", "typed-code", "--artifact-type", "typed-code", "--claim", "claim-7",
            "--round", str(number), "--acs", str(self.acs), "--target", "pull request 7",
            "--repo-root", str(self.repo), "--base-sha", self.base, "--head-sha", self.head,
            "--target-branch", "main", "--retained", "[]", "--staffing", str(self.staffing),
            "--gate-evidence", str(gates), "--schema", str(REVIEW_VERDICT_SCHEMA),
            "--out-dir", str(out_dir), *extra,
        ])
        assert code == 0, answer
        return out_dir

    def claim_all(self, out_dir: Path) -> None:
        for lens in self.staffed(out_dir):
            _, transport, model = ROUTES[lens]
            code, answer = run_json(gate.main, [
                "claim", "--out-dir", str(out_dir), "--lens", lens,
                "--transport", transport, "--model", model, "--effort", "high",
                "--reason", "initial",
            ])
            assert code == 0, answer

    def staffed(self, out_dir: Path | None = None) -> list[str]:
        return [entry["lens"] for entry in self.meta(out_dir)["lenses"]]

    def meta(self, out_dir: Path | None = None) -> dict:
        directory = out_dir or self.dir
        return json.loads((directory / "round.json").read_text(encoding="utf-8"))

    def reports(self, dest: Path, findings: dict[str, list[dict]] | None = None,
                overrides: dict[str, dict] | None = None,
                round_dir: Path | None = None) -> list[str]:
        """One report file per staffed lens; returns the --report flags naming them."""
        raised = findings or {}
        dest.mkdir(parents=True, exist_ok=True)
        flags: list[str] = []
        for lens in self.staffed(round_dir):
            body = {"lens": lens, "verdict": "findings" if raised.get(lens) else "clean",
                    "findings": raised.get(lens, [])}
            body.update((overrides or {}).get(lens, {}))
            path = dest / f"{lens}.report.json"
            path.write_text(json.dumps(body), encoding="utf-8")
            flags += ["--report", f"{lens}={path}"]
        return flags

    def routes(self, dest: Path, overrides: dict[str, dict] | None = None,
               lenses: list[str] | None = None) -> Path:
        entries = []
        for lens in (lenses if lenses is not None else self.staffed()):
            vendor, transport, model = ROUTES[lens]
            entry = {"lens": lens, "vendor": vendor, "transport": transport, "model": model}
            entry.update((overrides or {}).get(lens, {}))
            entries.append(entry)
        path = dest / "routes.json"
        path.write_text(json.dumps(entries), encoding="utf-8")
        return path

    def clone(self, dest: Path) -> Path:
        shutil.copytree(self.dir, dest)
        return dest


@pytest.fixture(scope="session")
def round1(tmp_path_factory) -> Round:
    return Round(tmp_path_factory.mktemp("panel"))


@pytest.fixture
def dest(tmp_path) -> Path:
    out = tmp_path / "work"
    out.mkdir()
    return out


def assemble(round_: Round, dest: Path, *, round_dir: Path | None = None,
             findings: dict[str, list[dict]] | None = None,
             reports: list[str] | None = None, routes: Path | None = None,
             extra: list[str] | None = None,
             repo_root: Path | str | None = "") -> tuple[int, dict, Path]:
    """Assemble over the round's own repository; a ``repo_root`` of None passes no flag."""
    directory = round_dir or round_.dir
    root = [] if repo_root is None else ["--repo-root", str(repo_root or round_.repo)]
    flags = reports if reports is not None else round_.reports(dest, findings)
    route_file = routes if routes is not None else round_.routes(dest)
    out = dest / "verdict.json"
    code, answer = run_json(assembler.main, [
        "--round-dir", str(directory), *flags, "--routes", str(route_file),
        "--out", str(out), "--schema", str(REVIEW_VERDICT_SCHEMA), *root, *(extra or []),
    ])
    return code, answer, out


def validate(verdict: Path, staffing: Path | None = None) -> tuple[int, dict]:
    """The shared review-verdict validator, invoked as a check run would."""
    argv = [sys.executable, str(VALIDATOR), str(verdict)]
    if staffing is not None:
        argv += ["--staffing", str(staffing)]
    proc = subprocess.run(argv, capture_output=True, text=True)
    return proc.returncode, json.loads(proc.stdout)


def suppressions_of(out: Path) -> list[dict]:
    return json.loads((out.parent / "suppressions.json").read_text(encoding="utf-8"))


class TestRoundTrip:
    def test_b11_a_clean_round_assembles_and_validates(self, round1, dest):
        """Every staffed lens reports clean: the envelope validates against the schema
        and against the staffing record the round was dispatched from."""
        code, answer, out = assemble(round1, dest)
        assert code == 0, answer
        assert answer["verdict"] == "clean"
        assert (answer["mechanical"], answer["advisory"], answer["suppressed"]) == (0, 0, 0)
        assert validate(out, round1.staffing) == (0, {"valid": True})
        verdict = json.loads(out.read_text(encoding="utf-8"))
        assert verdict["schema_version"] == "4"
        assert [entry["lens"] for entry in verdict["lenses"]] == round1.staffed()
        assert verdict["staffing_record"] == round1.meta()["staffing_record"]

    def test_b11_a_findings_round_assembles_and_validates(self, round1, dest):
        code, answer, out = assemble(round1, dest, findings={
            "correctness": [mechanical("F1", "correctness")],
            "security": [advisory("F9", "security")],
        })
        assert code == 0, answer
        assert answer["verdict"] == "findings"
        assert (answer["mechanical"], answer["advisory"]) == (1, 1)
        assert validate(out, round1.staffing) == (0, {"valid": True})

    def test_b11_the_envelope_carries_the_rounds_own_identity(self, round1, dest):
        code, _, out = assemble(round1, dest)
        assert code == 0
        verdict = json.loads(out.read_text(encoding="utf-8"))
        meta = round1.meta()
        for field in ("artifact_class", "round", "base_sha", "head_sha", "claim_id",
                      "retained_categories"):
            assert verdict[field] == meta[field], field

    def test_a_findings_lens_attribution_is_forced_to_the_reporting_lens(self, round1, dest):
        """A lens cannot file a finding under another lens's name."""
        code, _, out = assemble(round1, dest, findings={
            "security": [mechanical("F1", "correctness")],
        })
        assert code == 0
        verdict = json.loads(out.read_text(encoding="utf-8"))
        assert verdict["findings"][0]["lens"] == "security"

    def test_the_verdict_file_is_deterministic(self, round1, dest):
        first = assemble(round1, dest, findings={"correctness": [mechanical("F1", "correctness")]})
        text = first[2].read_text(encoding="utf-8")
        second = assemble(round1, dest, findings={"correctness": [mechanical("F1", "correctness")]})
        assert second[2].read_text(encoding="utf-8") == text
        assert text == json.dumps(json.loads(text), indent=2, sort_keys=True) + "\n"


class TestCoverage:
    @pytest.mark.parametrize("outcomes", [
        ("unread",), ("unparseable",), ("no-output",), ("unread", "unparseable", "no-output"),
    ], ids=lambda o: "+".join(o))
    def test_a_lens_whose_every_ingest_was_refused_is_not_covered(self, round1, dest, tmp_path,
                                                                 outcomes):
        """The gate records every ingest it refuses: unread for a clean report from a reviewer
        that never opened the target, unparseable and no-output for the others. A report file
        beside a refused attempt is the refused output under another name, and a second refused
        attempt is no more coverage than the first, so the lens fails as a silent one does."""
        round_dir = round1.clone(tmp_path / "round-refused")
        lens = round1.staffed()[0]
        with (round_dir / "attempts.jsonl").open("a", encoding="utf-8") as ledger:
            for attempt, outcome in enumerate(outcomes, start=1):
                ledger.write(json.dumps({
                    "kind": "outcome", "lens": lens, "attempt": attempt, "outcome": outcome,
                    "output_path": str(round_dir / f"{lens}.attempt-{attempt}.out"),
                    "timestamp": "2026-10-10T00:00:00+00:00",
                }) + "\n")
        code, answer, out = assemble(round1, dest, round_dir=round_dir)
        assert code == 2
        assert answer["errors"][0]["code"] == "incomplete-round"
        message = answer["errors"][0]["message"]
        assert lens in message
        for attempt, outcome in enumerate(outcomes, start=1):
            assert f"attempt {attempt} {outcome}" in message
        assert not out.exists()

    def test_a_refused_ingest_followed_by_a_parsed_one_is_covered(self, round1, dest, tmp_path):
        round_dir = round1.clone(tmp_path / "round-recovered")
        lens = round1.staffed()[0]
        with (round_dir / "attempts.jsonl").open("a", encoding="utf-8") as ledger:
            for attempt, outcome in ((1, "unread"), (2, "parsed")):
                ledger.write(json.dumps({
                    "kind": "outcome", "lens": lens, "attempt": attempt, "outcome": outcome,
                    "output_path": str(round_dir / f"{lens}.attempt-{attempt}.out"),
                    "timestamp": "2026-10-10T00:00:00+00:00",
                }) + "\n")
        code, answer, out = assemble(round1, dest, round_dir=round_dir)
        assert code == 0, answer
        assert out.exists()

    def test_b11_a_staffed_lens_with_no_report_refuses(self, round1, dest):
        """Fail closed: silence is incompleteness, never a clean lens."""
        flags = round1.reports(dest)
        code, answer, out = assemble(round1, dest, reports=flags[:-2])
        assert code == 2
        assert answer["errors"][0]["code"] == "incomplete-round"
        assert round1.staffed()[-1] in answer["errors"][0]["message"]
        assert not out.exists()

    def test_b11_the_complete_set_of_reports_assembles(self, round1, dest):
        """The acceptance twin: every staffed lens reporting is what completes the round."""
        code, answer, _ = assemble(round1, dest)
        assert code == 0, answer

    def test_a_staffed_lens_with_no_route_refuses(self, round1, dest):
        code, answer, _ = assemble(
            round1, dest, routes=round1.routes(dest, lenses=round1.staffed()[:-1])
        )
        assert code == 2
        assert answer["errors"][0]["code"] == "incomplete-round"
        assert round1.staffed()[-1] in answer["errors"][0]["message"]

    def test_b11_a_report_from_an_unstaffed_lens_refuses(self, round1, dest):
        """Fail closed the other way: output from a lens nobody dispatched is not coverage."""
        stray = dest / "stray.report.json"
        stray.write_text(json.dumps({"lens": "prose-flow", "verdict": "clean", "findings": []}),
                         encoding="utf-8")
        flags = round1.reports(dest) + ["--report", f"prose-flow={stray}"]
        code, answer, out = assemble(round1, dest, reports=flags)
        assert code == 2
        assert answer["errors"][0]["code"] == "unstaffed-report"
        assert "prose-flow" in answer["errors"][0]["message"]
        assert not out.exists()

    def test_a_route_for_an_unstaffed_lens_refuses(self, round1, dest):
        path = dest / "routes.json"
        entries = json.loads(round1.routes(dest).read_text(encoding="utf-8"))
        entries.append({"lens": "prose-flow", "vendor": "openai", "transport": "codex",
                        "model": "gpt-5.6-sol"})
        path.write_text(json.dumps(entries), encoding="utf-8")
        code, answer, _ = assemble(round1, dest, routes=path)
        assert code == 2
        assert answer["errors"][0]["code"] == "unstaffed-report"

    def test_two_reports_for_one_lens_refuse(self, round1, dest):
        """A lens has exactly one entry; two double-count its coverage."""
        flags = round1.reports(dest)
        code, answer, _ = assemble(round1, dest, reports=flags + flags[:2])
        assert code == 2
        assert answer["errors"][0]["code"] == "duplicate-report"

    def test_a_report_filed_under_the_wrong_lens_refuses(self, round1, dest):
        code, answer, _ = assemble(
            round1, dest, reports=round1.reports(dest, overrides={"security": {"lens": "spelling"}})
        )
        assert code == 2
        assert answer["errors"][0]["code"] == "lens-mismatch"

    def test_a_report_that_states_its_own_lens_correctly_assembles(self, round1, dest):
        """The acceptance twin: the emitted reports name themselves, and that is what passes."""
        code, answer, _ = assemble(round1, dest)
        assert code == 0, answer

    def test_a_round_directory_with_no_metadata_refuses(self, round1, dest, tmp_path):
        empty = tmp_path / "empty"
        empty.mkdir()
        code, answer, _ = assemble(round1, dest, round_dir=empty)
        assert code == 2
        assert answer["errors"][0]["code"] == "bad-round"

    def test_an_unreadable_report_refuses(self, round1, dest):
        flags = round1.reports(dest)
        flags[-1] = f"{round1.staffed()[-1]}={dest / 'absent.json'}"
        code, answer, _ = assemble(round1, dest, reports=flags)
        assert code == 2
        assert answer["errors"][0]["code"] == "bad-report"

    def test_a_routes_entry_missing_its_model_refuses(self, round1, dest):
        code, answer, _ = assemble(
            round1, dest, routes=round1.routes(dest, overrides={"security": {"model": ""}})
        )
        assert code == 2
        assert answer["errors"][0]["code"] == "bad-routes"


class TestAuthorization:
    def test_b11_a_route_the_gate_never_authorized_refuses(self, round1, dest):
        """Output from a dispatch that went around the gate is refused rather than read."""
        code, answer, out = assemble(
            round1, dest,
            routes=round1.routes(dest, overrides={"security": {"model": "some-other-model"}}),
        )
        assert code == 2
        assert answer["errors"][0]["code"] == "unauthorized-dispatch"
        assert "security" in answer["errors"][0]["message"]
        assert not out.exists()

    def test_a_transport_swap_the_gate_never_saw_refuses(self, round1, dest):
        code, answer, _ = assemble(
            round1, dest,
            routes=round1.routes(dest, overrides={"correctness": {"transport": "openrouter"}}),
        )
        assert code == 2
        assert answer["errors"][0]["code"] == "unauthorized-dispatch"

    def test_the_claimed_routes_assemble(self, round1, dest):
        """The acceptance twin: the routes the gate recorded are the ones that pass."""
        code, answer, _ = assemble(round1, dest)
        assert code == 0, answer

    def test_a_round_with_no_attempt_ledger_refuses(self, round1, dest, tmp_path):
        directory = round1.clone(tmp_path / "unledgered")
        (directory / "attempts.jsonl").unlink()
        code, answer, _ = assemble(round1, dest, round_dir=directory)
        assert code == 2
        assert answer["errors"][0]["code"] == "unauthorized-dispatch"

    def test_a_corrupt_attempt_ledger_refuses(self, round1, dest, tmp_path):
        directory = round1.clone(tmp_path / "corrupt")
        with (directory / "attempts.jsonl").open("a", encoding="utf-8") as handle:
            handle.write("not a record\n")
        code, answer, _ = assemble(round1, dest, round_dir=directory)
        assert code == 2
        assert answer["errors"][0]["code"] == "unreadable-ledger"


class TestSubstitutionAndVendors:
    def test_a_declared_substitution_is_carried_into_the_lens_entry(self, round1, dest):
        """A round that lost diversity silently is indistinguishable from one that kept it."""
        substitution = {"declared_transport": "openrouter", "reason": "the credential expired",
                        "transport_error": "402 Insufficient credits"}
        routes = round1.routes(dest, overrides={
            "security": {"vendor": "openai", "transport": "codex", "model": "gpt-5.6-sol",
                         "substitution": substitution},
        })
        # The swapped route is claimed at the gate like any other dispatch.
        directory = round1.clone(dest / "swapped")
        code, _ = run_json(gate.main, [
            "claim", "--out-dir", str(directory), "--lens", "security",
            "--transport", "codex", "--model", "gpt-5.6-sol", "--effort", "high",
            "--reason", "transport-error", "--evidence", "402 Insufficient credits",
        ])
        assert code == 0
        code, answer, out = assemble(round1, dest, round_dir=directory, routes=routes)
        assert code == 0, answer
        verdict = json.loads(out.read_text(encoding="utf-8"))
        entry = next(item for item in verdict["lenses"] if item["lens"] == "security")
        assert entry["substitution"] == substitution
        assert validate(out, round1.staffing) == (0, {"valid": True})

    def test_the_distinct_vendor_count_is_reported(self, round1, dest):
        code, answer, _ = assemble(round1, dest)
        assert code == 0
        assert answer["distinct_vendors"] == len({vendor for vendor, _, _ in ROUTES.values()})

    def test_a_collapse_onto_one_vendor_shows_as_one(self, round1, dest, tmp_path):
        """One distinct vendor means the panel collapsed; the count is what says so."""
        directory = round1.clone(tmp_path / "collapsed")
        overrides = {}
        for lens in round1.staffed():
            overrides[lens] = {"vendor": "openai", "transport": "codex", "model": "gpt-5.6-sol"}
            code, _ = run_json(gate.main, [
                "claim", "--out-dir", str(directory), "--lens", lens,
                "--transport", "codex", "--model", "gpt-5.6-sol", "--effort", "high",
                "--reason", "transport-error", "--evidence", "openrouter returned 402",
            ])
            assert code == 0
        code, answer, _ = assemble(
            round1, dest, round_dir=directory, routes=round1.routes(dest, overrides=overrides)
        )
        assert code == 0, answer
        assert answer["distinct_vendors"] == 1


class TestDowngrade:
    def test_b11_an_unevidenced_mechanical_arrives_as_a_marked_advisory(self, round1, dest):
        """Never dropped and never left blocking: the demotion stays countable."""
        code, answer, out = assemble(round1, dest, findings={
            "correctness": [mechanical("F1", "correctness", evidence="")],
        })
        assert code == 0, answer
        assert (answer["mechanical"], answer["advisory"]) == (0, 1)
        finding = json.loads(out.read_text(encoding="utf-8"))["findings"][0]
        assert finding["type"] == "advisory"
        assert finding["downgraded_from"] == "mechanical"
        assert validate(out, round1.staffing) == (0, {"valid": True})

    def test_a_mechanical_finding_with_no_evidence_key_is_downgraded_too(self, round1, dest):
        finding = mechanical("F1", "correctness")
        del finding["evidence"]
        code, answer, out = assemble(round1, dest, findings={"correctness": [finding]})
        assert code == 0, answer
        assert json.loads(out.read_text(encoding="utf-8"))["findings"][0]["type"] == "advisory"

    def test_an_evidenced_mechanical_stays_mechanical(self, round1, dest):
        """The acceptance twin: evidence is the whole of what the downgrade turns on."""
        code, answer, out = assemble(round1, dest, findings={
            "correctness": [mechanical("F1", "correctness")],
        })
        assert code == 0
        assert answer["mechanical"] == 1
        assert "downgraded_from" not in json.loads(out.read_text(encoding="utf-8"))["findings"][0]

    def test_the_other_findings_of_that_report_are_unaffected(self, round1, dest):
        """The permissive branch: the report is not discarded over one unevidenced claim."""
        code, answer, _ = assemble(round1, dest, findings={
            "correctness": [mechanical("F1", "correctness", evidence=" "),
                            mechanical("F2", "correctness")],
        })
        assert code == 0, answer
        assert (answer["mechanical"], answer["advisory"]) == (1, 1)


class TestDuplicateIds:
    def test_two_lenses_raising_one_id_assemble_apart(self, round1, dest):
        """Each lens numbers its own findings f1..fN, so one number from two lenses is two
        claims, and the qualified id the envelope carries is what tells them apart."""
        code, answer, out = assemble(round1, dest, findings={
            "correctness": [mechanical("F1", "correctness")],
            "security": [mechanical("F1", "security")],
        })
        assert code == 0, answer
        assert answer["mechanical"] == 2
        raised = json.loads(out.read_text(encoding="utf-8"))["findings"]
        assert sorted(item["id"] for item in raised) == [
            "correctness.r1.F1", "security.r1.F1"
        ]
        assert validate(out, round1.staffing) == (0, {"valid": True})

    def test_one_lens_raising_one_id_twice_refuses(self, round1, dest):
        """Two findings under one id in one lens cannot be dispositioned apart."""
        code, answer, out = assemble(round1, dest, findings={
            "correctness": [mechanical("F1", "correctness"),
                            mechanical("F1", "correctness", ac="C2")],
        })
        assert code == 2
        assert answer["errors"][0]["code"] == "duplicate-finding-id"
        assert not out.exists()

    def test_distinct_ids_across_lenses_assemble(self, round1, dest):
        code, answer, _ = assemble(round1, dest, findings={
            "correctness": [mechanical("F1", "correctness")],
            "security": [mechanical("F2", "security")],
        })
        assert code == 0, answer
        assert answer["mechanical"] == 2

    def test_a_finding_with_no_id_refuses(self, round1, dest):
        finding = mechanical("F1", "correctness")
        del finding["id"]
        code, answer, _ = assemble(round1, dest, findings={"correctness": [finding]})
        assert code == 2
        assert answer["errors"][0]["code"] == "bad-report"

    @pytest.mark.parametrize("item", ["F 1", "F1 ", " F1", "F\t1"])
    def test_a_finding_id_carrying_whitespace_refuses(self, round1, dest, item):
        """An id is one token. Whitespace inside it makes the id the verdict carries
        ambiguous to every reader that splits or quotes it."""
        code, answer, _ = assemble(
            round1, dest, findings={"correctness": [mechanical(item, "correctness")]})
        assert code == 2
        assert answer["errors"][0]["code"] == "bad-report"


class TestIndictment:
    def test_b6_an_indictment_halts_the_round_on_the_upstream_defect(self, round1, dest):
        """A finding indicting the ruler ends the campaign, not the round: every further
        round would measure against a ruler known to be bent."""
        code, answer, out = assemble(
            round1, dest,
            findings={"correctness": [mechanical("F1", "correctness")]},
            extra=["--indict", "correctness.r1.F1=a.txt", "--repo-root", str(round1.repo)],
        )
        assert code == 0, answer
        assert answer["verdict"] == "halted"
        verdict = json.loads(out.read_text(encoding="utf-8"))
        halt = verdict["halt"]
        assert halt["reason"] == "upstream-defect"
        assert halt["indicted_finding"] == "correctness.r1.F1"
        assert halt["indicted_artifact"] == "a.txt"
        assert halt["abandoned_lenses"] == []
        assert halt["artifact_digest"] == "sha256:" + hashlib.sha256(
            (round1.repo / "a.txt").read_bytes()
        ).hexdigest()
        assert verdict["findings"], "a halt keeps the finding that caused it"
        assert validate(out, round1.staffing) == (0, {"valid": True})

    def test_b6_the_halted_verdict_is_what_the_resume_check_reads(self, round1, dest):
        """The emitter refuses a resume over an unchanged ruler, reading this envelope."""
        code, _, out = assemble(
            round1, dest,
            findings={"correctness": [mechanical("F1", "correctness")]},
            extra=["--indict", "correctness.r1.F1=a.txt", "--repo-root", str(round1.repo)],
        )
        assert code == 0
        verdict = json.loads(out.read_text(encoding="utf-8"))
        with pytest.raises(emitter.Refusal) as caught:
            emitter.check_resume([verdict], str(round1.repo))
        assert caught.value.code == "unchanged-ruler"

    def test_b6_without_the_indictment_the_same_round_is_a_findings_verdict(self, round1, dest):
        """The acceptance twin: the flag, not the finding, is what halts."""
        code, answer, out = assemble(round1, dest, findings={
            "correctness": [mechanical("F1", "correctness")],
        })
        assert code == 0
        assert answer["verdict"] == "findings"
        assert "halt" not in json.loads(out.read_text(encoding="utf-8"))

    def test_an_indictment_naming_no_finding_of_this_round_refuses(self, round1, dest):
        code, answer, out = assemble(
            round1, dest,
            findings={"correctness": [mechanical("F1", "correctness")]},
            extra=["--indict", "F404=a.txt", "--repo-root", str(round1.repo)],
        )
        assert code == 2
        assert answer["errors"][0]["code"] == "bad-indictment"
        assert not out.exists()

    def test_an_unreadable_indicted_artifact_refuses(self, round1, dest):
        code, answer, _ = assemble(
            round1, dest,
            findings={"correctness": [mechanical("F1", "correctness")]},
            extra=["--indict", "correctness.r1.F1=no/such/file.md", "--repo-root", str(round1.repo)],
        )
        assert code == 2
        assert answer["errors"][0]["code"] == "bad-indictment"

    def test_an_indictment_without_a_repo_root_refuses(self, round1, dest):
        """The recorded path is repo-relative because the resume check re-reads it there. An
        indictment names a finding, and a round holding a finding needs the repository."""
        code, answer, _ = assemble(
            round1, dest,
            findings={"correctness": [mechanical("F1", "correctness")]},
            extra=["--indict", "correctness.r1.F1=a.txt"], repo_root=None,
        )
        assert code == 2
        assert answer["errors"][0]["code"] == "unreadable-repository"

    def test_an_artifact_outside_the_repository_refuses(self, round1, dest):
        outside = dest / "outside.md"
        outside.write_text("criteria\n", encoding="utf-8")
        code, answer, _ = assemble(
            round1, dest,
            findings={"correctness": [mechanical("F1", "correctness")]},
            extra=["--indict", f"correctness.r1.F1={outside}", "--repo-root", str(round1.repo)],
        )
        assert code == 2
        assert answer["errors"][0]["code"] == "bad-indictment"


class TestEnvelopeValidation:
    def test_an_envelope_the_schema_rejects_writes_nothing(self, round1, dest, tmp_path):
        directory = round1.clone(tmp_path / "bad-head")
        meta = json.loads((directory / "round.json").read_text(encoding="utf-8"))
        meta["head_sha"] = "not-a-sha"
        (directory / "round.json").write_text(json.dumps(meta), encoding="utf-8")
        code, answer, out = assemble(round1, dest, round_dir=directory)
        assert code == 2
        assert answer["errors"][0]["code"] == "invalid-envelope"
        assert not out.exists()
        assert not (out.parent / "suppressions.json").exists()

    def test_b11_a_staffing_record_edited_after_the_round_refuses(self, round1, dest, tmp_path):
        """The verdict names the bytes it is answerable to; edited bytes are not those."""
        directory = round1.clone(tmp_path / "edited-staffing")
        edited = tmp_path / "staffing-edited.json"
        edited.write_text(round1.staffing.read_text(encoding="utf-8") + " ", encoding="utf-8")
        meta = json.loads((directory / "round.json").read_text(encoding="utf-8"))
        meta["staffing_record"]["path"] = str(edited)
        (directory / "round.json").write_text(json.dumps(meta), encoding="utf-8")
        code, answer, out = assemble(round1, dest, round_dir=directory)
        assert code == 2
        assert answer["errors"][0]["code"] == "invalid-envelope"
        assert not out.exists()

    def test_b11_a_staffing_record_staffing_other_lenses_refuses(self, round1, dest, tmp_path):
        """Layer 1: coverage is checked against the staffing record, not the class table."""
        directory = round1.clone(tmp_path / "other-lenses")
        other = tmp_path / "staffing-other.json"
        other.write_text(json.dumps({
            "lenses": [*LENSES, "prose-flow"], "excluded": [],
            "recommending_model": "moonshotai/kimi-k2.7-code",
            "decision": "as-recommended", "force_full": False,
        }), encoding="utf-8")
        meta = json.loads((directory / "round.json").read_text(encoding="utf-8"))
        meta["staffing_record"] = {
            "path": str(other),
            "digest": "sha256:" + hashlib.sha256(other.read_bytes()).hexdigest(),
        }
        (directory / "round.json").write_text(json.dumps(meta), encoding="utf-8")
        code, answer, _ = assemble(round1, dest, round_dir=directory)
        assert code == 2
        assert answer["errors"][0]["code"] == "invalid-envelope"
        assert "prose-flow" in answer["errors"][0]["message"]

    def test_a_moved_staffing_record_degrades_to_schema_only_with_a_warning(
        self, round1, dest, tmp_path
    ):
        """The digest recorded at emission governs; a moved file costs the path check alone."""
        directory = round1.clone(tmp_path / "moved-staffing")
        meta = json.loads((directory / "round.json").read_text(encoding="utf-8"))
        meta["staffing_record"]["path"] = str(tmp_path / "gone" / "staffing.json")
        (directory / "round.json").write_text(json.dumps(meta), encoding="utf-8")
        code, answer, out = assemble(round1, dest, round_dir=directory)
        assert code == 0, answer
        assert any("not readable" in warning for warning in answer["warnings"])
        assert out.is_file()

    def test_a_relative_staffing_path_resolves_against_the_round_dir(
        self, round1, dest, tmp_path, monkeypatch
    ):
        """A same-named file in the invoking working directory must not shadow the round's
        own record — validation cannot depend on where assembly ran."""
        directory = round1.clone(tmp_path / "relative-staffing")
        shutil.copy(round1.staffing, directory / "staffing.json")
        meta = json.loads((directory / "round.json").read_text(encoding="utf-8"))
        meta["staffing_record"]["path"] = "staffing.json"
        (directory / "round.json").write_text(json.dumps(meta), encoding="utf-8")
        decoy_cwd = tmp_path / "decoy-cwd"
        decoy_cwd.mkdir()
        (decoy_cwd / "staffing.json").write_text(
            round1.staffing.read_text(encoding="utf-8") + " ", encoding="utf-8")
        monkeypatch.chdir(decoy_cwd)
        code, answer, out = assemble(round1, dest, round_dir=directory)
        assert code == 0, answer
        assert "warnings" not in answer
        assert out.is_file()

    def test_a_readable_staffing_record_reports_no_warning(self, round1, dest):
        """The acceptance twin: nothing is warned about when the record is where it says."""
        code, answer, _ = assemble(round1, dest)
        assert code == 0
        assert "warnings" not in answer

    def test_no_schema_anywhere_refuses_rather_than_writing_an_unchecked_envelope(
        self, round1, dest, tmp_path
    ):
        out = dest / "verdict.json"
        code, answer = run_json(assembler.main, [
            "--round-dir", str(round1.dir), *round1.reports(dest),
            "--routes", str(round1.routes(dest)), "--out", str(out),
            "--schema", str(tmp_path / "no-such-schema.json"),
        ])
        assert code == 2
        assert answer["errors"][0]["code"] == "no-schema"
        assert not out.exists()


@pytest.fixture(scope="module")
def round2(tmp_path_factory) -> tuple[Round, Path]:
    """A real second round: round 1 assembled, dispositioned, and re-emitted.

    The ledger the suppression filter reads is therefore the one the emitter wrote from
    a verdict the assembler produced, not a fixture in its shape.
    """
    workspace = tmp_path_factory.mktemp("second")
    campaign = Round(workspace / "campaign")
    code, _, first = assemble(
        campaign, workspace,
        findings={"correctness": [mechanical("F1", "correctness")],
                  "security": [advisory("F2", "security")]},
    )
    assert code == 0
    dispositions = workspace / "dispositions.json"
    dispositions.write_text(json.dumps([
        {"round": 1, "id": "correctness.r1.F1", "disposition": "rebutted",
         "evidence": "the reader is documented as skipping blank trailing records"},
        {"round": 1, "id": "security.r1.F2", "disposition": "advisory-deferred"},
    ]), encoding="utf-8")
    (campaign.repo / "a.txt").write_text("two\nthree\n", encoding="utf-8")
    (campaign.repo / "reader.txt").write_text(
        "open\nread\nparse strictly\nclose twice\nfinish\n", encoding="utf-8")
    campaign.head = campaign.commit("three")
    directory = campaign.emit(
        2, workspace / "round-2",
        "--prior-verdict", str(first), "--disposition", str(dispositions),
    )
    campaign.claim_all(directory)
    return campaign, directory


class TestSuppression:
    """PANEL-B11 over a real second round: the ledger is the one the emitter wrote."""

    def test_the_emitted_ledger_carries_the_lens_that_raised_each_settled_item(self, round2):
        """Suppression matches the qualified id, which carries the lens and the round of the
        item it cites, so the ledger has to carry the lens."""
        source, directory = round2
        ledger = source.meta(directory)["prior_dispositions"]
        assert {(entry["lens"], entry["id"]) for entry in ledger} == {
            ("correctness", "correctness.r1.F1"), ("security", "security.r1.F2")
        }

    def test_b11_a_settled_id_reused_by_a_fresh_finding_is_not_suppressed(self, round2, dest):
        """Reviewers number findings f1..fN fresh each round, so a bare id that happens to
        match a settled one is a new claim rather than a citation of it."""
        source, directory = round2
        code, answer, out = assemble(
            source, dest, round_dir=directory,
            reports=source.reports(
                dest, {"correctness": [mechanical("F1", "correctness")]}, round_dir=directory),
        )
        assert code == 0, answer
        assert (answer["suppressed"], answer["mechanical"]) == (0, 1)
        assert suppressions_of(out) == []
        raised = json.loads(out.read_text(encoding="utf-8"))["findings"]
        assert [(item["lens"], item["id"], item["type"]) for item in raised] == [
            ("correctness", "correctness.r2.F1", "mechanical")
        ]
        assert validate(out, source.staffing) == (0, {"valid": True})

    def test_b11_an_exact_re_citation_of_a_settled_item_is_suppressed(self, round2, dest):
        """A settled item does not re-enter the campaign, whatever the lens says this round.
        The citation is the settled item's qualified id, which names the round it settled in."""
        source, directory = round2
        code, answer, out = assemble(
            source, dest, round_dir=directory,
            reports=source.reports(
                dest, {"correctness": [mechanical("correctness.r1.F1", "correctness")]},
                round_dir=directory),
        )
        assert code == 0, answer
        assert answer["suppressed"] == 1
        assert answer["verdict"] == "clean"
        assert json.loads(out.read_text(encoding="utf-8"))["findings"] == []

    def test_b11_every_suppression_names_the_settled_item_it_matched(self, round2, dest):
        """The filter is auditable: what was dropped, and what settled it."""
        source, directory = round2
        code, _, out = assemble(
            source, dest, round_dir=directory,
            reports=source.reports(
                dest, {"correctness": [mechanical("correctness.r1.F1", "correctness")]},
                round_dir=directory),
        )
        assert code == 0
        assert suppressions_of(out) == [{
            "lens": "correctness", "finding_id": "correctness.r1.F1",
            "settled_id": "correctness.r1.F1",
            "settled_round": 1, "disposition": "rebutted",
        }]

    def test_b11_a_qualified_id_matching_no_settled_item_stays_live(self, round2, dest):
        """A qualified id is a citation, not a settlement: one naming nothing in the ledger is
        a live finding, and it reaches the envelope under the id the lens wrote."""
        source, directory = round2
        code, answer, out = assemble(
            source, dest, round_dir=directory,
            reports=source.reports(
                dest, {"correctness": [mechanical("correctness.r99.f1", "correctness")]},
                round_dir=directory),
        )
        assert code == 0, answer
        assert (answer["suppressed"], answer["mechanical"]) == (0, 1)
        assert suppressions_of(out) == []
        raised = json.loads(out.read_text(encoding="utf-8"))["findings"]
        assert [item["id"] for item in raised] == ["correctness.r99.f1"]
        assert validate(out, source.staffing) == (0, {"valid": True})

    def test_b11_a_ledger_id_already_qualified_is_keyed_as_written(self):
        """Ids the assembler qualified in an earlier round reach the ledger already carrying
        lens and round; the index keys those as written rather than qualifying them twice."""
        index = assembler.settled_index({"prior_dispositions": [
            {"round": 1, "id": "correctness.r1.f1", "lens": "correctness",
             "disposition": "fixed"},
            {"round": 1, "id": "f2", "lens": "security", "disposition": "advisory-deferred"},
            {"round": 1, "id": "security.r1.", "lens": "security", "disposition": "fixed"},
        ]})
        assert set(index) == {
            "correctness.r1.f1", "security.r1.f2", "security.r1.security.r1."
        }

    def test_b11_another_lens_citing_the_settled_id_is_suppressed(self, round2, dest):
        """A settled item is settled whichever lens raised it first, and every lens is shown
        the id that cites it, so writing that id is a citation whoever writes it."""
        source, directory = round2
        code, answer, out = assemble(
            source, dest, round_dir=directory,
            reports=source.reports(
                dest, {"security": [mechanical("correctness.r1.F1", "security")]},
                round_dir=directory),
        )
        assert code == 0, answer
        assert answer["suppressed"] == 1
        assert answer["verdict"] == "clean"
        assert suppressions_of(out) == [{
            "lens": "security", "finding_id": "correctness.r1.F1",
            "settled_id": "correctness.r1.F1",
            "settled_round": 1, "disposition": "rebutted",
        }]

    def test_b11_another_lens_reusing_a_settled_number_is_not_suppressed(self, round2, dest):
        """A bare id is nobody's citation: the lens that raised it this round owns it."""
        source, directory = round2
        code, answer, out = assemble(
            source, dest, round_dir=directory,
            reports=source.reports(
                dest, {"security": [mechanical("F1", "security")]}, round_dir=directory),
        )
        assert code == 0, answer
        assert (answer["suppressed"], answer["mechanical"]) == (0, 1)
        assert suppressions_of(out) == []
        assert validate(out, source.staffing) == (0, {"valid": True})

    def test_b11_a_round_matching_nothing_writes_an_empty_suppression_record(self, round2, dest):
        """suppressions.json is always written, so its absence is never the answer."""
        source, directory = round2
        code, answer, out = assemble(
            source, dest, round_dir=directory,
            reports=source.reports(
                dest, {"correctness": [mechanical("F7", "correctness")]}, round_dir=directory),
        )
        assert code == 0, answer
        assert answer["suppressed"] == 0
        assert suppressions_of(out) == []

    def test_b11_the_ledger_reaches_the_envelope_with_its_evidence_intact(self, round2, dest):
        """Dispositions carry into the verdict, evidence and all, so the next round sees them."""
        source, directory = round2
        code, _, out = assemble(source, dest, round_dir=directory,
                                reports=source.reports(dest, round_dir=directory))
        assert code == 0
        carried = json.loads(out.read_text(encoding="utf-8"))["prior_dispositions"]
        rebuttal = next(entry for entry in carried if entry["id"] == "correctness.r1.F1")
        assert rebuttal["disposition"] == "rebutted"
        assert "blank trailing records" in rebuttal["evidence"]
        assert rebuttal["round"] == 1
        assert validate(out, source.staffing) == (0, {"valid": True})

    def test_the_round_trip_closes_at_the_emitter(self, round2):
        """What the assembler writes, the emitter reads back as a prior verdict: this
        round exists only because round 1's assembled envelope seeded it, schema-checked."""
        source, directory = round2
        assert source.meta(directory)["round"] == 2
        assert source.staffed(directory) == LENSES


def without(finding: dict, *keys: str) -> dict:
    return {key: value for key, value in finding.items() if key not in keys}


def assemble_one(round2: tuple[Round, Path], dest: Path, finding: dict,
                 repo_root: Path | str | None = "") -> tuple[dict, dict]:
    """The stdout answer and the envelope's one finding, over the delta round."""
    source, directory = round2
    code, answer, out = assemble(
        source, dest, round_dir=directory, repo_root=repo_root,
        reports=source.reports(dest, {"correctness": [finding]}, round_dir=directory),
    )
    assert code == 0, answer
    assert validate(out, source.staffing) == (0, {"valid": True})
    return answer, json.loads(out.read_text(encoding="utf-8"))["findings"][0]


def located(path: str, line: int | None = None, **overrides: Any) -> dict:
    location = {"path": path} if line is None else {"path": path, "line": line}
    return mechanical("F1", "correctness", location=location, **overrides)


class TestFindingFields:
    def test_ang_h1_severity_and_location_reach_a_version_4_envelope(self, round1, dest):
        code, answer, out = assemble(round1, dest, findings={
            "correctness": [mechanical("F1", "correctness", severity="polish",
                                       location={"path": "reader.txt", "line": 3})],
            "security": [advisory("F2", "security", location={"path": "caller.txt"})],
        })
        assert code == 0, answer
        verdict = json.loads(out.read_text(encoding="utf-8"))
        assert verdict["schema_version"] == "4"
        assert [(item["severity"], item["location"]) for item in verdict["findings"]] == [
            ("polish", {"path": "reader.txt", "line": 3}), ("misleads", {"path": "caller.txt"}),
        ]
        assert validate(out, round1.staffing) == (0, {"valid": True})

    @pytest.mark.parametrize("finding", [
        without(mechanical("F7", "correctness"), "severity"),
        mechanical("F7", "correctness", severity="important"),
        without(mechanical("F7", "correctness"), "location"),
        mechanical("F7", "correctness", location="a.txt:1"),
        mechanical("F7", "correctness", location={"line": 1}),
        mechanical("F7", "correctness", location={"path": "  ", "line": 1}),
        *(mechanical("F7", "correctness", location={"path": "a.txt", "line": line})
          for line in (0, -1, 1.5, "1", True, None)),
    ], ids=["no-severity", "unknown-severity", "no-location", "location-not-an-object", "no-path",
            "blank-path", "line-0", "line-negative", "line-fraction", "line-string", "line-true",
            "line-null"])
    def test_ang_h1_a_malformed_finding_refuses_naming_its_lens_and_id(
        self, round1, dest, finding
    ):
        code, answer, out = assemble(round1, dest, findings={"correctness": [finding]})
        assert code == 2
        assert answer["errors"][0]["code"] == "bad-report"
        assert "correctness" in answer["errors"][0]["message"]
        assert "F7" in answer["errors"][0]["message"]
        assert not out.exists()

    def test_ang_h6_only_the_schemas_fields_reach_the_envelope(self, round2, dest):
        """A lens-written provenance or demotion marker is a claim only the assembler makes,
        and any other key would fail the closed finding shape and refuse the whole round."""
        finding = located("reader.txt", 3, provenance="pre-existing", file="reader.txt",
                          downgraded_from="mechanical")
        finding["location"]["column"] = 4
        _, recorded = assemble_one(round2, dest, finding)
        assert recorded["provenance"] == "introduced"
        assert recorded["location"] == {"path": "reader.txt", "line": 3}
        assert set(recorded) == {"id", "lens", "type", "ac", "claim", "evidence", "severity",
                                 "location", "provenance"}


class TestProvenance:
    """Provenance over a second round, whose lenses are on delta scope from the change commit.

    The round's base is still the campaign's merge base, so what the change commit wrote stays
    introduced although the delta no longer shows it.
    """

    @pytest.mark.parametrize(("line", "expected"), [
        (1, "pre-existing"), (2, "pre-existing"), (3, "introduced"), (4, "introduced"),
        (5, "introduced"),
    ], ids=["first-line", "untouched", "change-wrote", "fix-wrote", "last-line"])
    def test_ang_h2_a_line_takes_the_provenance_blame_gives_it(self, round2, dest, line, expected):
        source, directory = round2
        entry = source.meta(directory)["lenses"][0]
        assert (entry["lens"], entry["delta_base_sha"]) == (
            "correctness", source.meta()["head_sha"])
        answer, recorded = assemble_one(round2, dest, located("reader.txt", line))
        assert recorded["provenance"] == expected
        assert "unresolved_locations" not in answer
        written = (dest / "verdict.json").read_bytes()
        assemble_one(round2, dest, located("reader.txt", line))
        assert (dest / "verdict.json").read_bytes() == written

    def test_ang_h2_the_last_line_of_an_untouched_file_predates_the_change(self, round2, dest):
        _, recorded = assemble_one(round2, dest, located("caller.txt", 3))
        assert recorded["provenance"] == "pre-existing"

    def test_ang_h2_a_commit_the_repository_tells_blame_to_ignore_still_counts(
        self, round2, dest, tmp_path
    ):
        """A repository may configure blame to skip its formatting commits. Skipping one of the
        change's own commits would hand its lines to the base and let a regression leave."""
        source, _ = round2
        repo = tmp_path / "ignoring"
        shutil.copytree(source.repo, repo, symlinks=True)
        (repo / "ignored-revs").write_text(source.meta()["head_sha"] + "\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "config", "blame.ignoreRevsFile",
                        str(repo / "ignored-revs")], check=True)
        _, recorded = assemble_one(round2, dest, located("reader.txt", 3), repo_root=repo)
        assert recorded["provenance"] == "introduced"

    @pytest.mark.parametrize(("path", "line", "expected"), [
        ("new näme.txt", None, "introduced"), ("caller.txt", None, "pre-existing"),
        ("reader.txt", None, "undetermined"), ("after.txt", None, "undetermined"),
        ("gone.txt", None, "introduced"), ("gone.txt", 1, "introduced"),
        ("before.txt", None, "introduced"),
    ], ids=["added", "untouched", "modified", "renamed", "deleted", "deleted-with-a-line",
            "renamed-away"])
    def test_ang_h3_a_whole_file_location_takes_what_the_change_did_to_the_file(
        self, round2, dest, path, line, expected
    ):
        answer, recorded = assemble_one(round2, dest, located(path, line))
        assert recorded["provenance"] == expected
        assert "unresolved_locations" not in answer

    @pytest.mark.parametrize(("path", "line"), [
        ("never/was.txt", 1), ("reader.txt", 6), ("docs", 1), ("vendored", None),
    ], ids=["in-neither-tree", "past-the-last-line", "directory", "submodule-entry"])
    def test_ang_h4_a_location_nothing_places_is_undetermined_and_named(
        self, round2, dest, path, line
    ):
        assert "160000 commit" in round2[0].git("ls-tree", "HEAD", "vendored")
        answer, recorded = assemble_one(round2, dest, located(path, line))
        assert recorded["provenance"] == "undetermined"
        assert recorded["location"] == located(path, line)["location"]
        assert answer["unresolved_locations"] == [
            {"finding_id": "correctness.r2.F1", "location": recorded["location"]}
        ]

    @pytest.mark.parametrize("path", ["../outside.txt", "{repo}/../outside.txt", "/etc/hosts"])
    def test_ang_h4_a_path_outside_the_repository_is_recorded_as_written(
        self, round2, dest, path
    ):
        source, _ = round2
        (source.workspace / "outside.txt").write_text("not the repository's\n", encoding="utf-8")
        written = path.format(repo=source.repo)
        answer, recorded = assemble_one(round2, dest, located(written, 1))
        assert recorded["provenance"] == "undetermined"
        assert recorded["location"] == {"path": written, "line": 1}
        assert [item["location"]["path"] for item in answer["unresolved_locations"]] == [written]

    @pytest.mark.parametrize("through_link", [False, True], ids=["root", "link-to-the-root"])
    def test_ang_h5_an_absolute_path_is_recorded_relative_to_the_root(
        self, round2, dest, tmp_path, through_link
    ):
        source, _ = round2
        link = tmp_path / "link"
        link.symlink_to(source.repo)
        root = link if through_link else source.repo
        answer, recorded = assemble_one(round2, dest, located(str(root / "reader.txt"), 3))
        assert recorded["location"] == {"path": "reader.txt", "line": 3}
        assert recorded["provenance"] == "introduced"
        assert "unresolved_locations" not in answer

    def test_ang_h7_a_finding_without_a_repo_root_refuses(self, round1, dest):
        code, answer, out = assemble(
            round1, dest, findings={"correctness": [mechanical("F1", "correctness")]},
            repo_root=None)
        assert code == 2
        assert answer["errors"][0]["code"] == "unreadable-repository"
        assert not out.exists()

    @pytest.mark.parametrize("clone", [
        None, ("--single-branch", "--branch", "main"),
        ("--single-branch", "--branch", "feature", "--depth", "1"),
    ], ids=["not-a-repository", "no-head-commit", "no-base-commit"])
    def test_ang_h7_a_repository_that_cannot_answer_refuses(self, round1, dest, tmp_path, clone):
        root = tmp_path / "elsewhere"
        if clone is None:
            root.mkdir()
        else:
            subprocess.run(["git", "clone", "-q", *clone, round1.repo.as_uri(), str(root)],
                           check=True)
        code, answer, out = assemble(
            round1, dest, findings={"correctness": [mechanical("F1", "correctness")]},
            repo_root=root)
        assert code == 2
        assert answer["errors"][0]["code"] == "unreadable-repository"
        assert not out.exists()

    def test_ang_h7_a_clean_round_needs_no_repo_root(self, round1, dest):
        code, answer, out = assemble(round1, dest, repo_root=None)
        assert code == 0, answer
        assert json.loads(out.read_text(encoding="utf-8"))["schema_version"] == "4"

    @pytest.mark.parametrize("line", [2, None], ids=["line", "whole-file"])
    @pytest.mark.parametrize(("where", "evidence", "expected"), [
        ("evidence", "breaks at `reader.txt:3`", "undetermined"),
        ("claim", "reader.txt:4 closes the handle this still reads", "undetermined"),
        ("evidence", "see caller.txt:1, then new näme.txt:1.", "undetermined"),
        ("evidence", "reader.txt:2 and caller.txt:1 both predate it", "pre-existing"),
        ("evidence", "copied from `old reader.txt:3`", "pre-existing"),
        ("evidence", "vendor/reader.txt:3 and reader.txt:6 are not there", "pre-existing"),
    ], ids=["changed-line", "claim", "spaced-name", "untouched-lines", "longer-name",
            "unresolvable"])
    def test_ang_h9_a_cited_line_the_change_wrote_leaves_it_undetermined(
        self, round2, dest, line, where, evidence, expected
    ):
        finding = located("caller.txt", line, **{where: evidence})
        answer, recorded = assemble_one(round2, dest, finding)
        assert recorded["provenance"] == expected
        assert "unresolved_locations" not in answer

    def test_ang_h10_a_pre_existing_mechanical_finding_stays_mechanical(self, round2, dest):
        answer, recorded = assemble_one(round2, dest, located("reader.txt", 2))
        assert (recorded["type"], recorded["provenance"]) == ("mechanical", "pre-existing")
        assert "downgraded_from" not in recorded
        assert answer["mechanical"] == 1


class TestSurface:
    def test_a_refusal_prints_json_not_a_traceback(self, tmp_path):
        proc = subprocess.run(
            [sys.executable, str(ASSEMBLER_PATH), "--round-dir", str(tmp_path / "nowhere"),
             "--routes", str(tmp_path / "routes.json"), "--out", str(tmp_path / "v.json")],
            capture_output=True, text=True,
        )
        assert proc.returncode == 2
        assert "Traceback" not in proc.stdout
        assert json.loads(proc.stdout)["errors"][0]["code"] == "bad-round"

    def test_the_deployed_script_names_no_repo_source_layout(self):
        assert ".agents" not in ASSEMBLER_PATH.read_text(encoding="utf-8")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
