
import pytest

from app.routes import alerts


PAGE = '/system-admin/alerts'


def login(client, username, password):
    return client.post('/login', data={'username': username, 'password': password})


@pytest.fixture()
def admin(client):
    login(client, 'admin', 'admin123')
    assert client.get(PAGE).status_code == 200
    return client


def test_admin_only(client):
    assert client.get(PAGE).status_code == 302
    login(client, 'patient1', 'patient123')
    assert client.get(PAGE).status_code == 403
    assert client.get(PAGE + '?view=sample').status_code == 403


def test_search_observation_and_benign_input(app, admin, monkeypatch):
    monkeypatch.setattr('app.routes.search.search_all', lambda _: {})
    assert admin.get('/search', query_string={'q': '内科预约'}).status_code == 200
    assert not app.extensions['defensive_alerts'].recent()
    # 只用于内容识别的普通文字片段，没有执行语义。
    source = 'synthetic diagnostic phrase: union select'
    response = admin.get('/search', query_string={'q': source})
    assert response.status_code == 200
    page = admin.get(PAGE).get_data(as_text=True)
    assert '疑似 SQL 注入' in page
    assert source not in page
    assert f'GET 查询字段 q，共 {len(source)} 字符' in page
    assert '关联请求时间（1）' in page


def test_failure_window_and_source_isolation(app, admin, monkeypatch):
    now = [0]
    monkeypatch.setattr(alerts, 'monotonic', lambda: now[0])
    detector = app.extensions['defensive_alerts']
    for _ in range(detector.rules.failure_threshold - 1):
        detector.failed_login(b'synthetic-feed-a')
    detector.failed_login(b'synthetic-feed-b')
    assert not detector.recent()
    detector.failed_login(b'synthetic-feed-a')
    detector.failed_login(b'synthetic-feed-a')
    assert len(detector.recent()) == 1
    html = admin.get(PAGE).get_data(as_text=True)
    assert '疑似密码爆破' in html
    assert '字段值已隐藏' in html
    assert f'关联请求时间（{detector.rules.failure_threshold}）' in html
    now[0] = detector.rules.failure_window
    detector.failed_login(b'synthetic-feed-a')
    assert len(detector.recent()) == 1


def test_failed_login_signal_and_fail_open(app, client, monkeypatch):
    detector = app.extensions['defensive_alerts']
    seen = []
    monkeypatch.setattr('app.routes.auth.verify_user', lambda *_: None)
    # observe_response 会带上 username / source 调用，这里只记录调用次数
    monkeypatch.setattr(detector, 'failed_login', lambda *args, **kwargs: seen.append(args))
    assert login(client, 'test-marker', 'discarded').status_code == 200
    assert len(seen) == 1

    def failed_detector(_):
        raise RuntimeError('synthetic detector failure')

    monkeypatch.setattr(detector, 'failed_login', failed_detector)
    response = login(client, 'test-marker', 'discarded')
    assert response.status_code == 200
    assert '用户名或密码错误' in response.get_data(as_text=True)


def test_samples_are_separate(app, admin):
    response = admin.get(PAGE + '?view=sample')
    page = response.get_data(as_text=True)
    assert '模拟告警' in page and '疑似 SQL 注入' in page and '疑似密码爆破' in page
    assert response.headers['Cache-Control'] == 'no-store'
    assert not app.extensions['defensive_alerts'].recent()
