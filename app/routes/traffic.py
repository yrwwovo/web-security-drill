"""F13 学员主动开启的个人流量摘要。

设计要点：
- 只在学员本人主动开始记录后采集，每段最长 5 分钟，只记录本人会话，不跨用户。
- 记录浏览类 GET 请求：首页 / 科室 / 医生 / 站内搜索 / 预约详情 / 报告下载，
  以及命中敏感词的未知路径探测；不记录表单内容和密码字段。
- 每条记录带一个“判定”列：用 F14 同一套规则做标注（SQL 注入、跨站脚本、
  路径穿越、水平越权、敏感路径探测），但这里只是给本人复盘，
  不做拦截、不进告警、不影响请求结果。
- 证据是否显示原文，与 F14 共用 `evidence` 模式（本地靶场 raw，真实数据 masked）。
"""

import csv
import io
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic

from flask import (Blueprint, abort, current_app, g, redirect, render_template,
                   request, session, url_for)

from app.auth import role_required
from app.security import evidence, rules as rule_config

traffic_bp = Blueprint('traffic', __name__, url_prefix='/patient/traffic')
ENDPOINTS = {
    'main.index': '/',
    'main.departments': '/departments',
    'main.doctors': '/doctors',
    'search.index': '/search',
    'patient.appointment_detail': '/patient/appointments',
    'doctor.report_download': '/doctor/report/download',
}
# 路径类探测（未注册路径）也纳入记录，但只记敏感词路径，避免 favicon 之类的噪音
PROBE_PREFIX = '/static/'
RECORD_SECONDS = 300
RETENTION_SECONDS = 900
SESSION_LIMIT = 128
BUCKET_SECONDS = 5


@dataclass(frozen=True)
class Entry:
    started: float
    timestamp: datetime
    route: str
    method: str
    status: int
    duration: float
    detail: str
    rule_id: str = ''
    rule_name: str = ''
    hidden: bool = False

    @property
    def suspicious(self):
        return bool(self.rule_name)


@dataclass
class Recording:
    user_id: int
    started: float
    finished: float | None = None
    entries: deque = field(default_factory=lambda: deque(maxlen=100))

    def end_time(self):
        return self.finished if self.finished is not None else self.started + RECORD_SECONDS



class TrafficStore:
    def __init__(self):
        self.recordings = {}
        self.lock = Lock()

    def prune(self, now):
        for key, recording in tuple(self.recordings.items()):
            if now >= recording.end_time() + RETENTION_SECONDS:
                del self.recordings[key]

    def current(self, key, user_id):
        recording = self.recordings.get(key)
        if recording is not None and recording.user_id == user_id:
            return recording
        return None


def store():
    return current_app.extensions['personal_traffic']


def init_app(app):
    app.extensions['personal_traffic'] = TrafficStore()
    app.register_blueprint(traffic_bp)
    app.before_request(begin_request)
    app.after_request(record_response)


def begin_request():
    if request.method != 'GET':
        return
    user = g.current_user
    key = session.get('traffic_recording')
    if user is None or user['role'] != 'patient' or not key:
        return
    if request.endpoint not in ENDPOINTS:
        # 未注册路径：只有看起来像在找后台/备份/配置时才记，避免 404 噪音
        path = request.path
        scan = rule_config.get_rules().counter('SCAN-001')
        if request.endpoint is not None or path.startswith(PROBE_PREFIX) or scan is None \
                or not scan.path_hits(path):
            return
    traffic = store()
    now = monotonic()
    with traffic.lock:
        recording = traffic.current(key, user['id'])
        if recording is not None and now < recording.end_time():
            g.traffic_request = (key, user['id'], now, datetime.now().astimezone())


def search_detail(endpoint, query, current_rules):
    """只展示短的普通搜索词；raw 模式下保留原始输入用于本地复盘。"""
    if endpoint != 'search.index':
        return '—', False
    query = (query or '').strip()
    if not query:
        return 'q＝（空）', False
    if current_rules.mode == 'raw':
        return 'q＝%s' % evidence.clean(query, current_rules.max_chars), False
    if len(query) > 80 or current_rules.match_search(query) or not all(
            character.isalpha() or character == ' ' for character in query):
        return 'q＝（已隐藏）', True
    return 'q＝%s' % query, False


def _route_label():
    """时间线里显示的具体路径（带资源编号），不是蓝图名。"""
    if request.endpoint == 'patient.appointment_detail':
        number = (request.view_args or {}).get('appointment_id', '')
        return '/patient/appointments/%s' % number
    if request.endpoint is None:
        return evidence.clean(request.path, 60)
    return ENDPOINTS.get(request.endpoint, request.path)


def _entry_detail(current_rules):
    """请求内容摘要 + 是否已隐藏。"""
    if request.endpoint == 'search.index':
        return search_detail(request.endpoint, request.args.get('q', ''), current_rules)
    if request.endpoint == 'doctor.report_download':
        name = request.args.get('file', '')
        if current_rules.mode == 'raw':
            return 'file＝%s' % evidence.clean(name, current_rules.max_chars), False
        return 'file＝（已隐藏）', True
    if request.endpoint == 'patient.appointment_detail':
        foreign = bool(g.get('foreign_resource'))
        if current_rules.mode != 'raw':
            return '预约编号（已隐藏）%s' % (' · 非本人' if foreign else ''), True
        number = (request.view_args or {}).get('appointment_id', '')
        return '预约 #%s%s' % (number, ' · 非本人' if foreign else ''), False
    return evidence.clean(request.path, current_rules.max_chars), False


def _entry_match(current_rules):
    """用同一套规则给这条请求做判定；判定只用于本人复盘，不进告警。"""
    if request.endpoint == 'search.index':
        return current_rules.primary(
            current_rules.match_for('/search', 'q', request.args.get('q', '')))
    if request.endpoint == 'doctor.report_download':
        return current_rules.primary(
            current_rules.match_for('/doctor/report/download', 'file',
                                    request.args.get('file', '')))
    if request.endpoint == 'patient.appointment_detail':
        return current_rules.counter('IDOR-001') if g.get('foreign_resource') else None
    if request.endpoint is None:
        scan = current_rules.counter('SCAN-001')
        if scan is not None and scan.path_hits(request.path):
            return scan
    return None


def record_response(response):
    capture = g.get('traffic_request')
    if capture is None:
        return response
    key, user_id, started, timestamp = capture
    done = monotonic()
    traffic = store()
    current_rules = rule_config.get_rules()
    detail, hidden = _entry_detail(current_rules)
    match = _entry_match(current_rules)
    entry = Entry(
        started=started, timestamp=timestamp, route=_route_label(),
        method=request.method, status=response.status_code,
        duration=round((done - started) * 1000, 1), detail=detail,
        rule_id=match.id if match else '', rule_name=match.name if match else '',
        hidden=hidden,
    )
    with traffic.lock:
        recording = traffic.current(key, user_id)
        if recording is not None and recording.finished is None and done < recording.end_time():
            recording.entries.append(entry)
    return response


def discard_recording():
    """注销或清空登录会话时撤销录制标识。"""
    key = session.pop('traffic_recording', None)
    if key is not None:
        traffic = store()
        with traffic.lock:
            traffic.recordings.pop(key, None)


def _stats(entries):
    total = len(entries)
    durations = [entry.duration for entry in entries]
    return {
        'total': total,
        'suspicious': sum(1 for entry in entries if entry.suspicious),
        'errors': sum(1 for entry in entries if entry.status >= 400),
        'avg': round(sum(durations) / total, 1) if total else 0.0,
        'max': max(durations) if durations else 0.0,
    }


def _buckets(entries, started, raw_mode):
    counter = Counter()
    for entry in entries:
        if entry.hidden and not raw_mode:
            continue
        offset = int((entry.started - started) // BUCKET_SECONDS) * BUCKET_SECONDS
        counter[offset] += 1
    return [
        (seconds, count, '低' if count == 1 else ('中' if count < 4 else '高'))
        for seconds, count in sorted(counter.items())
    ]


def _current_recording(traffic, key, user_id, now):
    recording = traffic.current(key, user_id)
    active = recording is not None and now < recording.end_time()
    return recording, active


@traffic_bp.route('', methods=['GET', 'POST'])
@role_required('patient')
def index():
    traffic = store()
    now = monotonic()
    user_id = g.current_user['id']
    key = session.get('traffic_recording')
    if request.method == 'POST':
        token = session.get('traffic_form_token')
        submitted = request.form.get('token', '')
        if not token or not submitted.isascii() or not compare_digest(token, submitted):
            abort(400)
        action = request.form.get('action')
        if action not in ('start', 'stop'):
            abort(400)
        with traffic.lock:
            traffic.prune(now)
            recording, active = _current_recording(traffic, key, user_id, now)
            if action == 'start' and not active:
                if recording is not None:
                    del traffic.recordings[key]
                if len(traffic.recordings) >= SESSION_LIMIT:
                    abort(503, '录制空间已满，请稍后重试')
                key = token_urlsafe(24)
                traffic.recordings[key] = Recording(user_id=user_id, started=now)
                session['traffic_recording'] = key
            elif action == 'stop' and active:
                recording.finished = now
        return redirect(url_for('traffic.index'), code=303)

    if 'traffic_form_token' not in session:
        session['traffic_form_token'] = token_urlsafe(24)
    current_rules = rule_config.get_rules()
    with traffic.lock:
        traffic.prune(now)
        recording, active = _current_recording(traffic, key, user_id, now)
        entries = sorted(recording.entries, key=lambda item: item.started) if recording is not None else []
    rules_hit = Counter(entry.rule_name for entry in entries if entry.suspicious)
    only = request.args.get('only', '')
    shown = [entry for entry in entries if entry.suspicious] if only == 'suspicious' else entries
    activity = _buckets(entries, recording.started, current_rules.mode == 'raw') if recording else []
    response = current_app.make_response(render_template(
        'patient/traffic.html', active=active, has_recording=recording is not None,
        entries=shown, total_entries=len(entries), stats=_stats(entries),
        routes=Counter(entry.route for entry in entries).most_common(),
        buckets=activity, rules_hit=rules_hit.most_common(), only=only,
        raw_mode=current_rules.mode == 'raw', token=session['traffic_form_token'],
    ))
    response.headers['Cache-Control'] = 'no-store'
    return response


def _csv_safe(value):
    """防 CSV 公式注入：以 = + - @ 开头的单元格加前缀。"""
    text = str(value)
    if text[:1] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + text
    return text


@traffic_bp.get('/export.csv')
@role_required('patient')
def export_csv():
    traffic = store()
    now = monotonic()
    user_id = g.current_user['id']
    with traffic.lock:
        traffic.prune(now)
        recording = traffic.current(session.get('traffic_recording'), user_id)
        entries = sorted(recording.entries, key=lambda item: item.started) if recording is not None else []
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(['时间', '方法', '请求路径', '请求内容', '状态码', '耗时(ms)', '判定'])
    for entry in entries:
        writer.writerow([
            entry.timestamp.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3],
            _csv_safe(entry.method), _csv_safe(entry.route), _csv_safe(entry.detail),
            entry.status, entry.duration, _csv_safe(entry.rule_name or '正常'),
        ])
    response = current_app.make_response('\ufeff' + buffer.getvalue())
    response.headers['Content-Type'] = 'text/csv; charset=utf-8'
    response.headers['Content-Disposition'] = 'attachment; filename=traffic.csv'
    response.headers['Cache-Control'] = 'no-store'
    return response
