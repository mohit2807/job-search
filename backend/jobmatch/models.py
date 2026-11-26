from pathlib import Path
import joblib
import numpy as np
from .features import FEATURES, pair_features

class Models:
    def __init__(self, directory):
        root = Path(directory)
        self.category = joblib.load(root/'category.joblib') if (root/'category.joblib').exists() else None
        self.suitability = joblib.load(root/'suitability.joblib') if (root/'suitability.joblib').exists() else None
        if self.suitability and self.suitability['features'] != FEATURES:
            raise ValueError('Suitability feature schema changed. Retrain model.')

    def classify(self, text):
        if self.category is None:
            return {'category': None, 'category_confidence': None}
        probabilities = self.category.predict_proba([text])[0]
        index = int(np.argmax(probabilities))
        return {'category': str(self.category.classes_[index]), 'category_confidence': float(probabilities[index])}

    def score(self, profile, job):
        # The same frozen, training-only vectorizer is used for every request.
        vectorizer = self.suitability['vectorizer'] if self.suitability else (self.category.named_steps['tfidf'] if self.category else None)
        if vectorizer is None:
            cs, js = set(profile['skills']), set(job['skills'])
            return {'score': None, 'score_status': 'suitability_model_untrained', 'features': None,
                    'matched_skills': sorted(cs & js), 'missing_skills': sorted(js - cs), 'unknown_requirements': ['model unavailable']}
        active = vectorizer
        features, explanations = pair_features(profile, job, active)
        score = None
        if self.suitability:
            model = self.suitability['model']
            positive = list(model.classes_).index(1)
            score = float(model.predict_proba([[features[k] for k in FEATURES]])[0, positive])
        return {'score': score, 'score_status': 'trained_model_estimate' if score is not None else 'suitability_model_untrained',
                'features': {k: None if np.isnan(v) else v for k, v in features.items()}, **explanations}
