"""Read-only source/history audit. Reports locations/rules, never matched values.

No app imports, network, Git writes or automatic deletions. Public dependency
advisories are a separate step. Heuristic detection is not a security guarantee.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MAX_FILE = 2 * 1024 * 1024
TEXT_SUFFIXES = {'.py', '.ts', '.tsx', '.js', '.jsx', '.cjs', '.mjs', '.json',
                 '.html', '.css', '.md', '.mmd', '.txt', '.yaml', '.yml', '.toml',
                 '.ini', '.cfg', '.cmd', '.ps1', '.sh', '.spec', '.env', '.key', '.pem'}
PRIVATE_PARTS = {'data', '.runtime', '.git', '.venv', '.browsers', 'node_modules',
                 '__pycache__', '.pytest_cache', 'secrets', 'credentials', '.aws', '.ssh'}
RULES = {
    'private-key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----'),
    'github-token': re.compile(r'\bgh[pousr]_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{50,}\b'),
    'google-api-key': re.compile(r'\bAIza[A-Za-z0-9_-]{35}\b'),
    'aws-access-key': re.compile(r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'),
    'provider-secret': re.compile(r'\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{32,}\b'),
    'credential-url': re.compile(r'https?://[^\s/:@\'"<>]+:[^\s/@\'"<>]{4,}@[^\s\'"<>]+'),
}
RISKY = re.compile(r'(?:^|/)(?:\.env(?:\..*)?|config\.yaml|credentials[^/]*\.json|id_(?:rsa|ed25519)[^/]*)$|\.(?:key|pem|p12|pfx|sqlite3?|db)(?:-(?:wal|shm|journal))?$', re.I)


def git(root: Path, *args: str, input_bytes: bytes | None = None) -> bytes:
    result = subprocess.run(['git', '-c', 'safe.directory=' + root.as_posix(), *args],
                            cwd=root, input=input_bytes, capture_output=True, timeout=60)
    if result.returncode:
        # Git stderr may quote private paths/content. Do not forward it.
        raise RuntimeError('Git operation failed: ' + args[0])
    return result.stdout


def public_source(name: str) -> bool:
    path = PurePosixPath(name.replace('\\', '/'))
    return not path.is_absolute() and not re.match(r'^[A-Za-z]:', str(path)) and '..' not in path.parts and not any(p.casefold() in PRIVATE_PARTS for p in path.parts)


def text_candidate(name: str) -> bool:
    path = PurePosixPath(name)
    return path.suffix.lower() in TEXT_SUFFIXES or path.name in {'.gitignore', '.gitattributes', '.env'} or path.name.startswith('.env.')


def risky_path(name: str) -> bool:
    return bool(RISKY.search(name)) and PurePosixPath(name).name not in {'.env.example', 'config.example.yaml'}


def scan_text(data: bytes) -> list[dict]:
    if b'\0' in data:
        return []
    value = data.decode('utf-8', errors='replace')
    findings = []
    for rule, pattern in RULES.items():
        for match in pattern.finditer(value):
            findings.append({'rule': rule, 'line': value.count('\n', 0, match.start()) + 1})
    return findings


def current_sources(root: Path) -> dict:
    raw = git(root, 'ls-files', '-z', '--cached', '--others', '--exclude-standard')
    names = sorted(set(p.decode('utf-8', 'surrogateescape') for p in raw.split(b'\0') if p))
    skipped = Counter()
    findings, risky = [], []
    count = total = 0
    for name in names:
        if risky_path(name):
            risky.append(name)
        if not public_source(name):
            skipped['private_or_generated_directory'] += 1
            continue
        if not text_candidate(name):
            skipped['non_text_extension'] += 1
            continue
        path = root / name
        try:
            resolved = path.resolve()
            linked = any(p.is_symlink() or p.is_junction() for p in [path, *path.parents] if p != root and p.is_relative_to(root))
            if linked or not resolved.is_relative_to(root) or not public_source(resolved.relative_to(root).as_posix()):
                skipped['link_or_outside_root'] += 1
                continue
            if not path.is_file():
                skipped['missing_worktree_file'] += 1
                continue
            if path.stat().st_size > MAX_FILE:
                skipped['size_limit'] += 1
                continue
            data = path.read_bytes()
        except OSError:
            skipped['read_error'] += 1
            continue
        if b'\0' in data:
            skipped['binary'] += 1
            continue
        count += 1
        total += len(data)
        findings.extend({'path': name, **finding} for finding in scan_text(data))
    return {'listed_paths': len(names), 'text_files_scanned': count, 'bytes_scanned': total,
            'findings': findings, 'risky_paths': risky, 'skipped': dict(skipped)}


def history_sources(root: Path) -> dict:
    commits = git(root, 'rev-list', '--all').decode('ascii').splitlines()
    blobs: dict[str, set[str]] = {}
    risky, skipped = set(), Counter()
    for commit in commits:
        for entry in git(root, 'ls-tree', '-r', '-z', commit).split(b'\0'):
            if not entry:
                continue
            metadata, raw_name = entry.split(b'\t', 1)
            mode, kind, oid = metadata.decode('ascii').split()
            name = raw_name.decode('utf-8', 'surrogateescape')
            if risky_path(name):
                risky.add(name)
            if not public_source(name) or not text_candidate(name):
                skipped['private_or_non_text_tree_entries'] += 1
                continue
            if mode == '120000' or kind != 'blob':
                skipped['link_or_non_blob'] += 1
                continue
            blobs.setdefault(oid, set()).add(name)
    # Inspect sizes first; never load a large blob and call it a completed scan.
    oids = list(blobs)
    sizes = git(root, 'cat-file', '--batch-check', input_bytes=('\n'.join(oids) + '\n').encode()) if oids else b''
    allowed = []
    for row in sizes.decode('ascii').splitlines():
        oid, kind, size = row.split()
        if kind != 'blob' or int(size) > MAX_FILE:
            skipped['size_limit_or_non_blob'] += 1
        else:
            allowed.append(oid)
    output = git(root, 'cat-file', '--batch', input_bytes=('\n'.join(allowed) + '\n').encode()) if allowed else b''
    offset = scanned = total = 0
    findings = []
    for expected in allowed:
        end = output.index(b'\n', offset)
        oid, kind, size = output[offset:end].decode('ascii').split()
        if oid != expected or kind != 'blob':
            raise RuntimeError('Unexpected Git blob response')
        start = end + 1
        data = output[start:start + int(size)]
        if len(data) != int(size):
            raise RuntimeError('Truncated Git blob response')
        offset = start + int(size) + 1
        if b'\0' in data:
            skipped['binary'] += 1
            continue
        scanned += 1
        total += len(data)
        findings.extend({'blob': oid, 'paths': sorted(blobs[oid]), **f} for f in scan_text(data))
    return {'commits': len(commits), 'unique_text_blobs_scanned': scanned, 'bytes_scanned': total,
            'findings': findings, 'risky_paths': sorted(risky), 'skipped': dict(skipped),
            'scope': 'commits reachable from local refs; not reflog, dangling objects or remote-only history'}


def audit(root: Path, history: bool = False) -> dict:
    root = root.resolve()
    actual = Path(git(root, 'rev-parse', '--show-toplevel').decode().strip()).resolve()
    if root != actual:
        raise ValueError('Audit root must be the repository root')
    result = {'format': 'lead-hunter-source-audit', 'version': 1,
              'limitations': ['pattern matching only; no proof that all secrets are absent',
                              'private data/ignored files/large files and non-text assets are excluded',
                              'does not audit dependencies, permissions, binaries or running services'],
              'rules': list(RULES), 'max_file_bytes': MAX_FILE, 'current': current_sources(root),
              'history': history_sources(root) if history else None}
    result['needs_review'] = bool(result['current']['findings'] or result['current']['risky_paths'] or
                                  result['current']['skipped'].get('read_error') or
                                  result['history'] and (result['history']['findings'] or result['history']['risky_paths']))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--history', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        result = audit(args.root, args.history)
        encoded = json.dumps(result, ensure_ascii=False, indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(encoded + '\n', encoding='utf-8')
            print(json.dumps({'current_files': result['current']['text_files_scanned'],
                              'findings': len(result['current']['findings']),
                              'history_blobs': (result['history'] or {}).get('unique_text_blobs_scanned'),
                              'needs_review': result['needs_review']}))
        else:
            print(encoded)
        return 1 if result['needs_review'] else 0
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        print('Audit incomplete; no source values were printed.')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
