"""Deterministic NLP; no downloaded models, embeddings, or network calls."""
import json
import re
from pathlib import Path
from nltk.tokenize import RegexpTokenizer

SKILLS = json.loads(Path(__file__).with_name('skills.json').read_text())
STOPWORDS = set('a an the and or of to in on for with from by at as is are was were be been it this that my our your i we'.split())
EDUCATION = {
    "Doctorate": [r'ph\.?d\.?', r'doctorate'],
    "Master’s degree": [r'm\.?tech\.?', r'm\.?sc\.?', r'm\.?s\.?', r'mba', r'master(?:s|[’\']s)?(?: of \w+)?'],
    "Bachelor’s degree": [r'b\.?tech\.?', r'b\.e\.', r'b\.?sc\.?', r'bachelor(?:s|[’\']s)?(?: of technology)?'],
    "Diploma": [r'diploma', r'associate(?:s|[’\']s)? degree']
}
EDU_RANK = {'Diploma': 1, 'Bachelor’s degree': 2, 'Master’s degree': 3, 'Doctorate': 4}
ROLES = ['software engineer', 'data scientist', 'data analyst', 'web developer', 'project manager', 'business analyst', 'accountant', 'human resources', 'sales manager', 'devops engineer', 'machine learning engineer']

def boundary(phrase):
    return r'(?<![\w+#])' + re.escape(phrase).replace(r'\ ', r'\s+') + r'(?![\w+#]|\.[a-z])'

def extract_skills(text):
    groups = {group: [name for name, aliases in entries.items() if any(re.search(boundary(alias), text, re.I) for alias in aliases)] for group, entries in SKILLS.items()}
    return sorted({s for values in groups.values() for s in values}), groups

def normalize_skills(values):
    lookup = {a.casefold(): name for entries in SKILLS.values() for name, aliases in entries.items() for a in [name, *aliases]}
    return sorted({lookup.get(str(v).strip().casefold(), str(v).strip()) for v in values if str(v).strip()})

def preprocess(text):
    text = text.lower()
    # Replace longest aliases first. Canonical multiword skills become one token.
    aliases = [(alias, re.sub(r'[^a-z0-9]', '_', name.lower()).strip('_')) for entries in SKILLS.values() for name, values in entries.items() for alias in values]
    # Explicit tokens prevent C/C++/C# from collapsing into the same word.
    special = {'C++': 'cplusplus', 'C#': 'csharp', 'C': 'clang'}
    aliases += [(k.lower(), v) for k, v in special.items()]
    for alias, token in sorted(aliases, key=lambda x: len(x[0]), reverse=True):
        if alias in ('c', 'c++', 'c#'):
            token = special[{'c': 'C', 'c++': 'C++', 'c#': 'C#'}[alias]]
        text = re.sub(boundary(alias), lambda _: token, text)
    tokens = RegexpTokenizer(r'[a-z0-9_]+').tokenize(text)
    return ' '.join(t for t in tokens if t not in STOPWORDS)

def extract_profile(text):
    skills, groups = extract_skills(text)
    degrees = [name for name, patterns in EDUCATION.items() if any(re.search(r'(?<!\w)' + p + r'(?!\w)', text, re.I) for p in patterns)]
    # Conservative explicit duration extraction. Dates and overlapping jobs need user review.
    durations = re.findall(r'(?<!\d)(\d{1,2}(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s*(?:of\s*)?(?:professional\s*|relevant\s*|work\s*)?experience', text, re.I)
    return {'text': text, 'skills': skills, 'skill_groups': groups,
            'experience_years': max(map(float, durations)) if durations else None,
            'experience_source': 'explicit duration; review required' if durations else 'unknown; enter manually',
            'education': max(degrees, key=lambda x: EDU_RANK[x]) if degrees else None,
            'education_mentions': degrees, 'role_keywords': [r for r in ROLES if re.search(boundary(r), text, re.I)],
            'category': None, 'category_confidence': None}