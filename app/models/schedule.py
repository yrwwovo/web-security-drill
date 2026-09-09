"""排班数据访问。"""

from app.db import execute, get_db, query_all, query_one


def list_future_schedules_by_doctor(doctor_id):
    return query_all(
        'SELECT id, doctor_id, work_date, time_slot, quota, booked_count, '
        '       (quota - booked_count) AS remaining '
        'FROM schedules '
        'WHERE doctor_id = %s AND work_date >= CURDATE() '
        'ORDER BY work_date, time_slot',
        (doctor_id,))


def get_schedule_by_id(schedule_id):
    return query_one('SELECT * FROM schedules WHERE id = %s', (schedule_id,))


def get_schedule_detail(schedule_id):
    """排班详情（含医生信息），用于预约确认页。"""
    return query_one(
        'SELECT s.id, s.work_date, s.time_slot, s.quota, s.booked_count, '
        '       (s.quota - s.booked_count) AS remaining, '
        '       d.id AS doctor_id, u.name AS doctor_name, d.title AS doctor_title, '
        '       dep.name AS department_name '
        'FROM schedules s '
        'JOIN doctors d ON d.id = s.doctor_id '
        'JOIN users u ON u.id = d.user_id '
        'JOIN departments dep ON dep.id = d.department_id '
        'WHERE s.id = %s',
        (schedule_id,))


def list_all_schedules():
    return query_all(
        'SELECT s.id, s.work_date, s.time_slot, s.quota, s.booked_count, '
        '       d.id AS doctor_id, u.name AS doctor_name '
        'FROM schedules s '
        'JOIN doctors d ON d.id = s.doctor_id '
        'JOIN users u ON u.id = d.user_id '
        'ORDER BY s.work_date DESC, s.time_slot, s.id DESC')


def create_schedule(doctor_id, work_date, time_slot, quota):
    return execute(
        'INSERT INTO schedules (doctor_id, work_date, time_slot, quota, booked_count) '
        'VALUES (%s, %s, %s, %s, 0)',
        (doctor_id, work_date, time_slot, quota))


def update_schedule(schedule_id, work_date, time_slot, quota):
    return execute(
        'UPDATE schedules SET work_date = %s, time_slot = %s, quota = %s '
        'WHERE id = %s',
        (work_date, time_slot, quota, schedule_id))


def delete_schedule(schedule_id):
    """删除排班并级联删除其预约（事务）。"""
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute('DELETE FROM appointments WHERE schedule_id = %s', (schedule_id,))
        cur.execute('DELETE FROM schedules WHERE id = %s', (schedule_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
