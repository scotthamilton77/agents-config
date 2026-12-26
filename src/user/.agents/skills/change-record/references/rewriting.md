# The rewrite pass

An editor may reword a record's wording and none of its facts. The editor is a model, and `dispatch-prose` runs it. The pass has four steps:

1. `extract-prose` writes a request that lists what may be reworded.
2. `dispatch-prose` sends the request to the editor, and writes a response that holds a replacement for each field the editor reworded.
3. The author reads the response, and takes out each replacement they do not accept.
4. `apply-prose` applies the rest.

One pass costs one Fable call. `dispatch-prose` makes that call through `claude`, the Claude CLI, which must be installed and signed in on the machine that runs the pass, whichever tool the author works in. An author with no Claude CLI skips the pass and goes on, because a record needs no rewrite pass to be published. `extract-prose` and `apply-prose` only read and write files. They run no program.

## What an editor may reword

A section is one field the schema marks `x-rewritable`. It is named by its path in the record, as in `/summary` or `/changes/0/text`. `fields.md` beside this file says which fields carry the mark. The request lists every section, and a replacement for anything else is refused.

Three kinds of marked text are not sections:

- a heads-up row that opens with a generator's name and a colon, which is the generator's
- the `"None."` entry of an empty heads-up list, which is no prose
- the reason of a filed row of discovered work, which is the tracker's

## `extract-prose`

```bash
uv run scripts/change_record.py extract-prose record.json [--output FILE]
```

`extract-prose` writes the request to stdout, or to the file `--output` names. The record must fit the schema.

```json
{
  "record_digest": "9f2c…",
  "record": {"pr": {}, "summary": "…"},
  "sections": [
    {"field": "/summary", "text": "…", "digest": "5d41…"},
    {"field": "/changes/0/text", "text": "…", "digest": "7b0e…"}
  ]
}
```

- `record_digest` is the record's digest, which `commands.md` beside this file describes under the record comment.
- `record` is the whole record. It is there to be read, and nothing in it is edited in place.
- `sections` gives each section's path as `field`, its `text`, and `digest`, the SHA-256 digest of that text as UTF-8.

Exit 0 written, 1 the record does not fit the schema, 2 unreadable or unparseable, or the output file cannot be written.

## `dispatch-prose`

```bash
uv run scripts/change_record.py dispatch-prose request.json --output response.json
```

`dispatch-prose` runs the editor on a request and writes the response. Each run is a new model call, and a run that succeeds replaces a file already at the output path. It prints one line that gives the number of replacements, the number of questions, and the run's cost and duration as the CLI reports them.

The editor runs in a clean context. The CLI is started in safe mode, with no tools, in an empty working directory. The model and the effort are read from `editor-pin.json` beside this file, which is the one place that sets them.

The editor is sent one prompt. It opens with the text of `editor-instructions.md` beside this file. The record follows, and then each section's `field` and `text`. The prompt leaves out the request's digests, because a model can miscopy one and the script already holds them.

The editor replies with one JSON object, bare or in a code fence:

```json
{
  "replacements": [{"field": "/summary", "text": "The editor's wording."}],
  "questions": [{"field": "/risk/rows/0/evidence", "question": "Which test shows that it did not happen?"}]
}
```

The object holds both lists, and an empty list says there is nothing for it. A question is passed on as the editor wrote it, whatever field it names, because it only informs the author.

A failed run writes no response and leaves a file already at the output path as it was. The cause is printed on stderr as the JSON result `lint` prints:

| Exit | Code | Cause |
| --- | --- | --- |
| 1 | `editor-reply` | The reply is not the object above, or a replacement in it names a field the request does not list, names a field another one named, or gives a text that is empty or only spaces. |
| 2 | `claude-failed` | The `claude` executable is not on the search path, it fails, or it runs past ten minutes. |
| 2 | `editor-pin` | The pin file names no model or no effort. |
| 2 | `not-a-request` | The request file is not one `extract-prose` wrote. |
| 2 | `unreadable`, `invalid-json`, `unwritable` | The pin file, the instruction file or the request cannot be read, or the output cannot be written. |

Exit 0 written.

## The response

`prose-response.schema.json` beside this file defines the response.

```json
{
  "record_digest": "9f2c…",
  "proposed": 2,
  "replacements": [
    {"field": "/summary", "section_digest": "5d41…", "text": "The editor's wording."},
    {"field": "/changes/0/text", "section_digest": "7b0e…", "text": "The editor's wording.", "corrected": "The author's wording."}
  ],
  "questions": [
    {"field": "/risk/rows/0/evidence", "question": "Which test shows that it did not happen?"}
  ]
}
```

`dispatch-prose` writes it from the editor's reply:

- `record_digest` is the request's.
- `replacements` has one entry for each section the editor reworded. `section_digest` is that section's `digest` in the request.
- `proposed` is the number of replacements the editor returned. Once an entry is gone, nothing can check that number beyond its not being lower than the number of entries left.
- `questions` has an entry for each thing the editor asks the author to supply or decide.

The author then decides, and edits the response in two ways only:

- To reject a replacement, delete its entry. Leave `proposed` as it is.
- To change a replacement, add `corrected` with the wording to apply. Leave `text` as the editor wrote it.

The script cannot judge meaning. Read each replacement against its section for a claim made stronger, an exception dropped, deferred work that is no longer mentioned, or a claim the section never made.

Read the questions before accepting replacements. The editor can reword a
section but cannot add, remove or move sections. Structural changes, such as
moving a caveat to Heads-up, remain the author's responsibility. The script
prints questions; it does not resolve them or block an application on them.

Assess omissions too. Check unchanged sections for writing defects that the
editor could have repaired within its authority. A response with no proposals
needs no corrections, so correction counts alone do not measure whether the
pass improved the prose. When evaluating the editor, record necessary edits
missed, useful edits accepted, unnecessary edits and meaning corrections.

## `apply-prose`

```bash
uv run scripts/change_record.py apply-prose record.json response.json
```

`apply-prose` checks the whole response before it writes anything. One refused replacement refuses the response, wherever it stands in the list, and the record file stays byte for byte as it was. A refusal prints the JSON result on stderr, in the form `lint` prints. The record must fit the schema, as it must for `extract-prose`. The response is refused under these codes:

| Code | What is refused |
| --- | --- |
| `response-schema` | A response that does not fit its schema. A fault inside an entry names the entry's section. |
| `stale-record` | A `record_digest` that is not the record's digest. The response was written against another record. |
| `stale-section` | A `section_digest` that is not the digest of the section's text now. A second replacement for one section fails here too. |
| `not-rewritable` | A `field` that names no section. |
| `protected-value` | Applied wording that drops or changes a protected value its section holds. The message names the value. |
| `added-value` | Applied wording that holds a protected value its section lacks and the record holds nowhere else. The message names the value. |
| `proposed-count` | More entries in `replacements` than `proposed` says the editor returned. |
| `one-pass` | A response that holds a replacement, while the record's revision is one a rewrite pass produced. |
| a code of `lint` | A result that fails `lint`. The findings are the ones `lint` reports for the record with the replacements applied. |

When nothing is refused, `apply-prose` writes the record file once:

- Each replaced section holds `corrected` where the entry has one, and `text` where it has none.
- `record.revision` is one higher.
- `record.rewrites` gains an entry. It gives the `revision` the pass produced, and each applied section with the digest of its old text and of its new. It counts `proposed`, `pruned`, `corrected` and `applied`. `pruned` is `proposed` less the entries left. `corrected` counts the entries whose `corrected` differs from their `text`.

`apply-prose` then prints one line for each question. A response with no replacement is valid, whether it only asks questions or the author rejected every replacement. It writes nothing and leaves no entry.

Exit 0 applied or nothing to apply, 1 refused, 2 unreadable or unparseable, or the record file cannot be written.

## Protected values

A replacement keeps every protected value its section's text holds. These are protected:

- a code span, with its backticks
- a URL
- a tracker id, a criterion or decision id, and a pull request number such as `#843`
- a commit id of seven hex characters or more, with a digit among them
- a number, and the digits inside a word such as `v2`
- a word the schema lists as a disposition, an outcome or a status, such as `fixed`, `Deferred` or `in flight`, in any letter case
- a value of `commit.attribution` that the text quotes
- in `pr.title` and `commit.subject`, the type, the component and the id in the closing brackets

A value may move within its section, and a value given twice may be given once. Sentence punctuation after a URL or an id is no part of it. A reference to a section of a spec is held to its number, so the word before the number may change.

The listed words are common ones. A section that says a run follows a fixed sequence must keep the word `fixed`, and an author who wants it gone edits the record by hand.

A replacement may bring in a protected value from another part of the record, such as an id that explains a term. A value the record holds nowhere is an invented one, and it is refused. A code span counts as held where the record gives its text without backticks. A pull request number counts as held where the record gives the number alone.

## One pass for each revision

Each rewrite entry records the revision its pass produced. While the record's revision is one an entry records, `apply-prose` refuses every response that holds a replacement. The next pass waits for a later revision. `publish` gives the record one when it posts an edit the author made after the rewritten revision was posted.

A response with no replacement uses no pass, and this rule never refuses one.

## Known limits

These checks are a net, and the author's read of each replacement is the safeguard. The protected-value check passes each of these:

- a URL that changes only in a closing parenthesis at its end
- a number that changes only in its sign, or in the parts of an exponent
- a commit id that holds no digit
- a tracker id with no dotted suffix, from a project other than the record's own
- a code span that runs across a line break

The added-value check catches an invented id, code span, URL, commit id or unusual number. It passes each of these:

- a small number, because nearly every one stands somewhere in a record
- a claim invented in plain words
- a true value set in a section where it does not belong

A heads-up row counts as a generator's only with the space after its colon, which is how every generator writes one. A replacement that restates its section's text is applied and counted like any other.
