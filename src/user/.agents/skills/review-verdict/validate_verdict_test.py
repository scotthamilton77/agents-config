#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["jsonschema>=4", "pytest>=8"]
# ///
"""Tests for the review verdict schema and its validator.

Run: uv run validate_verdict_test.py
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
VALIDATOR_PATH = HERE / "validate_verdict.py"


def _load_validator():
    spec = importlib.util.spec_from_file_location("validate_verdict", VALIDATOR_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validator = _load_validator()

SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40
DIGEST_A = "sha256:" + "a" * 64
DIGEST_B = "sha256:" + "b" * 64

BLANKS = ["", "   \t\n"]


def write_staffing(tmp_path: Path, lenses: list[str], name: str = "staffing.json") -> tuple[Path, str]:
    """Write a staffing record and return it with the digest of the bytes on disk."""
    path = tmp_path / name
    path.write_text(json.dumps({"lenses": lenses}), encoding="utf-8")
    return path, "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def lens_entry(name: str = "correctness", **overrides: Any) -> dict[str, Any]:
    entry = {
        "lens": name,
        "verdict": "clean",
        "vendor": "anthropic",
        "transport": "openrouter",
        "model": "anthropic/claude-opus-5",
    }
    entry.update(overrides)
    return entry


def valid_verdict() -> dict[str, Any]:
    return {
        "schema_version": "3",
        "artifact_class": "python-package",
        "round": 1,
        "base_sha": SHA_A,
        "head_sha": SHA_B,
        "claim_id": "claim-1",
        "retained_categories": [],
        "staffing_record": {"digest": DIGEST_A},
        "lenses": [lens_entry()],
        "prior_dispositions": [],
        "verdict": "clean",
        "findings": [],
    }


def mechanical_finding() -> dict[str, Any]:
    return {
        "id": "f1",
        "lens": "correctness",
        "type": "mechanical",
        "ac": "A1",
        "claim": "the parser drops the trailing record",
        "evidence": "test_parser.py::test_trailing fails on head",
    }


def version_4_finding(**overrides: Any) -> dict[str, Any]:
    """Return a mechanical finding with the three fields version 4 requires."""
    return {
        **mechanical_finding(),
        "severity": "breaks",
        "location": {"path": "src/parser.py", "line": 12},
        "provenance": "introduced",
        **overrides,
    }


def version_4_verdict(*findings: dict[str, Any]) -> dict[str, Any]:
    doc = valid_verdict()
    doc["schema_version"] = "4"
    doc["verdict"] = "findings" if findings else "clean"
    doc["findings"] = list(findings)
    return doc


def halt_failure(**overrides: Any) -> dict[str, Any]:
    entry = {
        "lens": "correctness",
        "transport": "openrouter",
        "error": "402 Insufficient credits",
    }
    entry.update(overrides)
    return entry


def halt_failures() -> list[dict[str, Any]]:
    """The floor for a halt: one lens's declared route died, then its failover died too."""
    return [halt_failure(), halt_failure(transport="codex", error="503 Service Unavailable")]


def halt_object(**overrides: Any) -> dict[str, Any]:
    entry = {
        "reason": "transport-failure",
        "failures": halt_failures(),
        "abandoned_lenses": [],
    }
    entry.update(overrides)
    return entry


def upstream_halt(**overrides: Any) -> dict[str, Any]:
    entry = {
        "reason": "upstream-defect",
        "indicted_finding": "f1",
        "indicted_artifact": "docs/criteria.md",
        "artifact_digest": DIGEST_B,
        "abandoned_lenses": ["security"],
    }
    entry.update(overrides)
    return entry


def halted_verdict() -> dict[str, Any]:
    doc = valid_verdict()
    doc["verdict"] = "halted"
    doc["lenses"] = []
    doc["findings"] = []
    doc["halt"] = halt_object()
    return doc


def is_valid(document: Any) -> bool:
    return validator.validate_document(document)["valid"] is True


def codes(document: Any) -> set[str]:
    result = validator.validate_document(document)
    return {err["code"] for err in result.get("errors", [])}


class TestEnvelopeSchema:
    """S6-A1: the envelope contract is enforced field by field."""

    def test_full_envelope_validates(self):
        """S6-A1: a complete, well-formed envelope validates."""
        assert is_valid(valid_verdict())

    def test_bare_verdict_and_findings_fails(self):
        """S6-A1: a document carrying only verdict+findings is not a verdict."""
        assert not is_valid({"verdict": "clean", "findings": []})

    def test_unknown_verdict_value_rejected(self):
        """S6-A1: verdict is a closed enum."""
        doc = valid_verdict()
        doc["verdict"] = "mostly-clean"
        assert not is_valid(doc)

    def test_unknown_finding_type_rejected(self):
        """S6-A1: finding type is a closed enum."""
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [{**mechanical_finding(), "type": "blocker"}]
        assert not is_valid(doc)

    @pytest.mark.parametrize("field", ["base_sha", "head_sha"])
    @pytest.mark.parametrize("bad", ["", "abc123", "A" * 40, "a" * 39, "a" * 41])
    def test_sha_fields_require_full_hex_object_id(self, field, bad):
        """S6-A1: base_sha/head_sha must be full 40-hex git object ids."""
        doc = valid_verdict()
        doc[field] = bad
        assert not is_valid(doc)

    def test_unknown_top_level_field_rejected(self):
        """S6-A1: the envelope is closed to unknown fields."""
        doc = valid_verdict()
        doc["notes"] = "extra"
        assert not is_valid(doc)

    @pytest.mark.parametrize("evidence", [None, "", "   \t\n"])
    def test_mechanical_finding_requires_non_blank_evidence(self, evidence):
        """S6-A1: mechanical findings carry evidence; omitted/empty/whitespace all fail."""
        finding = mechanical_finding()
        if evidence is None:
            del finding["evidence"]
        else:
            finding["evidence"] = evidence
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [finding]
        assert not is_valid(doc)

    @pytest.mark.parametrize("evidence", [None, "", "   "])
    def test_same_finding_as_advisory_validates(self, evidence):
        """S6-A1: the identical finding typed advisory validates without evidence."""
        finding = mechanical_finding()
        finding["type"] = "advisory"
        if evidence is None:
            del finding["evidence"]
        else:
            finding["evidence"] = evidence
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [finding]
        assert is_valid(doc)


class TestDispositionsAndCoverage:
    """S6-A1: dispositions and lens coverage are typed too."""

    def test_rebutted_disposition_requires_non_blank_evidence(self):
        """S6-A1: a rebuttal without evidence is not a disposition."""
        doc = valid_verdict()
        doc["prior_dispositions"] = [{"round": 1, "id": "f1", "disposition": "rebutted"}]
        assert not is_valid(doc)
        doc["prior_dispositions"][0]["evidence"] = "   "
        assert not is_valid(doc)
        doc["prior_dispositions"][0]["evidence"] = "claim rests on a misread of the guard"
        assert is_valid(doc)

    def test_fixed_disposition_needs_no_evidence(self):
        """S6-A1: on a class with no test gate, a fix carries no mandatory evidence."""
        doc = valid_verdict()
        doc["prior_dispositions"] = [{"round": 2, "id": "f1", "disposition": "fixed"}]
        assert is_valid(doc)

    def test_unknown_disposition_rejected(self):
        """S6-A1: disposition is a closed enum."""
        doc = valid_verdict()
        doc["prior_dispositions"] = [{"round": 1, "id": "f1", "disposition": "ignored"}]
        assert not is_valid(doc)

    def test_lenses_must_be_non_empty(self):
        """S6-A1: coverage is read off the artifact, so at least one lens is reported."""
        doc = valid_verdict()
        doc["lenses"] = []
        assert not is_valid(doc)

    def test_retained_categories_may_be_empty_but_must_be_present(self):
        """S6-A1: an explicitly empty retained list is legal; a missing one is not."""
        assert is_valid(valid_verdict())
        doc = valid_verdict()
        del doc["retained_categories"]
        assert not is_valid(doc)


class TestInternalConsistency:
    """S6-A4: the verdict field and the findings array must agree."""

    def test_findings_verdict_with_empty_array_fails(self):
        """S6-A4: verdict "findings" with an empty findings array fails validation."""
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = []
        assert not is_valid(doc)

    def test_clean_verdict_with_empty_array_validates(self):
        """S6-A4: the inverse — verdict "clean" with no findings validates."""
        doc = valid_verdict()
        doc["verdict"] = "clean"
        doc["findings"] = []
        assert is_valid(doc)

    def test_clean_verdict_with_findings_fails(self):
        """S6-A4: verdict "clean" cannot carry findings."""
        doc = valid_verdict()
        doc["verdict"] = "clean"
        doc["findings"] = [mechanical_finding()]
        assert not is_valid(doc)

    def test_all_advisory_findings_are_schema_valid(self):
        """S6-A4: an all-advisory findings verdict is schema-valid (terminal-clean-eligible)."""
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [{**mechanical_finding(), "type": "advisory"}]
        assert is_valid(doc)
        assert all(f["type"] == "advisory" for f in doc["findings"])


class TestHaltedVerdict:
    """A round that loses every transport for a lens stops rather than reading as clean."""

    def test_halted_with_empty_lenses_validates(self):
        """A well-formed halt validates even when the round died on its first dispatch."""
        assert is_valid(halted_verdict())

    def test_halted_with_reported_lenses_validates(self):
        """A halt after some lenses already reported is equally valid."""
        doc = halted_verdict()
        doc["lenses"] = [lens_entry()]
        assert is_valid(doc)

    def test_halted_without_halt_object_is_invalid(self):
        """verdict "halted" without the halt object it requires is invalid."""
        doc = halted_verdict()
        del doc["halt"]
        assert not is_valid(doc)

    def test_halt_on_clean_verdict_is_invalid(self):
        """halt is rejected outside a halted verdict — here, clean."""
        doc = valid_verdict()
        doc["halt"] = halt_object()
        assert not is_valid(doc)

    def test_halt_on_findings_verdict_is_invalid(self):
        """halt is rejected outside a halted verdict — here, findings."""
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [mechanical_finding()]
        doc["halt"] = halt_object()
        assert not is_valid(doc)

    def test_findings_verdict_with_empty_lenses_is_invalid(self):
        """The halted relaxation on lens coverage must not leak into "findings"."""
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [mechanical_finding()]
        doc["lenses"] = []
        assert not is_valid(doc)

    def test_halt_failures_empty_is_invalid(self):
        """A halt with no recorded failure is not a halt."""
        doc = halted_verdict()
        doc["halt"] = halt_object(failures=[])
        assert not is_valid(doc)

    def test_halt_failures_single_well_formed_entry_is_invalid(self):
        """A halt can never be caused by one dead transport — the declared route and the
        failover it fell over to both have to die. A lone, otherwise-valid entry is still not a
        halt."""
        doc = halted_verdict()
        doc["halt"] = halt_object(failures=[halt_failure()])
        assert not is_valid(doc)

    def test_halt_failures_two_entries_validates(self):
        """The floor: declared route died, failover died too. Exactly two entries validates."""
        doc = halted_verdict()
        assert len(doc["halt"]["failures"]) == 2
        assert is_valid(doc)

    def test_halt_failures_more_than_two_entries_validates(self):
        """Parallel dispatches can exhaust their routes together, producing more than two."""
        doc = halted_verdict()
        doc["halt"] = halt_object(failures=[
            halt_failure(lens="correctness", transport="openrouter"),
            halt_failure(lens="correctness", transport="codex"),
            halt_failure(lens="security", transport="openrouter"),
        ])
        assert is_valid(doc)

    @pytest.mark.parametrize("field", ["lens", "transport", "error"])
    def test_halt_failure_missing_field_is_invalid(self, field):
        """Every failure entry names what failed, on what transport, and why — checked against
        an otherwise well-formed two-entry array so the two-failure floor isn't what fails it."""
        bad = halt_failure()
        del bad[field]
        doc = halted_verdict()
        doc["halt"] = halt_object(failures=[bad, halt_failure(transport="codex")])
        assert not is_valid(doc)
        doc["halt"] = halt_object(failures=[halt_failure(), halt_failure(transport="codex")])
        assert is_valid(doc)

    @pytest.mark.parametrize("field", ["lens", "transport", "error"])
    @pytest.mark.parametrize("blank", ["", "   \t\n"])
    def test_halt_failure_blank_field_is_invalid(self, field, blank):
        """Whitespace is not a declaration on a failure entry either — same isolation as above."""
        doc = halted_verdict()
        doc["halt"] = halt_object(
            failures=[halt_failure(**{field: blank}), halt_failure(transport="codex")]
        )
        assert not is_valid(doc)
        doc["halt"] = halt_object(failures=[halt_failure(), halt_failure(transport="codex")])
        assert is_valid(doc)

    def test_halt_carries_unknown_key_is_rejected(self):
        """halt is closed to unknown fields, same as every other envelope object."""
        doc = halted_verdict()
        doc["halt"] = halt_object(note="extra")
        assert not is_valid(doc)

    def test_halt_failure_carries_unknown_key_is_rejected(self):
        """A failure entry is closed to unknown fields too — checked against an otherwise
        well-formed two-entry array."""
        doc = halted_verdict()
        doc["halt"] = halt_object(
            failures=[halt_failure(note="extra"), halt_failure(transport="codex")]
        )
        assert not is_valid(doc)
        doc["halt"] = halt_object(failures=[halt_failure(), halt_failure(transport="codex")])
        assert is_valid(doc)

    def test_halted_verdict_may_carry_findings_lenses_reported_before_it_stopped(self):
        """A halted round keeps whatever findings its lenses reported before the stop."""
        doc = halted_verdict()
        doc["findings"] = [mechanical_finding()]
        assert is_valid(doc)

    def test_halted_verdict_may_carry_no_findings(self):
        """Equally, a halted round with nothing gathered yet is valid."""
        doc = halted_verdict()
        doc["findings"] = []
        assert is_valid(doc)

    def test_duplicate_lens_rejected_on_halted_verdict(self):
        """The duplicate-lens check runs regardless of which verdict value it's checking."""
        doc = halted_verdict()
        doc["lenses"] = [lens_entry("correctness"), lens_entry("correctness", transport="codex")]
        assert not is_valid(doc)
        assert "duplicate-lens" in codes(doc)

    def test_duplicate_finding_id_rejected_on_halted_verdict(self):
        """Likewise duplicate-finding-id — the check is not verdict-specific."""
        doc = halted_verdict()
        doc["findings"] = [mechanical_finding(), mechanical_finding()]
        assert not is_valid(doc)
        assert "duplicate-finding-id" in codes(doc)


class TestNoPlanningJargon:
    """S6-A5: the shipped artifacts read standalone."""

    JARGON = re.compile(r"D[0-9]|S6-|AC[0-9]|\bslice\b|\bcharter\b|\bmilestone\b", re.IGNORECASE)

    @pytest.mark.parametrize(
        "name", ["SKILL.md", "verdict.schema.json", "validate_verdict.py"]
    )
    def test_shipped_files_carry_no_planning_jargon(self, name):
        """S6-A5: no decision/slice/tracker identifiers in the shipped artifacts."""
        text = (HERE / name).read_text(encoding="utf-8")
        assert self.JARGON.search(text) is None, f"planning jargon in {name}"

    def test_this_test_file_is_where_criteria_ids_live(self):
        """S6-A5: criteria identifiers appear here and only here."""
        assert "S6-A5" in Path(__file__).read_text(encoding="utf-8")


class TestValidatorBehaviour:
    """S6-A6: the validator is deterministic and never crashes."""

    def test_double_validation_is_byte_identical(self):
        """S6-A6: validating the same document twice returns the identical result."""
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [
            {**mechanical_finding(), "id": "z9", "evidence": ""},
            {**mechanical_finding(), "id": "a1", "type": "bogus"},
        ]
        doc["base_sha"] = "nope"
        first = json.dumps(validator.validate_document(doc), sort_keys=True)
        second = json.dumps(validator.validate_document(doc), sort_keys=True)
        assert first == second

    def test_non_json_file_yields_typed_error_not_traceback(self, tmp_path):
        """S6-A6: malformed input produces a typed error and the unusable exit code."""
        path = tmp_path / "verdict.json"
        path.write_text("this is not json {", encoding="utf-8")
        result, code = validator.validate_path(path)
        assert code == validator.EXIT_UNUSABLE
        assert result["valid"] is False
        assert [err["code"] for err in result["errors"]] == ["invalid-json"]

    def test_missing_file_yields_unreadable(self, tmp_path):
        """S6-A6: a missing file is a typed "unreadable" error, not an exception."""
        result, code = validator.validate_path(tmp_path / "absent.json")
        assert code == validator.EXIT_UNUSABLE
        assert [err["code"] for err in result["errors"]] == ["unreadable"]

    def test_duplicate_finding_ids_rejected(self):
        """S6-A6: finding ids are unique within the artifact."""
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [mechanical_finding(), mechanical_finding()]
        assert not is_valid(doc)
        assert "duplicate-finding-id" in codes(doc)

    def test_exit_codes_end_to_end(self, tmp_path):
        """S6-A6: exit 0 valid, 1 invalid, 2 unparseable."""
        good = tmp_path / "good.json"
        good.write_text(json.dumps(valid_verdict()), encoding="utf-8")
        bad = tmp_path / "bad.json"
        doc = valid_verdict()
        doc["head_sha"] = ""
        bad.write_text(json.dumps(doc), encoding="utf-8")
        broken = tmp_path / "broken.json"
        broken.write_text("{", encoding="utf-8")
        for path, expected in ((good, 0), (bad, 1), (broken, 2)):
            proc = subprocess.run(
                [sys.executable, str(VALIDATOR_PATH), str(path)],
                capture_output=True, text=True, check=False,
            )
            assert proc.returncode == expected, proc.stderr
            assert json.loads(proc.stdout)["valid"] is (expected == 0)


class TestWhatActuallyRanTheLens:
    """A lens entry records what ran it, so a later reader is not left with the invoker's memory."""

    @pytest.mark.parametrize("version", ["1", "2", "5"])
    def test_ang_v3_foreign_schema_version_is_rejected(self, version):
        """The accepted versions are a closed set, so an older and a newer one are both refused."""
        doc = valid_verdict()
        doc["schema_version"] = version
        errors = validator.validate_document(doc)["errors"]
        assert [(err["code"], err["path"]) for err in errors] == [("schema", "/schema_version")]

    @pytest.mark.parametrize("field", ["vendor", "transport", "model"])
    def test_lens_entry_without_run_record_is_rejected(self, field):
        """Omitting what ran the lens is not a way to avoid declaring it."""
        entry = lens_entry()
        del entry[field]
        doc = valid_verdict()
        doc["lenses"] = [entry]
        assert not is_valid(doc)

    @pytest.mark.parametrize("field", ["vendor", "transport", "model"])
    def test_blank_run_record_is_rejected(self, field):
        """Whitespace is not a declaration; the blank-string escape is closed on every field."""
        doc = valid_verdict()
        doc["lenses"] = [lens_entry(**{field: "   "})]
        assert not is_valid(doc)

    def test_substitution_records_what_was_declared_and_why(self):
        """A lens re-dispatched onto a substitute stays inside the round, with the swap on record."""
        doc = valid_verdict()
        doc["lenses"] = [lens_entry(
            transport="openrouter", model="openai/gpt-5.6-sol", vendor="openai",
            substitution={"declared_transport": "codex", "declared_model": "gpt-5.6-terra",
                          "reason": "codex credential expired; 401 from the provider"},
        )]
        assert is_valid(doc)

    def test_substitution_without_a_reason_is_rejected(self):
        """An unexplained swap is the thing this field exists to stop."""
        doc = valid_verdict()
        doc["lenses"] = [lens_entry(substitution={"declared_transport": "codex"})]
        assert not is_valid(doc)

    def test_blank_substitution_reason_is_rejected(self):
        doc = valid_verdict()
        doc["lenses"] = [lens_entry(substitution={"reason": "  "})]
        assert not is_valid(doc)

    def test_substitution_transport_error_validates(self):
        """The verbatim error the declared route returned is recorded on the substitution."""
        doc = valid_verdict()
        doc["lenses"] = [lens_entry(substitution={
            "declared_transport": "codex",
            "reason": "codex credential expired; 401 from the provider",
            "transport_error": "401 Missing bearer authentication",
        })]
        assert is_valid(doc)

    @pytest.mark.parametrize("value", ["", "   "])
    def test_blank_substitution_transport_error_is_rejected(self, value):
        """Whitespace is not a verbatim error either."""
        doc = valid_verdict()
        doc["lenses"] = [lens_entry(
            substitution={"reason": "codex credential expired", "transport_error": value}
        )]
        assert not is_valid(doc)

    def test_substitution_without_transport_error_still_validates(self):
        """transport_error is optional — a swap forced by nothing in particular has none to record."""
        doc = valid_verdict()
        doc["lenses"] = [lens_entry(substitution={"reason": "operator chose a faster route"})]
        assert is_valid(doc)

    def test_one_vendor_across_the_panel_still_validates(self):
        """Collapse is an observation the reader derives, never a schema error that stalls a round."""
        doc = valid_verdict()
        doc["lenses"] = [
            lens_entry("correctness", vendor="openai", model="openai/gpt-5.6-sol"),
            lens_entry("security", vendor="openai", model="openai/gpt-5.6-terra"),
        ]
        assert is_valid(doc)

    def test_a_lens_reporting_twice_is_rejected(self):
        """Re-dispatch produces one entry. Two attempts reported as two lenses inflates coverage."""
        doc = valid_verdict()
        doc["lenses"] = [lens_entry("correctness"), lens_entry("correctness", transport="codex")]
        assert not is_valid(doc)
        assert "duplicate-lens" in codes(doc)

    def test_distinct_lenses_are_not_duplicates(self):
        doc = valid_verdict()
        doc["lenses"] = [lens_entry("correctness"), lens_entry("security")]
        assert is_valid(doc)


class TestUnevidencedMechanicalDowngrade:
    """The harvester demotes a mechanical finding with no evidence; the demotion stays visible."""

    def test_downgraded_advisory_validates(self):
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [{"id": "f1", "lens": "correctness", "type": "advisory",
                            "ac": "A1", "claim": "the reader mishandles an empty file",
                            "downgraded_from": "mechanical"}]
        assert is_valid(doc)

    def test_downgraded_marker_on_a_mechanical_finding_is_rejected(self):
        """A finding cannot claim it was demoted and still block."""
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [{**mechanical_finding(), "downgraded_from": "mechanical"}]
        assert not is_valid(doc)

    def test_downgraded_marker_is_a_closed_value(self):
        doc = valid_verdict()
        doc["verdict"] = "findings"
        doc["findings"] = [{"id": "f1", "lens": "correctness", "type": "advisory",
                            "ac": "A1", "claim": "c", "downgraded_from": "advisory"}]
        assert not is_valid(doc)


class TestFindingSeverityLocationAndProvenance:
    """A version 4 finding says how much it matters, where it is and whether the change wrote it."""

    @pytest.mark.parametrize("overrides", [
        {},
        {"severity": "misleads"},
        {"severity": "polish"},
        {"location": {"path": "src/parser.py", "line": 1}},
        {"location": {"path": "src/parser.py"}},
        {"provenance": "pre-existing"},
        {"provenance": "undetermined"},
    ])
    def test_ang_v1_well_formed_version_4_finding_validates(self, overrides):
        doc = version_4_verdict(version_4_finding(**overrides))
        assert validator.validate_document(doc) == {"valid": True}

    @pytest.mark.parametrize("field", ["severity", "location", "provenance"])
    def test_ang_v1_version_4_finding_missing_a_field_is_rejected(self, field):
        """The second finding is the short one, so the rule reaches every finding."""
        short = version_4_finding(id="f2")
        del short[field]
        errors = validator.validate_document(version_4_verdict(version_4_finding(), short))["errors"]
        assert [(err["code"], err["path"]) for err in errors] == [("schema", "/findings/1")]
        assert f"'{field}'" in errors[0]["message"]

    @pytest.mark.parametrize(("overrides", "path", "named"), [
        ({"severity": "important"}, "/severity", "important"),
        ({"provenance": "unknown"}, "/provenance", "unknown"),
        ({"location": {"line": 12}}, "/location", "'path'"),
        ({"location": {"path": ""}}, "/location/path", "''"),
        ({"location": {"path": " \t"}}, "/location/path", "does not match"),
        ({"location": {"path": "src/parser.py", "line": 0}}, "/location/line", "0"),
        ({"location": {"path": "src/parser.py", "line": 1.5}}, "/location/line", "1.5"),
        ({"location": {"path": "src/parser.py", "line": "12"}}, "/location/line", "'12'"),
        ({"location": {"path": "src/parser.py", "line": None}}, "/location/line", "None"),
        ({"location": {"path": "src/parser.py", "end_line": 14}}, "/location", "'end_line'"),
        ({"verification_vote": "CONFIRMED"}, "", "'verification_vote'"),
    ])
    def test_ang_v1_malformed_version_4_finding_is_rejected(self, overrides, path, named):
        doc = version_4_verdict(version_4_finding(**overrides))
        errors = validator.validate_document(doc)["errors"]
        assert [(err["code"], err["path"]) for err in errors] == [("schema", f"/findings/0{path}")]
        assert named in errors[0]["message"]

    @pytest.mark.parametrize(("field", "values", "writer"), [
        ("severity", ["breaks", "misleads", "polish"], "lens"),
        ("location", ["path", "line"], "lens"),
        ("provenance", ["introduced", "pre-existing", "undetermined"], "harvester"),
    ])
    def test_ang_v5_skill_body_states_each_field_its_values_and_its_writer(
            self, field, values, writer):
        body = (HERE / "SKILL.md").read_text(encoding="utf-8")
        section = body.split("### Finding\n")[1].split("\n### ")[0]
        rows = [line.strip("| ").split(" | ") for line in section.splitlines()
                if line.startswith("|")]
        stated = {row[0]: row[1:] for row in rows}
        meaning, written_by = stated[f"`{field}`"]
        assert [value for value in values if f"`{value}`" not in meaning] == []
        assert written_by == f"the {writer}"


class TestStaffingRecordReference:
    """PANEL-B2: the verdict names the staffing decision it was dispatched from."""

    def test_staffing_record_is_required(self):
        """PANEL-B2: a round that names no staffing record cannot be checked for coverage."""
        doc = valid_verdict()
        del doc["staffing_record"]
        assert not is_valid(doc)

    def test_prior_envelope_without_staffing_record_is_rejected(self):
        """PANEL-B2: the shape that validated before staffing existed no longer does, version
        string aside — so an old verdict cannot pass by relabelling itself."""
        doc = valid_verdict()
        del doc["staffing_record"]
        doc["schema_version"] = "3"
        assert not is_valid(doc)

    def test_digest_is_required(self):
        """PANEL-B2: a reference with no digest identifies nothing."""
        doc = valid_verdict()
        doc["staffing_record"] = {}
        assert not is_valid(doc)

    @pytest.mark.parametrize("digest", [
        "",
        "   ",
        "a" * 64,
        "sha256:" + "a" * 63,
        "sha256:" + "a" * 65,
        "sha256:" + "A" * 64,
        "sha256:" + "g" * 64,
        "sha1:" + "a" * 40,
    ])
    def test_digest_must_be_a_sha256_hex_string(self, digest):
        """PANEL-B2: the digest is a full lowercase sha256, prefix included."""
        doc = valid_verdict()
        doc["staffing_record"] = {"digest": digest}
        assert not is_valid(doc)

    def test_path_hint_is_optional_and_validates(self):
        """PANEL-B2: the path is a locating hint; present or absent, the digest does the work."""
        doc = valid_verdict()
        doc["staffing_record"] = {"digest": DIGEST_A, "path": ".review/staffing-1.json"}
        assert is_valid(doc)

    @pytest.mark.parametrize("blank", BLANKS)
    def test_blank_path_hint_is_rejected(self, blank):
        """PANEL-B2: whitespace is not a hint."""
        doc = valid_verdict()
        doc["staffing_record"] = {"digest": DIGEST_A, "path": blank}
        assert not is_valid(doc)

    def test_staffing_record_is_closed_to_unknown_keys(self):
        """PANEL-B2: the reference carries a digest and a hint, not a copy of the record."""
        doc = valid_verdict()
        doc["staffing_record"] = {"digest": DIGEST_A, "lenses": ["correctness"]}
        assert not is_valid(doc)


class TestTransferredDisposition:
    """PANEL-B6: a pre-existing finding leaves the campaign only with provenance and an owner."""

    def transferred(self, **overrides: Any) -> dict[str, Any]:
        entry = {
            "round": 1,
            "id": "f1",
            "disposition": "transferred",
            "evidence": "present at base a1b2c3; predates this change",
            "work_item": "proj-412",
        }
        entry.update(overrides)
        return entry

    def test_a_fixed_entry_names_the_markdown_artifact_the_lens_located_it_in(self):
        """A prose-located fix in a typed-code round carries the Markdown file instead of a test."""
        doc = valid_verdict()
        doc["prior_dispositions"] = [{
            "round": 1, "id": "f1", "disposition": "fixed",
            "artifact": "docs/routing.md", "evidence": "the sentence is rewritten; doc-lint exit 0",
        }]
        assert is_valid(doc)
        doc["prior_dispositions"][0]["artifact"] = "src/reader.py"
        assert not is_valid(doc)

    def test_transferred_with_provenance_and_work_item_validates(self):
        """PANEL-B6: both halves present is the only shape a transfer takes."""
        doc = valid_verdict()
        doc["prior_dispositions"] = [self.transferred()]
        assert is_valid(doc)

    def test_transferred_without_work_item_fails(self):
        """PANEL-B6: a defect ruled out of scope with nothing filed for it is a dropped defect."""
        entry = self.transferred()
        del entry["work_item"]
        doc = valid_verdict()
        doc["prior_dispositions"] = [entry]
        assert not is_valid(doc)

    def test_transferred_without_evidence_fails(self):
        """PANEL-B6: without the provenance basis the transfer is the assembler's say-so."""
        entry = self.transferred()
        del entry["evidence"]
        doc = valid_verdict()
        doc["prior_dispositions"] = [entry]
        assert not is_valid(doc)

    @pytest.mark.parametrize("blank", BLANKS)
    @pytest.mark.parametrize("field", ["evidence", "work_item"])
    def test_transferred_blank_half_fails(self, field, blank):
        """PANEL-B6: the blank-string escape is closed on both halves."""
        doc = valid_verdict()
        doc["prior_dispositions"] = [self.transferred(**{field: blank})]
        assert not is_valid(doc)

    def test_work_item_is_available_to_other_dispositions(self):
        """PANEL-B6: only transfer requires a work item; recording one elsewhere is legal."""
        doc = valid_verdict()
        doc["prior_dispositions"] = [
            {"round": 1, "id": "f1", "disposition": "advisory-deferred", "work_item": "proj-413"}
        ]
        assert is_valid(doc)

    def test_other_dispositions_still_need_no_work_item(self):
        """PANEL-B6: the requirement did not leak onto the rest of the enum."""
        doc = valid_verdict()
        doc["prior_dispositions"] = [{"round": 2, "id": "f1", "disposition": "fixed"}]
        assert is_valid(doc)


class TestTypedCodeFixEvidence:
    """PANEL-B5: on typed code a claimed fix is checkable, so it is checked."""

    def fixed(self, **overrides: Any) -> dict[str, Any]:
        entry = {
            "round": 1,
            "id": "f1",
            "disposition": "fixed",
            "evidence": "test_parser.py::test_trailing fails at base, passes at head",
        }
        entry.update(overrides)
        return entry

    def typed_code(self, dispositions: list[dict[str, Any]]) -> dict[str, Any]:
        doc = valid_verdict()
        doc["artifact_class"] = "typed-code"
        doc["prior_dispositions"] = dispositions
        return doc

    def test_typed_code_fixed_with_evidence_validates(self):
        """PANEL-B5: evidence naming the fails-without/passes-with observation validates."""
        assert is_valid(self.typed_code([self.fixed()]))

    def test_typed_code_fixed_without_evidence_fails(self):
        """PANEL-B5: on a class with a test gate, "fixed" alone is an unbacked claim."""
        entry = self.fixed()
        del entry["evidence"]
        assert not is_valid(self.typed_code([entry]))

    @pytest.mark.parametrize("blank", BLANKS)
    def test_typed_code_fixed_with_blank_evidence_fails(self, blank):
        """PANEL-B5: whitespace does not name a test."""
        assert not is_valid(self.typed_code([self.fixed(evidence=blank)]))

    def test_other_class_fixed_without_evidence_validates(self):
        """PANEL-B5: the same entry on a class with no test gate validates — the demand is
        scoped to where a mutation observation exists to make."""
        entry = self.fixed()
        del entry["evidence"]
        doc = valid_verdict()
        doc["prior_dispositions"] = [entry]
        assert doc["artifact_class"] != "typed-code"
        assert is_valid(doc)

    @pytest.mark.parametrize("disposition", ["advisory-deferred"])
    def test_typed_code_leaves_other_dispositions_alone(self, disposition):
        """PANEL-B5: the rule attaches to "fixed", not to every entry on a typed-code round."""
        doc = self.typed_code([{"round": 1, "id": "f1", "disposition": disposition}])
        assert is_valid(doc)

    def test_typed_code_rebutted_still_requires_evidence(self):
        """PANEL-B5: the pre-existing rebuttal requirement is untouched by the new one."""
        doc = self.typed_code([{"round": 1, "id": "f1", "disposition": "rebutted"}])
        assert not is_valid(doc)

    def test_typed_code_second_entry_is_checked_too(self):
        """PANEL-B5: the rule applies per entry, not just to the first one in the array."""
        bad = self.fixed(id="f2")
        del bad["evidence"]
        assert not is_valid(self.typed_code([self.fixed(), bad]))


class TestUpstreamDefectHalt:
    """PANEL-B6: a finding that indicts the ruler stops the campaign instead of re-running it."""

    def upstream_halted(self, **overrides: Any) -> dict[str, Any]:
        doc = halted_verdict()
        doc["halt"] = upstream_halt(**overrides)
        return doc

    def test_upstream_defect_halt_validates(self):
        assert is_valid(self.upstream_halted())

    def test_transport_failure_halt_validates(self):
        """PANEL-B6: the transport shape keeps its own required keys alongside the reason."""
        assert is_valid(halted_verdict())

    def test_halt_without_a_reason_is_invalid(self):
        """PANEL-B6: the reason selects the shape, so an unlabelled halt matches neither."""
        doc = halted_verdict()
        del doc["halt"]["reason"]
        assert not is_valid(doc)

    @pytest.mark.parametrize("reason", ["", "   ", "transport_failure", "upstream defect", "other"])
    def test_unknown_halt_reason_is_invalid(self, reason):
        """PANEL-B6: the reason is a closed pair of values."""
        doc = halted_verdict()
        doc["halt"] = halt_object(reason=reason)
        assert not is_valid(doc)

    def test_upstream_defect_carrying_failures_is_invalid(self):
        """PANEL-B6: nothing failed in transport — a failure list here would invent a cause."""
        doc = self.upstream_halted(failures=halt_failures())
        assert not is_valid(doc)

    def test_transport_failure_carrying_indictment_is_invalid(self):
        """PANEL-B6: and the indictment fields do not belong on the transport shape either."""
        doc = halted_verdict()
        doc["halt"] = halt_object(indicted_finding="f1")
        assert not is_valid(doc)

    @pytest.mark.parametrize("field", [
        "indicted_finding", "indicted_artifact", "artifact_digest", "abandoned_lenses",
    ])
    def test_upstream_defect_missing_field_is_invalid(self, field):
        """PANEL-B6: every key of the upstream shape is required."""
        halt = upstream_halt()
        del halt[field]
        doc = halted_verdict()
        doc["halt"] = halt
        assert not is_valid(doc)

    @pytest.mark.parametrize("blank", BLANKS)
    @pytest.mark.parametrize("field", ["indicted_finding", "indicted_artifact"])
    def test_upstream_defect_blank_field_is_invalid(self, field, blank):
        """PANEL-B6: naming neither the finding nor the artifact leaves the halt unresumable."""
        assert not is_valid(self.upstream_halted(**{field: blank}))

    @pytest.mark.parametrize("digest", ["", "   ", "b" * 64, "sha256:" + "b" * 63, "sha256:xyz"])
    def test_upstream_defect_digest_must_be_sha256(self, digest):
        """PANEL-B6: the resume check recomputes this digest, so a malformed one blocks resumption
        rather than being compared loosely."""
        assert not is_valid(self.upstream_halted(artifact_digest=digest))

    def test_upstream_defect_abandoned_lenses_may_be_empty(self):
        """PANEL-B6: an indictment raised by the last lens abandons nothing, and says so."""
        assert is_valid(self.upstream_halted(abandoned_lenses=[]))

    def test_upstream_defect_is_closed_to_unknown_keys(self):
        assert not is_valid(self.upstream_halted(note="extra"))

    def test_upstream_defect_halt_on_clean_verdict_is_invalid(self):
        """PANEL-B6: both shapes are confined to a halted verdict."""
        doc = valid_verdict()
        doc["halt"] = upstream_halt()
        assert not is_valid(doc)

    def test_upstream_defect_halt_carries_the_indicting_finding(self):
        """PANEL-B6: the halt names a finding the round actually reported."""
        doc = self.upstream_halted(indicted_finding="f1")
        doc["findings"] = [mechanical_finding()]
        assert is_valid(doc)
        assert doc["halt"]["indicted_finding"] == doc["findings"][0]["id"]


class TestStaffingCoverage:
    """PANEL-B2: coverage is checked against the staffing record, never against a class table."""

    def staffed_verdict(self, digest: str, lenses: list[str]) -> dict[str, Any]:
        doc = valid_verdict()
        doc["staffing_record"] = {"digest": digest}
        doc["lenses"] = [lens_entry(name) for name in lenses]
        return doc

    def run(self, tmp_path, doc, staffing_path):
        path = tmp_path / "verdict.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        return validator.validate_path(path, staffing_path)

    def test_exact_coverage_validates(self, tmp_path):
        """PANEL-B2: the reported set equals the staffed set, and the digest is the file's."""
        staffing, digest = write_staffing(tmp_path, ["correctness", "security"])
        doc = self.staffed_verdict(digest, ["correctness", "security"])
        result, code = self.run(tmp_path, doc, staffing)
        assert result["valid"] is True, result
        assert code == validator.EXIT_VALID

    def test_digest_mismatch_is_reported(self, tmp_path):
        """PANEL-B2: a record edited after the round no longer matches the bytes the verdict names."""
        staffing, _ = write_staffing(tmp_path, ["correctness"])
        doc = self.staffed_verdict(DIGEST_A, ["correctness"])
        result, code = self.run(tmp_path, doc, staffing)
        assert code == validator.EXIT_INVALID
        assert [err["code"] for err in result["errors"]] == ["staffing-digest-mismatch"]

    def test_lens_not_staffed_is_reported(self, tmp_path):
        """PANEL-B2: a lens nobody staffed reporting into the round is a coverage claim, not coverage."""
        staffing, digest = write_staffing(tmp_path, ["correctness"])
        doc = self.staffed_verdict(digest, ["correctness", "security"])
        result, code = self.run(tmp_path, doc, staffing)
        assert code == validator.EXIT_INVALID
        assert [err["code"] for err in result["errors"]] == ["lens-not-staffed"]
        assert "security" in result["errors"][0]["message"]

    def test_staffing_coverage_gap_is_reported(self, tmp_path):
        """PANEL-B2: a staffed lens that never reported leaves the round incomplete."""
        staffing, digest = write_staffing(tmp_path, ["correctness", "security"])
        doc = self.staffed_verdict(digest, ["correctness"])
        result, code = self.run(tmp_path, doc, staffing)
        assert code == validator.EXIT_INVALID
        assert [err["code"] for err in result["errors"]] == ["staffing-coverage-gap"]
        assert "security" in result["errors"][0]["message"]

    def test_both_directions_report_together(self, tmp_path):
        """PANEL-B2: a swapped lens is both an unstaffed report and a gap, and both are named."""
        staffing, digest = write_staffing(tmp_path, ["correctness", "security"])
        doc = self.staffed_verdict(digest, ["correctness", "test-adequacy"])
        result, code = self.run(tmp_path, doc, staffing)
        assert code == validator.EXIT_INVALID
        assert {err["code"] for err in result["errors"]} == {
            "lens-not-staffed", "staffing-coverage-gap"
        }

    def test_missing_staffing_file_is_unusable(self, tmp_path):
        """PANEL-B2: the check cannot run, so the run fails closed rather than skipping it."""
        doc = self.staffed_verdict(DIGEST_A, ["correctness"])
        result, code = self.run(tmp_path, doc, tmp_path / "absent.json")
        assert code == validator.EXIT_UNUSABLE
        assert [err["code"] for err in result["errors"]] == ["unreadable"]

    def test_unparseable_staffing_file_is_unusable(self, tmp_path):
        staffing = tmp_path / "staffing.json"
        staffing.write_text("{not json", encoding="utf-8")
        doc = self.staffed_verdict(DIGEST_A, ["correctness"])
        result, code = self.run(tmp_path, doc, staffing)
        assert code == validator.EXIT_UNUSABLE
        assert [err["code"] for err in result["errors"]] == ["unreadable"]

    @pytest.mark.parametrize("record", [
        {}, {"lenses": "correctness"}, {"lenses": [1, 2]}, {"lenses": {"correctness": True}}, [],
    ])
    def test_staffing_without_a_lens_list_is_unusable(self, tmp_path, record):
        """PANEL-B2: a record that cannot answer the coverage question is refused, never read as
        staffing nothing — which would silently pass a verdict reporting no lenses."""
        staffing = tmp_path / "staffing.json"
        staffing.write_text(json.dumps(record), encoding="utf-8")
        doc = self.staffed_verdict(DIGEST_A, ["correctness"])
        result, code = self.run(tmp_path, doc, staffing)
        assert code == validator.EXIT_UNUSABLE
        assert [err["code"] for err in result["errors"]] == ["unreadable"]

    def test_without_staffing_the_coverage_check_does_not_run(self, tmp_path):
        """PANEL-B2: the check is opt-in; schema validation alone is unchanged by it."""
        doc = self.staffed_verdict(DIGEST_A, ["correctness", "security"])
        result, code = self.run(tmp_path, doc, None)
        assert result["valid"] is True
        assert code == validator.EXIT_VALID

    def test_staffing_errors_join_schema_errors(self, tmp_path):
        """PANEL-B2: a document can be wrong in both ways at once and hears about both."""
        staffing, digest = write_staffing(tmp_path, ["correctness"])
        doc = self.staffed_verdict(digest, ["correctness"])
        doc["head_sha"] = "nope"
        doc["lenses"].append(lens_entry("security"))
        result, code = self.run(tmp_path, doc, staffing)
        assert code == validator.EXIT_INVALID
        assert {"schema", "lens-not-staffed"} <= {err["code"] for err in result["errors"]}

    def test_result_is_deterministic_with_staffing(self, tmp_path):
        """PANEL-B2: repeated validation of the same pair is byte-identical."""
        staffing, digest = write_staffing(tmp_path, ["correctness", "security", "test-adequacy"])
        doc = self.staffed_verdict(digest, ["docs-quality"])
        first = json.dumps(self.run(tmp_path, doc, staffing)[0], sort_keys=True)
        second = json.dumps(self.run(tmp_path, doc, staffing)[0], sort_keys=True)
        assert first == second


class TestStaffingArgumentSpellings:
    """PANEL-B2: the staffing record is named as a second positional or behind --staffing."""

    def paths(self, tmp_path, lenses, reported, tag="a"):
        """A matched verdict/staffing pair under its own names, so two pairs coexist."""
        staffing, digest = write_staffing(tmp_path, lenses, name=f"staffing-{tag}.json")
        doc = valid_verdict()
        doc["staffing_record"] = {"digest": digest}
        doc["lenses"] = [lens_entry(name) for name in reported]
        verdict = tmp_path / f"verdict-{tag}.json"
        verdict.write_text(json.dumps(doc), encoding="utf-8")
        return verdict, staffing

    def test_positional_and_flag_parse_alike(self, tmp_path):
        verdict, staffing = self.paths(tmp_path, ["correctness"], ["correctness"])
        assert validator.parse_args([str(verdict), str(staffing)]) == (verdict, staffing)
        assert validator.parse_args([str(verdict), "--staffing", str(staffing)]) == (
            verdict, staffing
        )
        assert validator.parse_args(["--staffing", str(staffing), str(verdict)]) == (
            verdict, staffing
        )

    def test_verdict_alone_parses_with_no_staffing(self, tmp_path):
        verdict, _ = self.paths(tmp_path, ["correctness"], ["correctness"])
        assert validator.parse_args([str(verdict)]) == (verdict, None)

    @pytest.mark.parametrize("argv", [
        [],
        ["--staffing"],
        ["a.json", "b.json", "c.json"],
        ["a.json", "b.json", "--staffing", "c.json"],
        ["a.json", "--staffing", "b.json", "--staffing", "c.json"],
    ])
    def test_unusable_argument_lists_are_refused(self, argv):
        """A misspelled invocation is a typed refusal, not a silently unchecked run."""
        with pytest.raises(validator.VerdictError) as caught:
            validator.parse_args(argv)
        assert caught.value.code == "unreadable"

    def test_exit_codes_end_to_end_with_staffing(self, tmp_path):
        """Exit 0 on a covered round, 1 on a gap, 2 on an unreadable record."""
        covered, staffing = self.paths(tmp_path, ["correctness"], ["correctness"])
        gapped, gap_staffing = self.paths(
            tmp_path, ["correctness", "security"], ["correctness"], tag="b"
        )
        cases = (
            ([str(covered), "--staffing", str(staffing)], 0),
            ([str(gapped), "--staffing", str(gap_staffing)], 1),
            ([str(covered), "--staffing", str(tmp_path / "absent.json")], 2),
        )
        for argv, expected in cases:
            proc = subprocess.run(
                [sys.executable, str(VALIDATOR_PATH), *argv],
                capture_output=True, text=True, check=False,
            )
            assert proc.returncode == expected, proc.stderr
            assert json.loads(proc.stdout)["valid"] is (expected == 0)

    def test_usage_refusal_prints_json_and_exits_unusable(self):
        """No arguments still produces the parsed contract on stdout."""
        proc = subprocess.run(
            [sys.executable, str(VALIDATOR_PATH)],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode == 2
        assert json.loads(proc.stdout)["errors"][0]["code"] == "unreadable"


SOUND = {
    "complete": True, "terminal_clean": True, "failed": [], "not_compared": [],
    "errors": [], "unaccounted": [],
}


class TestRoundStatus:
    """A round's completeness and its terminal-clean state are decided from supplied facts.

    No case here touches the network, GitHub or git: every fact is a literal.
    """

    def status(self, doc: Any, **facts: Any) -> dict[str, Any]:
        """Judge a document against the head and merge base ``valid_verdict`` declares."""
        facts.setdefault("head_sha", SHA_B)
        facts.setdefault("merge_base", SHA_A)
        return validator.round_status(doc, **facts)

    def staffing(self, *lenses: str, digest: str = DIGEST_A):
        return validator.Staffing(digest=digest, lenses=frozenset(lenses))

    def round_of(self, number: int, findings: list[dict[str, Any]] | None = None,
                 dispositions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        doc = valid_verdict()
        doc["round"] = number
        doc["findings"] = findings or []
        doc["verdict"] = "findings" if findings else "clean"
        doc["prior_dispositions"] = dispositions or []
        return doc

    def advisory_finding(self, **overrides: Any) -> dict[str, Any]:
        return {**mechanical_finding(), "type": "advisory", **overrides}

    @pytest.mark.parametrize("findings", [[], [mechanical_finding()],
                                          [{**mechanical_finding(), "type": "advisory"}]])
    def test_halted_round_is_neither_complete_nor_terminal_clean(self, findings):
        """A halt is incomplete by construction, whatever findings it holds."""
        doc = halted_verdict()
        doc["findings"] = findings
        assert is_valid(doc)
        result = self.status(doc)
        assert result["complete"] is False
        assert result["terminal_clean"] is False
        assert result["failed"] == ["halted"]

    def test_schema_invalid_envelope_is_incomplete_and_carries_the_validator_errors(self):
        """Every compared field is sound here, so only the schema can refuse this round."""
        doc = valid_verdict()
        doc["notes"] = "extra"
        result = self.status(doc)
        assert result["complete"] is False
        assert result["terminal_clean"] is False
        assert result["failed"] == ["live-and-authentic"]
        assert result["errors"] == validator.validate_document(doc)["errors"]
        assert result["errors"]

    def test_envelope_without_retained_categories_is_incomplete(self):
        """Retention is declared by the schema's required field, so its absence is a schema error."""
        doc = valid_verdict()
        del doc["retained_categories"]
        result = self.status(doc)
        assert result["complete"] is False
        assert any("retained_categories" in err["message"] for err in result["errors"])

    @pytest.mark.parametrize("document", [None, [], "verdict", 3, {}, {"verdict": "halted"}])
    def test_malformed_envelope_is_incomplete_not_a_crash(self, document):
        result = self.status(document)
        assert result["complete"] is False
        assert result["terminal_clean"] is False
        assert result["errors"]

    def test_base_differing_from_the_merge_base_fails_base_sync(self):
        result = self.status(valid_verdict(), merge_base=SHA_C)
        assert result["complete"] is False
        assert result["terminal_clean"] is False
        assert result["failed"] == ["base-sync"]

    def test_head_differing_from_the_current_head_fails_liveness(self):
        result = self.status(valid_verdict(), head_sha=SHA_C)
        assert result["complete"] is False
        assert result["terminal_clean"] is False
        assert result["failed"] == ["live-and-authentic"]

    @pytest.mark.parametrize(("staffed", "reported"), [
        (["correctness", "security"], ["correctness"]),
        (["correctness"], ["correctness", "security"]),
        (["correctness", "security"], ["correctness", "test-adequacy"]),
    ])
    def test_lenses_other_than_the_staffed_set_fail_lens_coverage(self, staffed, reported):
        doc = valid_verdict()
        doc["lenses"] = [lens_entry(name) for name in reported]
        result = self.status(doc, staffing=self.staffing(*staffed))
        assert result["complete"] is False
        assert result["terminal_clean"] is False
        assert result["failed"] == ["lens-coverage"]
        assert result["not_compared"] == []
        assert {err["code"] for err in result["errors"]} <= {
            "lens-not-staffed", "staffing-coverage-gap"
        }
        assert result["errors"]

    def test_staffing_digest_mismatch_fails_lens_coverage(self):
        result = self.status(valid_verdict(), staffing=self.staffing("correctness", digest=DIGEST_B))
        assert result["complete"] is False
        assert result["failed"] == ["lens-coverage"]
        assert [err["code"] for err in result["errors"]] == ["staffing-digest-mismatch"]

    def test_without_a_staffing_record_lens_coverage_is_reported_as_not_compared(self):
        """An absent staffing record is stated in the result and does not make a round incomplete."""
        result = self.status(valid_verdict())
        assert result["not_compared"] == ["lens-coverage"]
        assert result["complete"] is True
        assert result["failed"] == []

    def test_undispositioned_prior_mechanical_finding_fails_ledger_coverage(self):
        prior = self.round_of(1, [mechanical_finding()])
        result = self.status(self.round_of(2), other_envelopes=[prior])
        assert result["complete"] is False
        assert result["terminal_clean"] is False
        assert result["failed"] == ["ledger-coverage"]
        assert result["unaccounted"] == [{"round": 1, "id": "f1"}]

    def test_dispositioned_prior_mechanical_finding_passes_ledger_coverage(self):
        prior = self.round_of(1, [mechanical_finding()])
        doc = self.round_of(2, dispositions=[{"round": 1, "id": "f1", "disposition": "fixed"}])
        result = self.status(doc, other_envelopes=[prior])
        assert result["complete"] is True
        assert result["unaccounted"] == []

    @pytest.mark.parametrize("entry", [
        {"round": 1, "id": "f2", "disposition": "fixed"},
        {"round": 2, "id": "f1", "disposition": "fixed"},
    ])
    def test_disposition_naming_another_round_or_id_accounts_for_nothing(self, entry):
        """An entry accounts for a finding only by naming both its round and its id."""
        prior = self.round_of(1, [mechanical_finding()])
        result = self.status(self.round_of(3, dispositions=[entry]), other_envelopes=[prior])
        assert result["failed"] == ["ledger-coverage"]
        assert result["unaccounted"] == [{"round": 1, "id": "f1"}]

    def test_prior_advisory_finding_needs_no_disposition(self):
        prior = self.round_of(1, [self.advisory_finding()])
        result = self.status(self.round_of(2), other_envelopes=[prior])
        assert result["complete"] is True
        assert result["unaccounted"] == []

    def test_round_one_with_no_prior_rounds_passes_ledger_coverage(self):
        result = self.status(self.round_of(1), other_envelopes=[])
        assert result["complete"] is True
        assert result["unaccounted"] == []

    def test_every_gap_in_every_prior_round_is_named_once_in_order(self):
        first = self.round_of(1, [mechanical_finding(), {**mechanical_finding(), "id": "f2"}])
        second = self.round_of(2, [{**mechanical_finding(), "id": "f1"}],
                               [{"round": 1, "id": "f1", "disposition": "fixed"}])
        doc = self.round_of(3, dispositions=[{"round": 1, "id": "f1", "disposition": "fixed"}])
        result = self.status(doc, other_envelopes=[second, first, second])
        assert result["unaccounted"] == [{"round": 1, "id": "f2"}, {"round": 2, "id": "f1"}]

    @pytest.mark.parametrize("override", [
        {"claim_id": "claim-2"},
        {"artifact_class": "typed-code"},
        {"round": 2},
        {"round": 3},
    ])
    def test_only_earlier_rounds_of_the_same_claim_and_class_are_prior_rounds(self, override):
        """Another claim's or class's findings, and this or a later round's, are not this ledger's."""
        other = {**self.round_of(1, [mechanical_finding()]), **override}
        result = self.status(self.round_of(2), other_envelopes=[other])
        assert result["complete"] is True
        assert result["unaccounted"] == []

    def test_malformed_other_envelopes_are_ordinary_input(self):
        """Nothing here names a finding of an earlier round of this claim, so nothing is owed."""
        prior = self.round_of(1, [mechanical_finding()])
        others = [
            None, "verdict", 7, [], {},
            {**prior, "round": "1"},
            {**prior, "round": None},
            {**prior, "findings": "f1"},
            {**prior, "findings": None},
            {key: value for key, value in prior.items() if key != "findings"},
            {**prior, "findings": [None, "f1", {"type": "mechanical"},
                                   {"type": "mechanical", "id": ["f1"]}]},
            {**prior, "claim_id": ["claim-1"]},
        ]
        result = self.status(self.round_of(2), other_envelopes=others)
        assert result["complete"] is True
        assert result["unaccounted"] == []

    def test_prior_round_under_an_older_contract_still_owes_its_findings(self):
        """An earlier round that no longer validates still raised the findings it lists."""
        prior = {**self.round_of(1, [mechanical_finding()]), "schema_version": "2"}
        del prior["staffing_record"]
        assert not is_valid(prior)
        result = self.status(self.round_of(2), other_envelopes=[prior])
        assert result["failed"] == ["ledger-coverage"]
        assert result["unaccounted"] == [{"round": 1, "id": "f1"}]

    def test_complete_clean_round_is_terminal_clean(self):
        doc = valid_verdict()
        assert doc["verdict"] == "clean"
        result = self.status(doc)
        assert (result["complete"], result["terminal_clean"]) == (True, True)

    def test_complete_advisory_only_round_is_terminal_clean(self):
        doc = self.round_of(1, [self.advisory_finding(), self.advisory_finding(id="f2")])
        assert doc["verdict"] == "findings"
        result = self.status(doc)
        assert (result["complete"], result["terminal_clean"]) == (True, True)

    def test_complete_round_with_a_mechanical_finding_is_not_terminal_clean(self):
        doc = self.round_of(1, [self.advisory_finding(id="f0"), mechanical_finding()])
        result = self.status(doc)
        assert (result["complete"], result["terminal_clean"]) == (True, False)

    def test_ang_v4_polish_pre_existing_mechanical_finding_still_blocks(self):
        """Only the type blocks, so the mildest severity and an old origin change nothing."""
        doc = version_4_verdict(version_4_finding(severity="polish", provenance="pre-existing"))
        result = self.status(doc)
        assert (result["complete"], result["terminal_clean"]) == (True, False)

    def test_ang_v4_breaks_advisory_findings_do_not_block(self):
        doc = version_4_verdict(
            version_4_finding(type="advisory"), version_4_finding(type="advisory", id="f2")
        )
        result = self.status(doc)
        assert (result["complete"], result["terminal_clean"]) == (True, True)

    @pytest.mark.parametrize(("transferred", "owed"), [
        (["f1", "f2"], []),
        (["f1"], [{"round": 1, "id": "f2"}]),
    ])
    def test_ang_t6_a_clean_sweep_after_transfers_is_terminal_clean(self, transferred, owed):
        """The sweep's envelope carries every transfer, so the campaign ends there, and one
        transfer left out keeps it open."""
        earlier = version_4_verdict(*(
            version_4_finding(id=name, provenance="pre-existing") for name in ("f1", "f2")
        ))
        sweep = {**version_4_verdict(), "round": 2, "prior_dispositions": [
            {"round": 1, "id": name, "disposition": "transferred", "work_item": "proj-412",
             "evidence": "no criterion covers it"} for name in transferred
        ]}
        result = self.status(sweep, other_envelopes=[earlier])
        assert (result["complete"], result["terminal_clean"]) == (not owed, not owed)
        assert result["unaccounted"] == owed

    def test_round_passing_all_five_checks_with_staffing_leaves_nothing_uncompared(self):
        prior = self.round_of(1, [mechanical_finding(), self.advisory_finding(id="f2")])
        doc = self.round_of(2, dispositions=[{"round": 1, "id": "f1", "disposition": "fixed"}])
        doc["lenses"] = [lens_entry("correctness"), lens_entry("security")]
        result = self.status(
            doc, other_envelopes=[prior], staffing=self.staffing("correctness", "security")
        )
        assert result == SOUND

    def test_every_failing_check_is_named_together_in_a_fixed_order(self):
        prior = self.round_of(1, [mechanical_finding()])
        result = self.status(
            self.round_of(2), head_sha=SHA_C, merge_base=SHA_C, other_envelopes=[prior],
            staffing=self.staffing("security"),
        )
        assert result["failed"] == [
            "base-sync", "live-and-authentic", "lens-coverage", "ledger-coverage"
        ]

    def test_result_is_plain_json_and_the_same_on_every_call(self):
        """The result survives a JSON round trip unchanged, and the arguments are left as given."""
        prior = self.round_of(1, [mechanical_finding()])
        doc = self.round_of(2)
        facts = {"head_sha": SHA_C, "merge_base": SHA_C, "other_envelopes": [prior],
                 "staffing": self.staffing("security", "test-adequacy")}
        before = json.dumps([doc, facts["other_envelopes"]], sort_keys=True)
        first = self.status(doc, **facts)
        second = self.status(doc, **facts)
        assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
        assert json.loads(json.dumps(first)) == first
        assert set(first) == set(SOUND)
        assert json.dumps([doc, facts["other_envelopes"]], sort_keys=True) == before

    def test_foreign_script_loads_the_validator_by_path_and_calls_the_function(self):
        """A caller outside this skill has only the file path, and that is enough."""
        spec = importlib.util.spec_from_file_location("verdict_validator_for_a_caller", VALIDATOR_PATH)
        assert spec and spec.loader
        foreign = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(foreign)
        assert foreign is not validator
        result = foreign.round_status(valid_verdict(), head_sha=SHA_B, merge_base=SHA_A)
        assert result == {**SOUND, "not_compared": ["lens-coverage"]}


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
