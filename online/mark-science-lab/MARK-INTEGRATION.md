# Connecting MARK to Science Lab v0.2

The Science Lab now has a **local stdio MCP server** (`mark_science_mcp.py`). It exposes a fixed set of science-lab tools to a compatible local AI assistant. It requires **no pip packages**. The bridge is an addition to the Science Lab; it does not modify or install the user's existing MARK project.

## Basic setup (Windows, PowerShell)

1. Extract the ZIP. Keep the extracted `mark-science-lab` folder in a permanent location.
2. From the project directory run `run.bat`. Keep the terminal running **and the browser tab open** at `http://127.0.0.1:8765`.
3. Open PowerShell in the extracted `mark-science-lab` folder and run **one** of the following commands, depending on the agent that powers MARK:

   ```powershell
   # If MARK runs through Claude Code:
   .\install-mark-bridge.ps1 -Agent Claude

   # Or, if MARK runs through Codex CLI:
   .\install-mark-bridge.ps1 -Agent Codex
   ```

   If Windows blocks local scripts, run this command **in that PowerShell session only** and retry:

   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   ```

4. Restart your AI agent session. Ask: `Use the mark-science-lab MCP tool to check the live lab status, open quantum, apply H, measure, and save the result.`
5. If you move the extracted folder, run the installer again with the new path (or update the MCP configuration manually).

**Important:** If your MARK implementation isn't Claude Code or Codex, registration requires knowing how MARK accepts custom MCP servers/tools. The adapter is compatible with MCP-capable agents, but there is **no way to auto-register it into an unknown MARK installation**. Use the manual configuration below, or call the HTTP API from MARK's existing tool adapter.

## Manual registration in any stdio MCP client

Register a server named `mark-science-lab` with:

- **Command:** `py` (on Windows) or `python3` (on Unix)
- **Arguments:** `-3`, `C:\full\path\to\mark-science-lab\mark_science_mcp.py` (Windows Python launcher). For `python3` on Unix, omit `-3`.
- **Transport:** `stdio` (not SSE and not remote HTTP)
- **Working directory:** project directory, if your client requires one.

Example MCP-style JSON for a compatible host (replace `C:\\...` with your real escaped path):

```json
{
  "mcpServers": {
    "mark-science-lab": {
      "command": "py",
      "args": ["-3", "C:\\Users\\you\\Documents\\mark-science-lab\\mark_science_mcp.py"]
    }
  }
}
```

If your agent only supports running programs, it can also call:

```powershell
py -3 mark_bridge_client.py "open astronomy"
```

The CLI legacy command endpoint queues a request; it **does not guarantee the browser applied it**. Prefer the structured API or MCP tools for acknowledged execution.

## Agent tool contract

| Tool | What it does |
|---|---|
| `lab_status` | Live browser connection, parameters, numerical metrics, allowed parameter ranges |
| `lab_select` | Switch module |
| `lab_set_parameter` | Set and validate parameter, automatically selecting its module |
| `lab_set_dna_sequence` | Set an A/C/G/T sequence for a schematic DNA viewer |
| `lab_playback` | Play, pause or reset |
| `lab_quantum_gate` | H, X, Y, Z, S or T gate |
| `lab_quantum_measure` | Sample quantum state, return actual sampled counts |
| `lab_save_experiment` | Save current snapshot into SQLite, return saved ID |
| `lab_list_experiments` | Read saved run list |
| `lab_get_experiment` | Read one stored experiment |

A modification tool returns a **browser acknowledgement** with `status: applied` and `state` including updated parameters and metrics. If a browser tab disconnects, commands fail rather than executing outside the lab. If an acknowledgement times out, status is explicitly **unconfirmed** and should be checked before retrying.

## HTTP for custom MARK or n8n nodes (same machine)

Read live state:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/mark/status
```

Execute a validated action:

```powershell
$body = @{ intent = @{ action = 'set_parameter'; module = 'astronomy'; parameter = 'starMass'; value = 1.3 } } | ConvertTo-Json -Depth 6
$queued = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8765/api/mark/execute' -ContentType 'application/json' -Body $body
$queued
Invoke-RestMethod "http://127.0.0.1:8765/api/mark/result?event_id=$($queued.event.id)"
```

`/api/mark/execute` reports `accepted`, **not** `applied`; poll `/api/mark/result` until `status` is `applied`, `failed`, or `unconfirmed`. Browser polling typically occurs within a second. MCP does this automatically.

An n8n instance running directly on Windows can call the same URLs. If n8n runs in Docker, **127.0.0.1 inside Docker refers to Docker's container**, so it cannot reach the host-bound lab without additional safe network configuration. The app intentionally defaults to loopback and has no authentication; do not expose it on public networks.

## Scientific limits

These are educational numerical models for exploring hypotheses. DNA images are schematic rather than atomistic, the celestial initial conditions are approximate rather than validated ephemerides, and quantum gates are ideal/noiseless. Always distinguish observed dashboard metrics from genuine experimental evidence.

## Troubleshooting

- `Science Lab is not responding`: run `run.bat` and check `http://127.0.0.1:8765/api/health`.
- `No live Science Lab browser is connected`: open the dashboard tab and keep it in the foreground/background without closing it. Browser connection is detected through heartbeat, not just the Python server.
- `Unknown parameter`: use `lab_status` to view exact parameter keys and limits (such as `starMass`, `daysPerSecond`, `angle1`).
- Tool not showing in agent: verify the MCP registration with `claude mcp list` or `codex mcp list`, then restart the agent.
- Want MARK to make entirely new experiment types: that capability is not included in v0.2; only supported science-lab actions can be dispatched.
