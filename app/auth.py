"""会话与权限控制。

- load_current_user：before_request 钩子，把 session 中的用户从数据库载入 g.current_user
- login_required / role_required：视图装饰器

越权拒绝时写入审计事件（SRS v1.1.0 G10-01：越权请求一律拒绝并记录审计）。
"""

from functools import wraps

from flask import g, redirect, request, session, url_for


def load_current_user():
    g.current_user = None
    user_id = session.get('user_id')
    if user_id:
        from app.models.user import get_user_by_id
        g.current_user = get_user_by_id(user_id)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.current_user is None:
            return redirect(url_for('auth.login'))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.current_user is None:
                return redirect(url_for('auth.login'))
            if g.current_user['role'] not in roles:
                from app.audit import record
                record('forbidden', required_roles=list(roles))
                return '无权访问该页面', 403
            return view(*args, **kwargs)
        return wrapped
    return decorator
