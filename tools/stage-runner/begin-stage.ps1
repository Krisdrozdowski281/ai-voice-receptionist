$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

try {
    $root = Get-StageRepositoryRoot
    $task = Get-StageTask
    $statePath = Get-StageStatePath
    $stateDir = Split-Path -Parent $statePath
    if (Test-Path -LiteralPath $statePath) {
        $existing = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
        if ($existing.taskHash -eq $task.Hash) {
            Write-Host 'This task already has a baseline snapshot; keeping it unchanged.'
            exit 0
        }
        throw 'A different stage snapshot is still active. Complete or manually resolve that stage before starting another.'
    }

    $branch = Invoke-StageGit -GitArgs @('branch', '--show-current')
    if ($branch -ne 'main') { throw "Stage must start on main; current branch is '$branch'." }

    $before = Get-StageWorktreeSnapshot
    $stagedPaths = @($before.Keys | Where-Object { $before[$_].Status[0] -ne ' ' -and $before[$_].Status[0] -ne '?' })
    if ($stagedPaths.Count) {
        throw "Pre-existing staged changes must be committed or unstaged before this task: $($stagedPaths -join ', ')"
    }
    foreach ($file in $task.Files) {
        if ($before.ContainsKey($file)) {
            throw "A file in the assigned scope already has local changes: $file. Resolve that work before starting this task."
        }
    }

    New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
    $state = [pscustomobject]@{
        repositoryRoot = $root
        taskHash = $task.Hash
        stage = $task.Stage
        scope = $task.Files
        baseline = $before
        startedAt = [DateTimeOffset]::Now.ToString('o')
    }
    $json = $state | ConvertTo-Json -Depth 8
    [System.IO.File]::WriteAllText($statePath, $json, [System.Text.UTF8Encoding]::new($false))
    Write-Host "Stage baseline saved for: $($task.Stage)"
    Write-Host 'Allowed paths:'
    $task.Files | ForEach-Object { Write-Host "  $_" }
    Write-Host 'Acceptance checks:'
    $task.AcceptanceCommands | ForEach-Object { Write-Host "  $_" }
    Write-Host 'Qwen can now begin the task in CURRENT_TASK.md.'
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
