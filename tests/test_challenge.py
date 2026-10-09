"""Security Challenge Framework 测试（Phase 2.0，无具体漏洞）。

面板路径：/admin（对匿名可见）；真实管理后台：/system-admin。
"""

import re

from conftest import login


def _login(client, username, password):
    return client.post('/login', data={'username': username, 'password': password},
                       follow_redirects=True)


def test_challenge_panel_public_submit_requires_login(client):
    """面板对访客可见；提交答案仍需要登录。"""
    resp = client.get('/admin', follow_redirects=False)
    assert resp.status_code == 200
    resp = client.get('/admin/1', follow_redirects=False)
    assert resp.status_code == 200
    resp = client.post('/admin/1/submit', data={'answer': 'x'},
                       follow_redirects=False)
    assert resp.status_code == 302


def test_challenge_list_shows_only_enabled(client):
    _login(client, 'patient1', 'patient123')
    resp = client.get('/admin')
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)
    assert '遗忘的测试账户' in text
    assert '废弃的旧管理门户' in text
    assert '越权的预约详情' in text
    assert '历史预约归档' in text
    assert '医生账户恢复' in text
    assert '医生端内部文件' in text
    assert '未开放' not in text
    for i in range(1, 7):
        assert 'href="/admin/%d"' % i in text


def test_challenge_page_no_vulnerability_leak(client):
    _login(client, 'patient1', 'patient123')
    resp = client.get('/admin/1')
    text = resp.get_data(as_text=True)
    assert 'SQL Injection' not in text
    assert 'IDOR' not in text
    assert 'answer_hash' not in text
    assert 'target_key' not in text
    assert '目标' in text


def test_disabled_challenge_detail_404(client):
    from app import create_app
    app = create_app()
    with app.app_context():
        from app.db import query_one
        row = query_one('SELECT id FROM challenges WHERE enabled = 0 ORDER BY id LIMIT 1')
        assert row, '需要有至少一个禁用挑战'
        disabled_id = row['id']
    _login(client, 'patient1', 'patient123')
    assert client.get('/admin/%d' % disabled_id).status_code == 404


def test_admin_challenge_management_access(client):
    _login(client, 'admin', 'admin123')
    assert client.get('/system-admin/challenges').status_code == 200
    assert client.get('/system-admin/challenges/1').status_code == 200
    assert client.get('/system-admin/challenges/create').status_code == 200


def test_admin_challenge_management_denied_for_others(client):
    _login(client, 'patient1', 'patient123')
    assert client.get('/system-admin/challenges').status_code == 403
    client.get('/logout')
    _login(client, 'doctor1', 'doctor123')
    assert client.get('/system-admin/challenges').status_code == 403


def test_admin_challenge_crud(client):
    import uuid
    _login(client, 'admin', 'admin123')

    title = 'pytest challenge %s' % uuid.uuid4().hex[:6]
    renamed = title + ' renamed'

    resp = client.post('/system-admin/challenges/create', data={
        'title': title, 'description': '测试任务目标',
        'difficulty': 'medium', 'enabled': '1', 'category': 'Web',
        'vulnerability_type': '', 'target_type': '', 'target_key': '',
        'answer_type': 'static', 'resolver_type': 'static',
        'answer': 'pytest-secret-answer', 'points': '120',
    }, follow_redirects=True)
    assert 'Challenge 已创建' in resp.get_data(as_text=True)

    resp = client.get('/system-admin/challenges')
    text = resp.get_data(as_text=True)
    match = re.search(r'href="/system-admin/challenges/(\d+)">%s</a>' % title, text)
    assert match
    challenge_id = int(match.group(1))

    resp = client.post('/system-admin/challenges/%d/edit' % challenge_id, data={
        'title': renamed, 'description': '测试任务目标',
        'difficulty': 'insane', 'enabled': '1', 'category': 'Web',
        'vulnerability_type': '', 'target_type': '', 'target_key': '',
        'answer_type': 'static', 'resolver_type': 'static',
        'answer': '', 'points': '200',
    }, follow_redirects=True)
    assert 'Challenge 已更新' in resp.get_data(as_text=True)

    resp = client.get('/system-admin/challenges')
    text = resp.get_data(as_text=True)
    assert renamed in text
    assert 'diff-insane' in text

    client.get('/logout')
    _login(client, 'patient1', 'patient123')
    resp = client.get('/admin')
    assert renamed in resp.get_data(as_text=True)

    client.get('/logout')
    _login(client, 'admin', 'admin123')
    resp = client.post('/system-admin/challenges/%d/toggle' % challenge_id, data={},
                       follow_redirects=True)
    assert 'Challenge 状态已切换' in resp.get_data(as_text=True)

    client.get('/logout')
    _login(client, 'patient1', 'patient123')
    assert renamed not in client.get('/admin').get_data(as_text=True)
    assert client.get('/admin/%d' % challenge_id).status_code == 404


def test_submit_wrong_answer_not_solved(client):
    _login(client, 'patient1', 'patient123')
    resp = client.post('/admin/1/submit', data={'answer': 'wrong-answer'},
                       follow_redirects=True)
    assert '答案不正确' in resp.get_data(as_text=True)
    assert 'MS{' not in resp.get_data(as_text=True)


def test_submit_correct_answer_solved(client):
    _login(client, 'patient1', 'patient123')
    resp = client.post('/admin/1/submit', data={'answer': 'test-account@medsecure.local'},
                       follow_redirects=True)
    text = resp.get_data(as_text=True)
    assert '挑战完成' in text
    assert 'MS{' in text
    assert '已完成' in text


def test_submission_history_recorded(client):
    _login(client, 'patient1', 'patient123')
    client.post('/admin/1/submit', data={'answer': 'xxx'}, follow_redirects=True)
    client.post('/admin/1/submit', data={'answer': 'test-account@medsecure.local'},
                follow_redirects=True)

    client.get('/logout')
    _login(client, 'admin', 'admin123')
    resp = client.get('/system-admin/challenges/1')
    text = resp.get_data(as_text=True)
    assert '提交记录' in text
    assert 'patient1' in text
    assert '正确' in text
    assert '错误' in text


def test_static_resolver_direct(client):
    from app.challenges.models import get_challenge
    from app.challenges.services import verify_answer
    from app import create_app
    app = create_app()
    with app.app_context():
        c1 = get_challenge(1)
        assert verify_answer(c1, 'test-account@medsecure.local') is True
        assert verify_answer(c1, 'wrong-email@medsecure.local') is False


def test_challenge_does_not_break_business(client):
    resp = client.get('/')
    assert resp.status_code == 200
    resp = client.get('/departments')
    assert resp.status_code == 200
    _login(client, 'patient1', 'patient123')
    assert client.get('/patient/appointments').status_code == 200
