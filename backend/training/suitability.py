"""Train ONLY from annotated candidate/job pairs. Split both entities disjointly."""
import argparse
import hashlib
import json
from pathlib import Path
import joblib
import numpy as np
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import roc_auc_score, brier_score_loss
from jobmatch.features import FEATURES, pair_features
from jobmatch.nlp import preprocess
from training.category import evaluate

def main():
    p=argparse.ArgumentParser(); p.add_argument('pairs'); p.add_argument('--output',default='artifacts'); args=p.parse_args()
    rows=[json.loads(line) for line in Path(args.pairs).read_text().splitlines() if line.strip()]
    # Connected components prevent any repeated candidate or job from crossing the split.
    parent={}
    def find(x):
        parent.setdefault(x,x)
        if parent[x]!=x: parent[x]=find(parent[x])
        return parent[x]
    def union(a,b): parent[find(a)]=find(b)
    for r in rows:
        if r.get('label') not in (0,1) or not r.get('annotator'): raise ValueError('Every row needs label 0/1 and annotator.')
        if not r.get('candidate_id') or not r.get('job_id'): raise ValueError('Missing entity IDs.')
        c,j=r['candidate'],r['job']
        # Join duplicate texts even if IDs differ.
        fingerprint=lambda t: hashlib.sha256(''.join(t.lower().split()).encode()).hexdigest()
        union('c:'+str(r['candidate_id']),'ct:'+fingerprint(c['text']))
        union('j:'+str(r['job_id']),'jt:'+fingerprint(j['description']))
        union('c:'+str(r['candidate_id']),'j:'+str(r['job_id']))
    groups={}
    for r in rows: groups.setdefault(find('c:'+str(r['candidate_id'])),[]).append(r)
    if len(groups)<5: raise ValueError('Need at least 5 independent candidate/job graph components for a disjoint holdout. Avoid pairing every candidate with every job.')
    rng=np.random.RandomState(42); keys=list(groups); rng.shuffle(keys); cut=max(1,round(len(keys)*.2))
    test=[r for k in keys[:cut] for r in groups[k]]; train=[r for k in keys[cut:] for r in groups[k]]
    if any(set(r['label'] for r in part)!={0,1} for part in (train,test)): raise ValueError('Both train and test need positive and negative labels; collect more independent annotated examples.')
    vectorizer=TfidfVectorizer(preprocessor=preprocess,token_pattern=r'(?u)\b\w+\b',ngram_range=(1,2),max_features=30000,sublinear_tf=True)
    vectorizer.fit([r['candidate']['text'] for r in train]+[r['job']['description'] for r in train])
    def matrix(part): return [[pair_features(r['candidate'],r['job'],vectorizer)[0][f] for f in FEATURES] for r in part]
    model=Pipeline([('imputer',SimpleImputer(strategy='constant',fill_value=0,keep_empty_features=True)),('scale',StandardScaler()),('classifier',LogisticRegression(max_iter=2000,random_state=42))])
    model.fit(matrix(train),[r['label'] for r in train]); y=[r['label'] for r in test]; x=matrix(test); probabilities=model.predict_proba(x)[:,list(model.classes_).index(1)]
    metrics=evaluate(y,model.predict(x),[0,1]); metrics.update(roc_auc=roc_auc_score(y,probabilities),brier_score=brier_score_loss(y,probabilities),train_size=len(train),test_size=len(test),components=len(groups),split='candidate AND job disjoint connected components',probability_note='Uncalibrated model estimate, not a hiring probability.')
    out=Path(args.output); out.mkdir(parents=True,exist_ok=True)
    joblib.dump({'model':model,'vectorizer':vectorizer,'features':FEATURES},out/'suitability.joblib'); (out/'suitability_metrics.json').write_text(json.dumps(metrics,indent=2))
    (out/'suitability_split.json').write_text(json.dumps({'train':[[r['candidate_id'],r['job_id']] for r in train],'test':[[r['candidate_id'],r['job_id']] for r in test]},indent=2))
    print(json.dumps(metrics,indent=2))
if __name__=='__main__': main()
