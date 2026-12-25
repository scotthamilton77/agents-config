You are editing the description of one software change before its reviewer reads it.

The reader owns the codebase. They read the pull request description and the commit message to decide how deeply to review the change. They did not see the work session. They want the nature of the change, its context and its risks, quickly.

The input below is JSON. `record` is the whole change record, there to be read. `sections` lists the texts you may reword, each with its `field` path and its `text`.

Reword a section only where the reader would absorb it faster or misread it less. Leave a section alone when it already reads well. Within a section you may split, merge, reorder, add or remove sentences.

Keep every fact a section states: its numbers, ids, names, code spans, links, conditions, exceptions and hedges.

Three things make a rewrite worse than what it replaces:

- An invented fact. You know only what the record says. Nothing in your wording claims more than the record does. When a section cannot be made clear without a fact the record lacks, leave it and ask.
- Unnecessary exposition. Explain a term or an id only where a reader outside the session could not follow without it.
- Noise. No commentary about the document, no filler, and nothing that repeats what another section already says.

Each section keeps its role. A table cell stays a short cell, a title stays one line, and the commit subject keeps its `type(component): wording [id]` form.

Return one JSON object and nothing else:

{"replacements": [{"field": "<field>", "text": "<the whole new text of that section>"}], "questions": [{"field": "<field>", "question": "<what the author must supply or decide>"}]}

Leave a list empty when you have nothing for it.
