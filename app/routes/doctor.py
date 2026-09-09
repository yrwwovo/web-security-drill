"""医生功能：工作台、排班、患者预约、标记完成、历史检查报告下载。"""

import os

from flask import (Blueprint, abort, current_app, flash, g, redirect,
                   render_template, request, send_file, url_for)

from app.auth import login_required, role_required
from app.challenges.q06_archive import list_reports
from app.models.appointment import (complete_appointment,
                                    list_appointments_by_doctor)
from app.models.doctor import get_doctor_by_user_id, get_doctor_profile
from app.models.schedule import list_future_schedules_by_doctor

doctor_bp = Blueprint('doctor', __name__, url_prefix='/doctor')


def _doctor_id():
    doctor = get_doctor_by_user_id(g.current_user['id'])
    return doctor['id'] if doctor else None


@doctor_bp.route('/dashboard')
@login_required
@role_required('doctor')
def dashboard():
    return render_template('doctor/dashboard.html',
                           info=get_doctor_profile(g.current_user['id']),
                           reports=list_reports())


@doctor_bp.route('/report/download')
@login_required
@role_required('doctor')
def report_download():
    """历史检查报告下载。

    Q06 指定缺陷：仅对 '../' 做一次弱清理（可被单层 ../internal/ 利用，
    访问到本不应开放的 internal/ 子目录）。

    沙箱硬边界：最终路径经 normpath 解析后必须仍在归档目录内，
    任何逃逸到真实系统文件（源码 / .env / /etc 等）的尝试均被阻止。
    """
    filename = request.args.get('file', '')
    # 弱清理（缺陷）：只移除第一次出现的 '../'
    filename = filename.replace('../', '', 1)
    base = os.path.abspath(current_app.config['CHALLENGE_ARCHIVE_DIR'])
    target = os.path.normpath(os.path.join(base, filename))
    if not target.startswith(base + os.sep) or not os.path.isfile(target):
        abort(404)
    return send_file(target, as_attachment=True,
                     download_name=os.path.basename(target))


@doctor_bp.route('/schedule')
@login_required
@role_required('doctor')
def schedule():
    doctor_id = _doctor_id()
    schedules = list_future_schedules_by_doctor(doctor_id) if doctor_id else []
    return render_template('doctor/schedule.html', schedules=schedules)


@doctor_bp.route('/appointments')
@login_required
@role_required('doctor')
def appointments():
    doctor_id = _doctor_id()
    appts = list_appointments_by_doctor(doctor_id) if doctor_id else []
    return render_template('doctor/appointments.html', appointments=appts)


@doctor_bp.route('/appointments/<int:appointment_id>/complete', methods=['POST'])
@login_required
@role_required('doctor')
def complete(appointment_id):
    try:
        complete_appointment(appointment_id, _doctor_id())
        flash('已标记就诊完成', 'success')
    except ValueError as exc:
        flash(str(exc), 'error')
    return redirect(url_for('doctor.appointments'))
