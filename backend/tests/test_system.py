import io
import numpy as np
import pytest
from pypdf import PdfWriter
from sklearn.feature_extraction.text import TfidfVectorizer
from jobmatch.nlp import preprocess, extract_profile, extract_skills
from jobmatch.features import pair_features
from jobmatch.providers import normalize, JobProvider, ProviderError
from jobmatch.app import create_app
from jobmatch.pdf import extract_pdf, PDFError

def test_technical_terms():
    text='C C++ C# R Go Node.js ReactJS Express.js Python SQL machine learning'
    tokens=preprocess(text).split()
    assert {'clang','cplusplus','csharp','r','go','node_js','react','express','machine_learning'} <= set(tokens)
    skills,_=extract_skills('JavaScript, React.js, ExpressJS, Go and PostgreSQL')
    assert {'JavaScript','React','Express','Go','PostgreSQL'}<=set(skills)
    assert 'Java' not in skills and 'SQL' not in skills and 'R' not in skills
    assert extract_skills('scalable cargo reaction expressions')[0]==[]

def test_unknown_and_degrees():
    p=extract_profile('B.Tech graduate; 2 years of experience with Python')
    assert p['education']=='Bachelor’s degree' and p['experience_years']==2
    assert extract_profile('Python developer')['experience_years'] is None
    assert extract_profile('Python developer')['education'] is None
    assert extract_profile('I want to be a developer')['education'] is None
    assert extract_profile('B.E. graduate')['education'] == 'Bachelor’s degree'

def test_features_actual_cosine():
    c=extract_profile('Python SQL machine learning Flask. B.Tech. 2 years of experience')
    j=extract_profile('Python SQL machine learning AWS. Bachelor of Technology. 2 years of experience')
    j['description']=j['text']
    v=TfidfVectorizer(preprocessor=preprocess,token_pattern=r'(?u)\b\w+\b').fit([c['text'],j['description']])
    f,why=pair_features(c,j,v)
    assert f['skill_match_ratio']==.75 and f['experience_match']==1 and f['education_match']==1
    assert why['missing_skills']==['AWS'] and len(why['matched_skills'])==3
    assert 0<f['tfidf_similarity']<1
    c['experience_years']=None
    assert np.isnan(pair_features(c,j,v)[0]['experience_match'])

def test_normalization_links_and_missing():
    j=normalize({'job_id':'a','job_title':'Dev','job_description':'Python','job_apply_link':'https://company.com/apply','job_apply_options':[{'publisher':'Board','apply_link':'https://board.com/a'},{'apply_link':'javascript:alert(1)'}]},'jsearch')
    assert len(j['application_options'])==2
    assert j['salary']['min'] is None and j['work_mode'] is None
    assert j['skills']==['Python']

def test_blank_pdf():
    b=io.BytesIO(); w=PdfWriter();w.add_blank_page(width=600,height=800);w.write(b)
    with pytest.raises(PDFError): extract_pdf(b.getvalue())
    with pytest.raises(PDFError): extract_pdf(b'garbage')

@pytest.fixture
def client(tmp_path):
    app=create_app({'TESTING':True,'SQLALCHEMY_DATABASE_URI':'sqlite:///'+str(tmp_path/'test.db'),'SECRET_KEY':'test','JOB_API_KEY':''})
    return app.test_client()

def test_api_profile_csrf_saved_isolation(client):
    token=client.get('/api/health').json['csrf_token']; headers={'X-CSRF-Token':token}
    assert client.put('/api/profile',json={}).status_code==403
    p={'text':'Python Flask developer','skills':['Python','ReactJS'],'experience_years':None,'education':None,'category':None}
    assert client.put('/api/profile',json=p,headers=headers).status_code==200
    assert 'React' in client.get('/api/profile').json['skills']
    assert client.post('/api/jobs/search',json={'preferences':{'role':'Developer'}},headers=headers).status_code==503
    j={'id':'test/job','title':'Test fixture'}
    assert client.post('/api/saved',json=j,headers=headers).status_code==201
    client.post('/api/saved',json=j,headers=headers)
    assert len(client.get('/api/saved').json)==1
    other=client.application.test_client()
    assert other.get('/api/saved').json==[]
    assert client.delete('/api/saved/test%2Fjob',headers=headers).status_code==200
    assert client.get('/api/saved').json==[]
    assert client.put('/api/profile',json={**p,'experience_years':-1},headers=headers).status_code==400
    assert client.post('/api/resume',data={'resume':(io.BytesIO(b'fake'),'x.pdf')},headers=headers).status_code==400
    assert client.delete('/api/profile',headers=headers).status_code==200
    assert client.get('/api/profile').json is None

def test_provider_dedup_and_rate_limit(monkeypatch):
    class Response:
        status_code=200;headers={}
        def raise_for_status(self): pass
        def json(self):return {'data':[{'job_id':'one','job_apply_link':'https://a.com'},{'job_id':'one','job_apply_link':'https://b.com'}]}
    import requests
    monkeypatch.setattr(requests.Session,'get',lambda *a,**k:Response())
    config={'JOB_API_KEY':'x','JOB_PROVIDER':'jsearch','JOB_API_HOST':'test','JOB_API_URL':'https://example.com'}
    jobs,page=JobProvider(config).search({'role':'Python'}, {},1)
    assert len(jobs)==1 and len(jobs[0]['application_options'])==2 and page==2
    Response.status_code=429;Response.headers={'Retry-After':'120'}
    with pytest.raises(ProviderError) as error: JobProvider(config).search({'role':'Python'}, {},1)
    assert error.value.status==429 and error.value.retry_after=='120'


def test_search_route_cursor_and_unknown_salary_period(client, monkeypatch):
    headers = {'X-CSRF-Token': client.get('/api/health').json['csrf_token']}
    profile = {'text': 'Python developer', 'skills': ['Python'], 'experience_years': None, 'education': None, 'category': None}
    assert client.put('/api/profile', json=profile, headers=headers).status_code == 200
    job = normalize({'job_id': 'fixture', 'job_title': 'Python developer', 'job_description': 'Python SQL', 'job_salary_currency': 'USD'}, 'openwebninja')
    seen = []
    def search(self, preferences, profile, page):
        seen.append(page)
        return [job], 'next/cursor=='
    monkeypatch.setattr(JobProvider, 'search', search)
    response = client.post('/api/jobs/search', json={'page': 'previous/cursor==', 'preferences': {'salary_min': 100, 'currency': 'USD', 'salary_period': 'YEAR'}}, headers=headers)
    assert response.status_code == 200
    assert seen == ['previous/cursor==']
    assert response.json['next_page'] == 'next/cursor=='
    assert 'Salary unknown or not comparable' in response.json['jobs'][0]['preference_warnings']
