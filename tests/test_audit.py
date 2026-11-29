"""审计留痕测试（SRS v1.1.0 G10-01 / UC-07）。

断言三件事：
1. 注册携带 role=admin 时账号仍为 patient，并写入 role_field_ignored；
2. 患者访问管理后台返回 403，并写入 forbidden；
3. 挑战答案提交写入 challenge_submit，且不记录答案明文。
"""

import logging
import uuid

from conftest import login

AUDIT_LOGGER = 'medsecure.audit'


def _audit_records(caplog, event):
    return [r.getMessage() for r in caplog.records
            if r.name == AUDIT_LOGGER and event in r.getMessage()]


def _register(client, username, password='pass1234', **extra):
    data = {'username': username, 'password': password, 'confirm': password,
            'name': 'Audit Probe', 'gender': 'male'}
    data.update(extra)
    return client.post('/register', data=data, follow_redirects=True)


def test_register_ignores_role_field_and_audits(app, client, caplog):
    caplog.set_level(logging.WARNING, logger=AUDIT_LOGGER)
    username = 'r_%s' % uuid.uuid4().hex[:8]

    resp = _register(client, username, role='admin')
    assert resp.status_code == 200

    with app.app_context():
        from app.db import query_one
        user = query_one('SELECT role FROM users WHERE username = %s', (username,))
    assert user is not None
    assert user['role'] == 'patient', '伪造 role 字段后账号仍必须是患者'

    messages = _audit_records(caplog, 'role_field_ignored')
    assert messages, '注册携带 role 字段应产生审计事件'
    assert 'admin' in messages[0] and 'patient' in messages[0]


def test_forbidden_admin_access_is_audited(app, client, caplog):
    caplog.set_level(logging.WARNING, logger=AUDIT_LOGGER)
    username = 'f_%s' % uuid.uuid4().hex[:8]
    _register(client, username)
    login(client, username, 'pass1234')

    resp = client.get('/system-admin/dashboard')
    assert resp.status_code == 403

    messages = _audit_records(caplog, 'forbidden')
    assert messages, '越权访问应产生 forbidden 审计事件'
    assert 'admin' in messages[0]


def test_challenge_submit_is_audited_without_answer_leak(client, caplog):
    caplog.set_level(logging.WARNING, logger=AUDIT_LOGGER)
    login(client, 'patient1', 'patient123')
    secret_answer = 'AUDITPROBE_%s' % uuid.uuid4().hex[:6]

    resp = client.post('/admin/1/submit', data={'answer': secret_answer},
                       follow_redirects=True)
    assert resp.status_code == 200

    messages = _audit_records(caplog, 'challenge_submit')
    assert messages, '挑战提交应产生审计事件'
    assert 'incorrect' in messages[0]
    assert secret_answer not in messages[0], '审计日志不得记录答案明文'
