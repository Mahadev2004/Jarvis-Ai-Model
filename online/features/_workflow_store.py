"""Persistent, single-worker checkpoints for explicitly submitted read workflows.

The OS file lock prevents two Mark processes from dispatching this queue at once.
It is not a sandbox: the fixed tool adapters still run inside Mark. Cancellation
and the elapsed-work budget are cooperative between bounded tool calls.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import time
import uuid

MAX_JOBS = 100
MAX_OUTPUT = 12_000
MAX_DB_BYTES = 64 * 1024 * 1024
TERMINAL = frozenset({'completed', 'failed', 'cancelled', 'interrupted', 'timed_out'})


def utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def job_id(value) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[a-f0-9]{32}', value):
        raise ValueError('Use the exact job_id returned when the workflow was submitted.')
    return value


def _ordinary(path: Path) -> None:
    if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
        raise ValueError('Workflow storage cannot contain symlinks or junctions.')
    if path.exists() and not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError('Workflow storage is occupied by a non-file.')


class WorkerLock:
    def __init__(self, path: Path):
        self.path, self.stream = path, None

    def acquire(self) -> bool:
        _ordinary(self.path)
        flags = os.O_RDWR | os.O_CREAT | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
        fd = os.open(self.path, flags, 0o600)
        self.stream = os.fdopen(fd, 'r+b', buffering=0)
        if os.fstat(fd).st_size == 0:
            self.stream.write(b'0')
        self.stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.stream.close()
            self.stream = None
            return False

    def release(self) -> None:
        if self.stream is None:
            return
        try:
            self.stream.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.stream.fileno(), fcntl.LOCK_UN)
        finally:
            self.stream.close()
            self.stream = None


class Store:
    def __init__(self, directory: Path, root: Path):
        self.directory, self.root = directory, root
        self.path = directory / 'jobs.sqlite3'
        self._check()
        with self.connection() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, root TEXT NOT NULL,
                state TEXT NOT NULL, steps TEXT NOT NULL, next_step INTEGER NOT NULL,
                results TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
                elapsed REAL NOT NULL, budget INTEGER NOT NULL,
                cancel_requested INTEGER NOT NULL, error TEXT NOT NULL)''')

    def _check(self) -> None:
        current = self.root
        for part in self.directory.relative_to(self.root).parts:
            current /= part
            if current.is_symlink() or getattr(current, 'is_junction', lambda: False)():
                raise ValueError('Workflow folders cannot be links.')
            if not current.is_dir():
                raise ValueError('Workflow folder is unavailable.')
        for suffix in ('', '-journal', '-wal', '-shm'):
            _ordinary(Path(str(self.path) + suffix))
        if self.path.exists() and self.path.stat().st_size > MAX_DB_BYTES:
            raise ValueError('Workflow database exceeds 64 MiB; archive it while Mark is stopped.')

    @contextmanager
    def connection(self):
        self._check()
        db = sqlite3.connect(self.path, timeout=3, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA journal_mode=DELETE')
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.execute('COMMIT')
        except BaseException:
            if db.in_transaction:
                db.execute('ROLLBACK')
            raise
        finally:
            db.close()

    @staticmethod
    def decode(row) -> dict:
        item = dict(row)
        item['steps'] = json.loads(item['steps'])
        item['results'] = json.loads(item['results'])
        item['cancel_requested'] = bool(item['cancel_requested'])
        return item

    def get(self, identifier: str) -> dict:
        identifier = job_id(identifier)
        with self.connection() as db:
            row = db.execute('SELECT * FROM jobs WHERE id=?', (identifier,)).fetchone()
        if row is None:
            raise ValueError('No workflow with that job_id exists in this workspace.')
        return self.decode(row)

    def list(self, limit=10) -> list[dict]:
        with self.connection() as db:
            rows = db.execute('SELECT * FROM jobs ORDER BY created DESC,id DESC LIMIT ?', (limit,)).fetchall()
        return [self.decode(row) for row in rows]

    def submit(self, title: str, steps: list[dict], budget: int) -> dict:
        identifier, now = uuid.uuid4().hex, utc()
        with self.connection() as db:
            count = db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]
            if count >= MAX_JOBS:
                raise ValueError('This workspace has 100 saved workflows. Archive its workflow folder while Mark is stopped before starting a new collection.')
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)', (
                identifier, title, str(self.root), 'queued', json.dumps(steps, ensure_ascii=True),
                0, '[]', now, now, 0.0, budget, 0, '',
            ))
        return self.get(identifier)

    def recover_abandoned(self) -> None:
        """Only the holder of WorkerLock may call this after acquiring it."""
        with self.connection() as db:
            db.execute("UPDATE jobs SET state='interrupted',error=?,updated=? WHERE state='running'", (
                'Previous worker stopped before recording this step. Explicit resume may repeat that read step.', utc()))

    def claim_next(self) -> dict | None:
        with self.connection() as db:
            row = db.execute("SELECT id FROM jobs WHERE state='queued' ORDER BY created,id LIMIT 1").fetchone()
            if row is None:
                return None
            db.execute("UPDATE jobs SET state='running',updated=? WHERE id=?", (utc(), row['id']))
        return self.get(row['id'])

    def cancel(self, identifier: str) -> dict:
        item = self.get(identifier)
        with self.connection() as db:
            db.execute("UPDATE jobs SET cancel_requested=1,updated=?,state=CASE WHEN state='queued' THEN 'cancelled' ELSE state END WHERE id=? AND state IN ('queued','running')", (utc(), item['id']))
        return self.get(identifier)

    def resume(self, identifier: str, budget: int | None = None) -> dict:
        item = self.get(identifier)
        if item['root'] != str(self.root):
            raise ValueError('This workflow belongs to a different workspace. Submit a new workflow for the current project.')
        if item['state'] not in {'failed', 'cancelled', 'interrupted', 'timed_out'}:
            raise ValueError('Only failed, cancelled, interrupted or timed-out workflows can be resumed.')
        proposed = budget if budget is not None else item['budget']
        if item['elapsed'] >= proposed:
            raise ValueError('The saved work budget is exhausted. Supply a larger max_seconds to resume.')
        with self.connection() as db:
            changed = db.execute("UPDATE jobs SET state='queued',cancel_requested=0,error='',budget=?,updated=? WHERE id=? AND state IN ('failed','cancelled','interrupted','timed_out')", (proposed, utc(), identifier)).rowcount
            if not changed:
                raise ValueError('Workflow changed concurrently; inspect status before resuming.')
        return self.get(identifier)

    def finish(self, identifier: str, state: str, error: str = '') -> dict:
        if state not in TERMINAL:
            raise ValueError('Invalid terminal workflow state.')
        with self.connection() as db:
            db.execute('UPDATE jobs SET state=?,error=?,updated=? WHERE id=?', (state, error[:500], utc(), identifier))
        return self.get(identifier)

    def checkpoint(self, identifier: str, index: int, step: dict, output: str, elapsed: float, success: bool) -> dict:
        item = self.get(identifier)
        results = item['results']
        # A failed/incomplete read may be retried; replace only its own latest attempt.
        results = [entry for entry in results if entry['step'] != index + 1]
        results.append({'step': index + 1, 'tool': step['tool'], 'action': step['arguments']['action'],
                        'status': 'done' if success else 'failed', 'output': output[:MAX_OUTPUT],
                        'output_truncated': len(output) > MAX_OUTPUT, 'original_characters': len(output),
                        'finished': utc()})
        with self.connection() as db:
            db.execute('UPDATE jobs SET results=?,next_step=?,elapsed=elapsed+?,updated=? WHERE id=?', (
                json.dumps(results, ensure_ascii=True), index + 1 if success else index,
                max(0.0, elapsed), utc(), identifier,
            ))
        return self.get(identifier)


def execute_one(store: Store, item: dict, dispatch, still_current=lambda: True) -> dict:
    """Run a previously claimed job; all adapters are fixed read operations."""
    identifier = item['id']
    while True:
        item = store.get(identifier)
        if item['root'] != str(store.root):
            return store.finish(identifier, 'interrupted', 'Saved workspace differs from the selected workspace. Submit a new workflow here; this copied record will not be dispatched.')
        if item['cancel_requested']:
            return store.finish(identifier, 'cancelled', 'Cancellation observed between steps.')
        if not still_current():
            return store.finish(identifier, 'interrupted', 'Configured workspace or workflow enablement changed; inspect before resuming.')
        if item['next_step'] >= len(item['steps']):
            return store.finish(identifier, 'completed')
        if item['elapsed'] >= item['budget']:
            return store.finish(identifier, 'timed_out', 'Elapsed-work budget reached; no further step was started.')
        index, begin = item['next_step'], time.monotonic()
        step = item['steps'][index]
        try:
            output = dispatch(step)
            if not isinstance(output, str):
                raise ValueError('Tool output is not text.')
            success = output.startswith('status=done ')
        except Exception:
            output, success = 'status=failed action=workflow_step reason="The tool raised an error; inspect the requested tool separately."', False
        item = store.checkpoint(identifier, index, step, output, time.monotonic() - begin, success)
        if not success:
            return store.finish(identifier, 'failed', 'A step did not report verified completion. Its bounded output is saved; later steps were not run.')
