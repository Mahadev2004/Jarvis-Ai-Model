# Register this project's local MCP server with a compatible AI agent.
# Usage (PowerShell): .\install-mark-bridge.ps1 -Agent Claude
#                     .\install-mark-bridge.ps1 -Agent Codex
param(
  [ValidateSet('Claude','Codex')]
  [string]$Agent = 'Claude'
)
$ErrorActionPreference = 'Stop'
$serverPath = Join-Path $PSScriptRoot 'mark_science_mcp.py'
if (-not (Test-Path -LiteralPath $serverPath)) { throw 'Could not find mark_science_mcp.py.' }

$pyLauncher = Get-Command py -ErrorAction SilentlyContinue
$python = Get-Command python -ErrorAction SilentlyContinue
if ($pyLauncher) {
  $pythonExe = $pyLauncher.Source
  $pythonArgs = @('-3')
} elseif ($python) {
  $pythonExe = $python.Source
  $pythonArgs = @()
} else {
  throw 'Python 3.10+ was not found on PATH. Install Python first.'
}

# A process-level MCP integration only makes sense when the AI agent can
# launch subprocesses on the SAME Windows computer as the local lab.
if ($Agent -eq 'Claude') {
  $agentCmd = Get-Command claude -ErrorAction SilentlyContinue
  if (-not $agentCmd) { throw 'Claude Code CLI was not found. Install it, or follow the manual MCP setup in README.md.' }
  Write-Host 'Registering for Claude Code (user scope)...'
  & $agentCmd.Source mcp add --transport stdio --scope user mark-science-lab -- $pythonExe @pythonArgs $serverPath
  if ($LASTEXITCODE -ne 0) { throw 'Claude MCP registration failed.' }
  & $agentCmd.Source mcp list
} else {
  $agentCmd = Get-Command codex -ErrorAction SilentlyContinue
  if (-not $agentCmd) { throw 'Codex CLI was not found. Install it, or follow manual MCP setup in README.md.' }
  Write-Host 'Registering for Codex (user scope)...'
  & $agentCmd.Source mcp add mark-science-lab -- $pythonExe @pythonArgs $serverPath
  if ($LASTEXITCODE -ne 0) { throw 'Codex MCP registration failed.' }
  & $agentCmd.Source mcp list
}
Write-Host ''
Write-Host 'Registered the MARK Science Lab MCP adapter.'
Write-Host 'Now run run.bat, open the science dashboard, and restart your AI-agent session.'
Write-Host 'Try: "Check Science Lab status, switch to astronomy, set starMass to 1.3, then report the measurements."'
