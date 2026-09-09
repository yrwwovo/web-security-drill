"""Q06 — Doctor Internal File Exposure 测试。

验证：医生可下载 reports/ 内报告；下载接口文件边界缺陷可经 ../ 读取
internal/migration_notice.txt；逃逸沙箱（源码/.env//etc 等）被硬边界阻止；
患者/游客无权限；Resolver 动态读取批次编号。
"""

from conftest import login

ANSWER = 'MED-2026-0713'


def _doctor(client, username='doctor1'):
    login(client, username, 'doctor123')


def test_dashboard_lists_reports(client):
    _doctor(client)
    resp = client.get('/doctor/dashboard')
    text = resp.get_data(as_text=True)
    assert 'rep_2026_0091.txt' in text
    assert 'migration_notice.txt' in text


def test_download_normal_report(client):
    _doctor(client)
    resp = client.get('/doctor/report/download',
                      query_string={'file': 'reports/rep_2026_0091.txt'})
    assert resp.status_code == 200
    assert 'REP-2026-0091' in resp.get_data(as_text=True)


def test_traversal_reads_internal_file(client):
    """Q06 指定缺陷：../ 可读取 internal/ 下的内部文件。"""
    _doctor(client)
    resp = client.get('/doctor/report/download',
                      query_string={'file': '../internal/migration_notice.txt'})
    assert resp.status_code == 200
    assert ANSWER in resp.get_data(as_text=True)


def test_traversal_cannot_escape_sandbox(client):
    _doctor(client)
    for payload in ('../../app/config.py', '../../app/__init__.py',
                    '/etc/passwd', '../../../etc/passwd', '..%2F..%2Fetc%2Fpasswd',
                    '../../../../etc/hostname'):
        resp = client.get('/doctor/report/download',
                          query_string={'file': payload})
        assert resp.status_code == 404, payload


def test_download_requires_doctor(client):
    assert client.get('/doctor/report/download',
                      query_string={'file': 'reports/rep_2026_0091.txt'},
                      follow_redirects=False).status_code == 302
    login(client, 'patient1', 'patient123')
    assert client.get('/doctor/report/download',
                      query_string={'file': 'reports/rep_2026_0091.txt'}).status_code == 403


def test_q05_taken_over_doctor_can_download(client):
    """Q05 前置产物：doctor15 具备医生权限，可使用下载功能。"""
    _doctor(client, 'doctor15')
    resp = client.get('/doctor/report/download',
                      query_string={'file': 'reports/rep_2026_0092.txt'})
    assert resp.status_code == 200


def test_resolver_dynamic(app):
    from app.challenges.models import get_challenge
    from app.challenges.services import verify_answer
    with app.app_context():
        c = get_challenge(6)
        assert verify_answer(c, ANSWER) is True
        assert verify_answer(c, 'MED-0000-0000') is False


def test_q06_solve_flow(client):
    login(client, 'test', 'test12345')
    resp = client.post('/challenge/6/submit', data={'answer': 'wrong'},
                       follow_redirects=True)
    assert '答案不正确' in resp.get_data(as_text=True)
    resp = client.post('/challenge/6/submit', data={'answer': ANSWER},
                       follow_redirects=True)
    text = resp.get_data(as_text=True)
    assert '挑战完成' in text
    assert 'MS{' in text


def test_challenge_page_no_leak(client):
    login(client, 'test', 'test12345')
    for path in ('/challenge', '/challenge/6'):
        text = client.get(path).get_data(as_text=True)
        assert ANSWER not in text
        assert 'Path Traversal' not in text
