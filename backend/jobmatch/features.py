import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from .nlp import EDU_RANK, normalize_skills

FEATURES = ['skill_match_ratio', 'matched_skill_count', 'missing_skill_count', 'experience_match', 'experience_difference', 'education_match', 'tfidf_similarity', 'category_match', 'candidate_skill_count', 'job_required_skill_count', 'skills_known', 'experience_known', 'education_known', 'category_known']

def pair_features(candidate, job, vectorizer):
    cs, js = set(normalize_skills(candidate.get('skills', []))), set(normalize_skills(job.get('skills', [])))
    matched, missing = sorted(cs & js), sorted(js - cs)
    ce, je = candidate.get('experience_years'), job.get('experience_years')
    exp_known = ce is not None and je is not None
    cd, jd = candidate.get('education'), job.get('education')
    edu_known = cd in EDU_RANK and jd in EDU_RANK
    cc, jc = candidate.get('category'), job.get('category')
    cat_known = bool(cc and jc)
    similarity = float(cosine_similarity(vectorizer.transform([candidate.get('text', '')]), vectorizer.transform([job.get('description', '')]))[0, 0])
    values = [len(matched)/len(js) if js else np.nan, len(matched), len(missing),
              float(ce >= je) if exp_known else np.nan, ce-je if exp_known else np.nan,
              float(EDU_RANK[cd] >= EDU_RANK[jd]) if edu_known else np.nan, similarity,
              float(cc == jc) if cat_known else np.nan, len(cs), len(js), float(bool(js)), float(exp_known), float(edu_known), float(cat_known)]
    return dict(zip(FEATURES, values)), {'matched_skills': matched, 'missing_skills': missing,
        'unknown_requirements': [k for k, known in [('skills', bool(js)), ('experience', exp_known), ('education', edu_known), ('category', cat_known)] if not known]}
