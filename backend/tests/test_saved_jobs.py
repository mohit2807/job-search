"""Regression coverage for long opaque IDs returned by real job providers."""
from jobmatch.app import create_app, SavedJob


def test_long_provider_id_save_reload_and_remove(tmp_path):
    config = {'TESTING': True, 'SECRET_KEY': 'saved-job-test',
              'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + str(tmp_path / 'saved.db')}
    app = create_app(config)
    client = app.test_client()
    headers = {'X-CSRF-Token': client.get('/api/health').json['csrf_token']}
    job = {'id': 'provider/' + 'long-opaque-id+' * 80 + '==',
           'title': 'Python Developer', 'description': 'Python, Flask and SQL',
           'application_options': [
               {'publisher': 'Employer', 'apply_link': 'https://employer.example/apply'},
               {'publisher': 'Board', 'apply_link': 'https://board.example/apply'}]}
    assert len(job['id']) > 255
    response = client.post('/api/saved', json=job, headers=headers)
    assert response.status_code == 201, response.json
    assert client.post('/api/saved', json=job, headers=headers).status_code == 201
    assert client.get('/api/saved').json == [job]
    with app.app_context():
        assert len(SavedJob.query.one().job_id) <= 255

    # New app and client, same DB/session: full provider ID and links must survive.
    restarted = create_app(config).test_client()
    restarted.set_cookie('session', client.get_cookie('session').value)
    assert restarted.get('/api/saved').json == [job]
    other = app.test_client()
    other_headers = {'X-CSRF-Token': other.get('/api/health').json['csrf_token']}
    assert other.delete('/api/saved', json={'id': job['id']}, headers=other_headers).status_code == 200
    assert client.get('/api/saved').json == [job]
    assert restarted.delete('/api/saved', json={'id': job['id']}, headers=headers).status_code == 200
    assert client.get('/api/saved').json == []


def test_distinct_long_ids_with_same_prefix_are_saved_separately(tmp_path):
    app = create_app({'TESTING': True, 'SECRET_KEY': 'test',
                      'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + str(tmp_path / 'distinct.db')})
    client = app.test_client()
    headers = {'X-CSRF-Token': client.get('/api/health').json['csrf_token']}
    ids = ['same-prefix-' * 50 + suffix for suffix in ('first', 'second')]
    for job_id in ids:
        assert client.post('/api/saved', json={'id': job_id, 'title': 'Developer'}, headers=headers).status_code == 201
    assert {j['id'] for j in client.get('/api/saved').json} == set(ids)
