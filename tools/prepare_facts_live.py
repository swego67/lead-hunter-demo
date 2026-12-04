"""Explicit small public-record fixture, never the user's workspace."""
import json
import re
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from platform_app.outbound import PublicFetcher
from platform_app.domain import prepare_company
from platform_app.storage import Store,now

if len(sys.argv)!=3 or sys.argv[1]!='--confirm-external-osm' or not re.fullmatch(r'[a-f0-9-]{36}',sys.argv[2]):raise SystemExit('Explicit live opt-in and UUID required')
folder=ROOT/'.runtime/facts-live'/sys.argv[2]
if folder.exists():raise SystemExit('Use a new isolated folder')
folder.mkdir(parents=True)
url='https://api.openstreetmap.org/api/0.6/nodes.json?nodes=4174201159,1391410439,4582332128'
status,headers,body=PublicFetcher(max_requests=1,max_bytes=200000,seconds=20).fetch(url,headers={'User-Agent':'LeadHunter/'+json.loads((ROOT/'desktop/package.json').read_text(encoding='utf-8'))['version']+' live-acceptance'})
if status!=200:raise SystemExit('OSM seed source unavailable: '+str(status))
elements=json.loads(body)['elements'];store=Store(folder/'platform.sqlite3')
records=[]
with store.connect() as db:
    for e in elements:
        if e.get('type')!='node' or e.get('id') not in (4174201159,1391410439,4582332128):continue
        # Deliberately emulate older imported cards missing fields, using only
        # today's public OSM data. No user's SQLite/config/history is read.
        c=prepare_company({'name':e['tags']['name'],'city':'Санкт-Петербург','category':'Салон красоты','source_note':'OpenStreetMap contributors (ODbL), individual object API, isolated acceptance'})
        c['coordinates']={k:e[k] for k in ('lat','lon')}
        c['parser_source']={'url':'https://www.openstreetmap.org/node/'+str(e['id']),'endpoint':url,'fetched_at':now(),'license':'ODbL','request_method':'GET','network_route':'direct'}
        cid=db.execute('INSERT INTO companies(record_key,payload,created_at,updated_at) VALUES (?,?,?,?)',(c['record_key'],json.dumps(c,ensure_ascii=False),now(),now())).lastrowid
        records.append({'id':cid,'name':c['name'],'source_id':e['id']})
assert len(records)==3
(folder/'seed.json').write_text(json.dumps({'public_objects':records,'personal_database_used':False,'external_seed_requests':1},ensure_ascii=False,indent=2),encoding='utf-8')
print(str(folder))
