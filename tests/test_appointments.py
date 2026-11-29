"""预约流程测试（创建 / 重复 / 取消 / 号源 / 医生完成，测试后恢复数据）。"""

import re
import uuid

from conftest import login


def _first_schedule_id_of_doctor(client, doctor_id):
    """从医生详情页解析第一个可预约排班 id。"""
    resp = client.get('/doctors/%d' % doctor_id)
    match = re.search(r'href="/patient/book/(\d+)"', resp.get_data(as_text=True))
    assert match, '医生 %d 页面没有排班链接' % doctor_id
    return int(match.group(1))


def _first_free_schedule_id(app, client, doctor_id, patient_id):
    """返回该医生名下第一个患者无【有效预约】的排班 id（保证测试可重复）。"""
    resp = client.get('/doctors/%d' % doctor_id)
    ids = [int(x) for x in re.findall(r'href="/patient/book/(\d+)"',
                                      resp.get_data(as_text=True))]
    assert ids
    with app.app_context():
        from app.db import query_one
        for sid in ids:
            row = query_one(
                "SELECT id FROM appointments WHERE patient_id = %s "
                "AND schedule_id = %s AND status IN ('pending', 'booked')",
                (patient_id, sid))
            if not row:
                return sid
    raise AssertionError('医生 %d 名下没有患者 %s 可用的空闲排班' % (doctor_id, patient_id))


def _cancel_forms_count(client):
    resp = client.get('/patient/appointments')
    return len(re.findall(r'action="/patient/appointments/(\d+)/cancel"',
                          resp.get_data(as_text=True)))


def _find_appointment_id_by_note(client, note):
    """按病情描述定位预约 id（避免依赖列表排序）。"""
    resp = client.get('/patient/appointments')
    match = re.search(
        r'<td>%s</td>[\s\S]*?action="/patient/appointments/(\d+)/cancel"' % note,
        resp.get_data(as_text=True))
    assert match, '未找到病情描述为 %s 的预约' % note
    return int(match.group(1))


def test_book_cancel_rebook_flow(app, client):
    """预约 → 重复预约拒绝 → 取消 → 号源恢复 → 再次预约同一排班成功。"""
    login(client, 'patient1', 'patient123')

    with app.app_context():
        from app.db import query_one
        patient_id = query_one(
            "SELECT id FROM users WHERE username = 'patient1'")['id']
    schedule_id = _first_free_schedule_id(app, client, 2, patient_id)
    before = _cancel_forms_count(client)

    resp = client.post('/patient/book/%d' % schedule_id, data={'note': 'first'},
                       follow_redirects=True)
    assert '预约成功' in resp.get_data(as_text=True)
    assert _cancel_forms_count(client) == before + 1

    resp = client.post('/patient/book/%d' % schedule_id, data={'note': 'dup'},
                       follow_redirects=True)
    # SRS v1.1.0 UC-03 异常流 a：重复提交按幂等处理，返回已存在的预约
    assert '无需重复提交' in resp.get_data(as_text=True)
    assert _cancel_forms_count(client) == before + 1, '重复提交不得新增预约记录'

    with app.app_context():
        from app.db import query_one
        booked_when_active = query_one(
            'SELECT booked_count FROM schedules WHERE id = %s',
            (schedule_id,))['booked_count']

    first_id = _find_appointment_id_by_note(client, 'first')
    resp = client.post('/patient/appointments/%d/cancel' % first_id, data={},
                       follow_redirects=True)
    assert '预约已取消' in resp.get_data(as_text=True)
    assert _cancel_forms_count(client) == before

    with app.app_context():
        from app.db import query_one
        after_cancel = query_one(
            'SELECT booked_count FROM schedules WHERE id = %s',
            (schedule_id,))['booked_count']
    assert after_cancel == booked_when_active - 1, \
        '取消后 booked_count 应恢复：%d -> %d' % (booked_when_active, after_cancel)

    resp = client.post('/patient/book/%d' % schedule_id, data={'note': 'rebook'},
                       follow_redirects=True)
    assert '预约成功' in resp.get_data(as_text=True)
    assert _cancel_forms_count(client) == before + 1

    rebook_id = _find_appointment_id_by_note(client, 'rebook')
    client.post('/patient/appointments/%d/cancel' % rebook_id, data={},
                follow_redirects=True)
    assert _cancel_forms_count(client) == before

    with app.app_context():
        from app.db import query_one
        final = query_one('SELECT booked_count FROM schedules WHERE id = %s',
                          (schedule_id,))['booked_count']
        assert final == booked_when_active - 1

    # 清理本测试产生的历史记录，保证可重复运行
    with app.app_context():
        from app.db import execute
        execute(
            "DELETE FROM appointments WHERE patient_id = %s AND schedule_id = %s "
            "AND note IN ('first', 'rebook')",
            (patient_id, schedule_id))


def test_cannot_cancel_others_appointment(client):
    login(client, 'patient1', 'patient123')
    resp = client.get('/patient/appointments')
    ids = re.findall(r'action="/patient/appointments/(\d+)/cancel"',
                     resp.get_data(as_text=True))
    assert ids
    client.get('/logout')

    username = 'p2_%s' % uuid.uuid4().hex[:8]
    client.post('/register', data={
        'username': username, 'password': 'patient222', 'confirm': 'patient222',
        'name': 'P2', 'gender': 'female'}, follow_redirects=True)
    login(client, username, 'patient222')

    resp = client.post('/patient/appointments/%s/cancel' % ids[0], data={},
                       follow_redirects=True)
    assert '预约不存在或不可取消' in resp.get_data(as_text=True)


def test_quota_full_rejected(app, client):
    login(client, 'patient1', 'patient123')
    schedule_id = _first_schedule_id_of_doctor(client, 4)

    with app.app_context():
        from app.db import execute, query_one
        original = query_one(
            'SELECT quota, booked_count FROM schedules WHERE id = %s',
            (schedule_id,))
        execute('UPDATE schedules SET quota = %s, booked_count = %s WHERE id = %s',
                (1, 1, schedule_id))
    try:
        resp = client.post('/patient/book/%d' % schedule_id, data={'note': 'x'},
                           follow_redirects=True)
        assert '号源已满' in resp.get_data(as_text=True)
    finally:
        with app.app_context():
            from app.db import execute
            execute('UPDATE schedules SET quota = %s, booked_count = %s WHERE id = %s',
                    (original['quota'], original['booked_count'], schedule_id))


def test_doctor_complete_flow(app, client):
    """患者预约 → 医生标记完成 → 管理员删除预约并恢复号源计数。"""
    login(client, 'patient1', 'patient123')
    schedule_id = _first_schedule_id_of_doctor(client, 5)
    client.post('/patient/book/%d' % schedule_id, data={'note': 'complete test'},
                follow_redirects=True)

    new_id = _find_appointment_id_by_note(client, 'complete test')
    client.get('/logout')

    login(client, 'doctor5', 'doctor123')
    resp = client.post('/doctor/appointments/%d/complete' % new_id, data={},
                       follow_redirects=True)
    assert '已标记就诊完成' in resp.get_data(as_text=True)
    client.get('/logout')

    login(client, 'admin', 'admin123')
    resp = client.post('/system-admin/appointments/%d/delete' % new_id, data={},
                       follow_redirects=True)
    assert '预约已删除' in resp.get_data(as_text=True)

    with app.app_context():
        from app.db import execute
        execute('UPDATE schedules SET booked_count = booked_count - 1 WHERE id = %s',
                (schedule_id,))


def test_concurrent_booking_single_slot(app):
    """两个患者并发预约同一仅剩 1 个号源的排班：恰好一人成功（FOR UPDATE 保证）。"""
    import threading

    with app.app_context():
        from app.db import execute, query_one
        from app.models.user import create_user

        schedule = query_one(
            'SELECT s.id, s.quota, s.booked_count FROM schedules s '
            'WHERE s.doctor_id = 6 AND s.work_date >= CURDATE() '
            'AND NOT EXISTS (SELECT 1 FROM appointments a WHERE a.schedule_id = s.id) '
            'ORDER BY s.id LIMIT 1')
        assert schedule, '没有可用的干净排班'
        schedule_id = schedule['id']
        original = (schedule['quota'], schedule['booked_count'])
        execute('UPDATE schedules SET quota = 1, booked_count = 0 WHERE id = %s',
                (schedule_id,))

        pa = create_user('race_a_%s' % uuid.uuid4().hex[:8], 'racepass123',
                         name='Race A', gender='male')[0]
        pb = create_user('race_b_%s' % uuid.uuid4().hex[:8], 'racepass123',
                         name='Race B', gender='female')[0]

    from app.models.appointment import create_appointment

    results = []
    barrier = threading.Barrier(2)

    def worker(patient_id):
        with app.app_context():
            barrier.wait()
            try:
                create_appointment(patient_id, schedule_id, note='race')
                results.append('ok')
            except ValueError as exc:
                results.append(str(exc))

    t1 = threading.Thread(target=worker, args=(pa,))
    t2 = threading.Thread(target=worker, args=(pb,))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert sorted(results) == ['ok', '号源已满，请选择其他时段'], results

    with app.app_context():
        from app.db import execute, query_one
        row = query_one('SELECT booked_count FROM schedules WHERE id = %s',
                        (schedule_id,))
        assert row['booked_count'] == 1
        execute('DELETE FROM appointments WHERE schedule_id = %s', (schedule_id,))
        execute('UPDATE schedules SET quota = %s, booked_count = %s WHERE id = %s',
                (original[0], original[1], schedule_id))
        execute('DELETE FROM users WHERE id IN (%s, %s)', (pa, pb))


def test_expired_schedule_rejected(app, client):
    """SRS v1.1.0 UC-03 异常流 e：过期排班不可预约，且不产生新记录。"""
    login(client, 'patient1', 'patient123')
    with app.app_context():
        from app.db import query_one
        row = query_one(
            'SELECT id FROM schedules WHERE work_date < CURDATE() ORDER BY id LIMIT 1')
        assert row, '种子数据应包含一条昨日排班'
        schedule_id = row['id']
        patient_id = query_one(
            "SELECT id FROM users WHERE username = 'patient1'")['id']
        before = query_one(
            'SELECT COUNT(*) AS c FROM appointments WHERE patient_id = %s',
            (patient_id,))['c']

    resp = client.post('/patient/book/%d' % schedule_id, data={'note': 'expired'},
                       follow_redirects=True)
    assert '已过期' in resp.get_data(as_text=True)

    with app.app_context():
        from app.db import query_one
        after = query_one(
            'SELECT COUNT(*) AS c FROM appointments WHERE patient_id = %s',
            (patient_id,))['c']
    assert after == before, '过期排班不得产生预约记录'
