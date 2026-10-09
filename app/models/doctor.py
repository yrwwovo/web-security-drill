"""医生数据访问。"""

from app.db import execute, get_db, query_all, query_one

_DOCTOR_SELECT = (
    'SELECT d.id, d.title, d.bio, d.department_id, u.name, u.gender, '
    '       dep.name AS department_name '
    'FROM doctors d '
    'JOIN users u ON u.id = d.user_id '
    'JOIN departments dep ON dep.id = d.department_id '
)


def list_doctors():
    return query_all(_DOCTOR_SELECT + 'ORDER BY d.id')


def get_doctor_by_id(doctor_id):
    return query_one(_DOCTOR_SELECT + 'WHERE d.id = %s', (doctor_id,))


def get_doctor_by_user_id(user_id):
    return query_one('SELECT * FROM doctors WHERE user_id = %s', (user_id,))


def get_doctor_profile(user_id):
    return query_one(
        'SELECT d.id, d.title, d.bio, d.department_id, u.name, '
        '       dep.name AS department_name, ds.staff_no '
        'FROM doctors d '
        'JOIN users u ON u.id = d.user_id '
        'JOIN departments dep ON dep.id = d.department_id '
        'LEFT JOIN doctor_staff ds ON ds.doctor_id = d.id '
        'WHERE d.user_id = %s',
        (user_id,))


def list_doctors_by_department(department_id):
    return query_all(_DOCTOR_SELECT + 'WHERE d.department_id = %s ORDER BY d.id',
                     (department_id,))


def create_doctor(user_id, department_id, title, bio=None):
    return execute(
        'INSERT INTO doctors (user_id, department_id, title, bio) '
        'VALUES (%s, %s, %s, %s)',
        (user_id, department_id, title, bio))


def update_doctor(doctor_id, department_id, title, bio=None):
    return execute(
        'UPDATE doctors SET department_id = %s, title = %s, bio = %s WHERE id = %s',
        (department_id, title, bio, doctor_id))


def delete_doctor(doctor_id):
    """级联删除医生档案及其排班、预约（事务）。"""
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            'DELETE FROM appointments WHERE schedule_id IN '
            '(SELECT id FROM schedules WHERE doctor_id = %s)',
            (doctor_id,))
        cur.execute('DELETE FROM schedules WHERE doctor_id = %s', (doctor_id,))
        cur.execute('DELETE FROM doctors WHERE id = %s', (doctor_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
