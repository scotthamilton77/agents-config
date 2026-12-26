#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["jsonschema>=4", "pytest>=8"]
# ///
"""Tests for the rewrite pass: the request, the editor's run, and the accepted rewrites taken back.

Run: uv run change_record_prose_test.py
"""

from __future__ import annotations

# The fence goes up when conftest is imported. This import comes first, so the
# fence also holds while this file runs as a script, before pytest starts.
import conftest  # noqa: F401

# isort: split

import copy
import difflib
import hashlib
import json
import shlex
import sys
from pathlib import Path
from typing import Any, NamedTuple

import pytest

import change_record

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
FIXTURES = {
    "843": SKILL / "examples" / "pr-843.json",
    "838": SKILL / "evals" / "records" / "pr-838.json",
    "839": SKILL / "evals" / "records" / "pr-839.json",
    "846": SKILL / "evals" / "records" / "pr-846.json",
}
EXAMPLE = json.loads(FIXTURES["843"].read_text(encoding="utf-8"))
SUBJECT = EXAMPLE["commit"]["subject"]
INSTRUCTIONS = SKILL / "references" / "editor-instructions.md"
PIN = SKILL / "references" / "editor-pin.json"

# One recorded editor run for each fixture, in a directory named for it. A run
# is the request that was sent, the response as the model returned it, and the
# settings the model was run at.
RUNS = {name: SKILL / "evals" / "rewrites" / f"pr-{name}" for name in FIXTURES}

# The example with a row a generator wrote at the head of its heads-up list,
# and a filed row closing its discovered work.
SEEDED = copy.deepcopy(EXAMPLE)
SEEDED["heads_up"].insert(0, "campaign: No review round has run on this pull request.")
SEEDED["discovered"]["rows"].append(
    {"status": "filed", "item": "ab-1x.2", "what": "A follow-up.", "reason": "The tracker's own reason."}
)
FILED_REASON = f"/discovered/rows/{len(SEEDED['discovered']['rows']) - 1}/reason"

QUESTIONS = [{"field": "/risk/rows/0/evidence", "question": "Which test shows that every slot has a pin?"}]


def swap(text: str, old: str, new: str) -> str:
    """Replace ``old`` with ``new`` in ``text``, and fail when ``old`` is not there to replace."""
    assert old in text
    return text.replace(old, new)


# One pass over the example. The editor proposes three rewrites. The author
# takes the third out, and corrects the first before applying it.
PROPOSED_SUMMARY = swap(EXAMPLE["summary"], "Every reviewer receives", "Each reviewer is handed")
CORRECTED_SUMMARY = swap(EXAMPLE["summary"], "Every reviewer receives", "Each reviewer gets")
NEW_WHY = swap(
    EXAMPLE["commit"]["why"],
    "Review cost and coverage were unpredictable.",
    "Nobody could predict review cost or coverage.",
)
NEW_CHANGE = swap(EXAMPLE["changes"][0]["text"], "pins effort", "sets effort")

# One case for each kind of protected value: the field, the text it holds, a
# replacement that drops or changes the value, and the value as a refusal names it.
PROTECTED = {
    "tracker-id": ("/summary", "It closes ab-1x.2 today.", "It closes ab-1x.3 today.", "ab-1x.2"),
    "tracker-id-by-prefix": (
        "/summary", "It sits under agents-config-9k9 now.", "It sits under the milestone now.", "agents-config-9k9",
    ),
    "criterion-id": ("/summary", "It meets CR-W4 in full.", "It meets CR-W5 in full.", "CR-W4"),
    "decision-id": ("/summary", "It follows D16 closely.", "It follows the decision closely.", "D16"),
    "pr-number": ("/summary", "It builds on #843 directly.", "It builds on #844 directly.", "#843"),
    "url": (
        "/summary", "See https://example.com/a/b for more.", "See https://example.com/a/c for more.",
        "https://example.com/a/b",
    ),
    "url-with-no-path": ("/summary", "See https://example.com first.", "See the page first.", "https://example.com"),
    "sha": ("/summary", "It landed in 3550f20d cleanly.", "It landed cleanly.", "3550f20d"),
    "number": ("/summary", "The limit is 65,536 characters.", "The limit is 65,535 characters.", "65,536"),
    "code-span": ("/summary", "Run `make ci` first.", "Run `make test` first.", "`make ci`"),
    "disposition": ("/summary", "The finding was rebutted there.", "The finding was answered there.", "rebutted"),
    "outcome": ("/summary", "Its outcome is Superseded now.", "Its outcome is replaced now.", "superseded"),
    "status": ("/summary", "The other slice is in flight.", "The other slice is under way.", "in flight"),
    "attribution": ("/summary", "Written with Claude Code throughout.", "Written with a tool.", "Claude Code"),
    "subject-type": ("/commit/subject", SUBJECT, swap(SUBJECT, "feat(", "fix("), "feat"),
    "subject-component": ("/commit/subject", SUBJECT, swap(SUBJECT, "(review-panel)", "(panel)"), "(review-panel)"),
    "subject-closing-id": ("/commit/subject", SUBJECT, swap(SUBJECT, "[9k9.408]", "(9k9.408)"), "[9k9.408]"),
}


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def content(record: dict[str, Any]) -> dict[str, Any]:
    """Return ``record`` without its bookkeeping group."""
    return {name: group for name, group in record.items() if name != "record"}


def digest_of(record: dict[str, Any]) -> str:
    """Return the record's digest, worked out apart from the script under test."""
    return sha256(json.dumps(content(record), sort_keys=True, separators=(",", ":"), ensure_ascii=False))


def at(record: Any, field: str) -> Any:
    """Return what ``record`` holds at ``field``, read apart from the script under test."""
    node = record
    for name in field.split("/")[1:]:
        node = node[int(name)] if isinstance(node, list) else node[name]
    return node


def put(record: dict[str, Any], field: str, text: str) -> dict[str, Any]:
    """Return a copy of ``record`` whose ``field`` holds ``text``."""
    changed = copy.deepcopy(record)
    parent, _, last = field.rpartition("/")
    holder = at(changed, parent)
    holder[int(last) if isinstance(holder, list) else last] = text
    return changed


def listed(record: dict[str, Any]) -> list[str]:
    """Return the path of every field of ``record`` an editor may rewrite, written out from the list of them."""
    generated = ("context: ", "discovered: ", "campaign: ")
    criteria = record.get("criteria", [])
    risk, heads_up = record["risk"]["rows"], record["heads_up"]
    return [
        "/pr/title",
        "/work_item/gloss",
        "/summary",
        *(f"/heads_up/{i}" for i, row in enumerate(heads_up) if row != "None." and not row.startswith(generated)),
        *(f"/risk/rows/{i}/{cell}" for i in range(len(risk)) for cell in ("failure", "exposed", "evidence", "recovery")),
        *(f"/changes/{i}/{part}" for i in range(len(record["changes"])) for part in ("topic", "text")),
        *(["/design_notes"] if "design_notes" in record else []),
        *(
            f"/discovered/rows/{i}/reason"
            for i, row in enumerate(record["discovered"]["rows"])
            if isinstance(row, dict) and row["status"] != "filed"
        ),
        *(f"/criteria/{i}/promise" for i in range(len(criteria)) if isinstance(criteria, list)),
        "/commit/subject",
        *(f"/commit/{name}" for name in ("why", "change", "verification") if name in record["commit"]),
        *(f"/replies/{i}/{part}" for i in range(len(record.get("replies", []))) for part in ("change", "verification")),
    ]


class Ran(NamedTuple):
    code: int
    out: str
    err: str

    @property
    def errors(self) -> list[dict[str, str]]:
        """Return the findings of the JSON result that closes stderr."""
        result = json.loads(self.err.strip().splitlines()[-1])
        assert result["valid"] is False
        return result["errors"]


class Desk:
    """A record file and a response file in a directory of their own, and the two subcommands run over them."""

    def __init__(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        self.path = tmp_path / "record.json"
        self.response_path = tmp_path / "response.json"
        self.capsys = capsys
        self.write(EXAMPLE)

    def write(self, record: dict[str, Any]) -> bytes:
        """Write ``record`` in the layout the script writes, and return the file's bytes."""
        self.path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return self.path.read_bytes()

    def record(self) -> dict[str, Any]:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def run(self, *argv: str) -> Ran:
        code = change_record.main(list(argv))
        captured = self.capsys.readouterr()
        return Ran(code, captured.out, captured.err)

    def request(self) -> dict[str, Any]:
        ran = self.run("extract-prose", str(self.path))
        assert ran.code == 0, ran.err
        return json.loads(ran.out)

    def fields(self) -> list[str]:
        return [section["field"] for section in self.request()["sections"]]

    def response(self, rewrites: dict[str, str], **more: Any) -> dict[str, Any]:
        """Return the response an editor gives the record's request, with one replacement per field of ``rewrites``."""
        request = self.request()
        digests = {section["field"]: section["digest"] for section in request["sections"]}
        replacements = [
            {"field": field, "section_digest": digests.get(field, sha256("")), "text": text}
            for field, text in rewrites.items()
        ]
        counted = {"proposed": len(replacements), "replacements": replacements}
        return {"record_digest": request["record_digest"], **counted, **more}

    def apply(self, response: dict[str, Any] | str) -> Ran:
        written = response if isinstance(response, str) else json.dumps(response)
        self.response_path.write_text(written, encoding="utf-8")
        return self.run("apply-prose", str(self.path), str(self.response_path))

    def refuse(self, response: dict[str, Any]) -> list[dict[str, str]]:
        """Apply ``response``, check that it is refused with the record file as it was, and return the findings."""
        before = self.path.read_bytes()
        ran = self.apply(response)
        assert ran.code == 1, ran.out + ran.err
        assert self.path.read_bytes() == before
        return ran.errors


@pytest.fixture
def desk(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Desk:
    return Desk(tmp_path, capsys)


class Passed(NamedTuple):
    response: dict[str, Any]
    after: dict[str, Any]


@pytest.fixture
def passed(desk: Desk) -> Passed:
    """Apply the one pass over the example, and return the response as the author left it and the record it gave."""
    response = desk.response({"/summary": PROPOSED_SUMMARY, "/commit/why": NEW_WHY, "/changes/0/text": NEW_CHANGE})
    del response["replacements"][2]
    response["replacements"][0]["corrected"] = CORRECTED_SUMMARY
    # Restating the editor's own text corrects nothing, so this entry is not counted as corrected.
    response["replacements"][1]["corrected"] = NEW_WHY
    ran = desk.apply(response)
    assert ran.code == 0, ran.err
    return Passed(response, desk.record())


class TestCrW1ExtractProse:
    @pytest.mark.parametrize("name", list(FIXTURES))
    def test_cr_w1_the_request_holds_the_record_its_digest_and_exactly_the_listed_sections(
        self, desk: Desk, name: str
    ):
        record = json.loads(FIXTURES[name].read_text(encoding="utf-8"))
        desk.write(record)
        request = desk.request()
        assert set(request) == {"record_digest", "record", "sections"}
        assert request["record"] == record
        assert request["record_digest"] == digest_of(record)
        assert sorted(section["field"] for section in request["sections"]) == sorted(listed(record))
        for section in request["sections"]:
            assert section["text"] == at(record, section["field"])
            assert section["digest"] == sha256(section["text"])

    def test_cr_w1_a_record_that_fills_every_marked_field_gets_a_section_for_each(self, desk: Desk):
        def marks(node: dict[str, Any], path: str = "") -> set[str]:
            below = [(f"{path}/{name}", child) for name, child in node.get("properties", {}).items()]
            below += [(f"{path}/0", node["items"])] if "items" in node else []
            return ({path} if node.get("x-rewritable") else set()).union(*(marks(child, at) for at, child in below))

        desk.write(EXAMPLE)
        marked = marks(change_record.load_schema())
        assert len(marked) > 10
        assert {"".join(f"/{'0' if part.isdigit() else part}" for part in field.split("/")[1:]) for field in desk.fields()} == marked

    def test_cr_w1_a_filed_reason_a_generated_row_and_the_entry_for_an_empty_list_are_no_sections(self, desk: Desk):
        desk.write(SEEDED)
        fields = desk.fields()
        assert "/heads_up/0" not in fields and "/heads_up/1" in fields
        assert FILED_REASON not in fields and "/discovered/rows/0/reason" in fields
        desk.write({**EXAMPLE, "heads_up": ["None."]})
        assert not [field for field in desk.fields() if field.startswith("/heads_up")]

    def test_cr_w1_clearing_a_mark_in_a_copied_schema_takes_the_field_out_of_the_request(
        self, desk: Desk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        schema = json.loads(change_record.SCHEMA_PATH.read_text(encoding="utf-8"))
        del schema["properties"]["summary"]["x-rewritable"]
        copied = tmp_path / "record.schema.json"
        copied.write_text(json.dumps(schema), encoding="utf-8")
        monkeypatch.setattr(change_record, "SCHEMA_PATH", copied)
        assert sorted(desk.fields()) == sorted(set(listed(EXAMPLE)) - {"/summary"})

    def test_an_output_that_cannot_be_written_fails_as_an_unwritable_record_does(self, desk: Desk, tmp_path: Path):
        ran = desk.run("extract-prose", str(desk.path), "--output", str(tmp_path / "no-such-directory" / "request"))
        assert ran.code == 2
        assert [finding["code"] for finding in ran.errors] == ["unwritable"]

    def test_a_record_that_does_not_fit_the_schema_is_refused_by_both_subcommands(self, desk: Desk):
        response = desk.response({"/summary": CORRECTED_SUMMARY})
        desk.write({name: group for name, group in EXAMPLE.items() if name != "discovered"})
        ran = desk.run("extract-prose", str(desk.path))
        assert (ran.code, ran.out) == (1, "")
        assert [finding["path"] for finding in ran.errors] == ["/discovered"]
        assert [finding["code"] for finding in desk.refuse(response)] == ["schema"]


class TestNeitherSubcommandLeavesTheProcess:
    def test_no_executable_on_the_fenced_path_is_run(self, desk: Desk, shim_dir: Path, tmp_path: Path):
        # The fence leaves no other name on the search path, and a shim comes first on it.
        log = tmp_path / "calls.log"
        for name in ("claude", "gh", "work", "git", "python3"):
            shim = shim_dir / name
            shim.write_text(f"#!/bin/sh\necho {name} >> {shlex.quote(str(log))}\n", encoding="utf-8")
            shim.chmod(0o755)
        response = desk.response({"/summary": CORRECTED_SUMMARY}, questions=QUESTIONS)
        ran = desk.run("extract-prose", str(desk.path), "--output", str(tmp_path / "request.json"))
        assert (ran.code, ran.out) == (0, "")
        assert json.loads((tmp_path / "request.json").read_text(encoding="utf-8")) == desk.request()
        assert desk.apply(response).code == 0
        assert desk.record()["summary"] == CORRECTED_SUMMARY
        assert not log.exists()


class TestCrW2StaleAndMalformedResponses:
    def test_cr_w2_a_response_written_against_another_record_is_refused(self, desk: Desk):
        response = {**desk.response({"/summary": CORRECTED_SUMMARY}), "record_digest": "0" * 64}
        assert [finding["code"] for finding in desk.refuse(response)] == ["stale-record"]

    def test_cr_w2_a_replacement_written_against_another_wording_is_refused_naming_its_section(self, desk: Desk):
        # The replacement also drops a value the summary holds, and a stale replacement is judged no further.
        response = desk.response({"/summary": "A summary in other words."})
        response["replacements"][0]["section_digest"] = sha256("another wording")
        (finding,) = desk.refuse(response)
        assert (finding["code"], finding["path"]) == ("stale-section", "/summary")

    def test_cr_w2_a_valid_replacement_ahead_of_a_stale_one_is_not_applied(self, desk: Desk):
        response = desk.response({"/summary": CORRECTED_SUMMARY, "/commit/why": NEW_WHY})
        response["replacements"][1]["section_digest"] = sha256("another wording")
        (finding,) = desk.refuse(response)
        assert (finding["code"], finding["path"]) == ("stale-section", "/commit/why")

    @pytest.mark.parametrize("first", [CORRECTED_SUMMARY, EXAMPLE["summary"]], ids=["reworded", "restated"])
    def test_cr_w2_a_second_replacement_for_one_section_is_stale(self, desk: Desk, first: str):
        response = desk.response({"/summary": first})
        second = {**response["replacements"][0], "text": PROPOSED_SUMMARY}
        response.update(proposed=2, replacements=[*response["replacements"], second])
        (finding,) = desk.refuse(response)
        assert (finding["code"], finding["path"]) == ("stale-section", "/summary")

    @pytest.mark.parametrize(
        ("spoil", "where"),
        [
            pytest.param(lambda entry: entry.pop("text"), "/replacements/0/text", id="missing-field"),
            pytest.param(lambda entry: entry.update(corrected=7), "/replacements/0/corrected", id="wrong-type"),
        ],
    )
    def test_cr_w2_a_response_that_fails_its_schema_is_refused_naming_the_section(
        self, desk: Desk, spoil: Any, where: str
    ):
        response = desk.response({"/summary": CORRECTED_SUMMARY})
        spoil(response["replacements"][0])
        (finding,) = desk.refuse(response)
        assert (finding["code"], finding["path"]) == ("response-schema", where)
        assert "/summary" in finding["message"]

    def test_cr_w2_a_response_that_is_not_json_is_refused(self, desk: Desk):
        before = desk.path.read_bytes()
        ran = desk.apply("these words are no JSON")
        assert ran.code == 2
        assert [finding["code"] for finding in ran.errors] == ["invalid-json"]
        assert desk.path.read_bytes() == before

    def test_cr_w2_a_response_holding_more_replacements_than_were_proposed_is_refused(self, desk: Desk):
        response = {**desk.response({"/summary": CORRECTED_SUMMARY}), "proposed": 0}
        assert [finding["code"] for finding in desk.refuse(response)] == ["proposed-count"]

    def test_cr_w2_a_response_of_questions_alone_is_valid_applies_nothing_and_prints_them(self, desk: Desk):
        before = desk.path.read_bytes()
        ran = desk.apply(desk.response({}, questions=QUESTIONS))
        assert ran.code == 0
        assert f"question on {QUESTIONS[0]['field']}: {QUESTIONS[0]['question']}" in ran.out.splitlines()
        assert desk.path.read_bytes() == before


class TestCrW3OnlyRewritableFields:
    @pytest.mark.parametrize(
        "field",
        [
            pytest.param("/work_item/slice", id="unmarked"),
            pytest.param("/heads_up/0", id="generated-row"),
            pytest.param(FILED_REASON, id="filed-reason"),
            pytest.param("/no/such/field", id="unknown"),
        ],
    )
    def test_cr_w3_a_replacement_for_a_field_that_is_no_section_is_refused_naming_it(self, desk: Desk, field: str):
        desk.write(SEEDED)
        (finding,) = desk.refuse(desk.response({field: "Another wording."}))
        assert (finding["code"], finding["path"]) == ("not-rewritable", field)


class TestCrW4ProtectedValues:
    @pytest.mark.parametrize(
        ("field", "old", "new", "value"), [pytest.param(*case, id=kind) for kind, case in PROTECTED.items()]
    )
    def test_cr_w4_a_replacement_that_drops_or_changes_a_protected_value_is_refused_naming_it(
        self, desk: Desk, field: str, old: str, new: str, value: str
    ):
        desk.write(put(EXAMPLE, field, old))
        # Changing a value also adds one, which a rule of its own judges.
        (finding,) = [each for each in desk.refuse(desk.response({field: new})) if each["code"] != "added-value"]
        assert (finding["code"], finding["path"]) == ("protected-value", field)
        assert f"`{value}`" in finding["message"]

    @pytest.mark.parametrize(
        ("text", "work_item", "values"),
        [
            pytest.param(
                "Follow section 3.4. The page is https://example.com/a/b.", EXAMPLE["work_item"]["id"],
                {"3.4", "https://example.com/a/b"}, id="at-a-sentence-end",
            ),
            pytest.param(
                "Section 3.4 applies, and https://example.com/a/b, the page, says how.", EXAMPLE["work_item"]["id"],
                {"3.4", "https://example.com/a/b"}, id="elsewhere-in-a-sentence",
            ),
            # An id with no hyphen has no project prefix, and no word is then read as an id of the project.
            pytest.param("Plain words alone.", "solo", set(), id="no-project-prefix"),
            pytest.param("The page was defaced.", EXAMPLE["work_item"]["id"], set(), id="a-word-of-hex-letters"),
        ],
    )
    def test_cr_w4_a_text_protects_exactly_these_values(self, text: str, work_item: str, values: set[str]):
        record = {**EXAMPLE, "work_item": {**EXAMPLE["work_item"], "id": work_item}}
        assert change_record.protected_values(text, "/summary", record) == values


# One invented value of each kind the protected-value rule reads, as a summary would state it. A quoted
# attribution value has no case, because the record that defines the value always holds it.
INVENTED = {
    "tracker-id": ("It closes zq-7x.2.", "zq-7x.2"),
    "tracker-id-by-prefix": ("It sits under agents-config-7zz7.", "agents-config-7zz7"),
    "criterion-id": ("It meets QQ-W77.", "QQ-W77"),
    "decision-id": ("It follows D999.", "D999"),
    "pr-number": ("It builds on #90210.", "#90210"),
    "url": ("See https://example.com/zz.", "https://example.com/zz"),
    "sha": ("It landed in 3550f20dbeef.", "3550f20dbeef"),
    "number": ("The limit is 65,519 characters.", "65,519"),
    "part-of-a-recorded-number": ("The limit is 552 characters.", "552"),
    "code-span": ("Run `make zebra` first.", "`make zebra`"),
    "fact-word": ("That finding was rebutted.", "rebutted"),
}


class TestAddedValues:
    @pytest.fixture(autouse=True)
    def a_record_to_reword(self, desk: Desk) -> None:
        desk.write(put(EXAMPLE, "/design_notes", "The gate is `make lint-notes`. It read 75529 lines of agents-config."))

    def reworded(self, desk: Desk, added: str) -> dict[str, Any]:
        return desk.response({"/summary": f"{desk.record()['summary']} {added}"})

    @pytest.mark.parametrize(("added", "value"), [pytest.param(*case, id=kind) for kind, case in INVENTED.items()])
    def test_a_value_the_record_holds_nowhere_is_refused_naming_it(self, desk: Desk, added: str, value: str):
        (finding,) = desk.refuse(self.reworded(desk, added))
        assert (finding["code"], finding["path"]) == ("added-value", "/summary")
        assert f"`{value}`" in finding["message"]

    @pytest.mark.parametrize(
        ("wording", "value"),
        [
            pytest.param(swap(SUBJECT, "feat(", "zeal("), "zeal", id="type"),
            pytest.param(swap(SUBJECT, "(review-panel)", "(zebra)"), "(zebra)", id="component"),
            pytest.param(swap(SUBJECT, "[9k9.408]", "[9k9.40877]"), "[9k9.40877]", id="closing-id"),
        ],
    )
    def test_an_invented_part_of_a_subject_is_refused_naming_it(self, desk: Desk, wording: str, value: str):
        added = [each["message"] for each in desk.refuse(desk.response({"/commit/subject": wording}))
                 if each["code"] == "added-value"]
        assert any(f"`{value}`" in message for message in added)

    def test_a_subject_that_loses_its_form_is_not_said_to_add_a_value(self, desk: Desk):
        found = desk.refuse(desk.response({"/commit/subject": "feat alone"}))
        assert {each["code"] for each in found} == {"protected-value"}

    @pytest.mark.parametrize(
        "added",
        ["Run `make lint-notes` first.", "It read 75529 lines.", "It is `agents-config`.", "This is #843 (the pins)."],
        ids=["code-span", "number", "span-the-record-gives-bare", "pr-number-the-record-gives-as-a-number"],
    )
    def test_a_value_from_another_part_of_the_record_is_not_an_added_one(self, desk: Desk, added: str):
        ran = desk.apply(self.reworded(desk, added))
        assert ran.code == 0, ran.err
        assert added in desk.record()["summary"]

    def test_a_digest_the_record_holds_is_not_an_added_value_and_its_digits_vouch_for_nothing(self, desk: Desk):
        digest = desk.record()["where_this_fits"]["digest"]
        assert "57882" in digest
        (finding,) = desk.refuse(self.reworded(desk, "The limit is 57882 characters."))
        assert finding["code"] == "added-value"
        ran = desk.apply(self.reworded(desk, f"Its stamp is `{digest}`."))
        assert ran.code == 0, ran.err

    def test_the_authors_wording_is_the_one_judged(self, desk: Desk):
        clean, invented = desk.record()["summary"], f"{desk.record()['summary']} The limit is 65,519 characters."
        response = desk.response({"/summary": clean})
        response["replacements"][0]["corrected"] = invented
        assert [each["code"] for each in desk.refuse(response)] == ["added-value"]
        response["replacements"][0].update(text=invented, corrected=clean)
        assert desk.apply(response).code == 0


class TestCrW5AppliedSections:
    def test_cr_w5_exactly_the_accepted_sections_change_the_revision_is_bumped_and_the_result_passes_lint(
        self, passed: Passed
    ):
        accepted = put(put(EXAMPLE, "/summary", CORRECTED_SUMMARY), "/commit/why", NEW_WHY)
        assert content(passed.after) == content(accepted)
        assert passed.after["record"]["revision"] == EXAMPLE["record"]["revision"] + 1
        assert change_record.lint_record(passed.after) == []

    def test_cr_w5_the_entry_names_each_applied_section_with_its_old_and_new_digests(self, passed: Passed):
        (entry,) = passed.after["record"]["rewrites"]
        assert entry["sections"] == [
            {"field": "/summary", "old_digest": sha256(EXAMPLE["summary"]), "new_digest": sha256(CORRECTED_SUMMARY)},
            {"field": "/commit/why", "old_digest": sha256(EXAMPLE["commit"]["why"]), "new_digest": sha256(NEW_WHY)},
        ]

    def test_a_result_that_fails_lint_is_refused_with_the_lint_findings(self, desk: Desk):
        one_sentence = "A run that dies follows a fixed recovery sequence."
        assert one_sentence in EXAMPLE["summary"]
        (finding,) = desk.refuse(desk.response({"/summary": f"Note that {one_sentence[0].lower()}{one_sentence[1:]}"}))
        assert (finding["code"], finding["path"]) == ("commentary", "/summary")

    @pytest.mark.parametrize(
        "render", [change_record.render_body, change_record.render_commit_message], ids=["body", "commit"]
    )
    def test_a_render_changes_only_in_the_lines_of_the_applied_sections(self, passed: Passed, render: Any):
        before, after = render(EXAMPLE).splitlines(), render(passed.after).splitlines()
        steps = difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
        swaps = [step for step in steps if step[0] != "equal"]
        # A line that is added, repeated or moved shows as a step that is no swap of lines in place.
        assert swaps and {step[0] for step in swaps} == {"replace"}
        for _, start, end, new_start, new_end in swaps:
            assert any(" ".join(before[start:end]) in text for text in (EXAMPLE["summary"], EXAMPLE["commit"]["why"]))
            assert any(" ".join(after[new_start:new_end]) in text for text in (CORRECTED_SUMMARY, NEW_WHY))


class TestCrW6SecondRun:
    def test_cr_w6_the_same_response_a_second_time_is_refused_on_its_section_digests(self, desk: Desk, passed: Passed):
        stale = [finding["path"] for finding in desk.refuse(passed.response) if finding["code"] == "stale-section"]
        assert stale == ["/summary", "/commit/why"]

    def test_cr_w6_a_response_of_questions_alone_is_accepted_both_times_and_changes_nothing(self, desk: Desk):
        before = desk.path.read_bytes()
        response = desk.response({}, questions=QUESTIONS)
        assert [desk.apply(response).code, desk.apply(response).code] == [0, 0]
        assert desk.path.read_bytes() == before

    def test_cr_w6_a_response_of_questions_alone_is_accepted_at_a_revision_a_pass_produced(
        self, desk: Desk, passed: Passed
    ):
        before = desk.path.read_bytes()
        ran = desk.apply(desk.response({}, questions=QUESTIONS))
        assert ran.code == 0, ran.err
        assert QUESTIONS[0]["question"] in ran.out
        assert desk.path.read_bytes() == before


class TestCrW9OnePassPerRevision:
    def test_cr_w9_a_second_pass_waits_for_a_revision_of_the_authors_own(self, desk: Desk, passed: Passed):
        produced = passed.after["record"]["revision"]
        assert [entry["revision"] for entry in passed.after["record"]["rewrites"]] == [produced]
        fresh = desk.response({"/changes/0/text": NEW_CHANGE})
        assert [finding["code"] for finding in desk.refuse(fresh)] == ["one-pass"]
        # An author's edit reaches the record as its next revision, which is the number publishing the edit gives it.
        edited = put(passed.after, "/work_item/slice", "the first slice of three in the item's acceptance text")
        desk.write({**edited, "record": {**edited["record"], "revision": produced + 1}})
        assert desk.apply(desk.response({"/changes/0/text": NEW_CHANGE})).code == 0
        assert desk.record()["changes"][0]["text"] == NEW_CHANGE
        assert [entry["revision"] for entry in desk.record()["record"]["rewrites"]] == [produced, produced + 2]


class TestCrW10Counts:
    def test_cr_w10_the_entry_counts_what_was_proposed_pruned_corrected_and_applied(self, passed: Passed):
        entry = passed.after["record"]["rewrites"][-1]
        counts = {name: entry[name] for name in ("proposed", "pruned", "corrected", "applied")}
        assert counts == {"proposed": 3, "pruned": 1, "corrected": 1, "applied": 2}


class TestCrW7EditorInstructions:
    def test_cr_w7_the_instructions_show_a_reply_with_exactly_the_fields_the_dispatch_reads(self):
        (line,) = [each for each in INSTRUCTIONS.read_text(encoding="utf-8").splitlines() if each.startswith("{")]
        shown, accepted = json.loads(line), change_record.EDITOR_REPLY["properties"]
        assert set(shown) == set(accepted)
        for group, entries in shown.items():
            assert entries
            for entry in entries:
                assert set(entry) == set(accepted[group]["items"]["properties"])

    @pytest.mark.parametrize("name", list(FIXTURES))
    def test_cr_w7_the_recorded_response_passes_every_check_apply_prose_makes_ahead_of_the_lint(
        self, desk: Desk, monkeypatch: pytest.MonkeyPatch, name: str
    ):
        # The lint judges the record the replacements leave, and an author who prunes
        # a response settles that. Every refusal that judges the response still stands.
        monkeypatch.setattr(change_record, "lint_record", lambda record: [])
        desk.write(json.loads(FIXTURES[name].read_text(encoding="utf-8")))
        ran = desk.run("apply-prose", str(desk.path), str(RUNS[name] / "response.json"))
        assert ran.code == 0, ran.err


class Editor:
    """A stand-in ``claude`` that records each call it gets and prints the answer it was given."""

    def __init__(self, desk: Desk, shims: Path) -> None:
        self.desk = desk
        self.log = desk.path.with_name("calls")
        self.log.mkdir()
        self.shim = shims / "claude"
        self.request_path = desk.path.with_name("request.json")
        assert desk.run("extract-prose", str(desk.path), "--output", str(self.request_path)).code == 0

    def script(self, *lines: str) -> None:
        self.shim.write_text("\n".join(["#!/bin/sh", *lines, ""]), encoding="utf-8")
        self.shim.chmod(0o755)

    def replies(self, reply: Any, **envelope: Any) -> None:
        """Have the stand-in answer with ``reply``, which is text as it stands and is otherwise written as JSON."""
        result = reply if isinstance(reply, str) else json.dumps(reply)
        answer = self.log / "answer.json"
        answer.write_text(json.dumps({"is_error": False, "result": result, **envelope}), encoding="utf-8")
        at = shlex.quote(str(self.log))
        self.script(
            f"echo call >> {at}/count", f'printf "%s\\n" "$@" > {at}/args', f"/bin/ls -A > {at}/files",
            f"pwd > {at}/cwd", f"/bin/cat > {at}/stdin", f"/bin/cat {at}/answer.json",
        )

    def dispatch(self) -> Ran:
        return self.desk.run("dispatch-prose", str(self.request_path), "--output", str(self.desk.response_path))

    def seen(self, name: str) -> str:
        return (self.log / name).read_text(encoding="utf-8")

    def response(self) -> dict[str, Any]:
        return json.loads(self.desk.response_path.read_text(encoding="utf-8"))


@pytest.fixture
def editor(desk: Desk, shim_dir: Path) -> Editor:
    return Editor(desk, shim_dir)


def reply(rewrites: dict[str, str], questions: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Return what an editor replies: its rewrites and its questions, and no digest."""
    return {
        "replacements": [{"field": field, "text": text} for field, text in rewrites.items()],
        "questions": questions or [],
    }


TWO_REWRITES = reply({"/summary": CORRECTED_SUMMARY, "/commit/why": NEW_WHY}, QUESTIONS)

# Each reply that is refused, and what the report must say.
REFUSED_REPLIES = {
    "no-json": ("I left every section as it was.", "not the JSON object"),
    "a-list": ([], "is not of type 'object'"),
    "no-questions": ({"replacements": []}, "/questions"),
    "unlisted-field": (reply({"/work_item/slice": "Another wording."}), "/work_item/slice"),
    "one-field-twice": (
        {"replacements": reply({"/summary": "One."})["replacements"] * 2, "questions": []}, "/summary",
    ),
    "empty-text": (reply({"/summary": ""}), "/summary"),
    "blank-text": (reply({"/summary": " \n "}), "/summary"),
}


class TestCrW11Dispatch:
    def test_cr_w11_the_editor_runs_at_the_pin_in_a_clean_context(self, editor: Editor):
        editor.replies(reply({}))
        ran = editor.dispatch()
        assert ran.code == 0, ran.err
        pin = json.loads(PIN.read_text(encoding="utf-8"))
        assert pin == {"model": "claude-fable-5-2", "effort": "medium"}
        args = editor.seen("args").splitlines()
        assert {"-p", "--safe-mode"} <= set(args)
        given = {name: args[args.index(name) + 1] for name in ("--model", "--effort", "--tools", "--output-format")}
        assert given == {
            "--model": pin["model"], "--effort": pin["effort"], "--tools": "", "--output-format": "json",
        }
        assert editor.seen("files") == ""
        assert Path(editor.seen("cwd").strip()) not in (Path.cwd(), HERE)

    def test_cr_w11_the_editor_is_sent_the_instructions_the_record_and_the_sections_and_no_digest(self, editor: Editor):
        editor.replies(reply({}))
        assert editor.dispatch().code == 0
        sent, instructions = editor.seen("stdin"), INSTRUCTIONS.read_text(encoding="utf-8")
        assert sent.startswith(instructions)
        request = json.loads(editor.request_path.read_text(encoding="utf-8"))
        sections = [{"field": each["field"], "text": each["text"]} for each in request["sections"]]
        assert json.loads(sent[len(instructions):]) == {"record": EXAMPLE, "sections": sections}
        assert not [digest for digest in (request["record_digest"], *(each["digest"] for each in request["sections"]))
                    if digest in sent]

    def test_cr_w11_a_pin_changed_in_a_copy_changes_the_dispatch(self, editor: Editor, monkeypatch: pytest.MonkeyPatch):
        copied = editor.desk.path.with_name("editor-pin.json")
        copied.write_text(json.dumps({"model": "another-model", "effort": "another-effort"}), encoding="utf-8")
        monkeypatch.setattr(change_record, "EDITOR_PIN_PATH", copied)
        editor.replies(reply({}))
        assert editor.dispatch().code == 0
        args = editor.seen("args").splitlines()
        assert (args[args.index("--model") + 1], args[args.index("--effort") + 1]) == ("another-model", "another-effort")

    @pytest.mark.parametrize("fence", ["{}", "```json\n{}\n```", "```\n{}\n```\n"], ids=["bare", "json-fence", "fence"])
    def test_a_reply_becomes_a_response_apply_prose_takes_as_it_stands(self, desk: Desk, editor: Editor, fence: str):
        editor.replies(fence.replace("{}", json.dumps(TWO_REWRITES, indent=1)), total_cost_usd=0.2, duration_ms=9000)
        ran = editor.dispatch()
        assert ran.code == 0, ran.err
        assert ran.out == f"wrote {desk.response_path}: replacements 2, questions 1, cost $0.20, 9 seconds\n"
        schema = json.loads(change_record.RESPONSE_SCHEMA_PATH.read_text(encoding="utf-8"))
        assert not change_record._schema_faults(editor.response(), schema)
        assert editor.response() == desk.response(
            {"/summary": CORRECTED_SUMMARY, "/commit/why": NEW_WHY}, questions=QUESTIONS
        )
        ran = desk.run("apply-prose", str(desk.path), str(desk.response_path))
        assert ran.code == 0, ran.err
        assert (desk.record()["summary"], desk.record()["commit"]["why"]) == (CORRECTED_SUMMARY, NEW_WHY)

    def test_a_reply_that_proposes_nothing_becomes_a_response_that_changes_nothing(self, desk: Desk, editor: Editor):
        before = desk.path.read_bytes()
        editor.replies(reply({}))
        assert editor.dispatch().code == 0
        assert (editor.response()["proposed"], editor.response()["replacements"]) == (0, [])
        assert desk.run("apply-prose", str(desk.path), str(desk.response_path)).code == 0
        assert desk.path.read_bytes() == before

    def test_a_question_is_passed_on_whatever_field_it_names(self, editor: Editor):
        questions = [{"field": "/no/such/field", "question": "Who owns this?"}]
        editor.replies(reply({}, questions))
        assert editor.dispatch().code == 0
        assert editor.response()["questions"] == questions

    def test_each_dispatch_makes_a_call_and_the_last_response_stands(self, editor: Editor):
        editor.replies(TWO_REWRITES)
        assert editor.dispatch().code == 0
        editor.replies(reply({"/summary": PROPOSED_SUMMARY}))
        assert editor.dispatch().code == 0
        assert editor.seen("count").splitlines() == ["call", "call"]
        assert [each["text"] for each in editor.response()["replacements"]] == [PROPOSED_SUMMARY]

    def fails(self, editor: Editor, code: int, error: str, *said: str) -> None:
        """Check that a dispatch fails with ``code`` and ``error``, saying ``said``, with and without a file at the output."""
        for held in (None, b"an earlier response"):
            if held is not None:
                editor.desk.response_path.write_bytes(held)
            ran = editor.dispatch()
            assert (ran.code, ran.out) == (code, "")
            assert {each["code"] for each in ran.errors} == {error}
            reported = json.dumps(ran.errors, ensure_ascii=False)
            assert all(word in reported for word in said), reported
            path = editor.desk.response_path
            assert (path.read_bytes() if path.exists() else None) == held

    @pytest.mark.parametrize(("replied", "said"), [pytest.param(*case, id=kind) for kind, case in REFUSED_REPLIES.items()])
    def test_a_refused_reply_writes_nothing(self, editor: Editor, replied: Any, said: str):
        editor.replies(replied)
        self.fails(editor, 1, "editor-reply", said)

    def test_a_missing_cli_writes_nothing(self, editor: Editor):
        self.fails(editor, 2, "claude-failed", "cannot run `claude")

    def test_a_cli_that_exits_with_an_error_writes_nothing(self, editor: Editor):
        editor.script("echo 'not signed in' >&2", "exit 3")
        self.fails(editor, 2, "claude-failed", "exited 3", "not signed in")

    def test_a_run_the_cli_reports_as_failed_writes_nothing(self, editor: Editor):
        editor.replies("the usage limit is reached", is_error=True)
        self.fails(editor, 2, "claude-failed", "the usage limit is reached")

    def test_a_run_past_the_time_limit_writes_nothing(self, editor: Editor, monkeypatch: pytest.MonkeyPatch):
        assert change_record.EDITOR_TIME_LIMIT == 600
        monkeypatch.setattr(change_record, "EDITOR_TIME_LIMIT", 0.3)
        editor.script("exec /bin/sleep 20")
        self.fails(editor, 2, "claude-failed", "stopped after 0.3 seconds")

    def test_an_unusable_request_or_output_is_refused_before_the_editor_runs(self, desk: Desk, editor: Editor):
        editor.replies(reply({}))
        ran = desk.run("dispatch-prose", str(editor.request_path), "--output", str(desk.path.parent / "none" / "r.json"))
        assert (ran.code, ran.errors[0]["code"]) == (2, "unwritable")
        ran = desk.run("dispatch-prose", str(desk.path), "--output", str(desk.response_path))
        assert (ran.code, ran.errors[0]["code"]) == (2, "not-a-request")
        assert not (editor.log / "count").exists()

    @pytest.mark.parametrize(
        ("file", "written", "named"),
        [
            pytest.param("EDITOR_PIN_PATH", None, [], id="no-pin-file"),
            pytest.param("EDITOR_PIN_PATH", "{}", ["model", "effort"], id="pin-names-neither"),
            pytest.param("EDITOR_PIN_PATH", '{"model": "m"}', ["effort"], id="pin-names-no-effort"),
            pytest.param("EDITOR_PIN_PATH", '{"effort": "e"}', ["model"], id="pin-names-no-model"),
            pytest.param("EDITOR_INSTRUCTIONS_PATH", None, [], id="no-instruction-file"),
        ],
    )
    def test_a_missing_file_or_a_pin_file_missing_a_key_fails_naming_the_file(
        self, desk: Desk, editor: Editor, monkeypatch: pytest.MonkeyPatch, file: str, written: str | None,
        named: list[str],
    ):
        path = desk.path.with_name("stand-in")
        if written is not None:
            path.write_text(written, encoding="utf-8")
        monkeypatch.setattr(change_record, file, path)
        ran = editor.dispatch()
        assert (ran.code, ran.out) == (2, "")
        assert all(word in ran.errors[0]["message"] for word in [str(path), *named])


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
