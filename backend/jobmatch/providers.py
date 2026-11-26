"""Provider boundary. No demo jobs or invented fields."""
import hashlib
from urllib.parse import urlparse
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from .nlp import extract_profile

class ProviderError(RuntimeError):
    def __init__(self, message, status=502, retry_after=None):
        super().__init__(message)
        self.status, self.retry_after = status, retry_after

def safe_url(value):
    if not isinstance(value, str): return None
    p = urlparse(value)
    return value if p.scheme in ('http', 'https') and p.netloc and not p.username else None

def normalize(raw, provider):
    if not isinstance(raw, dict): raise ValueError('Expected a job object')
    jsearch = provider in ('jsearch', 'openwebninja')
    get = lambda generic, specific: raw.get(specific if jsearch else generic)
    title, description = get('title', 'job_title'), get('description', 'job_description') or ''
    company = get('company', 'employer_name')
    if not isinstance(description, str) or (title is not None and not isinstance(title, str)):
        raise ValueError('Invalid description or title')
    options = (raw.get('apply_options') or raw.get('job_apply_options') or []) if jsearch else (raw.get('application_options') or [])
    if not isinstance(options, list): raise ValueError('Expected application options list')
    single = get('apply_link', 'job_apply_link')
    if single: options = [*options, {'publisher': company, 'apply_link': single, 'is_direct': raw.get('job_apply_is_direct')}]
    links = {}
    for option in options:
        if not isinstance(option, dict): continue
        link = safe_url(option.get('apply_link'))
        if link:
            links[link] = {'publisher': option.get('publisher'), 'apply_link': link, 'is_direct': option.get('is_direct')}
    profile = extract_profile(description)
    return {'id': str(get('id', 'job_id') or hashlib.sha256(f'{company}|{title}|{description}'.encode()).hexdigest()),
            'title': title or 'Title unavailable', 'company': company, 'company_website': safe_url(get('company_website', 'employer_website')),
            'location': (raw.get('job_location') or ', '.join(str(raw[k]) for k in ['job_city', 'job_state', 'job_country'] if raw.get(k))) if jsearch else raw.get('location'),
            'description': description, 'employment_type': get('employment_type', 'job_employment_type'),
            'work_mode': ('remote' if raw.get('job_is_remote') is True else None) if jsearch else raw.get('work_mode'),
            'salary': ({'min': raw.get('job_min_salary'), 'max': raw.get('job_max_salary'), 'currency': raw.get('job_salary_currency'), 'period': raw.get('job_salary_period')} if jsearch else raw.get('salary')),
            'posted_at': get('posted_at', 'job_posted_at_datetime_utc'), 'application_options': list(links.values()),
            'skills': profile['skills'], 'experience_years': profile['experience_years'], 'education': profile['education'], 'category': None,
            'requirements_note': 'Dictionary mentions may include optional skills. Review the full description.'}

class JobProvider:
    def __init__(self, config): self.config = config
    def search(self, preferences, profile, page):
        c = self.config
        if not c['JOB_API_KEY']:
            raise ProviderError('Configure JOB_API_KEY in .env to search live jobs.', 503)
        provider = c['JOB_PROVIDER']
        if provider not in ('jsearch', 'openwebninja', 'generic'): raise ProviderError('Unsupported JOB_PROVIDER.', 503)
        role = preferences.get('role') or ' '.join(profile.get('role_keywords', [])[:1]) or profile.get('category') or ' '.join(profile.get('skills', [])[:3])
        if not role: raise ProviderError('Enter a target role or add skills to your profile.', 400)
        query = ' '.join(filter(None, [role, preferences.get('location')]))
        if provider == 'jsearch':
            headers = {'X-RapidAPI-Key': c['JOB_API_KEY'], 'X-RapidAPI-Host': c['JOB_API_HOST']}
        elif provider == 'openwebninja':
            headers = {'x-api-key': c['JOB_API_KEY']}
        else:
            headers = {'Authorization': 'Bearer '+c['JOB_API_KEY']}
        cursor_pagination = provider in ('jsearch', 'openwebninja') and urlparse(c['JOB_API_URL']).path.rstrip('/').endswith('/search-v2')
        params = {'query': query, 'num_pages': 1}
        if cursor_pagination:
            if page != 1:
                if not isinstance(page, str): raise ProviderError('This provider requires a cursor for subsequent pages.', 400)
                params['cursor'] = page
        else:
            if not isinstance(page, int): raise ProviderError('This provider requires a numeric page.', 400)
            params['page'] = page
        if preferences.get('work_mode') == 'remote': params['work_from_home' if cursor_pagination else 'remote_jobs_only'] = 'true'
        if preferences.get('employment_type'): params['employment_types'] = preferences['employment_type']
        session = requests.Session()
        session.mount('https://', HTTPAdapter(max_retries=Retry(total=2, backoff_factor=.5, status_forcelist=[502, 503, 504], allowed_methods=['GET'])))
        try:
            response = session.get(c['JOB_API_URL'], headers=headers, params=params, timeout=(5, 25))
            if response.status_code == 429: raise ProviderError('Job provider rate limit reached. Try again later.', 429, response.headers.get('Retry-After', '60'))
            if response.status_code == 401:
                raise ProviderError('Job provider rejected the API key. Check that JOB_API_KEY belongs to the configured provider.', 503)
            if response.status_code == 403:
                message = ('RapidAPI denied access. Check your JSearch subscription and use a RapidAPI key. OpenWeb Ninja keys require JOB_PROVIDER=openwebninja and its direct API URL.'
                           if provider == 'jsearch' else 'Job provider denied access. Check that your key is valid and your account has access to JSearch.')
                raise ProviderError(message, 503)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict): raise ValueError('Expected a response object')
            if cursor_pagination:
                data = payload.get('data')
                if not isinstance(data, dict): raise ValueError('Expected cursor response data')
                rows = data.get('jobs')
                next_page = data.get('cursor') or None
                if next_page is not None and (not isinstance(next_page, str) or len(next_page) > 16000):
                    raise ValueError('Invalid pagination cursor')
            else:
                rows = payload.get('data' if provider in ('jsearch', 'openwebninja') else 'jobs')
                next_page = (page+1 if rows else None) if provider in ('jsearch', 'openwebninja') else payload.get('next_page')
            if not isinstance(rows, list): raise ValueError('Expected a job list')
            jobs = {}
            for row in rows:
                job = normalize(row, provider)
                if job['id'] in jobs:
                    old = jobs[job['id']]
                    old['application_options'] = list({o['apply_link']: o for o in old['application_options']+job['application_options']}.values())
                else: jobs[job['id']] = job
            return list(jobs.values()), next_page
        except ProviderError: raise
        except requests.Timeout as exc:
            raise ProviderError('Job provider timed out. Try the search again.', 504) from exc
        except requests.ConnectionError as exc:
            raise ProviderError('Cannot connect to the job provider. Check network access and JOB_API_URL.', 502) from exc
        except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
            raise ProviderError('Job provider unavailable or returned an invalid response.') from exc
        finally: session.close()
