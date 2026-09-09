"""账户恢复 / 找回密码（Q05 场景）。

正常流程：输入账号 → 预留手机尾号验证身份 → 重置"刚验证过的账号"。

Q05 指定缺陷：重置步骤的目标身份直接信任表单中的 username，
未与已验证身份（session）可靠绑定。

硬边界（不可逾越）：
- admin 账号不允许在线重置
- 非指定 Challenge 医生（doctor15 除外）不允许在线重置
- 患者账号仅可重置与已验证身份一致的账号
"""

from flask import (Blueprint, flash, redirect, render_template, request,
                   session, url_for)

from app.models.user import get_user_by_username, set_user_password

recovery_bp = Blueprint('recovery', __name__)

# Q05 指定可被接管的 Challenge 医生账号
CHALLENGE_DOCTOR_USERNAME = 'doctor15'


@recovery_bp.route('/recovery', methods=['GET', 'POST'])
def start():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        phone_last4 = request.form.get('phone_last4', '').strip()
        user = get_user_by_username(username)
        if not user or not user.get('phone') or not user['phone'].endswith(phone_last4):
            flash('身份验证失败：账号或预留手机尾号不匹配', 'error')
        else:
            session['recovery_verified_username'] = username
            flash('身份验证通过，请设置新密码', 'success')
            return redirect(url_for('recovery.reset'))
    return render_template('recovery/start.html')


@recovery_bp.route('/recovery/reset', methods=['GET', 'POST'])
def reset():
    verified = session.get('recovery_verified_username')
    if not verified:
        flash('请先完成身份验证', 'error')
        return redirect(url_for('recovery.start'))

    if request.method == 'POST':
        # Q05 指定缺陷：重置目标身份直接信任表单字段，未与已验证身份绑定
        target_username = request.form.get('username', '').strip()
        new_password = request.form.get('password', '')
        confirm = request.form.get('confirm', '')

        if len(new_password) < 6:
            flash('新密码长度至少 6 位', 'error')
        elif new_password != confirm:
            flash('两次输入的密码不一致', 'error')
        else:
            target = get_user_by_username(target_username)
            if not target:
                flash('目标账号不存在', 'error')
            elif (target['role'] == 'admin'
                  or (target['role'] == 'doctor'
                      and target['username'] != CHALLENGE_DOCTOR_USERNAME)):
                flash('该账号不支持在线密码重置，请联系管理员', 'error')
            elif target['role'] != 'doctor' and target_username != verified:
                flash('身份验证未通过，仅可重置已验证的账号', 'error')
            else:
                set_user_password(target['id'], new_password)
                session.pop('recovery_verified_username', None)
                flash('密码已重置，请使用新密码登录', 'success')
                return redirect(url_for('auth.login'))

    return render_template('recovery/reset.html', verified=verified)
