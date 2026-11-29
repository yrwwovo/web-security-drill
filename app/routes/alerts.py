"""F14 应用层旁路告警，只保留管理员可见的信号摘要。"""
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from hmac import digest
import re
from threading import Lock
from time import monotonic

from flask import Blueprint, current_app, g, render_template, request

from app.auth import role_required


alerts_bp = Blueprint('alerts', __name__, url_prefix='/system-admin/alerts')
SQL_SIGNAL = re.compile(r'\bunion\s+(?:all\s+)?select\b', re.IGNORECASE)
WINDOW_SECONDS = 60
FAILURE_LIMIT = 5
SOURCE_LIMIT = 512


@dataclass(frozen=True)
class Alert:
    time: str
    category: str
    endpoint: str
    explanation: str
    evidence: str
    request_times: tuple[str, ...] = ()


def timestamp():
    return datetime.now().astimezone().strftime('%H:%M:%S.%f')[:-3]


class Detector:
    def __init__(self):
        self.alerts = deque(maxlen=100)
        self.failures = OrderedDict()
        self.lock = Lock()

    def emit(self, category, endpoint, explanation, evidence, request_times=()):
        self.alerts.append(Alert(timestamp(), category, endpoint, explanation,
                                 evidence, request_times))

    def search(self, query):
        if SQL_SIGNAL.search(query[:512]):
            with self.lock:
                self.emit('疑似 SQL 注入', '/search', '搜索输入命中 SQL 关键字组合',
                          f'GET 查询字段 q，共 {len(query)} 字符，原文已隐藏',
                          (timestamp(),))

    def failed_login(self, group):
        now = monotonic()
        with self.lock:
            while self.failures and now - next(iter(self.failures.values()))[0] >= WINDOW_SECONDS:
                self.failures.popitem(last=False)
            if group not in self.failures and len(self.failures) >= SOURCE_LIMIT:
                self.failures.popitem(last=False)
            _, times = self.failures.setdefault(group, (now, []))
            if len(times) < FAILURE_LIMIT:
                times.append(timestamp())
                if len(times) == FAILURE_LIMIT:
                    self.emit('疑似密码爆破', '/login', '同一来源和账号的短时多次登录失败达到阈值',
                              f'POST 表单字段 username / password，{len(times)} 次失败，字段值已隐藏',
                              tuple(times))

    def recent(self):
        with self.lock:
            return tuple(reversed(self.alerts))


def init_app(app):
    app.extensions['defensive_alerts'] = Detector()
    app.register_blueprint(alerts_bp)
    app.after_request(observe_response)


def observe_response(response):
    """业务已生成响应，检测异常时直接返回原响应。"""
    try:
        detector = current_app.extensions['defensive_alerts']
        if request.method == 'GET' and request.endpoint == 'search.index':
            detector.search(request.args.get('q', ''))
        elif g.get('failed_login_observed'):
            username = request.form.get('username', '').strip().casefold()[:128]
            source = request.remote_addr or ''
            secret = current_app.secret_key
            key = secret.encode() if isinstance(secret, str) else secret
            group = digest(key, f'{source}\0{username}'.encode(), sha256)
            detector.failed_login(group)
    except Exception:
        current_app.logger.warning('F14 告警观测处理失败')
    return response


@alerts_bp.get('')
@role_required('admin')
def index():
    response = current_app.make_response(render_template(
        'admin/alerts.html', alerts=current_app.extensions['defensive_alerts'].recent(),
        samples=request.args.get('view') == 'sample',
    ))
    response.headers['Cache-Control'] = 'no-store'
    return response
