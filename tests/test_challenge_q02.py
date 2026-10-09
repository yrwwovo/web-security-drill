"""Q02 — Legacy Administration Portal 测试。

验证：robots.txt 只泄露旧路径（不含真实管理后台 /system-admin）；旧门户登录流程设置
无完整性保护的 legacy_role Cookie；伪造 admin 身份后可看到 Verification Code；
旧门户与真实 /admin 完全隔离；Challenge 页面不泄露答案。
"""

import base64

from conftest import login

CODE = 'LGC-2026-0417'


def _cookie(role):
    return base64.b64encode(role.encode('utf-8')).decode('ascii')


def test_robots_txt_exists_and_hides_legacy_path_only(client):
    resp = client.get('/robots.txt')
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)
    assert '/old_-adm1n/' in text
    assert '/admin' not in text


def test_legacy_login_page(client):
    resp = client.get('/old_-adm1n/')
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)
    assert '旧版管理系统' in text
    assert CODE not in text
    assert 'admin123' not in text
    assert '当前身份' not in text
    assert 'guest' not in text


def test_legacy_page_no_solving_hints(client):
    """旧登录页源码不得包含任何解题提示（编码方式/校验缺陷/漏洞机制/开发注释）。"""
    resp = client.get('/old_-adm1n/')
    text = resp.get_data(as_text=True)
    assert 'base64' not in text
    assert '完整性校验' not in text
    assert '修改 Cookie' not in text
    assert '绕过' not in text
    assert 'legacy_role' not in text
    assert 'legacy authentication compatibility retained for migration' not in text
    assert 'migration' not in text
    assert 'guest' not in text
    assert 'role' not in text
    assert '当前身份' not in text


def test_legacy_login_failure_message(client):
    """错误凭据只显示普通登录失败信息，不泄露身份 / Cookie 机制。"""
    resp = client.post('/old_-adm1n/login', data={'username': 'x', 'password': 'y'},
                       follow_redirects=True)
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)
    assert '用户名或密码错误' in text
    assert '当前身份' not in text
    assert 'guest' not in text
    assert 'legacy_role' not in text
    assert 'base64' not in text


def test_legacy_login_sets_guest_cookie(client):
    resp = client.post('/old_-adm1n/login', data={'username': 'x', 'password': 'y'},
                       follow_redirects=False)
    assert resp.status_code == 302
    assert 'legacy_role' in resp.headers.get('Set-Cookie', '')
    assert _cookie('guest') in resp.headers.get('Set-Cookie', '')


def test_guest_cookie_no_admin_content(client):
    client.set_cookie('legacy_role', _cookie('guest'))
    resp = client.get('/old_-adm1n/')
    assert CODE not in resp.get_data(as_text=True)


def test_forged_admin_cookie_reveals_code(client):
    client.set_cookie('legacy_role', _cookie('admin'))
    resp = client.get('/old_-adm1n/')
    assert resp.status_code == 200
    assert CODE in resp.get_data(as_text=True)


def test_invalid_cookie_treated_as_guest(client):
    client.set_cookie('legacy_role', '!!!not-base64!!!')
    resp = client.get('/old_-adm1n/')
    assert resp.status_code == 200
    assert CODE not in resp.get_data(as_text=True)


def test_legacy_portal_not_real_admin(client):
    """旧门户的 admin 身份不能访问真实管理后台（未登录 302 / 无权限 403，绝不为 200）。"""
    client.set_cookie('legacy_role', _cookie('admin'))
    assert client.get('/system-admin/dashboard').status_code != 200
    assert client.get('/system-admin/challenges').status_code != 200


def test_real_admin_session_unaaffected_by_legacy(client):
    client.set_cookie('legacy_role', _cookie('admin'))
    login(client, 'admin', 'admin123')
    assert client.get('/system-admin/dashboard').status_code == 200


def test_challenge_page_no_code_leak(client):
    login(client, 'patient1', 'patient123')
    resp = client.get('/admin/2')
    text = resp.get_data(as_text=True)
    assert CODE not in text
    assert 'old_-adm1n' not in text
    assert 'base64' not in text


def test_q02_solve_flow(client):
    login(client, 'patient1', 'patient123')
    resp = client.post('/admin/2/submit', data={'answer': 'WRONG-CODE'},
                       follow_redirects=True)
    assert '答案不正确' in resp.get_data(as_text=True)

    resp = client.post('/admin/2/submit', data={'answer': CODE},
                       follow_redirects=True)
    text = resp.get_data(as_text=True)
    assert '挑战完成' in text
    assert 'MS{' in text
