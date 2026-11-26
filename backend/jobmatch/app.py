import os
import secrets
import hashlib
import json
from pathlib import Path
from flask import Flask, request, jsonify, session
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from dotenv import load_dotenv
from sqlalchemy import UniqueConstraint
from werkzeug.exceptions import HTTPException
from .nlp import extract_profile, normalize_skills, EDU_RANK
from .pdf import extract_pdf, PDFError
from .providers import JobProvider, ProviderError
from .models import Models

ROOT = Path(__file__).resolve().parents[2]
db = SQLAlchemy()

class Candidate(db.Model):
    id = db.Column(db.String(64), primary_key=True)
    profile = db.Column(db.JSON, nullable=False)

class SavedJob(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    owner = db.Column(db.String(64), nullable=False, index=True)
    job_id = db.Column(db.String(255), nullable=False)
    job = db.Column(db.JSON, nullable=False)
    __table_args__ = (UniqueConstraint('owner', 'job_id'),)


def saved_job_key(provider_id):
    """Bound the indexed key while keeping the full provider ID in job JSON.

    Short IDs keep their existing keys so previously saved records need no migration.
    Provider IDs can be opaque strings much longer than a MySQL VARCHAR(255).
    """
    if not isinstance(provider_id, str) or not provider_id.strip():
        raise ValueError('Job is missing a valid provider ID.')
    if len(provider_id) <= 255:
        return provider_id
    return 'sha256:' + hashlib.sha256(provider_id.encode('utf-8')).hexdigest()

def create_app(test_config=None):
    load_dotenv(ROOT/'.env')
    app = Flask(__name__, static_folder=str(ROOT/'frontend/dist/jobmatch/browser'), static_url_path='')
    app.config.update(SECRET_KEY=os.getenv('SECRET_KEY') or secrets.token_hex(32), MAX_CONTENT_LENGTH=10*1024*1024,
        SQLALCHEMY_DATABASE_URI=os.getenv('DATABASE_URL', 'sqlite:///jobmatch.db'),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE') == 'true',
        **{k: os.getenv(k, v) for k, v in {'JOB_PROVIDER':'jsearch', 'JOB_API_KEY':'', 'JOB_API_URL':'https://jsearch.p.rapidapi.com/search', 'JOB_API_HOST':'jsearch.p.rapidapi.com'}.items()})
    if test_config: app.config.update(test_config)
    CORS(app, origins=[os.getenv('FRONTEND_ORIGIN', 'http://localhost:4200')], supports_credentials=True)
    db.init_app(app)
    with app.app_context(): db.create_all()
    models = Models(ROOT/'artifacts')
    provider = JobProvider(app.config)

    def owner():
        if 'owner' not in session: session['owner'] = secrets.token_hex(24)
        return session['owner']

    def body():
        value = request.get_json(silent=True)
        if not isinstance(value, dict): raise ValueError('Expected a JSON object.')
        return value

    def csrf_check():
        if request.method in ('POST', 'PUT', 'DELETE') and request.headers.get('X-CSRF-Token') != session.get('csrf', secrets.token_hex(32)):
            return jsonify(error='Session expired. Reload the page.'), 403
    app.before_request(csrf_check)

    @app.get('/')
    def frontend():
        if (ROOT/'frontend/dist/jobmatch/browser/index.html').exists():
            return app.send_static_file('index.html')
        return jsonify(message='Build frontend with npm run build --prefix frontend, or use the Angular dev server.')

    @app.get('/api/health')
    def health():
        owner()
        if 'csrf' not in session: session['csrf'] = secrets.token_hex(24)
        return jsonify(category_model=models.category is not None, suitability_model=models.suitability is not None,
            provider_configured=bool(app.config['JOB_API_KEY']), csrf_token=session['csrf'])

    @app.post('/api/resume')
    def resume():
        file = request.files.get('resume')
        if not file or not file.filename.lower().endswith('.pdf'): raise ValueError('Upload a PDF in the resume field.')
        data = file.read()
        if not data.startswith(b'%PDF-'): raise ValueError('File does not have a PDF signature.')
        text, method = extract_pdf(data, os.getenv('ENABLE_OCR') == 'true')
        profile = {**extract_profile(text), **models.classify(text), 'extraction_method': method}
        row = db.session.get(Candidate, owner())
        if row: row.profile = profile
        else: db.session.add(Candidate(id=owner(), profile=profile))
        db.session.commit()
        return jsonify(profile)

    @app.get('/api/profile')
    def get_profile():
        row = db.session.get(Candidate, owner())
        return jsonify(row.profile if row else None)

    @app.put('/api/profile')
    def update_profile():
        data = body()
        text = data.get('text', '')
        skills = data.get('skills', [])
        years = data.get('experience_years')
        if not isinstance(text, str) or len(text) > 150000: raise ValueError('Invalid resume text.')
        if not isinstance(skills, list) or len(skills) > 200 or any(not isinstance(x, str) or len(x)>100 for x in skills): raise ValueError('Invalid skills.')
        if years is not None and (not isinstance(years, (int, float)) or not 0 <= years <= 80): raise ValueError('Experience must be between 0 and 80, or null.')
        if data.get('education') is not None and data['education'] not in EDU_RANK: raise ValueError('Invalid education.')
        category = data.get('category')
        if category is not None and (not isinstance(category, str) or len(category)>100): raise ValueError('Invalid category.')
        profile = {**extract_profile(text), **models.classify(text), 'skills': normalize_skills(skills), 'experience_years': years, 'education': data.get('education')}
        if category != profile.get('category'): profile.update(category=category, category_confidence=None)
        row = db.session.get(Candidate, owner())
        if row: row.profile = profile
        else: db.session.add(Candidate(id=owner(), profile=profile))
        db.session.commit()
        return jsonify(profile)

    @app.post('/api/jobs/search')
    def search():
        data = body()
        row = db.session.get(Candidate, owner())
        if not row: raise ValueError('Upload or create your profile first.')
        prefs, page = data.get('preferences', {}), data.get('page', 1)
        valid_page = (type(page) is int and 1 <= page <= 100) or (isinstance(page, str) and 0 < len(page) <= 16000)
        if not isinstance(prefs, dict) or not valid_page: raise ValueError('Invalid preferences or page.')
        for k in ('role', 'location', 'employment_type', 'work_mode'):
            if k in prefs and (not isinstance(prefs[k], str) or len(prefs[k]) > 200): raise ValueError('Invalid preference: '+k)
        minimum = prefs.get('salary_min')
        if minimum is not None and (not isinstance(minimum, (int, float)) or not 0 <= minimum <= 1e9): raise ValueError('Invalid salary minimum.')
        jobs, next_page = provider.search(prefs, row.profile, page)
        results = []
        for job in jobs:
            if models.category: job['category'] = models.classify(job['description'])['category']
            salary = job.get('salary') or {}
            warnings = []
            if prefs.get('work_mode'):
                if job.get('work_mode') and job['work_mode'].lower() != prefs['work_mode'].lower(): continue
                if not job.get('work_mode'): warnings.append('Work mode unknown')
            if minimum is not None:
                comparable = salary.get('currency') == prefs.get('currency') and (salary.get('period') or '').upper() == (prefs.get('salary_period') or '').upper()
                top = salary.get('max') if salary.get('max') is not None else salary.get('min')
                if comparable and isinstance(top, (float, int)) and top < minimum: continue
                if not comparable or top is None: warnings.append('Salary unknown or not comparable')
            results.append({**job, **models.score(row.profile, job), 'preference_warnings': warnings})
        results.sort(key=lambda j: j['score'] if j['score'] is not None else ((j.get('features') or {}).get('tfidf_similarity') or 0), reverse=True)
        return jsonify(jobs=results, next_page=next_page)

    @app.get('/api/saved')
    def saved(): return jsonify([r.job for r in SavedJob.query.filter_by(owner=owner()).order_by(SavedJob.id.desc()).all()])

    @app.post('/api/saved')
    def save():
        job = body()
        key = saved_job_key(job.get('id'))
        if len(json.dumps(job, ensure_ascii=False, allow_nan=False).encode('utf-8')) > 200000:
            raise ValueError('Job details are too large to save.')
        row = SavedJob.query.filter_by(owner=owner(), job_id=key).first()
        if not row:
            db.session.add(SavedJob(owner=owner(), job_id=key, job=job)); db.session.commit()
        return jsonify(saved=True), 201

    @app.delete('/api/saved', defaults={'job_id': None})
    @app.delete('/api/saved/<path:job_id>')
    def delete(job_id):
        key = saved_job_key(body().get('id') if job_id is None else job_id)
        SavedJob.query.filter_by(owner=owner(), job_id=key).delete(); db.session.commit()
        return jsonify(deleted=True)

    @app.delete('/api/profile')
    def clear():
        Candidate.query.filter_by(id=owner()).delete()
        SavedJob.query.filter_by(owner=owner()).delete(); db.session.commit()
        return jsonify(deleted=True)

    @app.errorhandler(Exception)
    def error(exc):
        if isinstance(exc, ProviderError):
            response = jsonify(error=str(exc)); response.status_code=exc.status
            if exc.retry_after: response.headers['Retry-After']=exc.retry_after
            return response
        if isinstance(exc, (ValueError, PDFError)): return jsonify(error=str(exc)), 400
        if isinstance(exc, HTTPException): return jsonify(error=exc.description), exc.code
        db.session.rollback(); app.logger.exception('Request failed')
        return jsonify(error='Internal server error. Check backend logs.'), 500
    return app
