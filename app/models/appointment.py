"""预约数据访问（创建 / 取消在事务内维护号源计数）。"""

from app.db import get_db, query_all, query_one

_APPOINTMENT_SELECT = (
    'SELECT a.id, a.status, a.note, a.created_at, '
    '       s.work_date, s.time_slot, '
    '       d.id AS doctor_id, u.name AS doctor_name, dep.name AS department_name, '
    '       p.name AS patient_name '
    'FROM appointments a '
    'JOIN schedules s ON s.id = a.schedule_id '
    'JOIN doctors d ON d.id = s.doctor_id '
    'JOIN users u ON u.id = d.user_id '
    'JOIN departments dep ON dep.id = d.department_id '
    'JOIN users p ON p.id = a.patient_id '
)


def create_appointment(patient_id, schedule_id, note=None):
    """事务：锁定排班行 → 校验号源 → 插入预约 → 号源 +1。

    失败（排班不存在 / 号源已满 / 已预约过）抛出 ValueError 并回滚。
    """
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            'SELECT quota, booked_count FROM schedules WHERE id = %s FOR UPDATE',
            (schedule_id,))
        sched = cur.fetchone()
        if not sched:
            raise ValueError('排班不存在')

        cur.execute(
            "SELECT id FROM appointments WHERE patient_id = %s AND schedule_id = %s "
            "AND status IN ('pending', 'booked')",
            (patient_id, schedule_id))
        if cur.fetchone():
            raise ValueError('您已预约过该时段')

        if sched['quota'] - sched['booked_count'] <= 0:
            raise ValueError('号源已满，请选择其他时段')

        cur.execute(
            'INSERT INTO appointments (patient_id, schedule_id, status, note) '
            'VALUES (%s, %s, %s, %s)',
            (patient_id, schedule_id, 'booked', note))
        appointment_id = cur.lastrowid

        cur.execute(
            'UPDATE schedules SET booked_count = booked_count + 1 WHERE id = %s',
            (schedule_id,))
        conn.commit()
        return appointment_id
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def cancel_appointment(appointment_id, patient_id):
    """事务：取消患者本人的已预约记录，并返还号源。

    预约不存在 / 非本人 / 状态不可取消时抛出 ValueError 并回滚。
    """
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT id, schedule_id, status FROM appointments "
            "WHERE id = %s AND patient_id = %s AND status = 'booked' FOR UPDATE",
            (appointment_id, patient_id))
        row = cur.fetchone()
        if not row:
            raise ValueError('预约不存在或不可取消')

        cur.execute(
            "UPDATE appointments SET status = 'cancelled' WHERE id = %s",
            (appointment_id,))
        cur.execute(
            'UPDATE schedules SET booked_count = booked_count - 1 WHERE id = %s',
            (row['schedule_id'],))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def list_appointments_by_patient(patient_id):
    return query_all(_APPOINTMENT_SELECT + 'WHERE a.patient_id = %s '
                     'ORDER BY s.work_date DESC, s.time_slot', (patient_id,))


def list_appointments_by_doctor(doctor_id):
    return query_all(_APPOINTMENT_SELECT + 'WHERE s.doctor_id = %s '
                     'ORDER BY s.work_date DESC, s.time_slot', (doctor_id,))


def complete_appointment(appointment_id, doctor_id):
    """医生将本人名下已预约的就诊标记为完成。

    预约不存在 / 非本人名下 / 状态不可完成时抛出 ValueError 并回滚。
    """
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT a.id FROM appointments a "
            "JOIN schedules s ON s.id = a.schedule_id "
            "WHERE a.id = %s AND s.doctor_id = %s AND a.status = 'booked' FOR UPDATE",
            (appointment_id, doctor_id))
        if not cur.fetchone():
            raise ValueError('预约不存在或不可完成')

        cur.execute(
            "UPDATE appointments SET status = 'completed' WHERE id = %s",
            (appointment_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def get_appointment_by_id(appointment_id):
    return query_one(_APPOINTMENT_SELECT + 'WHERE a.id = %s', (appointment_id,))


def get_appointment_detail(appointment_id):
    """预约详情（含医生工号）。

    Q03 指定缺陷路径：仅按 ID 读取，不校验预约归属（只读水平越权，
    归属校验应由路由层授权完成，此处刻意缺失）。
    """
    return query_one(
        'SELECT a.id, a.status, a.note, a.created_at, '
        '       s.work_date, s.time_slot, '
        '       d.id AS doctor_id, u.name AS doctor_name, dep.name AS department_name, '
        '       p.name AS patient_name, ds.staff_no AS doctor_staff_no '
        'FROM appointments a '
        'JOIN schedules s ON s.id = a.schedule_id '
        'JOIN doctors d ON d.id = s.doctor_id '
        'JOIN users u ON u.id = d.user_id '
        'JOIN departments dep ON dep.id = d.department_id '
        'JOIN users p ON p.id = a.patient_id '
        'LEFT JOIN doctor_staff ds ON ds.doctor_id = d.id '
        'WHERE a.id = %s',
        (appointment_id,))


def list_all_appointments():
    return query_all(_APPOINTMENT_SELECT + 'ORDER BY s.work_date DESC, s.time_slot')


def delete_appointment(appointment_id):
    """删除预约；若为已预约状态则返还号源（事务）。"""
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            'SELECT schedule_id, status FROM appointments WHERE id = %s FOR UPDATE',
            (appointment_id,))
        row = cur.fetchone()
        if not row:
            raise ValueError('预约不存在')
        if row['status'] == 'booked':
            cur.execute(
                'UPDATE schedules SET booked_count = booked_count - 1 WHERE id = %s',
                (row['schedule_id'],))
        cur.execute('DELETE FROM appointments WHERE id = %s', (appointment_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
