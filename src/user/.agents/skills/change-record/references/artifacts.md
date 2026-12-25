# The three artifacts

`render` fills one template per artifact from the record. The templates sit beside this file: `pr-body.md`, `commit-message.txt` and `review-reply.txt`. A template is the exact form of its artifact, so read it for the order and the wording of every heading and label. This file gives the rules for what the author writes into each.

## One rule for length

Write what this reader needs for this decision, then stop. When a section needs more room than its reader will give it, something in it belongs in another section.

## The goal of each section

| Prose | Who reads it, and when | What it must let them do | It is done when |
| --- | --- | --- | --- |
| **PR title and commit subject** | Someone scanning a list of pull requests or a one-line log. | Tell this change from its neighbours. | It states what is true after the merge, on one line. |
| **Summary** | The owner, who did not see the session, deciding how deeply to review. | Grasp the problem, what is true now, and what remains. | The reader could explain the change to someone else. |
| **Heads-up** | The same reader, deciding where to look hardest. | See each thing that should lower their confidence. | Each row states one concern and stands alone. |
| **Risk row** | The same reader, weighing whether to merge. | See what could go wrong, who is exposed, how we know it did not, and what to do if it did. | A reader can scan across the row without rereading a cell. |
| **Changes** | A reader about to open the diff. | Know what each group of files is for before reading it. | Every changed area has a line, and no line argues why. |
| **Design notes** | A reader who opened the fold because they doubt a decision or want to learn from it. | Follow the reasoning for one decision at a time. | Each note gives the decision, the plausible alternative, and what breaks under it, with one step of reasoning per sentence. |
| **Verification** | A reader checking a claim. | See each gate, its exit status and where it ran, then what was not run and why. | Nothing in it tells the story of how the gates came to pass. |
| **Discovered-work reason** | A reader triaging the backlog. | Know why the item is not in this pull request. | The reason is stated once. |
| **Commit message: Why, Change, Verification** | Someone reading the log alone a year from now, with no pull request beside it. | Decide whether this is the commit they are looking for. | Why gives the problem that forced the change, Change gives what behaves differently now, and Verification gives what proved it. |
| **Review reply** | The reviewer who raised the finding, reading on the thread alone. | Confirm the response without asking a follow-up. | It says what changed and how to check it, and it leaves out the investigation. |

## Reading a template

- `${a.b}` stands for the record field at that path.
- A line whose slot passes through a list, written `[]`, appears once per entry of that list.
- The lines between `{{#a.b}}` and `{{/a.b}}` appear only when the record holds a value at that path. A group the record does not hold therefore takes its heading or its fold with it. So does a group whose every value is empty, such as a blast radius with two empty diagrams.
- The lines between `{{#a.b=x,y}}` and `{{/a.b}}` appear only when the record's value at that path is one of those named. The body's template does this with `pr.type`, so each such block names the commit types whose body carries it.
- A slot that stands alone on its line is a block, and its value keeps its own lines. Any other slot is set on the template's line.
- A blank line of a template is left out where the line before it is blank. Lines that vanish between two blank lines therefore leave one blank line behind.
- Text in parentheses is left out, parentheses included, when the record holds a value for none of the slots inside them.

Some slots name no record field. The slots under `this_item`, and each slot that ends in `.branch`, draw the tree of the "Where this fits" section. `render` works them out from the ancestry and the upcoming items, and it takes the work item out of the ancestry to show it under this pull request's line. `${commit_message}` is the rendered commit message. `${decisions}` is the decisions block carried over from the pull request's existing body. `${record_comment_url}` is the comment the record is posted in.

## Line breaks

A line ends at a line feed or a carriage return, alone or as a pair. What an artifact does with a line break depends on the field that holds it.

| Field | A line break in it |
| --- | --- |
| `pr.title`, `commit.subject`, `work_item.id`, `work_item.gloss`, `work_item.slice`, and the four fields of `commit.attribution` | `lint` refuses it, under `commit-subject` for the subject and `line-break` for the rest. Each is a fact or is one line by form. A break there would change the fact, or would move the lines git reads the trailers from. |
| Any value set in a table cell | It becomes `<br>`, so the value stays in its row. |
| `design_notes` and the two diagram sources | It stays. Each is a block and keeps its own lines. |
| `commit.why`, `commit.change` and `commit.verification` | It reads as a space. Each is one paragraph, which `render` wraps at 72 columns. |
| Every other field, such as the summary, a heads-up entry, a change, and a reply's `change` and `verification` | It reads as one space, together with the space around it. The template gives the field one line or one paragraph. |

## The pull request body: `pr-body.md`

The sections a body carries follow the record's `pr.type`.

| Type | The body carries |
| --- | --- |
| `feat`, `fix`, `refactor`, `perf`, `test` | Every section, with Criteria as a table. |
| `spec` | Every section, with Criteria as one line and the items the spec mints as its blast radius. |
| `docs`, `chore`, `build`, `ci`, `style`, `revert` | Heads-up, Risk, Changes, Discovered work and Verification. |

The type decides, and what the record holds does not. A `docs` record that holds `criteria`, `blast_radius` or `where_this_fits` renders with no Criteria section, no blast-radius fold and no Where this fits section. Its work item is still named in the commit message, which every body carries in a fold. `lint` accepts such a record, so look at the type before filling those groups.

- **Summary.** It has no heading. It gives the problem, then what is true now, then what remains.
- **Heads-up.** Anything that should lower a reader's confidence. Write `None.` when there is nothing.
- **Where this fits.** The author writes one line, saying which slice of its parent item this pull request is. The rest comes from the tracker and from GitHub. A fenced block holds a tree with each parent item at its own depth, this pull request marked `▶ THIS PR` with the work item's title and id under it, and up to five open sibling items under "Up next" with a count of the rest. The branch is absent when there is none. The tree shows short ids and cuts a title past 72 characters, because the block does not wrap. Under the block, "Builds on" and "Concurrent" are lists with one pull request to a line, and the scope table follows in a fold.
- **Blast radius.** A fold under the risk table. It shows each diagram the record holds. It then shows the items a spec mints as a table, when the record holds them. An item that is not minted yet has an empty id.
- **Discovered work.** A row is filed and names its tracker item, or is not filed, or is in flight and names the other pull request. An in-flight row says what this pull request told the other one. Write a single `None.` row when nothing was found.
- **Verification.** Each gate with its exit status and where it ran, then what was not run and why.
- **Criteria.** A table with one row for each criterion. On a `spec` it is the one line the record holds, set under the heading with no table.

`render` writes some values in a form of its own:

- A list that holds only `None.` renders as one bullet, or as one table row, that reads `None.`.
- A reference to another pull request reads `#12 (its gloss)`. A list of them has one to a line, and an empty one reads `none`.
- A row in flight shows its pull request beside its status, as `in flight (#12)`.
- In a table cell, a `|` is escaped and a line break becomes `<br>`, as the table above says.
- The findings table shows each disposition as Fixed, Rejected or Deferred. A finding reads Superseded when the author's reply to that finding says so.
- A row of the findings table names its finding's claim and artifact class beside the finding's id, as `lens.r1.f1 (claim a1b.3, prose)`, when the campaign's findings come from more than one claim or more than one class. Finding ids start again with each claim and each class, so two rows could otherwise carry one id. A campaign with one claim and one class shows the id alone.
- The decisions block another tool keeps in the body is carried over byte for byte, in the place the template gives it.

## The commit message: `commit-message.txt`

- The subject is `<type>(<component>): <what is true after this merges> [<short id>]`, at most 100 characters. The component is the thing a reader would search for. A tracker id is never the component. The short id is the work item's id without its project prefix.
- The work item appears twice. The first body line names it in a sentence for the human. The `Work-item` trailer names it for git, which reads trailers only from the last paragraph.
- A trivial change omits Why, Change and Verification, and keeps the work-item line and the trailers.
- The trailers are `Work-item`, `Co-authored-by` and one session trailer whose key the authoring tool defines. Nothing else is a trailer.
- The message carries no table, `<details>` fold, fenced block or HTML comment. `render` refuses a field that holds one. One quoted in a code span is a literal, so it passes.
- `render` wraps Why, Change and Verification at 72 columns. It never wraps the subject, the work-item line or a trailer. It never splits a code span, and a span longer than a line takes a line of its own.
- `render` reads the wrapped message with the readers `lint` uses, and refuses prose whose wrapped form holds a construct. Three backticks or tildes in running prose open a fenced block where they come first on a line. Three hyphens standing alone end the message for git where they come first on a line, and the trailers below them are lost.

## The review reply: `review-reply.txt`

- One reply goes on each finding that changed code or prose. Its entry names the finding by `claim_id`, `artifact_class` and `finding_id` together.
- The outcome is Fixed, Superseded, Rejected or Deferred. Superseded means the finding's target no longer exists because the design was restated, and the reply shows it is gone. A deferral names the item that inherits the finding.
- A rejection gets a reply only when a reviewer asks on the thread. That reply gives the evidence against the finding.
- Campaign status is stated once, in the body's Verification section, and never in a reply.
- The commit follows the Change line in parentheses. A reply whose entry names no commit ends its Change line without one.
- A reply is three lines whatever its entry holds, because a line break in `change` or `verification` reads as a space.
