"""首页 / 公开页面蓝图。"""

from flask import Blueprint, Response, abort, render_template

from app.models.department import get_department_by_id, list_departments
from app.models.doctor import get_doctor_by_id, list_doctors, list_doctors_by_department
from app.models.schedule import list_future_schedules_by_doctor

main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def index():
    """首页：科室与医生概览（验证 Web 与数据库连通）。"""
    db_ok = False
    departments = []
    doctors = []
    try:
        departments = list_departments()
        doctors = list_doctors()
        db_ok = True
    except Exception:
        db_ok = False
    return render_template('main/index.html', db_ok=db_ok,
                           departments=departments, doctors=doctors)


@main_bp.route('/robots.txt')
def robots():
    content = (
        'User-agent: *\n'
        'Disallow: /old_-adm1n/\n'
    )
    return Response(content, mimetype='text/plain')


@main_bp.route('/departments')
def departments():
    return render_template('main/departments.html', departments=list_departments())


@main_bp.route('/departments/<int:department_id>')
def department_detail(department_id):
    department = get_department_by_id(department_id)
    if not department:
        abort(404)
    doctors = list_doctors_by_department(department_id)
    return render_template('main/department_detail.html',
                           department=department, doctors=doctors)


@main_bp.route('/doctors')
def doctors():
    return render_template('main/doctors.html', doctors=list_doctors())


@main_bp.route('/doctors/<int:doctor_id>')
def doctor_detail(doctor_id):
    doctor = get_doctor_by_id(doctor_id)
    if not doctor:
        abort(404)
    schedules = list_future_schedules_by_doctor(doctor_id)
    return render_template('main/doctor_detail.html', doctor=doctor, schedules=schedules)
