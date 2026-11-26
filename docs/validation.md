# Verified local run

## Actual data

Downloaded the user-specified Kaggle archive (`hadikp/resume-data-pdf`) and inspected its real contents: **8,905 PDFs in 97 parent folders**. Sampled PDFs were image-only; pypdf-only processing found no usable text in the full initial extraction pass. Tesseract OCR was installed and used as fallback.

The initial training run deliberately selected **20 PDFs per mapped category**, with seed 42: 900 PDFs, 45 normalized categories. 889 extracted successfully; 11 failed/empty files were recorded. Removing 9 normalized-text duplicates left **880 resumes**. Full-data OCR was not completed. Reproduce the exploratory dataset with:

```sh
OMP_THREAD_LIMIT=1 PYTHONPATH=backend python -m training.prepare data/resume-data-pdf.zip --ocr --workers 8 --per-category 20
PYTHONPATH=backend MPLCONFIGDIR=/tmp/jobmatch-mpl python -m training.category --compare-rf
```

Omit `--per-category 20` to process the entire archive for the final university evaluation. This can take substantial time. Mapping provenance, original folders and extraction failures are retained in `data/inspection.json` and `resumes.jsonl`. Ambiguous DOT/PBO labels stay separate.

## Category holdout results

704 training / 176 testing resumes, stratified seed 42; vectorization fitted only on training data.

| Metric | Logistic Regression | Random Forest |
|---|---:|---:|
| Accuracy | 0.7557 | 0.7614 |
| Macro-F1 | 0.7415 | 0.7347 |

Logistic Regression macro precision: 0.7903; macro recall: 0.7537. The persisted production pipeline is Logistic Regression. Detailed per-category reports, exact split hashes and confusion matrix are in `artifacts/`. These are exploratory results from a small subset, not full-dataset benchmarks. Near duplicates/person overlap may remain beyond exact normalized deduplication.

## Application verification

- Angular production build passed (Angular 21.2, TypeScript 5.9).
- Eight automated tests passed, including provider normalization/rate limits, profile/CSRF/session persistence, technical term preservation, missingness and suitability training mechanics.
- The suitability trainer was exercised with explicitly diagnostic test fixtures in a temporary directory. Those test artifacts are not production models or a claimed real evaluation.
- A real held-out Kaggle image PDF passed the multipart upload endpoint, Tesseract OCR, category prediction and candidate/job feature calculation using a temporary database. Smoke-test details are saved in `artifacts/smoke_test.json`.
- Flask served the compiled Angular app successfully; the desktop browser rendered the dashboard and its empty/model-configuration states.
- SQLite persistence was tested. MySQL configuration is included; no MySQL server was available for a live MySQL check.
- JSearch and generic provider adapters are implemented and fixture-tested. Live provider calls have not been verified without the user's API key and final provider schema.
- The real suitability model remains untrained because the supplied resume dataset has no suitability annotations. No suitability scores or production labels were fabricated.

The local verification environment used Python 3.9.6 and emitted a LibreSSL/urllib3 compatibility warning. Use Python 3.11/3.12 with OpenSSL for clean setup and live API access. Installed backend versions are recorded in `backend/requirements-tested-py39.txt`; normal setup should use `requirements.txt` or `requirements-ocr.txt` with the newer Python runtime.
