"""管理员后台 CRUD 测试（创建后删除，自清理）。"""

import re
import uuid

from conftest import login


def test_admin_department_crud(client):
    login(client, 'admin', 'admin123')
    name = 'Dept_%s' % uuid.uuid4().hex[:8]

    resp = client.post('/system-admin/departments/create',
                       data={'name': name, 'description': 'pytest'},
                       follow_redirects=True)
    assert '科室已创建' in resp.get_data(as_text=True)

    resp = client.post('/system-admin/departments/create',
                       data={'name': name, 'description': ''},
                       follow_redirects=True)
    assert '科室名称已存在' in resp.get_data(as_text=True)

    resp = client.get('/system-admin/departments')
    text = resp.get_data(as_text=True)
    match = re.search(
        r'<td>%s</td>[\s\S]*?action="/system-admin/departments/(\d+)/delete"' % name,
        text)
    assert match
    dept_id = int(match.group(1))

    resp = client.post('/system-admin/departments/%d/delete' % dept_id, data={},
                       follow_redirects=True)
    assert '科室已删除' in resp.get_data(as_text=True)


def test_admin_user_crud(client):
    login(client, 'admin', 'admin123')
    username = 'u_%s' % uuid.uuid4().hex[:8]

    resp = client.post('/system-admin/users/create', data={
        'username': username, 'password': 'admin123', 'role': 'doctor',
        'name': 'U Test', 'gender': 'male', 'phone': '', 'email': ''},
        follow_redirects=True)
    assert '用户已创建' in resp.get_data(as_text=True)

    resp = client.post('/system-admin/users/create', data={
        'username': username, 'password': 'admin123', 'role': 'doctor',
        'name': 'Dup', 'gender': 'male', 'phone': '', 'email': ''},
        follow_redirects=True)
    assert '用户名已存在' in resp.get_data(as_text=True)

    resp = client.post('/system-admin/users/1/delete', data={}, follow_redirects=True)
    assert '不能删除当前登录的管理员账号' in resp.get_data(as_text=True)

    resp = client.get('/system-admin/users')
    text = resp.get_data(as_text=True)
    match = re.search(
        r'<td>%s</td>[\s\S]*?action="/system-admin/users/(\d+)/delete"' % username,
        text)
    assert match
    user_id = int(match.group(1))

    resp = client.post('/system-admin/users/%d/delete' % user_id, data={},
                       follow_redirects=True)
    assert '用户已删除' in resp.get_data(as_text=True)


def test_admin_doctor_crud(client):
    login(client, 'admin', 'admin123')
    username = 'd_%s' % uuid.uuid4().hex[:8]
    client.post('/system-admin/users/create', data={
        'username': username, 'password': 'doctor123', 'role': 'doctor',
        'name': 'D Test', 'gender': 'male', 'phone': '', 'email': ''},
        follow_redirects=True)

    resp = client.get('/system-admin/doctors/create')
    match = re.search(r'<option value="(\d+)">%s' % username,
                      resp.get_data(as_text=True))
    assert match
    user_id = int(match.group(1))

    resp = client.post('/system-admin/doctors/create', data={
        'user_id': user_id, 'department_id': '3', 'title': 'pytest doctor',
        'bio': 'created by pytest'}, follow_redirects=True)
    assert '医生已创建' in resp.get_data(as_text=True)

    resp = client.get('/system-admin/doctors')
    match = re.search(
        r'<td>D Test</td>[\s\S]*?action="/system-admin/doctors/(\d+)/delete"',
        resp.get_data(as_text=True))
    assert match
    doctor_id = int(match.group(1))

    resp = client.post('/system-admin/doctors/%d/delete' % doctor_id, data={},
                       follow_redirects=True)
    assert '医生已删除' in resp.get_data(as_text=True)

    resp = client.get('/system-admin/users')
    match = re.search(
        r'<td>%s</td>[\s\S]*?action="/system-admin/users/(\d+)/delete"' % username,
        resp.get_data(as_text=True))
    client.post('/system-admin/users/%d/delete' % int(match.group(1)), data={},
                follow_redirects=True)


def test_admin_schedule_crud(client):
    login(client, 'admin', 'admin123')

    resp = client.post('/system-admin/schedules/create', data={
        'doctor_id': '2', 'work_date': '2031-06-01', 'time_slot': 'morning',
        'quota': '25'}, follow_redirects=True)
    assert '排班已创建' in resp.get_data(as_text=True)

    resp = client.post('/system-admin/schedules/create', data={
        'doctor_id': '2', 'work_date': '2031-06-01', 'time_slot': 'morning',
        'quota': '25'}, follow_redirects=True)
    assert '同时段已有排班' in resp.get_data(as_text=True)

    resp = client.get('/system-admin/schedules')
    match = re.search(
        r'<td>2031-06-01</td>[\s\S]*?action="/system-admin/schedules/(\d+)/delete"',
        resp.get_data(as_text=True))
    assert match
    schedule_id = int(match.group(1))

    resp = client.post('/system-admin/schedules/%d/delete' % schedule_id, data={},
                       follow_redirects=True)
    assert '排班已删除' in resp.get_data(as_text=True)
