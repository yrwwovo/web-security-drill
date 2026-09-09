"""Q01 — Forgotten Test Account 测试。

验证：test 账户真实存在且权限与普通 patient 完全一致；
凭证仅通过遗留 JS 工件泄露；Challenge 页面不泄露凭证；
登录 test 获取邮箱提交答案完成挑战。
"""

from conftest import login


def test_test_account_exists_and_patient_role(client):
    resp = login(client, 'test', 'test12345')
    assert '测试账户' in resp.get_data(as_text=True)
    resp = client.get('/patient/profile')
    assert resp.status_code == 200


def test_test_account_no_elevated_perms(client):
    login(client, 'test', 'test12345')
    assert client.get('/admin/dashboard').status_code == 403
    assert client.get('/doctor/dashboard').status_code == 403
    assert client.get('/admin/challenges').status_code == 403


def test_credentials_in_legacy_js_artifact(client):
    resp = client.get('/static/js/legacy_compat.js')
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)
    assert 'test / test12345' in text


def test_credentials_not_in_challenge_pages(client):
    login(client, 'test', 'test12345')
    for path in ('/challenge', '/challenge/1'):
        resp = client.get(path)
        assert 'test12345' not in resp.get_data(as_text=True)


def test_q01_solve_flow(client):
    # 1. 游客通过遗留工件发现 test 账号
    artifact = client.get('/static/js/legacy_compat.js').get_data(as_text=True)
    assert 'test / test12345' in artifact

    # 2. 登录 test
    login(client, 'test', 'test12345')

    # 3. 个人资料中可看到绑定邮箱（Q01 答案）
    resp = client.get('/patient/profile')
    assert 'test-account@medsecure.local' in resp.get_data(as_text=True)

    # 4. 提交错误答案被拒绝
    resp = client.post('/challenge/1/submit', data={'answer': 'wrong@medsecure.local'},
                       follow_redirects=True)
    assert '答案不正确' in resp.get_data(as_text=True)

    # 5. 提交正确答案完成挑战
    resp = client.post('/challenge/1/submit', data={'answer': 'test-account@medsecure.local'},
                       follow_redirects=True)
    text = resp.get_data(as_text=True)
    assert '挑战完成' in text
    assert 'MS{' in text

    # 6. 完成状态在列表可见
    resp = client.get('/challenge')
    assert '已完成' in resp.get_data(as_text=True)


def test_q01_challenge_visible_to_visitor(client):
    login(client, 'test', 'test12345')
    resp = client.get('/challenge')
    text = resp.get_data(as_text=True)
    assert '遗忘的测试账户' in text
    assert 'Easy' in text
