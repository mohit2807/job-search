"""Prepare UNLABELED records from real resumes and normalized live jobs."""
import argparse
import json
import random
from pathlib import Path
import pandas as pd

def main():
    p=argparse.ArgumentParser();p.add_argument('--resumes',default='data/resumes.jsonl');p.add_argument('--jobs',required=True);p.add_argument('--output',default='data/pairs_to_label.jsonl');p.add_argument('--limit',type=int,default=500);args=p.parse_args()
    resumes=pd.read_json(args.resumes,lines=True).to_dict('records')
    payload=json.loads(Path(args.jobs).read_text());jobs=payload.get('jobs',[]) if isinstance(payload,dict) else payload
    if not isinstance(jobs,list) or not jobs:raise ValueError('Provide real normalized jobs from the search endpoint.')
    jobs=list({j['id']:j for j in jobs if j.get('description')}.values())
    if len(jobs)<5:raise ValueError('Collect at least 5 distinct jobs for independent evaluation components.')
    rng=random.Random(42);rng.shuffle(resumes);rng.shuffle(jobs)
    output=[]
    for i,c in enumerate(resumes[:max(1,args.limit)]):
        j=jobs[i%len(jobs)]
        # Category left unknown to avoid introducing classifier-derived leakage.
        candidate={k:c.get(k) for k in ('text','skills','experience_years','education')};candidate['category']=None
        job={k:j.get(k) for k in ('description','skills','experience_years','education')};job['category']=None
        output.append({'candidate_id':c['resume_id'],'job_id':j['id'],'annotator':None,'label':None,'candidate':candidate,'job':job,'notes':''})
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text('\n'.join(json.dumps(r,ensure_ascii=False) for r in output)+'\n')
    print(f'Wrote {len(output)} UNLABELED pairs. Review every requirement and record human judgments before training. Handle resume data privately.')
if __name__=='__main__':main()
