"""患者功能：个人资料、预约（查看 / 创建 / 取消）。

SRS v1.1.0 UC-03：创建预约支持幂等（重复提交返回已存在预约）；
过期排班由数据访问层拒绝，视图统一转为 flash 提示。
"""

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

IDEMPOTENT_BOOK_MESSAGE = '该时段您已预约，已为您保留原预约（无需重复提交）'


@patient_bp.route('/profile', methods=['GET'])
@login_required
@role_required('patient')
def profile():
    """个人资料查看页：只读展示，不出现可编辑表单。"""
    return render_template('patient/profile.html')


@patient_bp.route('/profile/edit', methods=['GET', 'POST'])
@login_required
@role_required('patient')
def profile_edit():
    """个人资料编辑页：独立的编辑表单，保存后回查看页。"""
    if request.method == 'POST':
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
            flash('资料修改成功', 'success')
            return redirect(url_for('patient.profile'))

    return render_template('patient/profile_edit.html')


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
    旁路观测：访问到不属于本人的记录时打一个标记，供 F14 统计越权遍历，
    这里只做记录，不改变本路由的既有行为（缺陷仍然保留）。
    """
    appt = get_appointment_detail(appointment_id)
    if not appt:
        abort(404)
    mine = {row['id'] for row in list_appointments_by_patient(g.current_user['id'])}
    if appt['id'] not in mine:
        g.foreign_resource = appointment_id
    return render_template('patient/appointment_detail.html', appt=appt)


@patient_bp.route('/history')
@login_required
@role_required('patient')
def history():
    """历史预约归档查询（Q04 场景页面）。

    正常业务边界：只查询当前患者自己的记录，页面仅显示
    医生 / 就诊日期 / 状态三个字段；初始状态不执行任何查询。
    doctor_name 为指定缺陷参数（详见 app/challenges/q04_search.py）。
    """
    doctor_name = request.args.get('doctor_name', '').strip() or None

    rows = []
    error = None
    searched = doctor_name is not None
    if searched:
        try:
            rows = search_records(doctor_name, g.current_user['name'])
        except Exception:
            error = '查询失败，请检查输入条件'

    return render_template('patient/history.html', rows=rows, error=error,
                           doctor_name=doctor_name or '', searched=searched)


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
            _appointment_id, created = create_appointment(
                g.current_user['id'], schedule_id, note)
            if created:
                flash('预约成功', 'success')
            else:
                # UC-03 异常流 a：重复提交按幂等处理，返回已存在的预约
                flash(IDEMPOTENT_BOOK_MESSAGE, 'success')
            return redirect(url_for('patient.appointments'))
        except ValueError as exc:
            flash(str(exc), 'error')
        except pymysql.err.IntegrityError:
            # 唯一约束兜底：并发下的重复提交同样按幂等处理
            flash(IDEMPOTENT_BOOK_MESSAGE, 'success')
            return redirect(url_for('patient.appointments'))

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
