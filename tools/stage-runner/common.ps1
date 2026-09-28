function Get-StageRepositoryRoot {
    return (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
}

function Invoke-StageGit {
    param([Parameter(Mandatory)][string[]]$GitArgs)
    $output = & git -C (Get-StageRepositoryRoot) @GitArgs 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "git $($GitArgs -join ' ') failed: $($output | Out-String)"
    }
    return (($output | Out-String).Trim())
}

function Get-StageTask {
    $root = Get-StageRepositoryRoot
    $taskPath = Join-Path $root 'CURRENT_TASK.md'
    $text = [System.IO.File]::ReadAllText($taskPath)
    if ($text -match '(?im)^\*\*Status:\*\*.*(?:no active qwen task is assigned|awaiting codex to publish the next bounded task)') {
        throw 'No active Qwen task is assigned in CURRENT_TASK.md; Codex must define one first.'
    }
    if ($text -match '(?im)^## Current objective\s*\r?\n\s*No active Qwen task is assigned') {
        throw 'No active Qwen task is assigned in CURRENT_TASK.md; Codex must define one first.'
    }

    $lines = $text -split "`r?`n"
    $header = [Array]::IndexOf($lines, '## Files in scope')
    if ($header -lt 0) {
        throw 'CURRENT_TASK.md must contain an exact ## Files in scope bullet list.'
    }
    $files = [System.Collections.Generic.List[string]]::new()
    for ($index = $header + 1; $index -lt $lines.Length; $index++) {
        if ($lines[$index] -match '^##\s') { break }
        if ($lines[$index] -match '^\s*[-*]\s+`?([^`]+?)`?\s*$') {
            $file = $Matches[1].Trim().Replace('\', '/')
            if ([System.IO.Path]::IsPathRooted($file) -or $file.Split('/') -contains '..' -or $file.Contains(':')) {
                throw "Unsafe scope path in CURRENT_TASK.md: $file"
            }
            $files.Add($file)
        }
    }
    if ($files.Count -eq 0) { throw 'The ## Files in scope section is empty.' }

    $checksHeader = [Array]::IndexOf($lines, '## Acceptance checks')
    if ($checksHeader -lt 0) { throw 'CURRENT_TASK.md must contain an exact ## Acceptance checks bullet list.' }
    $checks = [System.Collections.Generic.List[string]]::new()
    for ($index = $checksHeader + 1; $index -lt $lines.Length; $index++) {
        if ($lines[$index] -match '^##\s') { break }
        if ($lines[$index] -match '^\s*[-*]\s+`([^`]+)`\s*$') { $checks.Add($Matches[1].Trim()) }
    }
    if ($checks.Count -eq 0) { throw 'The ## Acceptance checks section is empty.' }
    foreach ($check in $checks) {
        $safePythonCommand = $check -match '^\.venv\\Scripts\\python\.exe -m (unittest|compileall) [A-Za-z0-9_. -]+$'
        if ($check -ne 'git diff --check' -and -not $safePythonCommand) {
            throw "Unsupported or unsafe acceptance command in CURRENT_TASK.md: $check"
        }
    }

    $stage = 'bounded backend task'
    if ($text -match '(?im)^\*\*Stage:\*\*\s*(.+)$') { $stage = $Matches[1].Trim() }
    $taskHash = (Get-FileHash -LiteralPath $taskPath -Algorithm SHA256).Hash
    return [pscustomobject]@{
        Text = $text
        Hash = $taskHash
        Stage = $stage
        Files = @($files | Select-Object -Unique)
        AcceptanceCommands = @($checks | Select-Object -Unique)
    }
}

function Get-StageWorktreeSnapshot {
    $root = Get-StageRepositoryRoot
    $statusText = Invoke-StageGit -GitArgs @('status', '--porcelain=v1', '--untracked-files=all')
    $snapshot = @{}
    foreach ($line in ($statusText -split "`r?`n" | Where-Object { $_ })) {
        if ($line.Length -lt 4) { continue }
        $file = $line.Substring(3).Replace('\', '/')
        if ($file.Contains(' -> ')) { throw "Rename state needs manual review before automation: $file" }
        $absolute = Join-Path $root $file
        $hash = '<deleted>'
        if (Test-Path -LiteralPath $absolute -PathType Leaf) {
            $hash = (Get-FileHash -LiteralPath $absolute -Algorithm SHA256).Hash
        }
        $snapshot[$file] = [pscustomobject]@{ Status = $line.Substring(0, 2); Hash = $hash }
    }
    return $snapshot
}

function Get-StageChangedPaths {
    param([Parameter(Mandatory)]$Before, [Parameter(Mandatory)]$After)
    $changed = [System.Collections.Generic.List[string]]::new()
    foreach ($file in $After.Keys) {
        if (-not $Before.ContainsKey($file)) { $changed.Add($file); continue }
        if ($Before[$file].Status -ne $After[$file].Status -or $Before[$file].Hash -ne $After[$file].Hash) {
            $changed.Add($file)
        }
    }
    foreach ($file in $Before.Keys) {
        if (-not $After.ContainsKey($file)) { $changed.Add($file) }
    }
    return @($changed | Select-Object -Unique)
}

function Get-StageStatePath {
    return Join-Path (Get-StageRepositoryRoot) 'tools\stage-runner\.state\baseline.json'
}
