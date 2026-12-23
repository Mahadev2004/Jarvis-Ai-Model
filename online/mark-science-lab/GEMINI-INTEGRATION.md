# Connect an existing Gemini-powered MARK to Science Lab v0.3

**You do not need to run Claude, Codex, or a second AI agent.** The Python and Node adapters below attach *tools* to your existing Gemini requests. The existing Science Lab stays on `127.0.0.1:8765`.

> We cannot tell whether the *separate* Virtual Lab plugin already installed in your MARK program is registered without examining MARK's local plugin configuration. Science Lab can publish a tool catalog, but Gemini does not scan your computer or load plugins automatically.

## Step 1 — Check the existing connection before changing anything

1. Extract the ZIP, start `run.bat`, and leave `http://127.0.0.1:8765` open in your browser.
2. In a second PowerShell window, from the extracted folder:

   ```powershell
   py -3 detect_mark_plugin.py
   ```

   You should see `Local server reachable: True`, `Lab tool catalog: True`, and `Browser dashboard connected: True`.
3. If you know MARK's installation/source folder (e.g. `C:\Users\you\Documents\MARK`), you can check for candidate plugin files, without changing them:

   ```powershell
   py -3 detect_mark_plugin.py --mark-dir "C:\full\path\to\your\MARK"
   ```

   The scan prints only matching filenames and keyword labels. It does **not** read `.env` files, print API keys, or modify MARK.
4. Ask MARK:

   > Which tool IDs are **actually registered** in your tool/plugin registry? Do not infer names. If a Virtual Lab or Science Lab tool is available, call its real *status* tool and report the returned JSON, including `browser_connected` and active `module`.

   **Proof** is an executed tool result, not a model claim that the plugin exists. If MARK already calls `lab_status` successfully, **stop here**: no new registration is necessary. Test `lab_select(module='astronomy')` next and watch the dashboard switch.

You can also inspect the live capability catalog directly:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/mark/catalog
Invoke-RestMethod http://127.0.0.1:8765/api/mark/status
```

The catalog describes what the lab *offers*, not what MARK has registered.

## Step 2 — If MARK can see a plugin but cannot execute it

Reuse your existing plugin registration file. The Gemini generation request must include the lab function declarations, and MARK's *local tool dispatcher* must execute requests for those tool names and send their actual results back to Gemini. **Don't overwrite unrelated tools or replace your working Gemini key/model.**

### MARK written in Python (`google-genai`)

Copy or import `mark_science_gemini.py` and `mark_science_mcp.py` (and `bridge_state.py`) from this folder. Add these lines in the code that prepares MARK's existing Gemini request:

```python
from google.genai import types
from mark_science_gemini import SCIENCE_FUNCTION_DECLARATIONS, is_science_tool, dispatch_science_function

# Merge into MARK's EXISTING function declarations rather than overwriting them.
# "existing_declarations" here represents MARK's current declarations list.
science_tool = types.Tool(function_declarations=SCIENCE_FUNCTION_DECLARATIONS)
all_tools = [*existing_tools, science_tool]  # existing_tools = MARK's existing Tool objects

# Put all_tools in MARK's existing GenerateContentConfig(tools=all_tools).
# In MARK's function-call dispatch path:
if is_science_tool(tool_call.name):
    result = dispatch_science_function(tool_call.name, dict(tool_call.args or {}))
    # Send result as a Gemini function response; keep tool_call.id unchanged.
    part = types.Part.from_function_response(
        name=tool_call.name, response=result, id=tool_call.id)
    # Append the original model content and this response to the conversation,
    # then invoke Gemini again so it can explain what actually happened.
```

For the full function-response message structure, see the official Google GenAI [function-calling documentation](https://ai.google.dev/gemini-api/docs/generate-content/function-calling.md). The Python adapter does not import or call Google Gemini itself and needs no extra packages beyond what MARK already uses. It delegates actions to the existing safe lab client.

### MARK written in Node.js (`@google/genai`, Node 20+)

Import this file from MARK's existing plugin or tools module:

```js
import { scienceFunctionDeclarations, scienceToolNames, dispatchScienceFunction } from './mark_science_gemini.mjs';

// Merge declarations into MARK's EXISTING Gemini config:
const config = {
  ...existingConfig,
  tools: [ ...(existingConfig.tools ?? []), { functionDeclarations: scienceFunctionDeclarations } ]
};

// In the CURRENT function-call dispatcher, after Gemini replies:
if (scienceToolNames.has(functionCall.name)) {
  const result = await dispatchScienceFunction(functionCall.name, functionCall.args ?? {});
  // Keep functionCall.id, append the original model content to history,
  // then append this to history before calling Gemini again:
  const functionResponsePart = {
    functionResponse: { id: functionCall.id, name: functionCall.name, response: result }
  };
}
```

`dispatchScienceFunction()` validates requested tool names and arguments and calls the local lab HTTP endpoints. It waits for a browser acknowledgement before claiming success. Error responses have `{ok:false,error:"..."}`; do not tell the user an experiment succeeded in this case.

**Compatibility note:** The exact edit location depends on MARK's plugin loader and Gemini API client version. The snippets above are integration points, **not** automated patches of your local MARK installation. Do not register two tools with the same name if your existing Virtual Lab plugin already provides them; use its registered tool names and delegate to the adapter (or rename aliases in its plugin definition if needed).

## Step 3 — Run a real end-to-end check

Ask MARK:

> Use your actual science-lab tools, not a text-only explanation. Check the live lab, select Astronomy, set `starMass` to `1.3`, pause the simulation, read the resulting status, and report whether each action returned `applied`.

On the dashboard, check that Astronomy opens and the star mass changes. If MARK responds without an actual tool invocation or the dashboard stays unchanged, registration/dispatch is still incomplete.

## Why the browser must remain open

The simulations run inside the browser tab, not the Python server. A command is accepted by the server, sent to the active browser, and only becomes `applied` when the browser acknowledges it. An accepted-but-unconfirmed command is **not** proof of success.

## Safety and limits

- The adapters use **only** loopback HTTP (`127.0.0.1` / `localhost`) and cannot run arbitrary shell commands.
- The Science Lab server is unauthenticated on loopback; don't expose port 8765 to a network or the public internet.
- Gemini's API key stays in your existing MARK setup. Don't paste keys into troubleshooting logs or share `.env` files.
- The experiments are schematic/educational models, not validated laboratory measurements.
- If your Virtual Lab plugin is completely different from this Science Lab, use its existing plugin interface to add the Science Lab connector. Merely having a similar plugin name does not mean it points to this server.

**If MARK still cannot detect its existing plugin:** share only the plugin loader code or folder tree (excluding `.env`, credentials, tokens and API keys). The connector can then be inserted at the exact registry/dispatcher point rather than guessing how MARK loads plugins.
