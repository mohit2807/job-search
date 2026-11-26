import argparse
import json
from pathlib import Path
import joblib
import pandas as pd
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, classification_report, confusion_matrix
from jobmatch.nlp import preprocess

def evaluate(y, predicted, labels):
    precision, recall, f1, _ = precision_recall_fscore_support(y, predicted, average='macro', zero_division=0)
    return {'accuracy':accuracy_score(y,predicted), 'macro_precision':precision, 'macro_recall':recall, 'macro_f1':f1,
            'classification_report':classification_report(y,predicted, output_dict=True, zero_division=0), 'labels':list(labels), 'confusion_matrix':confusion_matrix(y,predicted, labels=labels).tolist()}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--data',default='data/resumes.jsonl'); p.add_argument('--output',default='artifacts'); p.add_argument('--compare-rf',action='store_true'); args=p.parse_args()
    frame=pd.read_json(args.data,lines=True).drop_duplicates('text_hash')
    if frame.category.value_counts().min()<2: raise SystemExit('Each category needs at least two distinct resumes. Inspect rare categories.')
    train,test=train_test_split(frame,test_size=max(.2,frame.category.nunique()/len(frame)),stratify=frame.category,random_state=42)
    pipeline=Pipeline([('tfidf',TfidfVectorizer(preprocessor=preprocess,token_pattern=r'(?u)\b\w+\b',ngram_range=(1,2),min_df=2,max_features=40000,sublinear_tf=True)),('classifier',LogisticRegression(max_iter=2000,class_weight='balanced',random_state=42))])
    
    pipeline.fit(train.text,train.category)
    report=evaluate(test.category,pipeline.predict(test.text),pipeline.classes_)
    report.update(train_size=len(train),test_size=len(test),seed=42,split_note='Normalized duplicate texts removed globally before stratified split; no person identifiers are available to guarantee person-level independence.')
    out=Path(args.output); out.mkdir(exist_ok=True,parents=True)
    joblib.dump(pipeline,out/'category.joblib')
    if args.compare_rf:
        tfidf=pipeline.named_steps['tfidf']; rf=RandomForestClassifier(n_estimators=150,max_depth=40,class_weight='balanced',random_state=42,n_jobs=-1)
        rf.fit(tfidf.transform(train.text),train.category)
        report['random_forest']=evaluate(test.category,rf.predict(tfidf.transform(test.text)),pipeline.classes_)
    (out/'category_metrics.json').write_text(json.dumps(report,indent=2))
    pd.concat([train.assign(split='train'),test.assign(split='test')])[['resume_id','text_hash','category','split']].to_csv(out/'category_split.csv',index=False)
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from sklearn.metrics import ConfusionMatrixDisplay
    fig,ax=plt.subplots(figsize=(14,12)); ConfusionMatrixDisplay.from_predictions(test.category,pipeline.predict(test.text),ax=ax,xticks_rotation=90,colorbar=False); fig.tight_layout(); fig.savefig(out/'confusion_matrix.png'); plt.close(fig)
    print(json.dumps({k:v for k,v in report.items() if k in ('accuracy','macro_f1','train_size','test_size')},indent=2))
if __name__=='__main__': main()
