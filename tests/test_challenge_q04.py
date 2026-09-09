"""Q04 — Historical Appointment SQL Injection 测试。

验证：历史预约查询为患者专属业务；doctor_name 为唯一漏洞参数（SQLi 生效）；
其余参数参数化；Q04 连接为最小权限只读，无法读主库与框架表；
Resolver 动态取身份证后六位。
"""

from conftest import login

ANSWER = '154216'


def test_history_requires_patient_role(client):
    assert client.get('/patient/history', follow_redirects=False).status_code == 302
    login(client, 'doctor1', 'doctor123')
    assert client.get('/patient/history').status_code == 403
    client.get('/logout')
    login(client, 'test', 'test12345')
    assert client.get('/patient/history').status_code == 200


def test_history_normal_parameterized_params(client):
    login(client, 'test', 'test12345')
    resp = client.get('/patient/history', query_string={'visit_date': '2026-05-12'})
    text = resp.get_data(as_text=True)
    assert '赵磊' in text and '154216' in text
    assert '冯磊' not in text

    resp = client.get('/patient/history', query_string={'status': 'cancelled'})
    text = resp.get_data(as_text=True)
    assert '孙强' in text
    assert '赵磊' not in text

    resp = client.get('/patient/history', query_string={'doctor_name': '王强'})
    assert '赵磊' in resp.get_data(as_text=True)


def test_q04_sqli_effective_on_designated_param(client):
    """doctor_name 为指定漏洞参数：注入可绕过条件返回全部记录。"""
    login(client, 'test', 'test12345')
    payload = "x' OR 1=1#"
    resp = client.get('/patient/history', query_string={'doctor_name': payload})
    text = resp.get_data(as_text=True)
    assert '赵磊' in text and '冯磊' in text
    assert text.count('ACC-') == 8


def test_other_params_parameterized(client):
    """visit_date / status 注入无效（保持参数化）。"""
    login(client, 'test', 'test12345')
    resp = client.get('/patient/history',
                      query_string={'visit_date': "2026-05-12' OR '1'='1"})
    text = resp.get_data(as_text=True)
    # 参数化生效：注入逻辑不成立（若注入成功会返回全部 8 条）；
    # 仅因 MySQL 日期宽松前缀解析匹配到 1 条
    assert '赵磊' in text and '冯磊' not in text
    assert text.count('ACC-') == 1


def test_q04_sqli_cannot_read_main_db(client):
    """UNION 读取主库 users → 权限拒绝 → 页面提示查询失败，无数据泄露。"""
    login(client, 'test', 'test12345')
    payload = ("x' UNION SELECT username, password_hash, 'x', 'x', 'x', '2026-01-01', "
               "'x' FROM medsecure.users#")
    resp = client.get('/patient/history', query_string={'doctor_name': payload})
    text = resp.get_data(as_text=True)
    assert '查询失败' in text
    assert 'pbkdf2' not in text
    assert '系统管理员' not in text


def test_q04_db_user_isolation_direct(app):
    """q04 连接直接读主库 → Access denied。"""
    import pymysql
    with app.app_context():
        from app.db_q04 import get_q04_db
        cur = get_q04_db().cursor()
        try:
            cur.execute('SELECT username FROM medsecure.users LIMIT 1')
            rows = cur.fetchall()
            assert not rows, 'Q04 用户不应能读取 medsecure.users'
        except pymysql.err.OperationalError as exc:
            assert exc.args[0] in (1044, 1142, 1143), exc
        finally:
            cur.close()


def test_resolver_dynamic(app):
    from app.challenges.models import get_challenge
    from app.challenges.services import verify_answer
    with app.app_context():
        c = get_challenge(4)
        assert verify_answer(c, ANSWER) is True
        assert verify_answer(c, '999999') is False


def test_q04_solve_flow(client):
    login(client, 'test', 'test12345')
    resp = client.post('/challenge/4/submit', data={'answer': 'wrong'},
                       follow_redirects=True)
    assert '答案不正确' in resp.get_data(as_text=True)
    resp = client.post('/challenge/4/submit', data={'answer': ANSWER},
                       follow_redirects=True)
    text = resp.get_data(as_text=True)
    assert '挑战完成' in text
    assert 'MS{' in text


def test_challenge_page_no_leak(client):
    login(client, 'test', 'test12345')
    for path in ('/challenge', '/challenge/4'):
        text = client.get(path).get_data(as_text=True)
        assert ANSWER not in text
        assert 'SQL Injection' not in text


def test_main_search_still_safe(client):
    """首页综合搜索框保持参数化，不受 Q04 影响。"""
    resp = client.get('/search', query_string={'q': "' OR '1'='1"})
    assert resp.status_code == 200
    assert '查询失败' not in resp.get_data(as_text=True)
