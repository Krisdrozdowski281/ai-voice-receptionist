# Cline to Codex stage handoff

This removes the manual prompt relay. Codex writes the bounded task to `CURRENT_TASK.md`; Cline/Qwen reads it and uses two small PowerShell scripts to start and finish the task. The existing Cline VS Code extension and Ollama model stay in use; no second Qwen runtime is installed.

## How it runs

1. Cline reads `CURRENT_TASK.md` first, then `BUILD_PLAN.md`.
2. Before editing, Cline runs `tools\stage-runner\begin-stage.ps1`. This saves a local snapshot of the exact task scope and all existing worktree changes.
3. Qwen implements only the listed files and performs the task checks.
4. Once, after it is done, Cline runs `tools\stage-runner\complete-stage.ps1`.
5. That script reruns the task's allow-listed acceptance checks and starts Codex CLI in non-interactive, read-only review mode. If Codex accepts, the script updates the two handoff documents, verifies the change scope, branch, upstream and GitHub remote, commits only the task files and handoff documents, pushes `main`, and confirms the remote SHA.

Any failed check, Codex rejection, malformed review result, out-of-scope edit, pre-existing change to a scoped file, existing staged work, or remote drift stops before commit/push. Existing unrelated unstaged/untracked changes are snapshotted, preserved, and excluded. Nothing force-pushes.

## Task authoring requirement

Each active task needs an exact scope section in `CURRENT_TASK.md`:

```markdown
## Files in scope
- `app/example.py`
- `tests/test_example.py`
```

Keep one repository-relative path per bullet. Do not assign the next task until the prior closeout is complete.

Each task also needs an exact `## Acceptance checks` list. For now the controller safely accepts `git diff --check` and Python `unittest` or `compileall` commands through the project virtualenv, for example:

```markdown
## Acceptance checks
- `.venv\Scripts\python.exe -m unittest discover -s tests -v`
- `.venv\Scripts\python.exe -m compileall -q app tests`
- `git diff --check`
```

## Requirements

- Windows PowerShell, Git, the project `.venv`, and authenticated Codex CLI (`codex login status`).
- The regular Qwen/Cline VS Code setup. The scripts do not launch a Cline task; Cline follows the project rule and invokes the scripts inside its assigned task.
- `CURRENT_TASK.md` must contain an active task. The current file says no task is assigned, so the runner will correctly refuse to start until Codex writes the next task.

Start and finish commands for Cline:

```powershell
& .\tools\stage-runner\begin-stage.ps1
& .\tools\stage-runner\complete-stage.ps1
```
