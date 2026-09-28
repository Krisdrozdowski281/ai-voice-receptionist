# Stage handoff and commit policy

- Start every task with `CURRENT_TASK.md`, then `BUILD_PLAN.md`. They define the active task, scope, acceptance checks, and stop point.
- Use `ARCHITECTURE.md` for binding technical constraints and `HANDOVER.md` for supporting project context. Do not substitute those files for the active task and build plan.
- Work only on the current bounded task. When its stop conditions pass, report changed files and exact check results, then stop. Do not select or begin the next task yourself.
- Leave all implementation changes uncommitted for Codex review. Do not commit or push directly from Cline/Qwen.
- Before editing, run `tools\stage-runner\begin-stage.ps1` to record the task's exact file scope and existing worktree state. If it refuses, stop and report its message.
- After the requested changes and checks are complete, run `tools\stage-runner\complete-stage.ps1` once. It runs acceptance checks, invokes Codex CLI for a read-only review, records task closeout, then commits/pushes only if Codex accepts. Do not make further edits after starting the handoff. Report its result and stop.
- Before pushing, verify the repository root, branch/upstream, remote URL, commit contents, and push target. Confirm any remaining worktree changes are intentionally excluded; never include unrelated work in the stage commit.
- Do not force-push, rewrite history, or push to an unexpected branch. If the remote or target is unclear, stop and report the issue.
- If instructions conflict, a required check fails, or the task is ambiguous, stop and report the specific issue instead of expanding scope.
- If a script is unavailable or refuses to run, stop and report the exact message. Do not try to bypass its checks.
