# Mark LVI Anatomy Connector

Adds an `anatomy_connect` plugin to Mark. It delegates technical-figure creation to Claude Code using the MIT-licensed Anatomy Agent Skill from `wheresryan22/anatomy`.

## What it does

- `doctor` — checks Node, Claude Code, Anatomy skill, Chrome/Edge, and the output directory.
- `install_skill` — asks for Mark HUD confirmation, then clones/updates Anatomy into `~/.claude/skills/anatomy`.
- `generate` — starts a background Claude Code/Anatomy build. Mark remains responsive.
- `status` — reads the durable job record.
- `verify` — uses Anatomy's own `scripts/capture.mjs` to capture the generated HTML/SVG in headless Chrome.
- `open` — opens the generated page in the system browser.
- `list_projects` — lists recent Anatomy projects.

Anatomy output is stored under the existing shared Mark workspace when one can be found; otherwise under `~/Documents/MarkAnatomy/anatomy_projects`.

## Requirements

- Mark LVI plugin system
- Claude Code authenticated and on PATH
- Node.js 20.10+ for Anatomy builds
- Git for the built-in skill installer
- Chrome, Chromium, or Edge for verification

The current `skills` CLI may require a newer Node release than Anatomy itself, so this connector installs Anatomy with `git clone` instead of requiring `npx skills add`.

## Install

Close Mark. From PowerShell, after extracting this ZIP:

```powershell
$MarkRepo = "%USERPROFILE%\Mark-LV"
$Python = "$MarkRepo\.venv-mark\Scripts\python.exe"
$Pack = "<EXTRACTED-FOLDER>\mark-lvi-anatomy-pack"

& $Python "$Pack\install_pack.py" --repo $MarkRepo
& $Python "$Pack\install_pack.py" --repo $MarkRepo --apply
& $Python "$Pack\validate_pack.py" --repo $MarkRepo
```

Enable `anatomy_connect` in Mark and reconnect/restart the session.

## First use

1. `Use anatomy_connect doctor.`
2. If the skill is missing: `Use anatomy_connect install_skill.` Confirm on the HUD.
3. Generate: `Use anatomy_connect to create a Figure project called token-bucket explaining how a token bucket rate limiter works, as interactive light-theme HTML.`
4. Ask for status using the same project name.
5. Verify, then open the output.

## Boundaries

This creates explanatory technical figures, not manufacturing CAD. Use Spatial Engineer for dimensions/assemblies/manufacturing geometry. Generation uses your Claude Code account and can consume Claude usage. The connector does not publish or push generated work.
