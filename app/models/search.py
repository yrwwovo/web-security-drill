"""医疗信息综合搜索（医生 / 科室 / 疾病 / 症状）。

所有查询均使用参数化 LIKE，SQL 集中在本模块，便于后续安全阶段扩展。
"""

from app.db import query_all

DOCTOR_LIMIT = 10
DEPARTMENT_LIMIT = 10
DISEASE_LIMIT = 10
SYMPTOM_LIMIT = 10


def _like(q):
    return '%%%s%%' % q


def search_doctors(q):
    like = _like(q)
    return query_all(
        'SELECT d.id, d.title, d.bio, u.name, d.department_id, '
        '       dep.name AS department_name '
        'FROM doctors d '
        'JOIN users u ON u.id = d.user_id '
        'JOIN departments dep ON dep.id = d.department_id '
        'WHERE u.name LIKE %s OR d.title LIKE %s OR dep.name LIKE %s OR d.bio LIKE %s '
        'ORDER BY d.id '
        'LIMIT %s',
        (like, like, like, like, DOCTOR_LIMIT))


def search_departments(q):
    like = _like(q)
    return query_all(
        'SELECT d.id, d.name, d.description, '
        '       (SELECT COUNT(*) FROM doctors WHERE department_id = d.id) AS doctor_count '
        'FROM departments d '
        'WHERE d.name LIKE %s OR d.description LIKE %s '
        'ORDER BY d.id '
        'LIMIT %s',
        (like, like, DEPARTMENT_LIMIT))


def search_diseases(q):
    like = _like(q)
    return query_all(
        'SELECT dis.id, dis.name, dis.intro, dis.department_id, '
        '       dep.name AS department_name '
        'FROM diseases dis '
        'LEFT JOIN departments dep ON dep.id = dis.department_id '
        'WHERE dis.name LIKE %s OR dis.intro LIKE %s OR dep.name LIKE %s '
        'ORDER BY dis.id '
        'LIMIT %s',
        (like, like, like, DISEASE_LIMIT))


def search_symptoms(q):
    like = _like(q)
    return query_all(
        'SELECT s.id, s.name, s.related_diseases, s.department_id, '
        '       dep.name AS department_name '
        'FROM symptoms s '
        'LEFT JOIN departments dep ON dep.id = s.department_id '
        'WHERE s.name LIKE %s OR s.related_diseases LIKE %s OR dep.name LIKE %s '
        'ORDER BY s.id '
        'LIMIT %s',
        (like, like, like, SYMPTOM_LIMIT))


def search_all(q):
    """返回四类分组结果。"""
    return {
        'doctors': search_doctors(q),
        'departments': search_departments(q),
        'diseases': search_diseases(q),
        'symptoms': search_symptoms(q),
    }
