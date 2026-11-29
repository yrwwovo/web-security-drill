"""个人流量页的正常浏览、身份隔离与保留边界。"""
import re

import pytest

from app.routes import traffic


PAGE = '/patient/traffic'


@pytest.fixture()
def learner(client):
    response = client.post('/login', data={'username': 'patient1', 'password': 'patient123'})
    assert response.location == '/patient/profile'
    return client


def action(client, name):
    token = re.search(rb'name="token" value="([^"]+)"', client.get(PAGE).data)[1].decode()
    return client.post(PAGE, data={'action': name, 'token': token}, follow_redirects=True)


def count(client, expected):
    assert f'id="traffic-count">{expected}<'.encode() in client.get(PAGE).data


def test_capture_and_stop(learner):
    assert learner.get('/').status_code == 200
    count(learner, 0)
    assert learner.post(PAGE, data={'action': 'start'}).status_code == 400
    assert action(learner, 'start').status_code == 200
    assert learner.get('/departments?probe=hidden-value').status_code == 200
    assert learner.head('/').status_code == 200
    assert learner.get('/doctors/1').status_code == 200
    for _ in range(2):
        assert learner.get('/doctors').status_code == 200
    page = action(learner, 'stop')
    assert b'<code>/doctors</code> 2' in page.data
    assert b'hidden-value' not in page.data
    assert page.headers['Cache-Control'] == 'no-store'
    assert learner.get('/').status_code == 200
    count(learner, 3)


def test_other_browser_and_logout(app, learner):
    with learner.session_transaction() as session:
        user_id = session['user_id']
    other = app.test_client()
    assert other.get(PAGE).status_code == 302
    with other.session_transaction() as session:
        session['user_id'] = user_id
    action(learner, 'start')
    other.get('/doctors')
    count(learner, 0)
    action(other, 'start')
    learner.get('/departments')
    count(learner, 1)
    count(other, 0)
    with learner.session_transaction() as session:
        key = session['traffic_recording']
    assert learner.get('/logout').status_code == 302
    assert key not in app.extensions['personal_traffic'].recordings
    assert learner.get(PAGE).status_code == 302


def test_expiry_and_time_buckets(learner, monkeypatch):
    clock = [0]
    monkeypatch.setattr(traffic, 'monotonic', lambda: clock[0])
    action(learner, 'start')
    clock[0] = 2
    learner.get('/')
    clock[0] = 8
    learner.get('/departments')
    html = learner.get(PAGE).get_data(as_text=True)
    assert '第 0–5 秒：1 条' in html
    assert '第 5–10 秒：1 条' in html
    clock[0] = traffic.RECORD_SECONDS
    learner.get('/doctors')
    count(learner, 2)
    assert '记录已结束' in learner.get(PAGE).get_data(as_text=True)


def test_only_latest_100_requests_are_kept(learner, monkeypatch):
    monkeypatch.setattr('app.routes.main.list_departments', lambda: [])
    action(learner, 'start')
    learner.get('/doctors')
    for _ in range(100):
        assert learner.get('/departments').status_code == 200
    count(learner, 100)
    html = learner.get(PAGE).get_data(as_text=True)
    assert '<code>/departments</code> 100 次' in html
    assert '<code>/doctors</code>' not in html


def test_search_details_and_activity(learner, monkeypatch):
    clock = [0]
    monkeypatch.setattr(traffic, 'monotonic', lambda: clock[0])
    monkeypatch.setattr('app.routes.search.search_all', lambda _: {})
    action(learner, 'start')
    learner.get('/search', query_string={'q': '内科预约'})
    learner.get('/search', query_string={'q': 'hidden-marker-123'})
    clock[0] = 6
    for _ in range(2):
        learner.get('/departments')
    clock[0] = 11
    for _ in range(4):
        learner.get('/doctors')
    html = learner.get(PAGE).get_data(as_text=True)
    assert 'q＝内科预约' in html
    assert 'q＝（已隐藏）' in html
    assert 'hidden-marker-123' not in html
    assert '第 0–5 秒：1 条 <strong>（低）' in html
    assert '第 5–10 秒：2 条 <strong>（中）' in html
    assert '第 10–15 秒：4 条 <strong>（高）' in html
