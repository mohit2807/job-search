"""Diagnostic fixtures verify training mechanics, never production training labels."""
import json
import os
import subprocess
import sys
from pathlib import Path
import joblib
import numpy as np

def test_suitability_training_disjoint_and_predicts(tmp_path):
    pairs=[]
    for i in range(30):
        label=i%2
        pairs.append({'candidate_id':f'candidate{i}','job_id':f'job{i}','annotator':'TEST-FIXTURE', 'label':label,
            'candidate':{'text':f'Python SQL experience candidateunique{i}','skills':['Python','SQL'],'experience_years':2,'education':None,'category':None},
            'job':{'description':f'{"Python SQL" if label else "Java AWS"} role jobunique{i}','skills':['Python','SQL'] if label else ['Java','AWS'],'experience_years':2,'education':None,'category':None}})
    source=tmp_path/'fixture.jsonl';source.write_text('\n'.join(json.dumps(r) for r in pairs));out=tmp_path/'models'
    result=subprocess.run([sys.executable,'-m','training.suitability',str(source),'--output',str(out)],env={**os.environ,'PYTHONPATH':'backend'},capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    bundle=joblib.load(out/'suitability.joblib');splits=json.loads((out/'suitability_split.json').read_text())
    train,test=splits['train'],splits['test']
    assert {c for c,j in train}.isdisjoint(c for c,j in test)
    assert {j for c,j in train}.isdisjoint(j for c,j in test)
    vocab=bundle['vectorizer'].vocabulary_
    for c,j in test:
        i=c.removeprefix('candidate')
        assert f'candidateunique{i}' not in vocab and f'jobunique{i}' not in vocab
    assert np.isfinite(bundle['model'].predict_proba([[np.nan]*len(bundle['features'])])).all()
