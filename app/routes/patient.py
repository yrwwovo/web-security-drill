"""患者功能：个人资料、预约（查看 / 创建 / 取消）。"""

import pymysql
from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, url_for)

from app.auth import login_required, role_required
from app.challenges.q04_search import search_records
from app.models.appointment import (cancel_appointment, create_appointment,
                                    get_appointment_detail,
                                    list_appointments_by_patient)
from app.models.schedule import get_schedule_detail
from app.models.user import update_user

patient_bp = Blueprint('patient', __name__, url_prefix='/patient')


@patient_bp.route('/profile', methods=['GET'])
@login_required
@role_required('patient')
def profile():
    return render_template('patient/profile.html')


@patient_bp.route('/profile', methods=['POST'])
@login_required
@role_required('patient')
def profile_edit():
    name = request.form.get('name', '').strip()
    gender = request.form.get('gender', '')
    phone = request.form.get('phone', '').strip() or None
    email = request.form.get('email', '').strip() or None

    if not name:
        flash('姓名不能为空', 'error')
    elif gender not in ('male', 'female'):
        flash('请选择性别', 'error')
    else:
        update_user(g.current_user['id'], name, gender, phone, email)
        flash('个人资料已更新', 'success')
    return redirect(url_for('patient.profile'))


@patient_bp.route('/appointments')
@login_required
@role_required('patient')
def appointments():
    return render_template('patient/appointments.html',
                           appointments=list_appointments_by_patient(g.current_user['id']))


@patient_bp.route('/appointments/<int:appointment_id>')
@login_required
@role_required('patient')
def appointment_detail(appointment_id):
    """预约详情。

    Q03 指定缺陷：只校验登录角色，不校验预约归属（只读水平越权）。
    """
    appt = get_appointment_detail(appointment_id)
    if not appt:
        abort(404)
    return render_template('patient/appointment_detail.html', appt=appt)


@patient_bp.route('/history')
@login_required
@role_required('patient')
def history():
    """历史预约归档查询（Q04 场景页面）。

    数据来自隔离只读数据域；其中 doctor_name 为指定缺陷参数。
    """
    doctor_name = request.args.get('doctor_name', '').strip() or None
    visit_date = request.args.get('visit_date', '').strip() or None
    status = request.args.get('status', '').strip() or None

    rows = []
    error = None
    try:
        rows = search_records(doctor_name, visit_date, status)
    except Exception:
        error = '查询失败，请检查输入条件'

    return render_template('patient/history.html', rows=rows, error=error,
                           doctor_name=doctor_name or '',
                           visit_date=visit_date or '',
                           status=status or '')


@patient_bp.route('/book/<int:schedule_id>', methods=['GET', 'POST'])
@login_required
@role_required('patient')
def book(schedule_id):
    schedule = get_schedule_detail(schedule_id)
    if not schedule:
        abort(404)

    if request.method == 'POST':
        note = request.form.get('note', '').strip() or None
        try:
            create_appointment(g.current_user['id'], schedule_id, note)
            flash('预约成功', 'success')
            return redirect(url_for('patient.appointments'))
        except ValueError as exc:
            flash(str(exc), 'error')
        except pymysql.err.IntegrityError:
            flash('您已预约过该时段', 'error')

    return render_template('patient/book.html', schedule=schedule)


@patient_bp.route('/appointments/<int:appointment_id>/cancel', methods=['POST'])
@login_required
@role_required('patient')
def cancel(appointment_id):
    try:
        cancel_appointment(appointment_id, g.current_user['id'])
        flash('预约已取消', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('patient.appointments'))
