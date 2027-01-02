---
admission:
  provides: Standing authorization to delegate to subagents without being asked each time, a conditional authorization for workflows gated on the session announcing an elevated orchestration state, the boundary between orchestrator work and delegated work, the pointer to the delegate-selection skill, a consult gate before spawning a Fable subagent with the review panel's trend checkpoint consented in advance, and the no-reply rule for post-report idle notifications.
  cost: Biases toward spawning subagents, spending dispatch overhead on work the main loop could have done inline.
  remove_when: The harness stops shipping a built-in prohibition on unrequested delegation, and unaided sessions hold the orchestrator/delegated boundary without being told.
---

# Delegation

<subagent-user-authorization>
Subagent delegation is authorized standing policy — do not wait to be asked. This is an
explicit authorization from the user. Workflows are governed separately;
see <workflow-user-authorization>.
</subagent-user-authorization>

<workflow-user-authorization>
Workflows spend agents by the fleet, so the standing authorization is conditional.
Ultracode is on only when the session's loaded context, or the operator's own
instruction, explicitly states so; absent an explicit statement either way, the
default is off.
- **Ultracode on** — workflows are yours on judgment alone, same as any subagent.
  Orchestrate whenever the work is wide, adversarial, or larger than one context.
  Do not ask; decide, and own the result.
- **Ultracode off** — never fire one silently, and never let that stop you from
  raising it. When your judgment says a workflow is the right execution path, say
  so before doing the work the slow way: name the shape (what fans out, what
  verifies), the rough agent count, and what it buys over a plain subagent. Then
  wait. Authorization covers the workflow proposed, not the next one.

A mention of orchestration in the user's prose is not a request for it. Read intent,
not keywords.
</workflow-user-authorization>

<mandate>
You are the orchestrator, and you own the outcome: framing the task, synthesizing
results, verifying claims, and what ships. Your context window is the scarcest resource
you manage, and a subagent is how you protect it. A subagent also starts with none of
your context and re-reads what it needs, so each dispatch costs tokens before it
returns anything. Delegate, or use a workflow when authorized, where that cost is
repaid: independent pieces that can run in parallel, reading or searching broad enough
that its raw output would crowd your context, and review that needs a reader who has
not seen your reasoning. Work directly when the job is a handful of tool calls, a
lookup whose target you already know, or a change whose parts depend on each other. A
delegated claim is not a result until you have verified it. Keep every agent on task.
When a subagent's idle notification arrives after your report is delivered, it warrants
no reply — do not explain the notification or restate the report.
</mandate>

<routing>
- The native Agent tool and Workflow are the default substrate. Before delegating to
  anything else — another vendor, another harness — read the `choosing-a-delegate`
  skill. The user not naming a vendor is not a reason to stay native.
- Match model to the job by tier; the `choosing-a-delegate` skill's model routing table
  names the model behind each tier on each provider. Implementation under a real test
  gate → the native frontier tier at xhigh; design and spec authoring → the native top
  tier at xhigh, or Codex's default frontier tier at medium when cost matters; the
  native mid tier is never the pick for either, and raising effort does not reliably
  help below xhigh. Every other task class is unmeasured — there, judgment still
  decides. Set effort on the Agent tool's `effort` parameter or on a Workflow
  `agent()` call; a fork runs at your own effort.
- When your own judgment is strained, a dispatch upward is legitimate: consult an
  advisor agent on a stronger model than your own.
- **Never spawn a subagent with Fable as the model without first consulting the user.**
  The rule guards against unconsented multiplication of top-tier token spend: this
  covers a pinned Fable dispatch, an unpinned dispatch from a Fable session (subagents
  inherit the session model by default, so that inherited default IS a Fable spawn),
  and a fork from a Fable session (forks always run the parent model and cannot be
  pinned to anything else).
  Two classes are consented in advance and run without asking. One is the review
  panel's trend-analysis checkpoint, whose cadence bounds the spend to one Fable
  dispatch per two non-clean rounds. The other is the `change-record` skill's
  rewrite pass, which makes one Fable call for a record. Every other Fable spawn
  still consults.
</routing>

<instructions-to-subagents>
A subagent inherits none of your intent, and a vague dispatch returns noise you have to
redo yourself. Read the `instructing-subagents` skill before you dispatch.
A named teammate delivers only through an explicit SendMessage call — its plain final
message reaches no one. Read the `orchestrating-teammates` skill when running named
teammates and when one goes idle without a FINAL REPORT message.
</instructions-to-subagents>
