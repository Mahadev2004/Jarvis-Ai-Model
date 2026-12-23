from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path


def atomic_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def prompt_for(req: dict) -> str:
    output_type = req.get("output_type", "html")
    theme = req.get("theme", "light")
    size = req.get("size", "figure")
    interactive = bool(req.get("interactive", True))
    return f"""Use the installed Anatomy skill to build this technical explainer.

Concept / object to explain:
{req['concept']}

Requirements:
- Anatomy size: {size.upper()}.
- Deliverable: {output_type}.
- Primary theme: {theme}.
- Interactive: {'yes' if interactive else 'no'}.
- Work only inside the current project directory. Do not edit Mark, other projects, Git config, credentials, or user configuration.
- Keep all source needed to reproduce the figure in this directory.
- If the output is standalone HTML, make the main page easy to find (prefer index.html or figure.html).
- Use Anatomy's normal truth-first workflow, detailed parts list, geometry/audit rules, and verification guidance.
- Run the relevant Anatomy checks that are practical for this {size} build. Do not publish anything and do not push to GitHub.
- If a requested fact or physical number is uncertain, label it rather than inventing precision.
- At the end, summarize the files produced and which verification checks actually ran.
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--request", required=True)
    args = ap.parse_args()
    req_path = Path(args.request).resolve()
    req = json.loads(req_path.read_text(encoding="utf-8"))
    project = Path(req["project_dir"]).resolve()
    job = project / "anatomy-job.json"
    claude = shutil.which("claude")
    state = {
        "schema_version": 1,
        "project": req.get("project"),
        "status": "running",
        "started_at": time.time(),
        "finished_at": None,
        "message": "Claude Code is running the Anatomy skill.",
        "result": "",
        "claude_pid": None,
    }
    atomic_json(job, state)
    if not claude:
        state.update(status="failed", finished_at=time.time(), message="Claude Code was not found on PATH.")
        atomic_json(job, state)
        return 2
    prompt = prompt_for(req)
    cmd = [
        claude,
        "-p",
        prompt,
        "--output-format", "json",
        "--max-turns", "30" if req.get("size") == "hero" else "18",
        "--permission-mode", "acceptEdits",
        "--allowedTools", "Read", "Write", "Edit", "Bash(node:*)", "Bash(date:*)",
        "--disallowedTools", "Bash(git push:*)", "Bash(git remote:*)", "Bash(npm publish:*)",
    ]
    out_file = project / "claude-result.json"
    err_file = project / "claude-stderr.log"
    env = dict(os.environ)
    try:
        with out_file.open("w", encoding="utf-8") as out, err_file.open("w", encoding="utf-8") as err:
            p = subprocess.Popen(cmd, cwd=str(project), env=env, stdout=out, stderr=err, text=True)
            state["claude_pid"] = p.pid
            atomic_json(job, state)
            rc = p.wait()
        if rc != 0:
            detail = err_file.read_text(encoding="utf-8", errors="replace")[-1800:] if err_file.exists() else ""
            state.update(status="failed", finished_at=time.time(), message=f"Claude Code exited with code {rc}. {detail}"[:2200])
            atomic_json(job, state)
            return rc or 1
        result = ""
        try:
            payload = json.loads(out_file.read_text(encoding="utf-8"))
            result = str(payload.get("result") or "")[:2500]
        except Exception:
            result = out_file.read_text(encoding="utf-8", errors="replace")[-2500:]
        state.update(status="completed", finished_at=time.time(), message="Anatomy generation completed.", result=result)
        atomic_json(job, state)
        return 0
    except Exception as exc:
        state.update(status="failed", finished_at=time.time(), message=f"{type(exc).__name__}: {exc}")
        atomic_json(job, state)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
