# MARK Science Lab v0.3

**Interactive local science dashboard + Gemini function-calling adapters for existing MARK agents (plus MCP support).**

Four functioning science-exploration modules (physics, DNA, astronomy, quantum), live visualizations and measurements, an experiment notebook with SQLite persistence, JSON export, and an MCP stdio server for AI agents running on the **same computer**. The package includes the original v0.1 functionality and the new v0.2 integration. No npm, pip installation, online services, or paid API keys are required to **run** this lab or its MCP server.

> **Research caveat:** These are simplified educational numerical simulations, not validated laboratory instruments or experimentally verified research models. Visual similarity is not scientific validation. See Scientific integrity below.

## NEW in v0.3 — Gemini-powered MARK / existing Virtual Lab plugin

You do **not** need to install another AI agent. First run `py -3 detect_mark_plugin.py` to inspect the local lab connection, optionally adding `--mark-dir "C:\path\to\MARK"` to identify possible existing plugin files. Ask MARK to report its actual registered tool IDs; don't rely on a claimed plugin name alone.

If the lab is not registered, integrate `mark_science_gemini.py` (Python) or `mark_science_gemini.mjs` (Node.js) into MARK's **current** Gemini tool registry and dispatch loop. **Neither file changes MARK automatically.** The lab also exposes a read-only `GET /api/mark/catalog` endpoint for local capability discovery.

See [GEMINI-INTEGRATION.md](GEMINI-INTEGRATION.md) for detailed checking, integration snippets, and an end-to-end test. The existing v0.2 MCP tools and all four simulation modules remain available.

## Quick start on Windows

1. Extract the ZIP to a permanent writable folder, such as `Documents\mark-science-lab`.
2. Install Python **3.10 or later** if necessary; make sure `py` or `python` works in PowerShell.
3. Double-click `run.bat` and keep its window open. It starts the local service and attempts to open the dashboard. Otherwise navigate to `http://127.0.0.1:8765`.
4. **Keep the web dashboard tab open** while MARK sends commands. The dashboard runs the simulations and acknowledges commands.
5. For an MCP-capable local MARK agent using Claude Code or Codex CLI, open a *second* PowerShell window in the extracted project folder and run one of:

   ```powershell
   # If MARK runs through Claude Code:
   .\install-mark-bridge.ps1 -Agent Claude

   # Or, if MARK runs through Codex CLI:
   .\install-mark-bridge.ps1 -Agent Codex
   ```

   Restart the relevant AI agent session. To test, ask:

   > Check the live Science Lab, open Astronomy, set the central star mass to 1.3 solar masses, pause, and explain the measurements. Then save the experiment.

   The installer **registers an MCP tool server in the selected compatible agent**, not directly into an unknown custom MARK installation. If your MARK is a custom program, follow [MARK-INTEGRATION.md](MARK-INTEGRATION.md) for manual MCP/HTTP wiring. It does not change or install MARK itself.

If a PowerShell execution policy blocks the local installer, see the session-only workaround in `MARK-INTEGRATION.md`.

Alternative PowerShell launch:

```powershell
py -3 server.py --open-browser
```

Linux/macOS:

```bash
./run.sh
```

## Science laboratories

| Lab | Interactive model | Measurements | Solver / technique |
|---|---|---|---|
| Physics | Two-link double pendulum; adjustable gravity, lengths, masses and angles | Angular time series, energy drift, trail | Fourth-order Runge–Kutta |
| DNA Studio | Mouse-rotatable B-DNA-inspired double helix, editable sequence, pitch and rise | Base composition, GC%, height and helix turns | Schematic geometry / complementary base pairing |
| Astronomy | Sun + Mercury, Venus, Earth and Mars with stellar mass, eccentricity and time controls | Planet distances, orbital traces and energy drift | Simplified Newtonian five-body model, leapfrog |
| Quantum | Rotatable Bloch sphere, H/X/Y/Z/S/T gates, measurement shots | Complex state, probabilities and sampled counts | Ideal single-qubit state-vector simulator |

The 3D displays use projected Canvas geometry rather than a hardware-accelerated 3D engine, allowing this prototype to run without external assets.

### Dashboard controls

- Choose a lab at the top or in the sidebar. Change parameters with sliders or number inputs.
- Play/pause and reset a simulation. Rotate/zoom the DNA, astronomy and quantum visuals by dragging/scrolling.
- Save runs to `data/experiments.sqlite3`; open **Saved experiments** to load or delete them. Loaded runs **restore parameters** and restart the model; they do not rewind the numerical solver.
- Export JSON including parameters, metrics, observations and model assumptions.
- The built-in MARK command drawer supports a small rule-based vocabulary, e.g. `open astronomy`, `set gravity to 8.5`, `pause`, `save experiment`, `apply H` (from Quantum), and `help`.

## v0.2: Agent integration

MARK can operate the lab through a restricted **MCP server** (`mark_science_mcp.py`) that exposes tools for:

- Reading connected browser status, numerical measurements, parameter ranges, and stored runs.
- Selecting a lab, adjusting permitted parameters, changing an illustrative DNA sequence.
- Playing/pausing/resetting simulations; applying ideal single-qubit gates and sampling quantum states.
- Saving and retrieving an experiment snapshot with a real SQLite run ID.

The MCP adapter sends structured actions through the local HTTP API. The browser applies them and returns an **acknowledgement**, updated state and actual sampled counts/saved run (where applicable). The adapter does not confuse *queued* with *applied*. If no dashboard is connected, commands are rejected rather than executed without visualization. If the browser does not acknowledge a queued action, the tool reports **unconfirmed**, not success.

**An actual local MARK connection is established only after you configure your installed agent.** The available project archive cannot inspect or alter the private MARK installation on your laptop. The integration is prepared and tested with a simulated dashboard client; a full visual browser test could not be performed in the development environment.

### MCP tool names

`lab_status`, `lab_select`, `lab_set_parameter`, `lab_set_dna_sequence`, `lab_playback`, `lab_quantum_gate`, `lab_quantum_measure`, `lab_save_experiment`, `lab_list_experiments`, `lab_get_experiment`.

See **[MARK-INTEGRATION.md](MARK-INTEGRATION.md)** for the one-command setup, tool descriptions, manual MCP configuration for custom agents, PowerShell examples, and n8n integration notes.

### Local HTTP endpoints

| Method | Path | Function |
|---|---|---|
| `GET` | `/api/health` | Server status / build version |
| `GET` | `/api/mark/status` | Live browser connection, current module/metrics/parameters |
| `POST` | `/api/mark/execute` | Submit validated structured intent; requires browser; returns accepted event ID |
| `GET` | `/api/mark/result?event_id=N` | Read queued/applied/failed/unconfirmed status and current state |
| `POST` | `/api/mark/state` | Browser heartbeat and telemetry (internal browser endpoint) |
| `GET` | `/api/mark/events?after=N&client_id=ID` | Read target-specific browser queue (internal) |
| `POST` | `/api/mark/ack` | Browser action acknowledgement (internal) |
| `GET` | `/api/runs?limit=40` | List stored experiments |
| `GET` | `/api/runs/N` | Read one saved run |
| `POST` | `/api/runs` | Store experiment snapshot |
| `DELETE` | `/api/runs/N` | Delete saved run |
| `POST` | `/api/mark/command` | Legacy rule-based natural-language intent parsing (does not dispatch) |
| `POST` | `/api/mark/dispatch` | Legacy queue, returns **accepted**, not confirmed applied |

Structured example:

```powershell
$body = @{ intent = @{ action = 'select_module'; module = 'quantum' } } | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8765/api/mark/execute' -ContentType 'application/json' -Body $body
```

To check actual execution, poll `/api/mark/result?event_id=N`, or use the MCP adapter, which handles the acknowledgement automatically.

### Security and constraints

By default the service binds only to **127.0.0.1**, has no public exposure, requires JSON for mutations, checks browser write origins, and strictly whitelists structured commands. **No shell commands, GitHub writes, arbitrary Python/JavaScript, filesystem operations, or generated biology experiments can be executed by the MCP science tools.** This is deliberate: broader capabilities must have separate permission checks.

Do not expose the HTTP server to the public internet. There is an experimental `--allow-lan` option in the backend, but it is **unauthenticated** and must not be used on untrusted networks. Additional authentication, HTTPS, origin and host restrictions, and user permissions are needed for remote access. The MCP adapter itself allows only loopback HTTP targets.

For n8n running directly on Windows, an HTTP Request node can reach `http://127.0.0.1:8765`; Docker n8n cannot use `127.0.0.1` to reach the host because that address refers to its own container. See integration guide for network considerations.

Multiple open browser tabs can have different simulations. Structured actions target the most recently active browser heartbeat; to avoid ambiguity, keep one dashboard tab open while MARK is controlling it.

## Project structure

```text
mark-science-lab/
├── README.md                  Installation and technical overview
├── MARK-INTEGRATION.md        MARK / MCP / HTTP / n8n connection guide
├── GEMINI-INTEGRATION.md      Gemini plugin detection and direct adapter guide
├── detect_mark_plugin.py      Read-only plugin reference and lab status scanner
├── mark_science_gemini.py     Python Gemini declaration / tool dispatcher
├── mark_science_gemini.mjs    Node Gemini declaration / tool dispatcher
├── install-mark-bridge.ps1    Agent registration helper for Windows
├── run.bat                    Windows app launcher
├── run.sh                     Linux/macOS launcher
├── server.py                  Local static web server, SQLite and HTTP API
├── bridge_state.py            Action whitelist, browser status and receipts
├── command_parser.py          Legacy safe rule-based command parser
├── mark_science_mcp.py        Local stdio MCP server for agents
├── mark_bridge_client.py     Legacy command-line dispatch helper
├── package.json               Optional Node test runner
├── web/                       Browser dashboard, scientific solvers and Canvas UI
├── tests/                     Backend, bridge, HTTP, MCP and solver tests
└── data/                      Local database (excluded from ZIP)
```

## Run tests (optional)

Python 3.10+ (required for the app):

```bash
python -m unittest discover -s tests -v
```

Node 20+ (required **only** for JavaScript tests):

```bash
npm test
```

## Scientific integrity

The physics model assumes ideal rigid rods and point masses. Astronomy uses approximate initial conditions and **not** calibrated ephemerides. DNA geometry is schematic: the tool does not model atoms, molecular forces, DNA stability or biological function. Quantum calculations use an ideal pure single qubit without hardware noise. Simulated measurements are not observations of physical apparatus. Treat these labs as educational research explorations until each domain engine is independently validated for its intended use.

For rigorous simulations, future versions can integrate domain tools such as SciPy, Astropy, REBOUND, Mol*, OpenMM, QuTiP and Qiskit, with measured input data, numerical convergence checks, provenance and documented units.

## Licensing

This project is provided for development and customization. No open-source license is granted by the package. Choose a license before publishing a public repository.
