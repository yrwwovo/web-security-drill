"""Challenge Player Identity 测试：进度绑定红队玩家，而非登录账号。

验证：
- 匿名访问 /admin 即建立 player_id，登录/登出/换账号后保持不变
- 同一浏览器 session 内切换账号（patient → doctor）后进度保持连续
- 新 session（新玩家）不继承其他玩家完成状态
- admin 新 session 不会获得其他 player 的状态
- challenge_submissions 审计仍记录实际 user_id
"""

from conftest import login

ANSWER_Q01 = 'test-account@medsecure.local'
ANSWER_Q03 = 'BTBU-D-1003'
ANSWER_Q04 = '154216'
ANSWER_Q05 = 'BTBU-D-1015'
ANSWER_Q06 = 'MED-2026-0713'


def _submit(client, challenge_id, answer):
    return client.post('/admin/%d/submit' % challenge_id,
                       data={'answer': answer}, follow_redirects=True)


def _detail_text(client, challenge_id):
    return client.get('/admin/%d' % challenge_id).get_data(as_text=True)


def test_admin_panel_anonymous_establishes_player_id(app, client):
    """匿名访问 /admin：面板可见，并从访客阶段建立 challenge_player_id。"""
    resp = client.get('/admin')
    assert resp.status_code == 200
    assert 'Security Challenges' in resp.get_data(as_text=True)

    with client.session_transaction() as sess:
        pid = sess.get('challenge_player_id')
        assert pid, '匿名访问 /admin 应生成 challenge_player_id'

    login(client, 'test', 'test12345')
    with client.session_transaction() as sess:
        assert sess.get('challenge_player_id') == pid, '登录不得更换 player_id'

    client.get('/logout')
    with client.session_transaction() as sess:
        assert sess.get('challenge_player_id') == pid, '登出不得清除 player_id'


def test_player_progress_survives_account_switch(app, client):
    """完整链路：匿名 → test 完成 Q01/Q03/Q04 → 接管 doctor15 → 切换账号后进度连续。"""
    try:
        # 匿名阶段先访问一次面板（建立 player_id）
        assert client.get('/admin').status_code == 200

        login(client, 'test', 'test12345')
        _submit(client, 1, ANSWER_Q01)
        _submit(client, 3, ANSWER_Q03)
        _submit(client, 4, ANSWER_Q04)

        # Q05：恢复流程验证 test 身份 → 重置 doctor15 密码
        client.post('/recovery', data={'username': 'test', 'phone_last4': '0099'},
                    follow_redirects=True)
        client.post('/recovery/reset',
                    data={'username': 'doctor15', 'password': 'scenario-pass1',
                          'confirm': 'scenario-pass1'}, follow_redirects=True)

        # 切换账号：退出 test，登录 doctor15（同一 session，player 身份不变）
        client.get('/logout')
        login(client, 'doctor15', 'scenario-pass1')

        # 此前完成的题目仍显示已完成；Q06 尚未完成
        for cid in (1, 3, 4):
            assert '已完成' in _detail_text(client, cid)
        assert '已完成' not in _detail_text(client, 6)

        # 继续完成 Q05、Q06
        _submit(client, 5, ANSWER_Q05)
        _submit(client, 6, ANSWER_Q06)
        for cid in (1, 3, 4, 5, 6):
            assert '已完成' in _detail_text(client, cid)
    finally:
        with app.app_context():
            from app.models.user import set_user_password, get_user_by_username
            for username, password in (('test', 'test12345'),
                                       ('doctor15', 'doctor123')):
                user = get_user_by_username(username)
                set_user_password(user['id'], password)


def test_new_player_does_not_inherit_progress(app, client):
    """新浏览器 session（新 player）不继承其他玩家的完成状态。"""
    login(client, 'patient1', 'patient123')
    _submit(client, 1, ANSWER_Q01)
    client.get('/logout')

    with app.test_client() as client2:
        login(client2, 'test', 'test12345')
        assert '已完成' not in _detail_text(client2, 1)


def test_admin_does_not_see_other_player_progress(app, client):
    """admin 在新 session 中不会意外获得其他 player 的 Challenge 状态。"""
    login(client, 'patient1', 'patient123')
    _submit(client, 1, ANSWER_Q01)
    client.get('/logout')

    with app.test_client() as client2:
        login(client2, 'admin', 'admin123')
        assert '已完成' not in _detail_text(client2, 1)


def test_submission_audit_records_user_id(app, client):
    """challenge_submissions 审计仍记录实际 user_id（管理员可见提交记录）。"""
    login(client, 'patient1', 'patient123')
    _submit(client, 1, ANSWER_Q01)
    client.get('/logout')

    with app.test_client() as client2:
        login(client2, 'admin', 'admin123')
        text = client2.get('/system-admin/challenges/1').get_data(as_text=True)
        assert '提交记录' in text
        assert 'patient1' in text
        assert '正确' in text
