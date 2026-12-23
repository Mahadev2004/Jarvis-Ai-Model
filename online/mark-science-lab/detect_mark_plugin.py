"""Read-only diagnostic for MARK's existing Virtual Lab plugin and local Science Lab.

No writes to MARK, no API keys read, no network other than 127.0.0.1:8765.
This can identify possible plugin references but cannot prove that an unknown
custom MARK plugin loader actually registered them.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

PATTERN = re.compile(r"virtual[ _-]?lab|science[ _-]?lab|mark_science|127\.0\.0\.1:8765|lab_status\b", re.I)
SKIP = {'.git', 'node_modules', '.venv', 'venv', 'dist', 'build', 'coverage', '.next', '__pycache__', '.idea', '.vscode', 'site-packages'}
ALLOWED = {'.py', '.json', '.js', '.mjs', '.cjs', '.ts', '.tsx', '.yaml', '.yml', '.toml', '.md'}
MAX_FILES = 2500


def read_local(route):
    try:
        with urlopen('http://127.0.0.1:8765' + route, timeout=2) as response:
            return json.loads(response.read(32768).decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, ValueError, OSError) as exc:
        return {'error': f'{type(exc).__name__}: {exc}'}


def scan_mark(mark_dir):
    root = Path(mark_dir).expanduser().resolve()
    if not root.is_dir():
        raise ValueError('MARK directory does not exist: ' + str(root))
    candidates = []
    scanned = 0
    for directory, subdirs, files in os.walk(root):
        depth = len(Path(directory).relative_to(root).parts)
        subdirs[:] = sorted(d for d in subdirs if d not in SKIP and depth < 6)
        for filename in sorted(files):
            path = Path(directory) / filename
            if path.suffix.lower() not in ALLOWED or filename.startswith('.'):
                continue
            if path.is_symlink():
                continue
            scanned += 1
            if scanned > MAX_FILES:
                return {'files_scanned': MAX_FILES, 'scan_truncated': True, 'candidates': candidates[:30]}
            # Skip oversized files, and only display filenames and *matching labels*,
            # never code snippets, tokens, or environment variables.
            try:
                if path.stat().st_size > 180_000:
                    continue
                text = path.read_text(encoding='utf-8', errors='ignore')
            except (OSError, PermissionError):
                continue
            matches = sorted(set(m.group(0).lower() for m in PATTERN.finditer(text)))
            if matches or PATTERN.search(filename):
                candidates.append({'file':str(path.relative_to(root)),
                                   'signals': matches[:6] or ['matching filename']})
    return {'files_scanned': scanned, 'scan_truncated': False, 'candidates': candidates[:30],
            'more_candidates': max(0, len(candidates)-30)}


def inspect(mark_dir=None):
    health = read_local('/api/health')
    catalog = read_local('/api/mark/catalog')
    status = read_local('/api/mark/status')
    output = {
        'lab_server_reachable': bool(health.get('ok')),
        'lab_server_version': health.get('version'),
        'lab_catalog_available': catalog.get('plugin_id') == 'mark-science-lab',
        'lab_browser_connected': status.get('browser_connected') if 'error' not in status else None,
        'lab_active_module': status.get('module'),
        'api_error': health.get('error') or catalog.get('error') or status.get('error'),
        'mark_plugin_registration_verified': False,
        'reason': 'Only MARK itself can confirm that its plugin registry actually loaded a tool.'
    }
    if mark_dir:
        output['mark_dir_scan'] = scan_mark(mark_dir)
    return output


def main():
    ap = argparse.ArgumentParser(description='Check local MARK Science Lab and locate possible Virtual Lab plugin references (read-only).')
    ap.add_argument('--mark-dir', help='Root directory of your existing MARK project; optional')
    ap.add_argument('--json', action='store_true', help='Print results as JSON')
    args = ap.parse_args()
    try:
        result = inspect(args.mark_dir)
    except ValueError as exc:
        ap.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print('MARK Science Lab detection (read-only)')
        print(f"  Local server reachable: {result['lab_server_reachable']}")
        print(f"  Lab version: {result['lab_server_version'] or 'unknown'}")
        print(f"  Lab tool catalog: {result['lab_catalog_available']}")
        print(f"  Browser dashboard connected: {result['lab_browser_connected']}")
        print(f"  Active lab: {result['lab_active_module'] or 'none'}")
        if result['api_error']:
            print('  API problem:', result['api_error'])
        if 'mark_dir_scan' in result:
            found=result['mark_dir_scan']
            print(f"  Scanned MARK files: {found['files_scanned']}")
            print(f"  Possible Virtual Lab plugin references: {len(found['candidates'])}" + ('+' if found.get('more_candidates') else ''))
            for candidate in found['candidates']:
                print('    -',candidate['file'],'(' + ', '.join(candidate['signals']) + ')')
            if found['scan_truncated']:
                print('  Scan limit reached; use a narrower MARK project path.')
        print('\nThese are connection checks and candidate files, not proof of MARK tool registration.')
        print('For proof, ask MARK to list actual registered tool IDs and execute lab_status.')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
