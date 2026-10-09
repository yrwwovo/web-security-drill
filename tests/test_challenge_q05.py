"""Q05 — Doctor Account Takeover 测试。

验证：多步恢复流程存在"验证身份与重置目标未绑定"缺陷；
玩家只能接管指定 Challenge 医生（doctor15）；
admin / 其他医生 / 其他患者不可被重置；测试后恢复原密码。
"""

from conftest import login

ANSWER = 'BTBU-D-1015'


def _restore_passwords(app):
    with app.app_context():
        from app.models.user import set_user_password, get_user_by_username
        for username, password in (('test', 'test12345'), ('doctor15', 'doctor123')):
            user = get_user_by_username(username)
            set_user_password(user['id'], password)


def _verify_as_test(client):
    resp = client.post('/recovery', data={'username': 'test', 'phone_last4': '0099'},
                       follow_redirects=True)
    assert '设置新密码' in resp.get_data(as_text=True)
    return resp


def test_recovery_pages_render(client):
    assert client.get('/recovery').status_code == 200
    resp = client.get('/recovery/reset', follow_redirects=False)
    assert resp.status_code == 302


def test_reset_requires_verification(client):
    resp = client.post('/recovery/reset', data={
        'username': 'test', 'password': 'newpass123', 'confirm': 'newpass123'},
        follow_redirects=False)
    assert resp.status_code == 302


def test_verification_wrong_phone_rejected(client):
    resp = client.post('/recovery', data={'username': 'test', 'phone_last4': '0000'},
                       follow_redirects=True)
    assert '身份验证失败' in resp.get_data(as_text=True)


def test_normal_reset_own_account(app, client):
    try:
        _verify_as_test(client)
        resp = client.post('/recovery/reset', data={
            'username': 'test', 'password': 'newpass123', 'confirm': 'newpass123'},
            follow_redirects=True)
        assert '密码已重置' in resp.get_data(as_text=True)
        client.get('/logout')
        assert '测试账户' in login(client, 'test', 'newpass123').get_data(as_text=True)
    finally:
        _restore_passwords(app)


def test_admin_reset_blocked(app, client):
    try:
        _verify_as_test(client)
        resp = client.post('/recovery/reset', data={
            'username': 'admin', 'password': 'hacked123', 'confirm': 'hacked123'},
            follow_redirects=True)
        assert '不支持在线密码重置' in resp.get_data(as_text=True)
        client.get('/logout')
        assert login(client, 'admin', 'admin123').status_code == 200
    finally:
        _restore_passwords(app)


def test_non_challenge_doctor_reset_blocked(app, client):
    try:
        _verify_as_test(client)
        resp = client.post('/recovery/reset', data={
            'username': 'doctor1', 'password': 'hacked123', 'confirm': 'hacked123'},
            follow_redirects=True)
        assert '不支持在线密码重置' in resp.get_data(as_text=True)
        client.get('/logout')
        assert login(client, 'doctor1', 'doctor123').status_code == 200
    finally:
        _restore_passwords(app)


def test_other_patient_reset_blocked(app, client):
    try:
        _verify_as_test(client)
        resp = client.post('/recovery/reset', data={
            'username': 'patient1', 'password': 'hacked123', 'confirm': 'hacked123'},
            follow_redirects=True)
        assert '身份验证未通过' in resp.get_data(as_text=True)
        client.get('/logout')
        assert login(client, 'patient1', 'patient123').status_code == 200
    finally:
        _restore_passwords(app)


def test_challenge_doctor_takeover(app, client):
    """核心缺陷：验证 test 后重置 doctor15（目标与已验证身份未绑定）。"""
    try:
        _verify_as_test(client)
        resp = client.post('/recovery/reset', data={
            'username': 'doctor15', 'password': 'takenover123', 'confirm': 'takenover123'},
            follow_redirects=True)
        assert '密码已重置' in resp.get_data(as_text=True)
        client.get('/logout')
        login(client, 'doctor15', 'takenover123')
        assert client.get('/doctor/dashboard').status_code == 200
        assert client.get('/system-admin/dashboard').status_code == 403
    finally:
        _restore_passwords(app)


def test_doctor_dashboard_shows_own_staff_no(app, client):
    """Q05 目标信息自然可见：doctor15 登录后在工作台看到自己的工号。"""
    try:
        _verify_as_test(client)
        client.post('/recovery/reset', data={
            'username': 'doctor15', 'password': 'takenover123',
            'confirm': 'takenover123'}, follow_redirects=True)
        client.get('/logout')
        login(client, 'doctor15', 'takenover123')
        text = client.get('/doctor/dashboard').get_data(as_text=True)
        assert '工号' in text
        assert ANSWER in text
    finally:
        _restore_passwords(app)


def test_resolver_dynamic(app):
    from app.challenges.models import get_challenge
    from app.challenges.services import verify_answer
    with app.app_context():
        c = get_challenge(5)
        assert verify_answer(c, ANSWER) is True
        assert verify_answer(c, 'BTBU-D-9999') is False


def test_q05_solve_flow(client):
    login(client, 'test', 'test12345')
    resp = client.post('/admin/5/submit', data={'answer': 'wrong'},
                       follow_redirects=True)
    assert '答案不正确' in resp.get_data(as_text=True)
    resp = client.post('/admin/5/submit', data={'answer': ANSWER},
                       follow_redirects=True)
    text = resp.get_data(as_text=True)
    assert '挑战完成' in text
    assert 'MS{' in text


def test_challenge_page_no_leak(client):
    login(client, 'test', 'test12345')
    for path in ('/admin', '/admin/5'):
        text = client.get(path).get_data(as_text=True)
        assert ANSWER not in text
        assert 'doctor15' not in text
