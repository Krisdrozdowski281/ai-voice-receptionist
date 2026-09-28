$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

function Invoke-AcceptanceCheck {
    param([string]$CommandText)
    $python = Join-Path (Get-StageRepositoryRoot) '.venv\Scripts\python.exe'
    $gitCheck = $CommandText -eq 'git diff --check'
    $Label = $CommandText
    Write-Host "`nRunning: $Label"
    if ($gitCheck) {
        $output = & git -C (Get-StageRepositoryRoot) diff --check 2>&1
    }
    else {
        $parts = $CommandText -split '\s+'
        if ($parts[0] -ne '.venv\Scripts\python.exe') { throw "Unsupported acceptance command: $CommandText" }
        $arguments = @($parts | Select-Object -Skip 1)
        if (@($arguments | Where-Object { $_ -notmatch '^[A-Za-z0-9_.-]+$' }).Count) {
            throw "Unsafe token in acceptance command: $CommandText"
        }
        $output = & $python @arguments 2>&1
    }
    $exitCode = $LASTEXITCODE
    $rendered = $output | Out-String
    if ($rendered.Trim()) { Write-Host $rendered.TrimEnd() }
    if ($exitCode -ne 0) { throw "Acceptance check failed: $Label (exit $exitCode)." }
    $evidence = (($output | Select-Object -Last 5) | Out-String).Trim()
    if (-not $evidence) { $evidence = 'passed with no output' }
    return [pscustomobject]@{ command = $Label; result = 'passed'; evidence = $evidence }
}

function Assert-StagePushTarget {
    $branch = Invoke-StageGit -GitArgs @('branch', '--show-current')
    if ($branch -ne 'main') { throw "Expected main before push; found '$branch'." }
    $upstream = Invoke-StageGit -GitArgs @('rev-parse', '--abbrev-ref', '@{upstream}')
    if ($upstream -ne 'origin/main') { throw "Expected upstream origin/main; found '$upstream'." }
    $remote = Invoke-StageGit -GitArgs @('remote', 'get-url', 'origin')
    if ($remote -notmatch '(?i)^https://github\.com/Krisdrozdowski281/ai-voice-receptionist\.git$') {
        throw "Unexpected origin remote; refusing to push: $remote"
    }
    [void](Invoke-StageGit -GitArgs @('fetch', 'origin'))
    $divergence = (Invoke-StageGit -GitArgs @('rev-list', '--left-right', '--count', 'HEAD...origin/main')) -split '\s+'
    if ([int]$divergence[0] -ne 0 -or [int]$divergence[1] -ne 0) {
        throw "main diverged from origin/main (ahead $($divergence[0]), behind $($divergence[1])); refusing to push."
    }
}

try {
    $root = Get-StageRepositoryRoot
    $task = Get-StageTask
    $statePath = Get-StageStatePath
    if (-not (Test-Path -LiteralPath $statePath)) {
        throw 'No begin-stage snapshot exists. Run tools\stage-runner\begin-stage.ps1 before implementation.'
    }
    $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    if ($state.taskHash -ne $task.Hash) {
        throw 'CURRENT_TASK.md changed after the baseline was captured. Stop for Codex review; do not continue this handoff.'
    }

    $before = @{}
    foreach ($property in $state.baseline.PSObject.Properties) { $before[$property.Name] = $property.Value }
    $afterQwen = Get-StageWorktreeSnapshot
    $qwenChanged = Get-StageChangedPaths -Before $before -After $afterQwen
    $outOfScope = @($qwenChanged | Where-Object { $_ -notin $task.Files })
    if ($outOfScope.Count) { throw "Changes outside the assigned Files in scope: $($outOfScope -join ', ')" }
    if (-not $qwenChanged.Count) { throw 'No changes were detected in the assigned files; stopping without Codex review or commit.' }

    $python = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) { throw 'Project virtualenv Python was not found at .venv\Scripts\python.exe.' }
    $checks = @()
    foreach ($check in $task.AcceptanceCommands) {
        $checks += Invoke-AcceptanceCheck -CommandText $check
    }

    $stateDir = Split-Path -Parent $statePath
    $reviewPath = Join-Path $stateDir 'review.json'
    $schemaPath = Join-Path $PSScriptRoot 'review-schema.json'
    $qwenPaths = $qwenChanged -join "`n- "
    $baselinePaths = @($before.Keys | Sort-Object) -join "`n- "
    $checkLines = @()
    foreach ($check in $checks) {
        $evidence = [regex]::Replace([string]$check.evidence, '[\r\n]+', ' ').Trim()
        $checkLines += ('- {0}: {1} - {2}' -f $check.command, $check.result, $evidence)
    }
    $checkText = $checkLines -join "`n"
    $prompt = @"
You are Codex performing the final review of one bounded Qwen implementation task.

Read CURRENT_TASK.md first, BUILD_PLAN.md second, then ARCHITECTURE.md. Review only these task implementation paths:
- $qwenPaths

The following worktree paths existed before this task. Preserve and ignore them; do not stage, edit, or commit them:
- $baselinePaths

Acceptance checks already run by the handoff controller:
$checkText

Inspect the actual diffs and full contents of new files. Check correctness, safety, security, architecture compliance, and task scope. If any material finding exists, return decision=reject, list findings, and do not modify any files.

This is a read-only review. Do not modify any files, do not run tests, and do not commit or push. The controller records completion and performs the commit/push only after checking your result.

Return only a JSON object that matches the required output schema.
"@

    $codexCommand = Get-Command codex -ErrorAction Stop
    Write-Host "`nStarting Codex review for: $($task.Stage)"
    $prompt | & $codexCommand.Source exec -C $root --sandbox read-only --ask-for-approval never --ephemeral --output-schema $schemaPath --output-last-message $reviewPath - 2>&1 | Tee-Object -Variable codexOutput | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "Codex review process failed (exit $LASTEXITCODE)." }
    if (-not (Test-Path -LiteralPath $reviewPath)) { throw 'Codex did not produce the required structured review result.' }
    $review = Get-Content -LiteralPath $reviewPath -Raw | ConvertFrom-Json
    if ($review.decision -ne 'accept' -or $review.findings.Count -gt 0) {
        throw "Codex rejected the task: $($review.summary) $($review.findings | ConvertTo-Json -Depth 5 -Compress)"
    }

    $afterCodex = Get-StageWorktreeSnapshot
    $codexChanged = Get-StageChangedPaths -Before $afterQwen -After $afterCodex
    if ($codexChanged.Count) { throw "Read-only Codex review changed files unexpectedly: $($codexChanged -join ', ')" }
    Assert-StagePushTarget

    $timestamp = [DateTimeOffset]::Now.ToString('yyyy-MM-dd HH:mm zzz')
    $reviewSummary = [regex]::Replace([string]$review.summary, '[\r\n]+', ' ').Trim()
    $taskRecordLines = [System.Collections.Generic.List[string]]::new()
    $taskRecordLines.Add('## Latest automated handoff result')
    $taskRecordLines.Add('')
    $taskRecordLines.Add(('- Completed: {0}' -f $timestamp))
    $taskRecordLines.Add(('- Task: {0}' -f $task.Stage))
    $taskRecordLines.Add(('- Codex review: accepted - {0}' -f $reviewSummary))
    $taskRecordLines.Add('- Changed files:')
    foreach ($file in $qwenChanged) { $taskRecordLines.Add(('  - `{0}`' -f $file)) }
    $taskRecordLines.Add('- Acceptance checks:')
    foreach ($check in $checks) {
        $evidence = [regex]::Replace([string]$check.evidence, '[\r\n]+', ' ').Trim()
        $taskRecordLines.Add(('  - `{0}`: {1} - {2}' -f $check.command, $check.result, $evidence))
    }
    $taskRecordLines.Add('- Next task: not assigned; Codex will define it separately.')
    $taskRecord = $taskRecordLines -join "`r`n"

    $currentTaskPath = Join-Path $root 'CURRENT_TASK.md'
    $currentTaskText = [System.IO.File]::ReadAllText($currentTaskPath)
    $currentTaskText = [regex]::Replace($currentTaskText, '(?m)^\*\*Status:\*\*.*$', '**Status:** Completed and accepted by Codex; awaiting Codex to publish the next bounded task', 1)
    $currentObjective = "## Current objective`r`n`r`nNo active Qwen task is assigned. Codex will define and record the next bounded Stage 2 task in this file.`r`n`r`n"
    $currentTaskText = [regex]::Replace($currentTaskText, '(?ms)^## Current objective\s*\r?\n.*?(?=^## |\z)', $currentObjective, 1)
    $currentTaskText = [regex]::Replace($currentTaskText, '(?m)^## Files in scope$', '## Completed files in scope', 1)
    $currentTaskText = [regex]::Replace($currentTaskText, '(?m)^## Acceptance checks$', '## Completed acceptance checks', 1)
    $currentTaskText = [regex]::Replace($currentTaskText, '(?ms)^## Latest automated handoff result\r?\n.*?(?=^## |\z)', '')
    $currentTaskText = $currentTaskText.TrimEnd() + "`r`n`r`n" + $taskRecord + "`r`n"
    [System.IO.File]::WriteAllText($currentTaskPath, $currentTaskText, [System.Text.UTF8Encoding]::new($false))

    $buildPlanPath = Join-Path $root 'BUILD_PLAN.md'
    $buildPlanText = [System.IO.File]::ReadAllText($buildPlanPath)
    $nextTaskLine = '**Next Qwen task:** none is assigned yet. Codex will define and record the next bounded task in `CURRENT_TASK.md`; Qwen must stop after the active task and not choose work independently.'
    if ($buildPlanText -notmatch '(?m)^\*\*(?:Exact )?Next Qwen task:\*\*') {
        throw 'BUILD_PLAN.md has no recognized Next Qwen task line to close out.'
    }
    $buildPlanText = [regex]::Replace($buildPlanText, '(?m)^\*\*(?:Exact )?Next Qwen task:\*\*.*$', [System.Text.RegularExpressions.MatchEvaluator]{ param($match) $nextTaskLine }, 1)
    $checkNames = @($checks | ForEach-Object { '{0} passed' -f $_.command }) -join '; '
    $buildRecordLines = [System.Collections.Generic.List[string]]::new()
    $buildRecordLines.Add('## Latest automated handoff result')
    $buildRecordLines.Add('')
    $buildRecordLines.Add(('- Completed: {0}' -f $timestamp))
    $buildRecordLines.Add(('- Task: {0}' -f $task.Stage))
    $buildRecordLines.Add(('- Codex review: accepted - {0}' -f $reviewSummary))
    $buildRecordLines.Add(('- Acceptance checks: {0}.' -f $checkNames))
    $buildRecord = $buildRecordLines -join "`r`n"
    $buildPlanText = [regex]::Replace($buildPlanText, '(?ms)^## Latest automated handoff result\r?\n.*?(?=^## |\z)', '')
    $buildPlanText = $buildPlanText.TrimEnd() + "`r`n`r`n" + $buildRecord + "`r`n"
    [System.IO.File]::WriteAllText($buildPlanPath, $buildPlanText, [System.Text.UTF8Encoding]::new($false))

    $afterCodex = Get-StageWorktreeSnapshot
    $allChanged = Get-StageChangedPaths -Before $before -After $afterCodex
    $allowed = @($task.Files) + @('CURRENT_TASK.md', 'BUILD_PLAN.md')
    $unexpected = @($allChanged | Where-Object { $_ -notin $allowed })
    if ($unexpected.Count) { throw "Codex or Qwen changed paths outside the permitted scope: $($unexpected -join ', ')" }
    foreach ($requiredDoc in @('CURRENT_TASK.md', 'BUILD_PLAN.md')) {
        if ($requiredDoc -notin $allChanged) { throw "Codex accepted but did not update $requiredDoc; refusing to commit." }
    }

    Assert-StagePushTarget

    $commitPaths = @($allChanged | Sort-Object -Unique)
    & git -C $root add -- $commitPaths
    if ($LASTEXITCODE -ne 0) { throw 'git add failed.' }
    [void](Invoke-StageGit -GitArgs @('diff', '--cached', '--check'))
    $slug = ($task.Stage.ToLowerInvariant() -replace '[^a-z0-9]+', ' ').Trim() -replace '\s+', '-'
    $message = "feat: complete $slug"
    & git -C $root commit -m $message
    if ($LASTEXITCODE -ne 0) { throw 'git commit failed.' }
    & git -C $root push origin main
    if ($LASTEXITCODE -ne 0) { throw 'git push failed.' }
    [void](Invoke-StageGit -GitArgs @('fetch', 'origin'))
    $localHead = Invoke-StageGit -GitArgs @('rev-parse', 'HEAD')
    $remoteHead = Invoke-StageGit -GitArgs @('rev-parse', 'origin/main')
    if ($localHead -ne $remoteHead) { throw 'Push returned, but origin/main does not match local HEAD.' }

    $finalSnapshot = Get-StageWorktreeSnapshot
    $remaining = Get-StageChangedPaths -Before $before -After $finalSnapshot
    if ($remaining.Count) { throw "Commit pushed, but worktree state differs from the starting baseline: $($remaining -join ', ')" }
    Remove-Item -LiteralPath $statePath -Force
    Write-Host "`nCodex accepted the task: $($review.summary)"
    Write-Host "Pushed $localHead to origin/main. Existing unrelated changes remain untouched."
}
catch {
    Write-Error "Stage handoff stopped: $($_.Exception.Message)"
    exit 1
}
