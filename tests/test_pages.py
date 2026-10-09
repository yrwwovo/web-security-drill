"""公开页面与难度机制测试。"""

import uuid

from conftest import login, register


def test_public_pages(client):
    for path in ('/', '/departments', '/doctors', '/departments/1', '/doctors/1'):
        resp = client.get(path)
        assert resp.status_code == 200, path


def test_not_found(client):
    assert client.get('/departments/999').status_code == 404
    assert client.get('/doctors/999').status_code == 404


def test_public_page_requires_no_login(client):
    assert client.get('/').status_code == 200


def test_difficulty_page_and_switch(client):
    resp = client.get('/lab/difficulty')
    assert resp.status_code == 200
    assert '当前难度' in resp.get_data(as_text=True)

    resp = client.post('/lab/difficulty', json={'difficulty': 'medium'})
    assert resp.get_json() == {'ok': True, 'difficulty': 'medium'}

    resp = client.post('/lab/difficulty', json={'difficulty': 'expert'})
    assert resp.status_code == 400

    client.post('/lab/difficulty', json={'difficulty': 'easy'})


def test_register_login_logout_flow(client):
    username = 't_flow_%s' % uuid.uuid4().hex[:8]
    resp = register(client, username=username, name='Flow User')
    assert '注册成功' in resp.get_data(as_text=True)

    resp = register(client, username=username, name='Dup')
    assert '用户名已存在' in resp.get_data(as_text=True)

    resp = login(client, username, 'wrongpass')
    assert '用户名或密码错误' in resp.get_data(as_text=True)

    resp = login(client, username, 'testpass123')
    assert 'Flow User' in resp.get_data(as_text=True)

    resp = client.get('/patient/profile')
    assert resp.status_code == 200
    assert username.encode() in resp.data
    assert '修改资料' in resp.get_data(as_text=True)
    # 查看页为只读展示，不出现可编辑表单字段
    assert 'name="name"' not in resp.get_data(as_text=True)
    assert 'name="phone"' not in resp.get_data(as_text=True)

    resp = client.get('/patient/profile/edit')
    assert resp.status_code == 200
    assert '<form' in resp.get_data(as_text=True)
    assert 'name="name"' in resp.get_data(as_text=True)

    resp = client.post('/patient/profile/edit', data={
        'name': 'Flow User 2', 'gender': 'female', 'phone': '', 'email': ''},
        follow_redirects=True)
    assert '资料修改成功' in resp.get_data(as_text=True)
    assert 'Flow User 2' in resp.get_data(as_text=True)

    resp = client.get('/logout', follow_redirects=True)
    assert resp.status_code == 200
    resp = client.get('/patient/profile', follow_redirects=False)
    assert resp.status_code == 302


def test_role_isolation(client):
    login(client, 'admin', 'admin123')
    assert client.get('/patient/profile').status_code == 403
    assert client.get('/doctor/dashboard').status_code == 403
    assert client.get('/system-admin/dashboard').status_code == 200
    client.get('/logout')

    login(client, 'doctor1', 'doctor123')
    assert client.get('/patient/profile').status_code == 403
    assert client.get('/doctor/dashboard').status_code == 200
    assert client.get('/system-admin/dashboard').status_code == 403
    client.get('/logout')

    login(client, 'patient1', 'patient123')
    assert client.get('/patient/profile').status_code == 200
    assert client.get('/doctor/dashboard').status_code == 403
    assert client.get('/system-admin/dashboard').status_code == 403
    client.get('/logout')
