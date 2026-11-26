"""Inspect actual category folders, extract PDFs, retain provenance, deduplicate."""
import argparse
import hashlib
import json
import random
import re
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
from jobmatch.pdf import extract_pdf
from jobmatch.nlp import extract_profile

def main():
    p=argparse.ArgumentParser()
    p.add_argument('source');p.add_argument('--output',default='data');p.add_argument('--ocr',action='store_true')
    p.add_argument('--category-map',default='backend/training/category_map.json')
    p.add_argument('--per-category',type=int,default=0,help='Deterministic subset per normalized category; 0 means all')
    p.add_argument('--workers',type=int,default=4)
    args=p.parse_args();source=Path(args.source);out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    archive=zipfile.ZipFile(source) if source.is_file() else None
    names=[n for n in archive.namelist() if n.lower().endswith('.pdf')] if archive else [str(f.relative_to(source)) for f in source.rglob('*') if f.suffix.lower()=='.pdf']
    folders=Counter(str(Path(n).parent) for n in names)
    print('Actual PDF folders:',dict(folders),flush=True)
    mapping=json.loads(Path(args.category_map).read_text()) if Path(args.category_map).exists() else {}
    if args.per_category:
        random.Random(42).shuffle(names);counts=Counter();selected=[]
        for name in names:
            category=mapping.get(Path(name).parent.name,Path(name).parent.name)
            if counts[category]<args.per_category:selected.append(name);counts[category]+=1
        names=selected
        print(f'Deterministic subset: {len(names)} PDFs (up to {args.per_category} per category)',flush=True)
    def process(name):
        try:
            path=Path(name)
            if len(path.parts)<2:raise ValueError('No category folder; inspect archive and provide a categorized directory.')
            text,method=extract_pdf(archive.read(name) if archive else (source/name).read_bytes(),args.ocr)
            profile=extract_profile(text)
            fingerprint=hashlib.sha256(re.sub(r'\W+','',text.casefold()).encode()).hexdigest()
            return {'resume_id':hashlib.sha256(name.encode()).hexdigest()[:20],'category':mapping.get(path.parent.name,path.parent.name),'source_category':path.parent.name,'path':name,'text':text,'text_hash':fingerprint,'extraction_method':method,**{k:v for k,v in profile.items() if k not in ('category','text')}},None
        except Exception as exc:return None,{'path':name,'error':str(exc)}
    records,failures=[],[]
    with ThreadPoolExecutor(max_workers=max(1,min(args.workers,8))) as executor:
        for index,(record,failure) in enumerate(executor.map(process,names)):
            if record:records.append(record)
            if failure:failures.append(failure)
            if (index+1)%25==0:print(f'Processed {index+1}/{len(names)} ({len(records)} readable)',flush=True)
    if archive:archive.close()
    report={'source':str(source),'discovered_pdfs':sum(folders.values()),'processed_pdfs':len(names),'per_category_limit':args.per_category,'folders':dict(folders),'failures':failures}
    if not records:
        (out/'inspection.json').write_text(json.dumps(report,indent=2))
        raise SystemExit('No usable categorized PDFs found. Inspect inspection.json; image PDFs need --ocr.')
    frame=pd.DataFrame(records);conflict=frame.groupby('text_hash').category.nunique();bad=set(conflict[conflict>1].index)
    clean=frame[~frame.text_hash.isin(bad)].drop_duplicates('text_hash').copy()
    clean.to_json(out/'resumes.jsonl',orient='records',lines=True,force_ascii=False)
    report.update(readable=len(frame),conflicting_duplicate_hashes=len(bad),duplicates_or_conflicts_removed=len(frame)-len(clean),retained=len(clean),categories=clean.category.value_counts().to_dict())
    (out/'inspection.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k not in ('failures','folders')},indent=2))
if __name__=='__main__':main()
