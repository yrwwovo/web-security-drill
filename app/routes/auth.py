"""注册 / 登录 / 登出。

SRS v1.1.0 G10-01：注册接口只创建患者角色；请求中携带的角色字段一律忽略，
并写入审计事件 role_field_ignored。
"""

import re

from flask import (Blueprint, flash, g, redirect, render_template, request,
                   session, url_for)

from app.audit import record
from app.models.user import create_user, get_user_by_username, verify_user

auth_bp = Blueprint('auth', __name__)

USERNAME_RE = re.compile(r'^[A-Za-z0-9_]{3,20}$')


def _clear_session_keep_player():
    """清空登录会话，但保留红队玩家稳定身份（challenge_player_id）。

    玩家在攻击链中切换账号（patient → doctor）时，
    Challenge 进度必须保持连续，不能因 session.clear() 丢失。
    """
    from app.routes.traffic import discard_recording
    discard_recording()
    player_id = session.get('challenge_player_id')
    session.clear()
    if player_id:
        session['challenge_player_id'] = player_id


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if g.current_user:
        return redirect(url_for('main.index'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm', '')
        name = request.form.get('name', '').strip()
        gender = request.form.get('gender', '')
        phone = request.form.get('phone', '').strip() or None
        email = request.form.get('email', '').strip() or None
        # G10-01：角色字段一律忽略；但只要携带了非 patient 的取值就留痕
        claimed_role = (request.form.get('role') or '').strip().lower()

        if not USERNAME_RE.fullmatch(username):
            flash('用户名需为 3-20 位字母、数字或下划线', 'error')
        elif len(password) < 6:
            flash('密码长度至少 6 位', 'error')
        elif password != confirm:
            flash('两次输入的密码不一致', 'error')
        elif not name:
            flash('请填写姓名', 'error')
        elif gender not in ('male', 'female'):
            flash('请选择性别', 'error')
        elif get_user_by_username(username):
            flash('用户名已存在', 'error')
        else:
            user_id, _ = create_user(username, password, role='patient', name=name,
                                     gender=gender, phone=phone, email=email)
            if claimed_role and claimed_role != 'patient':
                record('role_field_ignored', claimed_role=claimed_role,
                       created_user_id=user_id, created_role='patient')
            flash('注册成功，请登录', 'success')
            return redirect(url_for('auth.login'))

    return render_template('auth/register.html')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if g.current_user:
        return redirect(url_for('main.index'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = verify_user(username, password)
        if user:
            _clear_session_keep_player()
            session['user_id'] = user['id']
            flash('登录成功，欢迎 %s' % user['name'], 'success')
            if user['role'] == 'patient':
                return redirect(url_for('patient.profile'))
            if user['role'] == 'doctor':
                return redirect(url_for('doctor.dashboard'))
            return redirect(url_for('main.index'))
        g.failed_login_observed = True
        flash('用户名或密码错误', 'error')

    return render_template('auth/login.html')


@auth_bp.route('/logout')
def logout():
    _clear_session_keep_player()
    flash('已退出登录', 'success')
    return redirect(url_for('main.index'))
