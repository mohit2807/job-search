"""Download public Kaggle archive, or use Kaggle CLI authentication if needed."""
import argparse
from pathlib import Path
import requests
p=argparse.ArgumentParser(); p.add_argument('--output',default='data/resume-data-pdf.zip'); args=p.parse_args()
path=Path(args.output); path.parent.mkdir(parents=True,exist_ok=True)
with requests.get('https://www.kaggle.com/api/v1/datasets/download/hadikp/resume-data-pdf',stream=True,timeout=(10,120)) as response:
    response.raise_for_status()
    with path.open('wb') as f:
        for chunk in response.iter_content(1024*1024): f.write(chunk)
print(path)
