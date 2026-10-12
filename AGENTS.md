# Project instructions for coding agents

Work only in this existing UK Trades AI Voice Receptionist checkout. Do not restart, rename, redesign, or create a parallel project.

## Source of truth

- At the start of a run, check `git status`, recent commits, and the top of `CURRENT_TASK.md`. Use `ARCHITECTURE.md` as the binding contract, `BUILD_PLAN.md` for stage order, and relevant `HANDOVER.md` sections for business context. Do not reread unrelated historical records for every edit.
- Preserve existing contracts, stage order, phase gates, and first-pilot scope. Do not infer approval or production readiness from a mock passing.
- Preserve all pre-existing uncommitted work. RAG is opt-in; do not scan or index this project unless expressly requested or clearly needed.

## Work and verification

- Continue through approved, bounded tasks without asking about routine coding decisions. Inspect the relevant implementation, make the smallest coherent change, add regression and failure-path tests, run the task's documented checks, and fix in-scope failures.
- Codex and Claude are the only active orchestrators and task implementers; Qwen, DeepSeek and other agents are out of the project (the original plan was authored by DeepSeek 4.1). One agent edits at a time. Either may select and implement the next bounded, offline task already within the approved stage when `CURRENT_TASK.md` has no active assignment. Record scope and checks before editing, then continue after acceptance. Never manufacture an owner approval or cross a phase gate.
- Keep secrets and business actions server-side. No paid provider run, real phone call, production migration, deployment, billing, or public release without explicit approval. Do not enable pricing or automated booking for the first pilot.
- Treat transcript fragments as advisory unless an approved trusted caller-turn source is established. Do not claim a live provider bridge is complete based on fakes or documentation alone.
- The old `tools/stage-runner` handoff is not the default for Codex-direct work. Preserve its files as history; do not invoke it unless the user specifically requests that workflow.

## Approvals and Git handoff

- Draft concrete safety/customer wording and a backend-owned routing recommendation yourself, using current authoritative sources where needed. Present one reviewable proposal; do not ask the owner to invent the text. Ask for owner approval before enabling safety wording on real calls. Ask separately only for material architecture/product decisions, explicit phase gates, credentials or paid/live actions, irreversible external effects, or an action denied by effective policy. If one path is blocked, record it once and continue independent approved work.
- After each significant finished checkpoint or completed stage, review the actual diff and required check results; commit and push only in-scope files to the existing GitHub branch. Verify branch, remote, and upstream first. Never force-push, overwrite remote work, or include unrelated changes.
- Keep `CURRENT_TASK.md` and handoff records accurate when the workflow requires updates. Report changed files, exact commands/results, commit and push outcome, remaining unverified work, and the specific reason for any pause. Do not call a queued, mocked, or partially accepted stage complete.
