"""科室数据访问。"""

from app.db import execute, query_all, query_one


def list_departments():
    return query_all(
        'SELECT d.id, d.name, d.description, '
        '       (SELECT COUNT(*) FROM doctors WHERE department_id = d.id) AS doctor_count '
        'FROM departments d ORDER BY d.id')


def get_department_by_id(department_id):
    return query_one('SELECT * FROM departments WHERE id = %s', (department_id,))


def create_department(name, description=None):
    return execute('INSERT INTO departments (name, description) VALUES (%s, %s)',
                   (name, description))


def update_department(department_id, name, description=None):
    return execute('UPDATE departments SET name = %s, description = %s WHERE id = %s',
                   (name, description, department_id))


def delete_department(department_id):
    if query_one('SELECT id FROM doctors WHERE department_id = %s', (department_id,)):
        raise ValueError('该科室下存在医生，无法删除')
    return execute('DELETE FROM departments WHERE id = %s', (department_id,))
