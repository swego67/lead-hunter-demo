"""Prepare fictional evaluation inputs. This tool never calls a model."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from platform_app.ai_contract import prepare_request
from platform_app.ai_prompt import build_message_prompt


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,help='Optional local JSON output; default is validation only')
    args=parser.parse_args()
    cases=json.loads((ROOT/'docs/ai/model_evaluation_cases.json').read_text(encoding='utf-8'))
    ids=set();prepared=[]
    for index,case in enumerate(cases,1):
        if case['id'] in ids:
            raise ValueError('Duplicate evaluation case')
        ids.add(case['id'])
        company={'id':index,'name':case['name'],'city':case['city'],
                 'category':case['category'],'is_demo':True,'draft':None}
        request=prepare_request(company,operation_id=f'{index:032x}',confirm_data=True,
                                **{key:case[key] for key in ('service','task','language','tone','incoming_text')})
        prompt=build_message_prompt(request)
        prepared.append({'case':case['id'],'request':asdict(request),
                         'messages':[{'role':'system','content':prompt.system},
                                     {'role':'user','content':prompt.user_json}],
                         'response_schema':prompt.response_schema,'review':case['review']})
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps({'real_model_calls':0,'cases':prepared},ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'{len(prepared)} fictional cases validated; real model calls: 0. Quality has NOT been measured.')


if __name__=='__main__':
    main()
