"""Legacy 旧版管理门户（Q02 模拟页面）。

与真实系统管理后台（/system-admin）完全无关：不使用 Flask session、
不连接业务数据库、不提供任何真实管理能力。旧系统"错误信任客户端身份状态"：
Cookie legacy_role = base64(role)，无完整性校验（Challenge 模拟缺陷）。
"""

import base64

from flask import (Blueprint, abort, make_response, redirect,
                   render_template, request, url_for)

legacy_bp = Blueprint('legacy', __name__, url_prefix='/old_-adm1n')

LEGACY_ROLE_COOKIE = 'legacy_role'


def _legacy_role():
    """读取旧系统身份 Cookie（base64 编码，无完整性校验——模拟缺陷）。"""
    raw = request.cookies.get(LEGACY_ROLE_COOKIE, '')
    try:
        role = base64.b64decode(raw).decode('utf-8')
    except Exception:
        return 'guest'
    return role if role in ('guest', 'admin') else 'guest'


@legacy_bp.route('/')
def index():
    if _legacy_role() == 'admin':
        return render_template('legacy/dashboard.html')
    return render_template('legacy/login.html')


@legacy_bp.route('/login', methods=['POST'])
def login():
    """旧系统登录：不校验任何真实凭证（系统已废弃），
    只把"guest"身份写入客户端 Cookie，无服务端完整性保护。
    页面始终提示普通登录失败信息，不暴露身份/Cookie 机制。"""
    resp = make_response(redirect(url_for('legacy.index', status='failed')))
    resp.set_cookie(LEGACY_ROLE_COOKIE,
                    base64.b64encode(b'guest').decode('ascii'))
    return resp
