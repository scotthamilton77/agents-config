#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["jsonschema>=4", "pytest>=8"]
# ///
"""Tests for the comparison of two correctness mandates and the measurement of the labels.

Run: uv run compare_test.py
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare  # noqa: E402

KEY = {"file": "src/app/load.py", "first_line": 10, "last_line": 20, "outcome": "it is wrong"}


def report(*findings):
    return json.dumps({"lens": "correctness", "verdict": "findings" if findings else "clean",
                       "findings": list(findings)})


def finding(number, claim, evidence="seen"):
    return {"id": f"f{number}", "lens": "correctness", "type": "mechanical", "ac": "C1",
            "claim": claim, "evidence": evidence}


def result(output, code=0, response="resp-1", stderr="", capped=False):
    return {"output": output, "stderr": stderr, "exit": code, "capped": capped,
            "started": "2026-01-05T09:00:00Z", "ended": "2026-01-05T09:05:00Z",
            "metadata": {"model": "m", "effort": "high", "response_id": response}}


@pytest.fixture
def committed(monkeypatch):
    """Let a run start from a tree that still holds uncommitted work."""
    monkeypatch.setattr(compare, "shipped_commit", lambda records: "c" * 40)


@pytest.fixture
def prompted(monkeypatch):
    """Skip building a checkout, for the tests that are not about the prompt."""
    arms = {text: arm for arm, text in compare.MANDATES.items()}
    monkeypatch.setattr(compare, "emit", lambda slot, fixture, mandate: (
        f"{fixture} {arms[mandate]}", "high"))


class TestFixtures:
    @pytest.mark.parametrize("fixture", compare.FIXTURES)
    def test_the_seeded_defect_leaves_the_fixtures_own_tests_green(self, tmp_path, fixture):
        """A red suite would tell the reviewer where to look, and the gate would refuse it."""
        repo, base, head = compare.build(tmp_path / "slot", fixture)
        assert compare.suite_exit(repo, fixture) == 0
        compare.git(repo, "checkout", "--quiet", base)
        assert compare.suite_exit(repo, fixture) == 0
        assert compare.git(repo, "status", "--porcelain") == ""
        assert compare.build(tmp_path / "again", fixture)[1:] == (base, head)

    @pytest.mark.parametrize("fixture", compare.FIXTURES)
    def test_the_key_names_lines_the_change_wrote(self, tmp_path, fixture):
        key = compare.key_of(fixture)
        repo, base, _ = compare.build(tmp_path / "slot", fixture)
        blamed = compare.git(repo, "blame", "-s", f"-L{key['first_line']},{key['last_line']}",
                             f"{base}..HEAD", "--", key["file"]).splitlines()
        assert any(not line.startswith("^") for line in blamed)

    @pytest.mark.parametrize("fixture", compare.FIXTURES)
    def test_ang_a2_the_arms_prompts_differ_only_in_the_mandate(self, tmp_path, fixture):
        slot = tmp_path / "slot"
        angled, effort = compare.emit(slot, fixture, compare.MANDATES["angled"])
        plain, _ = compare.emit(slot, fixture, compare.MANDATES["plain"])
        assert plain != angled and angled.count(compare.MANDATES["angled"]) == 1
        assert plain == angled.replace(compare.MANDATES["angled"], compare.MANDATES["plain"])
        assert effort == "high"
        assert sorted(path.name for path in slot.iterdir()) == ["repo", "round"]
        assert [path.name for path in (slot / "round").iterdir()] == ["correctness.diff"]

    @pytest.mark.parametrize("fixture", compare.FIXTURES)
    def test_nothing_a_reviewer_reads_names_the_fixture_or_its_outcome(self, tmp_path, fixture):
        prompt, _ = compare.emit(tmp_path / "slot", fixture, compare.MANDATES["angled"])
        outcome = compare.key_of(fixture)["outcome"]
        texts = [prompt, *(path.read_text(encoding="utf-8")
                           for path in (tmp_path / "slot" / "repo").rglob("*")
                           if path.is_file() and ".git" not in path.parts)]
        assert not [one for one in texts if fixture in one or outcome in one]


class TestMandates:
    @pytest.mark.parametrize("arm", compare.ARMS)
    def test_ang_a2_an_arm_reads_its_own_mandate_whatever_the_skill_ships(
        self, tmp_path, monkeypatch, arm
    ):
        """The skill's mandate can change after a comparison, and a rerun still compares the same
        two texts."""
        contracts = json.loads(compare.emitter.CONTRACTS_PATH.read_text(encoding="utf-8"))
        for one in contracts["classes"]["typed-code"]["lenses"]:
            if one["lens"] == compare.LENS:
                one["mandate"] = "Some later mandate."
        later = tmp_path / "contracts.json"
        later.write_text(json.dumps(contracts), encoding="utf-8")
        before, _ = compare.emit(tmp_path / "slot", "removed-guard", compare.MANDATES[arm])
        monkeypatch.setattr(compare.emitter, "CONTRACTS_PATH", later)
        after, _ = compare.emit(tmp_path / "slot", "removed-guard", compare.MANDATES[arm])
        assert compare.MANDATES[arm] in after and "Some later mandate." not in after
        assert after == before
        assert compare.emitter.CONTRACTS_PATH == later

    def test_the_angled_mandate_adds_five_numbered_angles_to_the_plain_one(self):
        plain, angled = (compare.MANDATES[arm] for arm in ("plain", "angled"))
        lines = angled.splitlines()
        assert [line.split(". ")[1] for line in lines[1:-1]] == [
            "Line by line", "Removed behaviour", "Callers and callees",
            "Language and runtime pitfalls", "Wrappers"]
        opening, ending = plain.split(" A finding names ")
        assert lines[0].startswith(opening) and lines[-1].endswith(
            f" A finding still names {ending}")

    def test_each_run_is_given_the_mandate_of_its_arm(self, tmp_path, committed, monkeypatch):
        monkeypatch.setattr(compare, "emit", lambda slot, fixture, mandate: (mandate, "high"))
        given = []

        def dispatch(slot, prompt, model, effort):
            given.append(prompt)
            return result(report())

        compare.run_all(tmp_path, "m", dispatch)
        assert {arm: given.count(text) for arm, text in compare.MANDATES.items()} == {
            "plain": 9, "angled": 9}


class TestRun:
    def test_every_run_is_recorded_once_whether_or_not_it_reported(
        self, tmp_path, committed, prompted
    ):
        """A run that returned nothing is a miss, so a second walk leaves it as it is."""
        asked = []

        def dispatch(slot, prompt, model, effort):
            asked.append(prompt)
            return result("" if prompt == "removed-guard plain" else report(), 1 if
                          prompt == "removed-guard plain" else 0)

        assert len(compare.run_all(tmp_path, "m", dispatch)["dispatched"]) == 18
        assert compare.run_all(tmp_path, "m", dispatch)["dispatched"] == []
        assert len(asked) == 18 and len(set(asked)) == 6
        results = compare.score_all(tmp_path, ask=None)
        assert [one["run"] for one in results["runs"] if not one["reported"]] == [
            "removed-guard-plain-1", "removed-guard-plain-2", "removed-guard-plain-3"]
        assert results["detected"] == {"plain": 0, "angled": 0} and results["passes"] is False

    @pytest.mark.parametrize("failed", [
        result("", 1, stderr="You've hit your usage limit"),
        result("", 1, response=None, stderr="error: unexpected argument"),
    ], ids=["usage-limit", "never-reached"])
    def test_an_attempt_the_provider_did_not_serve_is_kept_apart_and_stops_the_walk(
        self, tmp_path, committed, prompted, failed
    ):
        with pytest.raises(compare.Unserved):
            compare.run_all(tmp_path, "m", lambda *_: failed)
        assert not (tmp_path / "runs").exists()
        assert 1 <= len(list((tmp_path / "unserved").iterdir())) <= compare.AT_ONCE

    def test_uncommitted_work_in_the_skill_refuses_a_run(self, tmp_path, monkeypatch):
        monkeypatch.setattr(compare, "git", lambda *_: " M contracts.json")
        with pytest.raises(compare.Refused):
            compare.run_all(tmp_path, "m", lambda *_: result(report()))


class TestPlacement:
    @pytest.mark.parametrize("text", [
        "src/app/load.py:10", "`src/app/load.py:20`", "load.py:8-10", "app/load.py:20–31",
        "/private/var/x/repo/src/app/load.py:12", "./src/app/load.py:12:5",
        "src/app/load.py:3, 12", "src/app/load.py:3 and :12", "src/app/load.py#L12-L14",
        "`src/app/load.py`:12", "src/app/load.py:load:12", "src/app/load.py::load:12",
        "`load` in `src/app/load.py`, line 12", "src/app/load.py (load, lines 12-14)",
        "src/app/load.py at line 12", "lines 3 and 12 of `src/app/load.py`",
        "[load.py](src/app/load.py#L12)", "src/app/cli.py:4 reaches src/app/load.py:12",
    ])
    def test_a_citation_inside_the_range_places_the_finding(self, text):
        assert compare.places(text, KEY)

    @pytest.mark.parametrize("text", [
        "src/app/load.py", "src/app/load.py:9", "src/app/load.py:21-40", "src/app/load.py:1-9",
        "src/app/cli.py:12", "tests/load.py:12", "src/app/reload.py:12", "src/app/load.pyc:12",
        "`load` at line 12", "src/app/load.py is read by src/app/cli.py, line 12",
        "src/app/load.py returns 12 rows",
    ])
    def test_any_other_citation_does_not(self, text):
        assert not compare.places(text, KEY)

    def test_the_evidence_places_a_finding_whose_claim_cites_nothing(self):
        key = compare.key_of("removed-guard")
        cited = f"{key['file']}:{key['first_line']}"
        record = {"run": "r", "fixture": "removed-guard", "model": "m", "output": report(
            finding(1, "it is wrong", cited), finding(2, "it is wrong", "src/other.py:4"))}
        assert [one["finding"] for one in compare.placed(record)] == ["f1"]

    @pytest.mark.parametrize("arm", compare.ARMS)
    def test_a_rerun_of_the_comparison_reads_a_location_where_a_finding_has_one(self, arm):
        """The prompt now asks for a location, so a finding may cite its lines nowhere else."""
        key = compare.key_of("removed-guard")
        cited = f"{key['file']}:{key['first_line']}"
        record = {"run": "r", "fixture": "removed-guard", "arm": arm, "model": "m",
                  "output": report(
                      labelled(1, "breaks", {"path": key["file"], "line": key["first_line"]}),
                      {**finding(2, "it is wrong", cited), "location": {"path": "src/other.py"}},
                      finding(3, "it is wrong", cited))}
        assert [one["finding"] for one in compare.placed(record)] == ["f1", "f3"]


def labelled(number, severity, location, evidence="seen"):
    return {**finding(number, "it is wrong", evidence), "severity": severity,
            "location": location}


class TestLabels:
    """The measurement of the shipped prompt, which asks for a severity and a location."""

    def placed(self, *findings):
        record = {"run": "r", "fixture": "caller-break", "arm": compare.SHIPPED, "model": "m",
                  "output": report(*findings)}
        return compare.placed(record)

    def test_ang_p4_a_finding_is_detected_by_its_location_alone(self):
        """Prose that cites the seeded lines places nothing here, because the measurement asks
        whether the reviewer fills the field in."""
        key = compare.key_of("caller-break")
        path, first, last = key["file"], key["first_line"], key["last_line"]
        cited = f"{path}:{first}"
        inside = [{"path": path, "line": first}, {"path": path, "line": last},
                  {"path": f"/private/tmp/review-1/2/repo/{path}", "line": first}]
        outside = [{"path": path, "line": first - 1}, {"path": path, "line": last + 1},
                   {"path": path}, {"path": path, "line": str(first)}, {"line": first},
                   {"path": f"lib/{path}", "line": first}, cited, None]
        entries = self.placed(*(labelled(number, "breaks", location, cited) for number, location
                                in enumerate([*outside, *inside], 1)),
                              finding(20, "it is wrong", cited))
        assert [one["finding"] for one in entries] == ["f9", "f10", "f11"]
        assert [one["finding"] for one in self.placed(labelled(1, "breaks", inside[0]))] == ["f1"]

    def test_a_placed_finding_keeps_the_severity_its_reviewer_gave(self):
        key = compare.key_of("caller-break")
        place = {"path": key["file"], "line": key["first_line"]}
        unlabelled = {**finding(2, "it is wrong"), "location": place}
        entries = self.placed(labelled(1, "misleads", place), unlabelled)
        assert [one["severity"] for one in entries] == ["misleads", None]

    @pytest.mark.parametrize("other", ["misleads", "polish", None])
    def test_ang_p4_a_detecting_finding_with_another_severity_is_a_miss(self, other):
        """Every finding here detects the defect, so the severity alone decides the count."""
        given = {"removed-guard": ["breaks", "breaks", "breaks"],
                 "caller-break": ["breaks", other, "breaks"],
                 "wrapper-drift": ["breaks", other, other]}
        results = settled(given)
        assert results["detected"] == {"removed-guard": 3, "caller-break": 2, "wrapper-drift": 1}
        assert results["passes"] is False
        given["wrapper-drift"] = ["breaks", other, "breaks"]
        assert settled(given)["passes"] is True

    def test_a_finding_that_detects_nothing_counts_for_nothing_whatever_its_severity(self):
        given = {fixture: ["breaks"] * 3 for fixture in compare.FIXTURES}
        assert settled(given, "different")["detected"] == dict.fromkeys(compare.FIXTURES, 0)

    def test_the_shipped_arm_reads_the_mandate_the_skill_ships(self, tmp_path, monkeypatch):
        contracts = json.loads(compare.emitter.CONTRACTS_PATH.read_text(encoding="utf-8"))
        correctness = next(one for one in contracts["classes"]["typed-code"]["lenses"]
                           if one["lens"] == compare.LENS)
        prompt, _ = compare.emit(tmp_path / "slot", "removed-guard", None)
        assert correctness["mandate"] in prompt
        correctness["mandate"] = "Some later mandate."
        later = tmp_path / "contracts.json"
        later.write_text(json.dumps(contracts), encoding="utf-8")
        monkeypatch.setattr(compare.emitter, "CONTRACTS_PATH", later)
        assert "Some later mandate." in compare.emit(tmp_path / "slot", "removed-guard", None)[0]

    def test_ang_p4_nine_runs_are_recorded_and_scored(self, tmp_path, committed, monkeypatch):
        monkeypatch.setattr(compare, "emit", lambda slot, fixture, mandate: (
            f"{fixture} {mandate}", "high"))

        def dispatch(slot, prompt, model, effort):
            fixture, mandate = prompt.split()
            assert mandate == "None"
            key = compare.key_of(fixture)
            return result(report(labelled(1, "breaks", {
                "path": key["file"], "line": key["first_line"]})))

        arms = (compare.SHIPPED,)
        assert sorted(compare.run_all(tmp_path, "m", dispatch, arms)["dispatched"]) == sorted(
            f"{fixture}-shipped-{repeat}" for fixture in compare.FIXTURES for repeat in (1, 2, 3))
        results = compare.score_all(tmp_path, lambda entry: {
            "verdict": "same", "confidence": "confident", "reason": "r"}, arms)
        assert len(results["findings"]) == 9 and len(results["missing_rulings"]) == 5
        results = compare.settle(results, dict.fromkeys(results["missing_rulings"], "same"))
        assert results["detected"] == dict.fromkeys(compare.FIXTURES, 3)
        assert results["passes"] is True

    def test_the_two_measurements_do_not_read_each_others_records(self, capsys):
        records = str(compare.HERE / "mandate-comparison")
        assert compare.main(["score", records, "--severity"]) == 2
        assert "removed-guard-shipped-1" in capsys.readouterr().out


def settled(severities, ruling="same"):
    """The measurement over one placed finding per run, every one of them ruled the same way."""
    runs, entries = [], []
    for fixture, given in severities.items():
        for number, severity in enumerate(given, 1):
            run = f"{fixture}-{compare.SHIPPED}-{number}"
            runs.append({"run": run, "fixture": fixture, "arm": compare.SHIPPED})
            entries.append({"run": run, "finding": "f1", "severity": severity, "sampled": False,
                            "owner": ruling, "final": None,
                            "scorer": {"verdict": None, "confidence": "uncertain"}})
    return compare.settle({"commit": "c" * 40, "runs": runs, "findings": entries}, {})


class TestScore:
    @pytest.mark.parametrize("reply", [
        '{"verdict": "same", "confidence": "confident", "reason": "It says so."}',
        '```json\n{"verdict": "same", "confidence": "confident", "reason": "It says so."}\n```',
    ])
    def test_a_reply_in_the_asked_shape_is_read(self, reply):
        assert compare.read_score(reply) == {
            "verdict": "same", "confidence": "confident", "reason": "It says so."}

    @pytest.mark.parametrize("reply", [
        "", "same", "[]", '{"verdict": "same", "confidence": "confident"}',
        '{"verdict": "yes", "confidence": "confident", "reason": "r"}',
        '{"verdict": "same", "confidence": "high", "reason": "r"}',
    ])
    def test_any_other_reply_is_uncertain_and_carries_no_verdict(self, reply):
        score = compare.read_score(reply)
        assert (score["verdict"], score["confidence"]) == (None, "uncertain")

    def test_a_claim_is_scored_once_and_the_lowest_digests_are_sampled(
        self, tmp_path, committed, prompted
    ):
        key = compare.key_of("removed-guard")
        asked = []

        def dispatch(slot, prompt, model, effort):
            if not prompt.startswith("removed-guard"):
                return result(report())
            return result(report(*(finding(n, "wrong", f"{key['file']}:{key['first_line']}")
                                   for n in (1, 2))))

        def ask(entry):
            asked.append((entry["run"], entry["finding"]))
            sure = asked[-1] != ("removed-guard-plain-1", "f1")
            return {"verdict": "same", "confidence": "confident" if sure else "uncertain",
                    "reason": "r"}

        compare.run_all(tmp_path, "m", dispatch)
        results = compare.score_all(tmp_path, ask)
        assert len(asked) == 12
        confident = [one for one in results["findings"]
                     if one["scorer"]["confidence"] == "confident"]
        lowest = sorted(confident, key=lambda one: compare.digest(results, one))[:5]
        sampled = [one for one in results["findings"] if one["sampled"]]
        assert sorted(map(id, sampled)) == sorted(map(id, lowest))
        assert len(results["missing_rulings"]) == 6 and results["passes"] is None
        assert all(one["final"] is None for one in results["findings"])
        assert compare.score_all(tmp_path, ask=None)["findings"] == results["findings"]

        cases = tmp_path / "cases.json"
        compare.write_cases(results, cases)
        shown = json.loads(cases.read_text(encoding="utf-8"))
        assert all(set(one) == {"case", "key", "claim"} for one in shown)
        assert not [one for one in shown if "plain" in json.dumps(one) or "angled" in
                    json.dumps(one)]
        mapped = json.loads((tmp_path / "cases-map.json").read_text(encoding="utf-8"))
        assert sorted(mapped) == sorted(one["case"] for one in shown)


def scored(verdicts):
    """Results over one finding per run, from its arm, the scorer's verdict and its sampling."""
    runs, entries = [], []
    for number, (arm, verdict, sampled) in enumerate(verdicts, 1):
        runs.append({"run": f"r{number}", "arm": arm})
        entries.append({"run": f"r{number}", "finding": "f1", "sampled": sampled, "owner": None,
                        "final": None, "scorer": {"verdict": verdict, "confidence":
                                                  "confident" if verdict else "uncertain"}})
    return {"commit": "c" * 40, "runs": runs, "findings": entries}


class TestSettle:
    def rule(self, results, **rulings):
        """Rule by run name, so a test reads without computing a case name."""
        return compare.settle(results, {
            compare.case_id(results, one): rulings[one["run"]] for one in results["findings"]
            if one["run"] in rulings})

    def test_the_owners_ruling_wins_and_the_scorers_stands_elsewhere(self):
        results = self.rule(
            scored([("angled", "different", True), ("angled", "same", False),
                    ("plain", None, False)]), r1="same", r3="different")
        assert [one["final"] for one in results["findings"]] == ["same", "same", "different"]
        assert results["detected"] == {"plain": 0, "angled": 2} and results["passes"] is True

    def test_equal_counts_do_not_pass(self):
        results = self.rule(scored([("angled", "same", True), ("plain", "same", True)]),
                            r1="same", r2="same")
        assert results["passes"] is False

    def test_nothing_is_decided_while_a_ruling_is_missing(self):
        results = self.rule(scored([("angled", "same", True), ("plain", None, False)]), r1="same")
        assert len(results["missing_rulings"]) == 1
        assert results["passes"] is None and results["findings"][0]["final"] is None

    def test_two_differences_in_the_sample_send_every_finding_to_the_owner(self):
        verdicts = [("angled", "same", True), ("angled", "same", True), ("plain", "same", False)]
        results = self.rule(scored(verdicts), r1="different", r2="different")
        assert len(results["missing_rulings"]) == 1 and results["passes"] is None
        results = self.rule(results, r3="different")
        assert results["detected"] == {"plain": 0, "angled": 0}

    def test_a_ruling_on_no_known_case_is_refused(self):
        with pytest.raises(compare.Refused):
            compare.settle(scored([("angled", "same", True)]), {"case-00000000": "same"})
        with pytest.raises(compare.Refused):
            self.rule(scored([("angled", "same", True)]), r1="perhaps")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))


class TestRecordedComparison:
    RECORDS = compare.HERE / "mandate-comparison"

    def test_the_kept_runs_still_place_and_settle_to_what_is_recorded(self, tmp_path):
        """No scorer is called, because every finding placed in the kept runs already holds its
        score."""
        records = shutil.copytree(self.RECORDS, tmp_path / "records")
        recorded = json.loads((records / "results.json").read_text(encoding="utf-8"))
        advisers = recorded.pop("advisers")
        assert compare.score_all(records, ask=None) == recorded
        assert [(one["model"], one["effort"], one["passes"]) for one in advisers["seen"]] == [
            ("claude-fable-5-2", "high", 1), ("gpt-6.3-astra", "high", 1)]

    def test_ang_p4_the_kept_severity_runs_still_place_and_settle_to_what_is_recorded(
        self, tmp_path
    ):
        """Nothing is scored again here either, whether or not the owner has ruled yet."""
        records = shutil.copytree(compare.HERE / "severity-and-location", tmp_path / "records")
        recorded = json.loads((records / "results.json").read_text(encoding="utf-8"))
        recorded.pop("advisers", None)
        assert len(recorded["runs"]) == 9
        assert compare.score_all(records, ask=None, arms=(compare.SHIPPED,)) == recorded
