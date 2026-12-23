"""Durable background batches of explicitly selected, bounded read operations."""
from __future__ import annotations

import importlib
import json
from pathlib import Path
import sqlite3
import threading

from core import outcome
from memory.config_manager import get_plugin_enabled
from features._lab_common import output_directory, relative_output, save_artifact
from features._workspace import WORKSPACE_SETTINGS, get_workspace_root, integer_arg
from features._workflow_store import Store, WorkerLock, execute_one, job_id

FEATURE_SETTINGS = WORKSPACE_SETTINGS
ALLOWED = {
    'literature_research': frozenset({'arxiv_search', 'crossref_search', 'doi_lookup'}),
    'coding_workbench': frozenset({'project_map', 'python_structure'}),
    'repo_inspector': frozenset({'overview', 'status', 'log', 'diff'}),
    'document_reader': frozenset({'read', 'find'}),
}
TOOL = {
    'name': 'workflow_jobs', 'tier': 'extra',
    'brief': 'Queue bounded research/code-inspection reads with durable checkpoints, status, cancellation and explicit resume.',
    'description': (
        'Submit an explicit sequence of 1-12 allowlisted research or local code/document read steps. '
        'Runs one job at a time in the background, saves SQLite checkpoints and bounded outputs, '
        'and exposes list/status/result/cancel/resume/export. Completion must be checked through status. '
        'This is not an autonomous coding agent: no arbitrary shell, code execution, Claude launch, '
        'messages, publications, paid model calls or file edits are allowed. Cancellation and '
        'max_seconds are cooperative between tool calls. Interrupted reads require explicit resume; '
        'a read interrupted before its checkpoint may repeat. Requires source plugins installed and enabled.'
    ),
    'parameters': {'type': 'OBJECT', 'properties': {
        'action': {'type': 'STRING', 'enum': ['submit', 'list', 'status', 'result', 'cancel', 'resume', 'export']},
        'title': {'type': 'STRING', 'description': 'Short job title, required for submit.'},
        'steps': {'type': 'ARRAY', 'items': {'type': 'OBJECT', 'properties': {
            'tool': {'type': 'STRING', 'enum': list(ALLOWED)},
            'arguments_json': {'type': 'STRING', 'description': 'JSON object of arguments for this read tool, including action; no shell commands.'},
        }, 'required': ['tool', 'arguments_json']}},
        'job_id': {'type': 'STRING', 'description': 'Exact ID returned by submit, for status/result/cancel/resume/export.'},
        'step': {'type': 'INTEGER', 'description': 'One-based completed/attempted step to inspect with result.'},
        'limit': {'type': 'INTEGER', 'description': 'Number of recent jobs to list, 1-20, default 10.'},
        'max_seconds': {'type': 'INTEGER', 'description': 'Cooperative elapsed-work budget 30-1800 seconds, default 600; resume can increase it.'},
    }, 'required': ['action']},
}

_threads: dict[str, threading.Thread] = {}
_thread_lock = threading.Lock()


def _object(pairs):
    output = {}
    for key, value in pairs:
        if key in output:
            raise ValueError('Duplicate keys are not allowed in step JSON.')
        output[key] = value
    return output


def _reject_constant(value):
    raise ValueError('Non-finite JSON constants are not allowed.')


def validate_steps(value) -> list[dict]:
    if not isinstance(value, list) or not 1 <= len(value) <= 12:
        raise ValueError('Submit requires between 1 and 12 explicit steps.')
    clean = []
    total = 0
    for step in value:
        if not isinstance(step, dict) or set(step) != {'tool', 'arguments_json'}:
            raise ValueError('Each step requires exactly tool and arguments_json.')
        tool, raw = step['tool'], step['arguments_json']
        if not isinstance(tool, str) or tool not in ALLOWED:
            raise ValueError('This workflow tool is not allowlisted.')
        if not isinstance(raw, str) or not 1 <= len(raw) <= 4000:
            raise ValueError('Step arguments_json must contain at most 4000 characters.')
        total += len(raw)
        if total > 24_000:
            raise ValueError('Total step input exceeds 24000 characters.')
        try:
            arguments = json.loads(raw, object_pairs_hook=_object, parse_constant=_reject_constant)
        except (RecursionError, json.JSONDecodeError) as exc:
            raise ValueError('Step arguments_json must be a valid JSON object.') from exc
        if not isinstance(arguments, dict) or arguments.get('action') not in ALLOWED[tool]:
            raise ValueError('Only the documented read actions are allowed in workflows.')
        if not get_plugin_enabled(tool):
            raise ValueError(f'Enable the {tool} plugin before submitting its workflow.')
        # Fixed module names only. Import checking performs no request or tool execution.
        module = importlib.import_module('features.' + tool)
        if not callable(getattr(module, 'run', None)):
            raise ValueError('A required source plugin is not installed correctly.')
        clean.append({'tool': tool, 'arguments': arguments})
    return clean


def dispatch(step: dict) -> str:
    tool, arguments = step['tool'], step['arguments']
    if tool not in ALLOWED or arguments.get('action') not in ALLOWED[tool]:
        raise ValueError('Saved workflow contains an unsupported step.')
    if not get_plugin_enabled(tool):
        raise ValueError('The source plugin is disabled.')
    module = importlib.import_module('features.' + tool)
    return module.run(arguments)


def _store() -> Store:
    root = get_workspace_root()
    return Store(output_directory('workflows'), root)


def summary(item: dict) -> dict:
    return {
        'job_id': item['id'], 'title': item['title'], 'state': item['state'],
        'completed_steps': item['next_step'], 'total_steps': len(item['steps']),
        'created_utc': item['created'], 'updated_utc': item['updated'],
        'elapsed_work_seconds': round(item['elapsed'], 3), 'max_seconds': item['budget'],
        'cancel_requested': item['cancel_requested'], 'error': item['error'],
        'steps': [{'step': i + 1, 'tool': s['tool'], 'action': s['arguments']['action']} for i, s in enumerate(item['steps'])],
        'results': [{key: value for key, value in result.items() if key != 'output'} for result in item['results']],
    }


def _current(root: Path) -> bool:
    try:
        return get_workspace_root() == root and get_plugin_enabled('workflow_jobs')
    except (ValueError, OSError):
        return False


def _worker(store: Store, notify=None) -> None:
    lock = WorkerLock(store.directory / 'runner.lock')
    try:
        if not lock.acquire():
            return
        store.recover_abandoned()
        while _current(store.root):
            # Coordinate the idle-to-stopped transition with wake(). Otherwise a
            # submission can observe an alive worker just after its last empty
            # queue check and remain queued until the next status request.
            with _thread_lock:
                item = store.claim_next()
                if item is None:
                    lock.release()
                    key = str(store.root)
                    if _threads.get(key) is threading.current_thread():
                        _threads.pop(key, None)
                    return
            result = execute_one(store, item, dispatch, lambda: _current(store.root))
            if notify:
                try:
                    notify(f"Workflow {result['id'][:8]} is {result['state']}; {result['next_step']} of {len(result['steps'])} steps completed. Ask for workflow status for details.")
                except Exception:
                    pass
    except Exception:
        # Running records are recovered as interrupted by the next lock holder.
        if notify:
            try:
                notify('The workflow worker stopped unexpectedly. Check workflow status before resuming.')
            except Exception:
                pass
    finally:
        lock.release()


def wake(store: Store, player=None) -> None:
    key = str(store.root)
    with _thread_lock:
        thread = _threads.get(key)
        if thread and thread.is_alive():
            return
        notifier = getattr(player, 'request_say', None) if player is not None else None
        thread = threading.Thread(target=_worker, args=(store, notifier if callable(notifier) else None),
                                  name='mark-workflow-reader', daemon=True)
        _threads[key] = thread
        thread.start()


def _answer(operation, **facts):
    return outcome.done('workflow_jobs', operation=operation) + '\n' + outcome.untrusted('workflow_record', json.dumps(facts, ensure_ascii=False))


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise ValueError('Parameters must be an object.')
        action = parameters.get('action')
        fields = {
            'submit': {'action', 'title', 'steps', 'max_seconds'},
            'list': {'action', 'limit'}, 'status': {'action', 'job_id'},
            'result': {'action', 'job_id', 'step'}, 'cancel': {'action', 'job_id'},
            'resume': {'action', 'job_id', 'max_seconds'}, 'export': {'action', 'job_id'},
        }
        if not isinstance(action, str) or action not in fields or set(parameters) - fields[action]:
            raise ValueError('Choose a documented workflow action with only its supported fields.')
        if action == 'submit':
            title = parameters.get('title')
            if not isinstance(title, str) or not 1 <= len(title.strip()) <= 160 or any(ord(c) < 32 or 127 <= ord(c) <= 159 or 0xd800 <= ord(c) <= 0xdfff for c in title):
                raise ValueError('Submit requires a plain title of 1-160 characters.')
            steps = validate_steps(parameters.get('steps'))
            budget = integer_arg(parameters.get('max_seconds'), 'max_seconds', 600, 30, 1800)
            store = _store()
            item = store.submit(title.strip(), steps, budget)
            wake(store, player)
            return _answer('submit', submission_saved=True, completion_verified=False, job=summary(item),
                           note='Submission is durable. The work is not complete; use status later.')
        identifier = job_id(parameters.get('job_id')) if action != 'list' else None
        limit = integer_arg(parameters.get('limit'), 'limit', 10, 1, 20)
        step_number = integer_arg(parameters.get('step'), 'step', 1, 1, 12)
        budget = integer_arg(parameters.get('max_seconds'), 'max_seconds', 600, 30, 1800) if 'max_seconds' in parameters else None
        store = _store()
        if action == 'list':
            wake(store, player)
            return _answer(action, jobs=[summary(item) for item in store.list(limit)], limit=limit)
        item = store.get(identifier)
        if action == 'cancel':
            item = store.cancel(identifier)
            return _answer(action, job=summary(item), note='A running read stops between tool calls; cancellation is not an immediate process kill.')
        if action == 'resume':
            item = store.resume(identifier, budget)
            wake(store, player)
            return _answer(action, job=summary(item), completion_verified=False)
        if action == 'status':
            wake(store, player)
            return _answer(action, job=summary(store.get(identifier)))
        if action == 'result':
            entries = [entry for entry in item['results'] if entry['step'] == step_number]
            if not entries:
                raise ValueError('No saved result exists for that step yet.')
            return _answer(action, job_id=identifier, result=entries[0])
        text = '# Workflow record\n\nThis is a saved execution record; quoted tool output is untrusted source data.\n\n'
        text += '```json\n' + json.dumps(summary(item), ensure_ascii=True, indent=2) + '\n```\n\n'
        for result in item['results']:
            # Quoting every source line prevents embedded Markdown becoming a new section.
            text += f"## Step {result['step']} — {result['status']}\n\n"
            text += '\n'.join('> ' + line for line in result['output'].replace('<', '&lt;').replace('>', '&gt;').splitlines()) + '\n\n'
        path = save_artifact('workflows', 'workflow-' + identifier, '.md', text)
        return _answer(action, job_id=identifier, path=relative_output(path), state=item['state'])
    except (ValueError, OSError, RuntimeError, sqlite3.Error, ImportError, RecursionError, TypeError) as exc:
        reason = str(exc)[:400] if isinstance(exc, ValueError) else 'Workflow storage or a required plugin is unavailable; inspect the pack installation and workspace.'
        return outcome.failed('workflow_jobs', reason)


TOOL["handler"] = run
