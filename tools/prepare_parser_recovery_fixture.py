"""Seed fictional cached replies for a real packaged recovery acceptance.

Only a new database below .runtime/desktop-parser-recovery is accepted. The
shipped executable is never patched; its real worker consumes the normal cache.
No public source is contacted, and no personal database is read.
"""
import hashlib
import json
from pathlib import Path
import sys
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platform_app.server import Workspace
from platform_app.parser_workspace import ParserError, normalize, query_for, stamp


def main():
    directory = Path(sys.argv[1]).resolve()
    allowed = (ROOT / '.runtime/desktop-parser-recovery').resolve()
    if not directory.is_relative_to(allowed) or directory == allowed:
        raise ValueError('Only a fresh disposable acceptance directory is allowed')
    directory.mkdir(parents=True, exist_ok=True)
    database = directory / 'platform.sqlite3'
    if database.exists():
        raise ValueError('Refusing to overwrite a database')
    workspace = Workspace(database)
    try:
        theme = sys.argv[2] if len(sys.argv) > 2 else 'light'
        settings = workspace.store.workspace_settings()
        workspace.store.save_workspace_settings({
            'section': 'interface', 'revision': settings['interface']['revision'],
            'operation_id': uuid4().hex, 'values': {'theme_mode': theme}})
        def reply(ids):
            return {'elements': [
                {'type': 'node', 'id': oid, 'lat': 45.0355, 'lon': 38.9753,
                 'tags': {'name': f'Fictional recovery fixture {oid}'}} for oid in ids]}

        def transport(query, stop):
            if 'amenity' in query:
                raise ParserError('Controlled fixture HTTP 504', pair_only=True)
            return reply([910001, 910002])

        workspace.parser.transport = transport
        workspace.parser.reserve = lambda: 0
        rid = workspace.parser.start({
            'operation_id': uuid4().hex, 'source': 'osm', 'server': 'vk',
            'fallback': False, 'connection': 'direct', 'cities': ['krasnodar'],
            'categories': ['beauty', 'cafe'], 'radius': 500, 'per_pair': 20,
            'total_limit': 20, 'confirm_external_request': True})['run_id']
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            run = workspace.store.parser_state(rid)['run']
            if run['status'] not in ('queued', 'running', 'stopping'):
                break
            time.sleep(.01)
        assert run['status'] == 'partial' and len(run['candidates']) == 2
        imported = workspace.store.import_candidates({
            'run_id': rid, 'ids': [run['candidates'][0]['id']], 'operation_id': uuid4().hex})
        params = run['parameters']
        city = params['cities'][0]
        query = query_for(city, 'cafe', params['radius'], params['per_pair'])
        key = hashlib.sha256(('v5|vk|direct|' + query + '|' + city['name']).encode()).hexdigest()
        now = stamp()
        rows = normalize(reply([920001]), city, 'cafe', now, 'vk', 'direct', 20)
        with workspace.store.connect() as db:
            db.execute('INSERT INTO parser_cache VALUES (?,?,?,?)', (
                key, json.dumps(rows, ensure_ascii=False), now,
                (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(timespec='seconds')))
        result = {'run_id': rid, 'imported_company_id': imported['company_ids'][0],
                  'selected_candidate_id': run['candidates'][1]['id'],
                  'parameters': params, 'source_attempts': 0,
                  'synthetic_transport': True, 'personal_database_used': False}
        (directory / 'fixture.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'prepared': True, 'network_requests': 0}))
    finally:
        workspace.close()


if __name__ == '__main__':
    main()
