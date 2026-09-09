"""Q03 — Appointment IDOR 测试。

验证：预约详情页只校验登录角色、不校验归属（只读水平越权）；
玩家（test）可读取李明最近一次预约的医生工号；只读，无写操作；
Resolver 动态从数据库取答案。
"""

from conftest import login

ANSWER = 'BTBU-D-1003'


def _li_ming_appointment_id(app):
    with app.app_context():
        from app.db import query_one
        row = query_one(
            "SELECT a.id FROM appointments a "
            "JOIN users u ON u.id = a.patient_id WHERE u.name = '李明' "
            'ORDER BY a.id LIMIT 1')
        return row['id']


def test_detail_requires_login(client):
    assert client.get('/patient/appointments/1', follow_redirects=False).status_code == 302


def test_own_appointment_detail_ok(app, client):
    login(client, 'patient1', 'patient123')
    resp = client.get('/patient/appointments/2')
    assert resp.status_code == 200
    assert '预约详情' in resp.get_data(as_text=True)


def test_idor_reads_other_patient_detail(app, client):
    """test 患者可读取李明（他人）的预约详情——Q03 指定缺陷。"""
    login(client, 'test', 'test12345')
    target_id = _li_ming_appointment_id(app)
    resp = client.get('/patient/appointments/%d' % target_id)
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)
    assert '李明' in text
    assert ANSWER in text


def test_idor_is_read_only(app, client):
    """越权仅限读取：不能取消/修改他人预约。"""
    login(client, 'test', 'test12345')
    target_id = _li_ming_appointment_id(app)
    resp = client.post('/patient/appointments/%d/cancel' % target_id, data={},
                       follow_redirects=True)
    assert '预约不存在或不可取消' in resp.get_data(as_text=True)
    with app.app_context():
        from app.db import query_one
        row = query_one('SELECT status FROM appointments WHERE id = %s',
                        (target_id,))
        assert row['status'] == 'booked'


def test_resolver_dynamic(app):
    from app.challenges.models import get_challenge
    from app.challenges.services import verify_answer
    with app.app_context():
        c = get_challenge(3)
        assert verify_answer(c, ANSWER) is True
        assert verify_answer(c, 'BTBU-D-9999') is False


def test_q03_solve_flow(app, client):
    login(client, 'test', 'test12345')
    resp = client.post('/challenge/3/submit', data={'answer': 'WRONG'},
                       follow_redirects=True)
    assert '答案不正确' in resp.get_data(as_text=True)
    resp = client.post('/challenge/3/submit', data={'answer': ANSWER},
                       follow_redirects=True)
    text = resp.get_data(as_text=True)
    assert '挑战完成' in text
    assert 'MS{' in text


def test_challenge_page_no_answer_leak(client):
    login(client, 'test', 'test12345')
    for path in ('/challenge', '/challenge/3'):
        text = client.get(path).get_data(as_text=True)
        assert ANSWER not in text
        assert 'IDOR' not in text


def test_business_unaffected(app, client):
    login(client, 'patient1', 'patient123')
    assert client.get('/patient/appointments').status_code == 200
    assert client.get('/').status_code == 200
