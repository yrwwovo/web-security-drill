"""管理员后台：用户 / 医生 / 科室 / 排班 / 预约管理（基本 CRUD）。"""

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, url_for)

from app.auth import login_required, role_required
from app.db import query_one
from app.models.appointment import (delete_appointment,
                                    list_all_appointments)
from app.models.department import (create_department, delete_department,
                                   get_department_by_id, list_departments,
                                   update_department)
from app.models.doctor import (create_doctor, delete_doctor, get_doctor_by_id,
                               list_doctors, update_doctor)
from app.models.schedule import (create_schedule, delete_schedule,
                                 list_all_schedules)
from app.models.user import (create_user, delete_user, get_user_by_id,
                             list_users, list_users_by_role, update_user)

admin_bp = Blueprint('admin', __name__, url_prefix='/system-admin')

ROLE_LABELS = {'patient': '患者', 'doctor': '医生', 'admin': '管理员'}


def _require_int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------- 仪表盘

@admin_bp.route('/dashboard')
@login_required
@role_required('admin')
def dashboard():
    counts = {
        'users': query_one('SELECT COUNT(*) AS c FROM users')['c'],
        'doctors': query_one('SELECT COUNT(*) AS c FROM doctors')['c'],
        'departments': query_one('SELECT COUNT(*) AS c FROM departments')['c'],
        'schedules': query_one('SELECT COUNT(*) AS c FROM schedules')['c'],
        'appointments': query_one('SELECT COUNT(*) AS c FROM appointments')['c'],
        'challenges': query_one('SELECT COUNT(*) AS c FROM challenges')['c'],
    }
    return render_template('admin/dashboard.html', counts=counts)


# ------------------------------------------------------------- 用户管理

@admin_bp.route('/users')
@login_required
@role_required('admin')
def users():
    return render_template('admin/users.html', users=list_users(),
                           role_labels=ROLE_LABELS)


@admin_bp.route('/users/create', methods=['POST'])
@login_required
@role_required('admin')
def user_create():
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    role = request.form.get('role', 'patient')
    name = request.form.get('name', '').strip()
    gender = request.form.get('gender', '') or None
    phone = request.form.get('phone', '').strip() or None
    email = request.form.get('email', '').strip() or None

    if not username or len(password) < 6 or not name:
        flash('请填写用户名、密码（至少 6 位）和姓名', 'error')
    elif role not in ROLE_LABELS:
        flash('无效的角色', 'error')
    elif gender not in ('male', 'female'):
        flash('请选择性别', 'error')
    else:
        try:
            create_user(username, password, role=role, name=name,
                        gender=gender, phone=phone, email=email)
            flash('用户已创建', 'success')
        except Exception:
            flash('用户名已存在', 'error')
    return redirect(url_for('admin.users'))


@admin_bp.route('/users/<int:user_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def user_edit(user_id):
    user = get_user_by_id(user_id)
    if not user:
        abort(404)

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        gender = request.form.get('gender', '') or None
        phone = request.form.get('phone', '').strip() or None
        email = request.form.get('email', '').strip() or None
        if not name or gender not in ('male', 'female'):
            flash('姓名或性别无效', 'error')
        else:
            update_user(user_id, name, gender, phone, email)
            flash('用户已更新', 'success')
            return redirect(url_for('admin.users'))

    return render_template('admin/user_form.html', user=user)


@admin_bp.route('/users/<int:user_id>/delete', methods=['POST'])
@login_required
@role_required('admin')
def user_delete(user_id):
    if user_id == g.current_user['id']:
        flash('不能删除当前登录的管理员账号', 'error')
    else:
        try:
            delete_user(user_id)
            flash('用户已删除', 'success')
        except ValueError as exc:
            flash(str(exc), 'error')
    return redirect(url_for('admin.users'))


# ------------------------------------------------------------- 科室管理

@admin_bp.route('/departments')
@login_required
@role_required('admin')
def departments():
    return render_template('admin/departments.html', departments=list_departments())


@admin_bp.route('/departments/create', methods=['POST'])
@login_required
@role_required('admin')
def department_create():
    name = request.form.get('name', '').strip()
    description = request.form.get('description', '').strip() or None
    if not name:
        flash('请填写科室名称', 'error')
    else:
        try:
            create_department(name, description)
            flash('科室已创建', 'success')
        except Exception:
            flash('科室名称已存在', 'error')
    return redirect(url_for('admin.departments'))


@admin_bp.route('/departments/<int:department_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def department_edit(department_id):
    department = get_department_by_id(department_id)
    if not department:
        abort(404)

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip() or None
        if not name:
            flash('请填写科室名称', 'error')
        else:
            try:
                update_department(department_id, name, description)
                flash('科室已更新', 'success')
                return redirect(url_for('admin.departments'))
            except Exception:
                flash('科室名称已存在', 'error')

    return render_template('admin/department_form.html', department=department)


@admin_bp.route('/departments/<int:department_id>/delete', methods=['POST'])
@login_required
@role_required('admin')
def department_delete(department_id):
    try:
        delete_department(department_id)
        flash('科室已删除', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('admin.departments'))


# ------------------------------------------------------------- 医生管理

@admin_bp.route('/doctors')
@login_required
@role_required('admin')
def doctors():
    return render_template('admin/doctors.html', doctors=list_doctors())


@admin_bp.route('/doctors/create', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def doctor_create():
    if request.method == 'POST':
        user_id = _require_int(request.form.get('user_id'))
        department_id = _require_int(request.form.get('department_id'))
        title = request.form.get('title', '').strip()
        bio = request.form.get('bio', '').strip() or None
        if not user_id or not department_id or not title:
            flash('请选择关联账号、科室并填写职称', 'error')
        else:
            try:
                create_doctor(user_id, department_id, title, bio)
                flash('医生已创建', 'success')
                return redirect(url_for('admin.doctors'))
            except Exception:
                flash('该账号已关联医生档案', 'error')

    return render_template('admin/doctor_form.html',
                           doctor=None,
                           doctor_users=list_users_by_role('doctor'),
                           departments=list_departments())


@admin_bp.route('/doctors/<int:doctor_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def doctor_edit(doctor_id):
    doctor = get_doctor_by_id(doctor_id)
    if not doctor:
        abort(404)

    if request.method == 'POST':
        department_id = _require_int(request.form.get('department_id'))
        title = request.form.get('title', '').strip()
        bio = request.form.get('bio', '').strip() or None
        if not department_id or not title:
            flash('请选择科室并填写职称', 'error')
        else:
            update_doctor(doctor_id, department_id, title, bio)
            flash('医生信息已更新', 'success')
            return redirect(url_for('admin.doctors'))

    return render_template('admin/doctor_form.html',
                           doctor=doctor,
                           doctor_users=[],
                           departments=list_departments())


@admin_bp.route('/doctors/<int:doctor_id>/delete', methods=['POST'])
@login_required
@role_required('admin')
def doctor_delete(doctor_id):
    delete_doctor(doctor_id)
    flash('医生已删除（其排班与预约一并删除）', 'success')
    return redirect(url_for('admin.doctors'))


# ------------------------------------------------------------- 排班管理

@admin_bp.route('/schedules')
@login_required
@role_required('admin')
def schedules():
    return render_template('admin/schedules.html',
                           schedules=list_all_schedules(),
                           doctor_options=list_doctors())


@admin_bp.route('/schedules/create', methods=['POST'])
@login_required
@role_required('admin')
def schedule_create():
    doctor_id = _require_int(request.form.get('doctor_id'))
    work_date = request.form.get('work_date', '').strip()
    time_slot = request.form.get('time_slot', '')
    quota = _require_int(request.form.get('quota'), 0)

    if not doctor_id or not work_date or time_slot not in ('morning', 'afternoon'):
        flash('请填写完整排班信息', 'error')
    elif not quota or quota <= 0:
        flash('号源数量必须为正整数', 'error')
    else:
        try:
            create_schedule(doctor_id, work_date, time_slot, quota)
            flash('排班已创建', 'success')
        except Exception:
            flash('该医生当天同时段已有排班', 'error')
    return redirect(url_for('admin.schedules'))


@admin_bp.route('/schedules/<int:schedule_id>/delete', methods=['POST'])
@login_required
@role_required('admin')
def schedule_delete(schedule_id):
    delete_schedule(schedule_id)
    flash('排班已删除（关联预约一并删除）', 'success')
    return redirect(url_for('admin.schedules'))


# ------------------------------------------------------------- 预约管理

@admin_bp.route('/appointments')
@login_required
@role_required('admin')
def appointments():
    return render_template('admin/appointments.html',
                           appointments=list_all_appointments())


@admin_bp.route('/appointments/<int:appointment_id>/delete', methods=['POST'])
@login_required
@role_required('admin')
def appointment_delete(appointment_id):
    try:
        delete_appointment(appointment_id)
        flash('预约已删除', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('admin.appointments'))
