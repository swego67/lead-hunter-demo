"""Explicit small live acceptance, with isolated data and honest failure reports."""
import argparse
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from platform_app.server import Workspace


def wait(workspace,rid):
    deadline=time.monotonic()+280
    while time.monotonic()<deadline:
        run=workspace.store.parser_state(rid)['run']
        if run['status'] not in ('queued','running','stopping'):return run
        time.sleep(.2)
    workspace.parser.cancel(rid)
    raise TimeoutError('Live acceptance deadline exceeded')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-external-osm',action='store_true',required=True,
                        help='Two pairs only: Sochi/cafe and Moscow/dentist, 500 m, 20 objects each. At most four attempts per pair.')
    parser.add_argument('--scenario',choices=('coverage','moscow-recovery'),default='coverage')
    args=parser.parse_args()
    folder=ROOT/'.runtime'/'source-quality-live'/str(uuid4());folder.mkdir(parents=True)
    report={'personal_database_used':False,'synthetic_transport':False,'network_settings_changed':False,
            'vpn_state_asserted':False,'connection':'direct','scenario':args.scenario,'runs':[],'passed':False}
    workspace=Workspace(folder/'workspace.sqlite3');started=time.monotonic()
    try:
        for city,category in ([('moscow','dentist')] if args.scenario=='moscow-recovery' else [('sochi','cafe'),('moscow','dentist')]):
            command={'operation_id':uuid4().hex,'source':'osm','server':'vk','fallback':True,'connection':'direct',
                     'cities':[city],'categories':[category],'radius':500,'per_pair':20,'total_limit':20,'confirm_external_request':True}
            rid=workspace.parser.start(command)['run_id'];run=wait(workspace,rid)
            result={'run_id':rid,'city':city,'category':category,'status':run['status'],'error':run['error'],
                    'quality':run['quality'],'progress':run['progress']}
            report['runs'].append(result)
            if run['candidates']:
                save={'run_id':rid,'ids':[c['id'] for c in run['candidates']],'operation_id':uuid4().hex}
                imported=workspace.store.import_candidates(save)
                assert workspace.store.import_candidates(save)['replayed']
                repeated=workspace.store.import_candidates({**save,'operation_id':uuid4().hex})
                assert repeated['new']==0
                result['imported']=imported['new'];result['deduplication_checked']=True
            if run['status'] in ('completed','limited'):
                used=workspace.store.parser_state()['usage']['day_used']
                cached=wait(workspace,workspace.parser.start({**command,'operation_id':uuid4().hex})['run_id'])
                assert all(p['cached'] for p in cached['progress'])
                assert workspace.store.parser_state()['usage']['day_used']==used
                result['cache_without_network']=True
            print(json.dumps({'city':city,'category':category,'status':run['status'],'quality':run['quality']},ensure_ascii=False),flush=True)
        companies=workspace.store.companies();workspace.close();workspace=Workspace(folder/'workspace.sqlite3')
        assert len(workspace.store.companies())==len(companies)
        for result in report['runs']:
            saved=workspace.store.parser_state(result['run_id'])['run']
            assert saved['quality']==result['quality'] and saved['status']==result['status']
        report['restart_preserved']=True
        report['external_attempts']=workspace.store.parser_state()['usage']['day_used']
        report['passed']=all(r['status'] in ('completed','limited') for r in report['runs'])
    except Exception as e:
        report['check_error_type']=type(e).__name__
    finally:
        workspace.close();report['seconds']=round(time.monotonic()-started,2)
        (folder/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'passed':report['passed'],'report':str(folder/'result.json')},ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
