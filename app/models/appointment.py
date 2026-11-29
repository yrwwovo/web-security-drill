"""预约数据访问（创建 / 取消在事务内维护号源计数）。

SRS v1.1.0 UC-03 对齐点：
- 异常流 e：过期排班（日期已过，或当日时段已结束）不可预约；
- 异常流 a：重复提交按幂等处理，返回已存在的有效预约，不产生第二条记录。
"""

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

# 过期判定在数据库侧完成，避免应用与数据库时区/时钟不一致：
# 日期早于今天，或当天但对应时段（上午 12:00 / 下午 18:00 前结束）已过。
_SCHEDULE_LOCK_SELECT = (
    'SELECT quota, booked_count, work_date, time_slot, '
    '       CASE '
    "           WHEN work_date < CURDATE() THEN 1 "
    "           WHEN work_date = CURDATE() AND time_slot = 'morning' "
    "                AND CURTIME() >= '12:00:00' THEN 1 "
    "           WHEN work_date = CURDATE() AND time_slot = 'afternoon' "
    "                AND CURTIME() >= '18:00:00' THEN 1 "
    '           ELSE 0 END AS is_expired '
    'FROM schedules WHERE id = %s FOR UPDATE'
)


def create_appointment(patient_id, schedule_id, note=None):
    """事务：锁定排班行 → 过期判定 → 幂等判定 → 号源判定 → 插入预约 → 号源 +1。

    返回 (appointment_id, created)：created=False 表示重复提交，返回的是既有有效预约。
    失败（排班不存在 / 已过期 / 号源已满）抛出 ValueError 并回滚。
    """
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(_SCHEDULE_LOCK_SELECT, (schedule_id,))
        sched = cur.fetchone()
        if not sched:
            raise ValueError('排班不存在')
        if sched['is_expired']:
            raise ValueError('该时段已过期，无法预约')

        cur.execute(
            "SELECT id FROM appointments WHERE patient_id = %s AND schedule_id = %s "
            "AND status IN ('pending', 'booked')",
            (patient_id, schedule_id))
        existing = cur.fetchone()
        if existing:
            # UC-03 异常流 a：幂等返回已存在的预约，不新增记录、不重复扣减号源
            conn.rollback()
            return existing['id'], False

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
        return appointment_id, True
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def cancel_appointment(appointment_id, patient_id):
    """事务：取消患者本人的已预约记录，并返还号源。

    预约不存在 / 非本人 / 状态不可取消时抛出 ValueError 并回滚。
    同一预约仅首次取消生效（状态条件保证），不会重复返还号源。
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
