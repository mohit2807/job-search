# Building a defensible suitability dataset

The Kaggle PDFs have resume folder labels. They have **no candidate–job suitability labels**. A second supervised model cannot honestly be trained using these alone. Do not label pairs using skill overlap and then claim the model independently learned suitability.

Collect real normalized job descriptions from an authorized API response (observe provider retention terms), and associate consented/anonymized resumes. Manually annotate independent candidate/job sets. Each JSONL row has this shape (this is a schema illustration, not a training observation):

```json
{"candidate_id":"stable-resume-id","job_id":"stable-job-id","annotator":"reviewer-id","label":1,"candidate":{"text":"original anonymized resume text","skills":["Python","SQL"],"experience_years":2,"education":"Bachelor’s degree","category":null},"job":{"description":"original job description","skills":["Python"],"experience_years":null,"education":null,"category":null}}
```

Use label 1 when the resume meets the role's core mandatory requirements and there is credible evidence for the work; label 0 when material mandatory requirements are unmet. When evidence is insufficient, defer annotation rather than defaulting to 0. Record optional notes, reason, source, and review date. Have a second reviewer independently label a subset and report agreement. Include difficult positive/negative examples, not only obvious role mismatches. Aim for hundreds to thousands of reviewed pairs; there is no universal minimum that guarantees useful performance.

Split **both candidate and job entities**, including identical texts, disjointly: the training command constructs connected components and holds out 20% of independent components with seed 42. A fully connected pairing graph cannot provide this holdout; gather multiple independent blocks. Every split must contain both labels. Use a separate validation set/cross-validation for tuning; do not repeatedly tune against the saved test scores.

TF-IDF is fitted on training pair texts only. Unknown numeric comparisons become NaN, then 0 after imputation, accompanied by explicit known/unknown indicators. Logistic Regression learns from all numerical features. Metrics include precision, recall, macro-F1, confusion matrix, ROC-AUC and Brier score. Probabilities are uncalibrated estimates; this project does not claim calibrated hiring probabilities. Category predictions are optional coarse relevance signals: folder names often differ from job titles and require review. Never train the resume classifier using suitability holdout resumes if you later add its category predictions as features.
