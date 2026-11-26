import pytest
import requests
from jobmatch.providers import JobProvider, ProviderError


def config(provider='openwebninja'):
    return {'JOB_PROVIDER': provider, 'JOB_API_KEY': 'TEST-SECRET',
            'JOB_API_URL': 'https://api.openwebninja.com/jsearch/search-v2',
            'JOB_API_HOST': 'jsearch.p.rapidapi.com'}


class Response:
    status_code = 200
    headers = {}
    def raise_for_status(self): pass
    def json(self):
        return {'status': 'OK', 'data': {'jobs': [
            {'job_id': 'one', 'job_title': 'Python developer', 'job_description': 'Python SQL',
             'job_location': 'Bengaluru', 'apply_options': [
                 {'publisher': 'Board A', 'apply_link': 'https://a.example/apply'},
                 {'publisher': 'Board B', 'apply_link': 'https://b.example/apply'}]}
        ], 'cursor': 'opaque+cursor/abc=='}}


def test_direct_auth_cursor_and_all_apply_options(monkeypatch):
    calls = []
    def get(*args, **kwargs):
        calls.append(kwargs)
        return Response()
    monkeypatch.setattr(requests.Session, 'get', get)
    provider = JobProvider(config())
    jobs, cursor = provider.search({'role': 'Python', 'work_mode': 'remote'}, {}, 1)
    assert calls[0]['headers'] == {'x-api-key': 'TEST-SECRET'}
    assert 'X-RapidAPI-Key' not in calls[0]['headers']
    assert 'page' not in calls[0]['params'] and 'cursor' not in calls[0]['params']
    assert calls[0]['params']['work_from_home'] == 'true'
    assert len(jobs) == 1 and len(jobs[0]['application_options']) == 2
    assert jobs[0]['location'] == 'Bengaluru'
    assert cursor == 'opaque+cursor/abc=='
    provider.search({'role': 'Python'}, {}, cursor)
    assert calls[1]['params']['cursor'] == cursor


@pytest.mark.parametrize('status,provider,expected', [
    (401, 'openwebninja', 'rejected the API key'),
    (403, 'openwebninja', 'denied access'),
    (403, 'jsearch', 'JSearch subscription'),
])
def test_actionable_auth_errors_do_not_expose_secret(monkeypatch, status, provider, expected):
    response = Response(); response.status_code = status
    monkeypatch.setattr(requests.Session, 'get', lambda *a, **k: response)
    with pytest.raises(ProviderError) as error:
        JobProvider(config(provider)).search({'role': 'Python'}, {}, 1)
    assert expected in str(error.value) and 'TEST-SECRET' not in str(error.value)
    assert error.value.status == 503


def test_missing_job_list_is_not_a_successful_empty_search(monkeypatch):
    response = Response(); response.json = lambda: {'status': 'ERROR', 'data': {}}
    monkeypatch.setattr(requests.Session, 'get', lambda *a, **k: response)
    with pytest.raises(ProviderError): JobProvider(config()).search({'role': 'Python'}, {}, 1)


def test_provider_timeout_is_specific(monkeypatch):
    def get(*a, **k): raise requests.Timeout()
    monkeypatch.setattr(requests.Session, 'get', get)
    with pytest.raises(ProviderError) as error: JobProvider(config()).search({'role': 'Python'}, {}, 1)
    assert error.value.status == 504 and 'timed out' in str(error.value)
