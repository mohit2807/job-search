# Pathfinder — AI-Powered Job Recommendation System

A university full-stack project using Angular + Angular Material, Flask, scikit-learn, NLTK, pypdf, and optional MySQL. No transformers, pretrained embeddings, or LLM APIs. Skill dictionaries and all ML training code are local.

## Current implementation and verified run

The category classifier is already trained locally on an explicitly selected OCR subset of the requested dataset. It achieved 75.6% holdout accuracy and 74.1% macro-F1 on 176 test resumes. [See the full validation record](docs/validation.md) for dataset counts, limitations, build/test evidence and remaining external inputs. The original downloaded ZIP is in `data/resume-data-pdf.zip`.

## 1. Install

Use Python 3.11 or 3.12 and Node 22.12+ / 24 LTS for Angular 21. On this machine Python 3.9 was used for backend validation; prefer the newer supported runtime for deployment.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
npm install --prefix frontend
```

Set a stable random SECRET_KEY in `.env`. Saved profiles/jobs belong to a signed, HttpOnly browser session. Keep the same hostname when accessing the app. Changing the secret or losing the cookie loses access to that session's records; this is a single-user academic app without accounts, login or cross-device recovery.

## 2. Dataset inspection and PDF → DataFrame

```sh
python scripts/download_dataset.py
# Image PDFs require OCR. On macOS:
brew install tesseract poppler
# On Ubuntu: sudo apt-get install tesseract-ocr poppler-utils
pip install -r backend/requirements-ocr.txt
PYTHONPATH=backend python -m training.prepare data/resume-data-pdf.zip --ocr
```

Source: https://www.kaggle.com/datasets/hadikp/resume-data-pdf . Download size is approximately 2 GB. If the public download endpoint requires authentication, use Kaggle's authenticated CLI to download `hadikp/resume-data-pdf` and pass the ZIP path. Do not commit credentials or resumes. Check the dataset's license/consent before redistribution; raw data and trained artifacts are gitignored by default.

The importer recursively discovers files without assuming counts or categories, reads ZIP entries without unsafe extraction, and treats each PDF's parent folder as its source category. `backend/training/category_map.json` documents equivalent folder variants observed in the actual archive. Ambiguous DOT and PBO labels stay separate. Original folder names survive in `source_category`. Remove or edit the mapping to study raw folder labels.

Outputs: `data/resumes.jsonl` (a Pandas-readable DataFrame), `data/inspection.json` (folder counts, extraction failures, duplicate and category analysis). Global normalized text duplicates are removed; conflicting labels for identical normalized text are excluded. OCR fallback only runs when pypdf finds insufficient text. Empty/unreadable PDFs are recorded, never silently turned into samples. Optional `--per-category 20` processes a deterministic subset for a quick training run; omitted means all PDFs. Report the subset explicitly in your university evaluation.

## 3. Train category classification

```sh
PYTHONPATH=backend MPLCONFIGDIR=/tmp/jobmatch-mpl python -m training.category --compare-rf
```

The stratified 80/20 holdout is created **before** TF-IDF fitting. Unigrams/bigrams + Logistic Regression predict the discovered category labels. Optional Random Forest uses the exact same training-only TF-IDF features and split. Preprocessing is saved as part of the joblib pipeline. Inspect `artifacts/category_metrics.json`, `category_split.csv` and `confusion_matrix.png`. The scripts report accuracy, macro precision/recall/F1, per-class metrics and a confusion matrix. Probabilities from predict_proba are estimates, not calibrated certainty.

Near-duplicate resumes can remain despite exact normalized deduplication; the dataset lacks reliable person IDs, so a person-disjoint evaluation cannot be guaranteed. This limitation is documented in the report. Do not claim holdout scores prove production performance.

## 4. Label and train suitability

Read [the annotation guide](docs/labeling.md). Provide real manually labeled candidate/job pairs in `data/labeled_pairs.jsonl`. To create an unlabeled template from actual search results saved as JSON:

```sh
PYTHONPATH=backend python -m training.make_pairs --jobs data/live_jobs.json
```

Review and annotate `data/pairs_to_label.jsonl`, then save reviewed rows to `data/labeled_pairs.jsonl`. The template leaves labels blank and never creates pseudo-ground-truth.

```sh
PYTHONPATH=backend python -m training.suitability data/labeled_pairs.jsonl
```

This saves `suitability.joblib`, metrics, and the candidate/job-disjoint split manifest. TF-IDF is consistently fitted on training pair texts only. Pair features include skill ratio/counts, experience match/difference, education match, text cosine similarity, category relevance, candidate/job skill counts, and missingness indicators. Unknown experience/education comparisons are not failed matches. The UI returns matched/missing skill names with the model score.

**No suitability artifact or fabricated training labels are supplied.** Until real annotations exist, scores remain “Unscored”; skill explanations and category classification still work. Once the category model is available, jobs are ordered by actual resume–description TF-IDF cosine similarity as a transparent fallback; this is never presented as a suitability probability. A supervised suitability model needs data the resume dataset does not contain.

## 5. Configure jobs and persistence

Put your real Job API key in `.env`; default is JSearch through RapidAPI. For an OpenWeb Ninja key, set `JOB_PROVIDER=openwebninja` and `JOB_API_URL=https://api.openwebninja.com/jsearch/search-v2`; these keys require the direct adapter rather than RapidAPI authentication. See [provider contract](docs/provider.md) for the generic configurable adapter and response shape. No fake jobs, salaries, application URLs, or fallback recommendations are returned. Full live-provider validation requires your key and final API schema.

SQLite runs immediately without a database server. For MySQL:

```sh
docker compose up -d mysql
```

Set `DATABASE_URL=mysql+pymysql://jobmatch:local-development-only@127.0.0.1:3306/jobmatch` in `.env` (or use your own password). Tables are created on startup. This repository includes MySQL configuration; verification may use SQLite when MySQL is unavailable.

## 6. Run

```sh
# terminal 1, from the project root
source .venv/bin/activate
python backend/run.py
# terminal 2
npm start --prefix frontend
```

Open http://localhost:4200 . After `npm run build --prefix frontend`, Flask also serves the built Angular app at http://127.0.0.1:5000 for a single-server local preview. Angular proxies `/api` to Flask on port 5000. Upload a PDF → review extracted skills, experience, education and category → save edits → set preferences → search jobs → read descriptions, compare skills and open any available application links → save jobs. Restart Flask after replacing model artifacts. PDFs are processed in memory, not persisted; extracted resume text and saved jobs persist in the database. “Delete my data” clears both for the active browser session.

The responsive dashboard includes empty/loading/error states, live model/API readiness, editable profiles, pagination, salary/work-mode preferences, saved opportunities and full job details. If the API returns unknown fields, the interface shows that explicitly. API responses are treated as text rather than rendered as HTML, and application links are checked for HTTP(S).

## 7. Verify

```sh
PYTHONPATH=backend pytest backend/tests -q
npm run build --prefix frontend
```

Tests cover technical terms, aliases and boundaries, missingness, actual cosine features, PDF errors, provider normalization, multiple application links, deduplication, rate limits, CSRF, session isolation, profile edits and saved-job persistence. These tests use clearly isolated fixtures, not fake live job results.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Model/provider readiness and CSRF token |
| POST | /api/resume | Multipart `resume` PDF, maximum 10 MB/50 pages |
| GET / PUT / DELETE | /api/profile | Fetch, edit or delete current profile and data |
| POST | /api/jobs/search | `{preferences: {...}, page: 1}` |
| GET / POST | /api/saved | List/save complete job |
| DELETE | /api/saved | Remove saved job with JSON `{id: "provider-id"}` (supports long opaque IDs) |
| DELETE | /api/saved/:jobId | Legacy removal route |

Mutations require `X-CSRF-Token` from health and the session cookie. Model artifacts are trusted local files: joblib must never load user uploads. CORS is limited to FRONTEND_ORIGIN. For public deployment add account authentication, migrations, request throttling, hardened PDF/OCR worker isolation, retention policies, HTTPS and a production WSGI server. Set COOKIE_SECURE=true with HTTPS and serve frontend/API on one origin.

## Code map

`backend/jobmatch/`: NLP, PDF handling, pair features, models, provider adapter, Flask routes and persistence. `backend/training/`: discovery and both training CLIs. `frontend/src/app/`: typed API client and dashboard. `notebooks/`: local/Colab walkthrough. `docs/`: labeling and provider contracts. `artifacts/`: saved pipelines and real evaluation reports. `data/`: local private dataset and extracted analysis.
