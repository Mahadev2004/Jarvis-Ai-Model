"""Project notebook, review queue and optional local service clients. No Qt dependency."""
from contextlib import closing
from datetime import datetime, timezone
import http.client
from http.cookies import SimpleCookie
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlencode, urlsplit
import uuid

DEMARLY, FOUNDER, ULTRON = SERVICES = ('Demarly', 'FounderOS', 'OpenUltron')
READS = {
    'Demarly · agents': (DEMARLY, '/agents'),
    'Demarly · open work': (DEMARLY, '/handoffs?state=open&limit=50'),
    'Demarly · needs input': (DEMARLY, '/needs-you'),
    'Demarly · knowledge graph': (DEMARLY, '/knowledge/graph'),
    'FounderOS · brain statistics': (FOUNDER, '/brain/stats'),
    'FounderOS · knowledge nodes': (FOUNDER, '/brain/nodes'),
    'FounderOS · coverage': (FOUNDER, '/brain/coverage'),
    'FounderOS · recently learned': (FOUNDER, '/brain/learned'),
    'OpenUltron · agents': (ULTRON, '/v1/managed-agents'),
    'OpenUltron · Voice ID': (ULTRON, '/v1/ultron/voice'),
    'OpenUltron · action history': (ULTRON, '/v1/ultron/actions'),
    'OpenUltron · diagnostics': (ULTRON, '/v1/ultron/diagnostics'),
    'OpenUltron · skills': (ULTRON, '/v1/skills'),
    'OpenUltron · speech status': (ULTRON, '/v1/speech/health'),
    'OpenUltron · models': (ULTRON, '/v1/models'),
    'OpenUltron · budget': (ULTRON, '/v1/budget'),
    'OpenUltron · usage': (ULTRON, '/v1/telemetry/stats'),
    'OpenUltron · digest history': (ULTRON, '/api/digest/history'),
}
SEND = ('Demarly handoff', 'FounderOS brain', 'OpenUltron memory', 'OpenUltron task')


def key(service):
    return 'JARVIS_' + service.upper()


def endpoint(service):
    value = os.getenv(key(service) + '_URL', '').strip()
    if not value:
        raise ValueError(f'{service} is not connected. Set {key(service)}_URL.')
    u = urlsplit(value)
    if (u.scheme != 'http' or u.hostname not in ('127.0.0.1', 'localhost', '::1')
            or u.username is not None or u.password is not None or u.query or u.fragment
            or not u.port or not re.fullmatch(r'[/a-zA-Z0-9_-]*', u.path)):
        raise ValueError('Use a direct loopback HTTP URL with a port and optional API prefix.')
    return u


def request(service, path, payload=None, ticket=None, timeout=8):
    u = endpoint(service)
    headers = {'Accept': 'application/json'}
    token = os.getenv(key(service) + '_TOKEN')
    cookie = os.getenv(key(service) + '_COOKIE')
    if service == ULTRON and os.getenv('JARVIS_OPENULTRON_OWNER'):
        headers['x-ultron-owner'] = os.environ['JARVIS_OPENULTRON_OWNER']
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if cookie:
        headers['Cookie'] = cookie
        if service == FOUNDER and payload is not None:
            cookies = SimpleCookie(cookie)
            if 'csrf_token' in cookies:
                headers['X-CSRF-Token'] = cookies['csrf_token'].value
    if ticket:
        headers['Idempotency-Key'] = ticket
    body = None
    if isinstance(payload,bytes):
        headers['Content-Type'] = 'application/octet-stream'
        body = payload
    elif payload is not None:
        headers['Content-Type'] = 'application/json'
        body = json.dumps(payload).encode()
    # No redirects, proxy inheritance or automatic replay of writes.
    with closing(http.client.HTTPConnection(u.hostname, u.port, timeout=timeout)) as conn:
        conn.request('POST' if body else 'GET', u.path.rstrip('/') + path, body, headers)
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            raise RuntimeError(f'{service} returned HTTP {response.status}. Check service, access and API prefix.')
        raw = response.read(524289)
        if len(raw) > 524288:
            raise RuntimeError('Response exceeds 512 KiB. Narrow your search.')
        result = json.loads(raw)
        if isinstance(result, dict) and (result.get('error') or result.get('success') is False):
            raise RuntimeError(f'{service} reported an error.')
        return result


def search(service, text):
    if not 1 <= len(text.strip()) <= 500:
        raise ValueError('Enter 1–500 search characters.')
    if service == ULTRON:
        return request(service, '/v1/memory/search', {'query': text, 'top_k': 8})
    prefix = '/brain/' if service == FOUNDER else '/knowledge/'
    return request(service, prefix + 'search?' + urlencode({'q': text, 'limit': 8}))


def agent_id(agent):
    if not re.fullmatch('[a-zA-Z0-9_-]{1,120}', agent):
        raise ValueError('Choose a valid OpenUltron agent ID.')
    return agent


def submission(target, project, text, agent, ticket):
    if target == SEND[0]:
        try:
            identifier = str(uuid.UUID(agent))
        except ValueError:
            raise ValueError('Enter the Demarly agent UUID.') from None
        return DEMARLY, '/handoffs', dict(agent_id=identifier, title=f'[{project}] {text}'[:200],
                                          brief=text, idempotency_key=ticket)
    if target == SEND[1]:
        return FOUNDER, '/brain/ingest/text', {'title': f'[{project}] {text.splitlines()[0]}'[:200], 'text': text}
    if target == SEND[2]:
        return ULTRON, '/v1/memory/store', {'content': text, 'metadata': {'project': project}}
    if target == SEND[3]:
        return ULTRON, '/v1/managed-agents/' + agent_id(agent) + '/tasks', {'description': f'[{project}] {text}'}
    raise ValueError('Unknown destination.')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class Notebook:
    def __init__(self, path=None):
        if path is None:
            path = Path(os.getenv('LOCALAPPDATA') or Path.home()) / 'JarvisAbhay' / 'projects.sqlite3'
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS reminders(ticket TEXT PRIMARY KEY, due INTEGER NOT NULL, period INTEGER NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS records(
                id TEXT PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL,
                state TEXT NOT NULL, updated TEXT NOT NULL, destination TEXT, agent TEXT, receipt TEXT)""")

    def query(self, sql, args=()):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            cur = db.execute(sql, args)
            return [dict(r) for r in cur] if cur.description else cur.rowcount

    def projects(self):
        return [r['project'] for r in self.query('SELECT DISTINCT project FROM records ORDER BY project')]

    def entries(self, project, term=''):
        return self.query('''SELECT * FROM records WHERE project=? AND instr(lower(body),lower(?))>0
                             ORDER BY updated DESC,rowid DESC LIMIT 150''', (project, term))

    def add(self, project, text, kind='Note'):
        project, text = project.strip(), text.strip()
        if not 1 <= len(project) <= 64 or not 1 <= len(text) <= 8000 or kind not in ('Note', 'Task'):
            raise ValueError('Use a project name of 1–64 characters and text of 1–8,000 characters.')
        ticket = str(uuid.uuid4())
        self.query('INSERT INTO records VALUES(?,?,?,?,?,?,NULL,NULL,NULL)',
                   (ticket, project, kind, text, 'Saved' if kind == 'Note' else 'Open', now()))
        return ticket

    def change(self, ticket, state):
        before = {'Done': 'Open', 'Open': 'Done', 'Cancelled': 'Open'}[state]
        if not self.query("UPDATE records SET state=?,updated=? WHERE id=? AND state=? AND kind='Task'",
                          (state, now(), ticket, before)):
            raise ValueError('This task cannot make that transition.')

    def send(self, ticket, target, agent):
        row = self.query('SELECT * FROM records WHERE id=?', (ticket,))[0]
        service, route, body = submission(target, row['project'], row['body'], agent, ticket)
        endpoint(service)
        if not self.query("""UPDATE records SET destination=?,agent=?,state='Sending',updated=?
                            WHERE id=? AND state IN ('Open','Saved')""", (target, agent, now(), ticket)):
            raise ValueError('Already handled. Verify the original submission before creating another.')
        try:
            result = request(service, route, body, ticket)
        except Exception:
            self.query("UPDATE records SET state='Check remote',updated=? WHERE id=?", (now(), ticket))
            raise RuntimeError('Check the remote service before resubmitting. No automatic retry.') from None
        ref = {k: str(result[k])[:120] for k in ('id','public_id','task_id','ingest_id','status','state')
               if isinstance(result, dict) and k in result}
        self.query("UPDATE records SET state='Submitted',receipt=?,updated=? WHERE id=?",
                   (json.dumps(ref), now(), ticket))
        return result
