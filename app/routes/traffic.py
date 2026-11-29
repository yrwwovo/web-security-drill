"""学员主动开启的个人流量摘要。"""
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic

from flask import Blueprint, abort, current_app, g, redirect, render_template, request, session, url_for

from app.auth import role_required
from app.routes.alerts import SQL_SIGNAL


traffic_bp = Blueprint('traffic', __name__, url_prefix='/patient/traffic')
ENDPOINTS = {
    'main.index': '/',
    'main.departments': '/departments',
    'main.doctors': '/doctors',
    'search.index': '/search',
}
RECORD_SECONDS = 300
RETENTION_SECONDS = 900
SESSION_LIMIT = 128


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
    if request.method != 'GET' or request.endpoint not in ENDPOINTS:
        return
    user = g.current_user
    key = session.get('traffic_recording')
    if user is None or user['role'] != 'patient' or not key:
        return
    traffic = store()
    now = monotonic()
    with traffic.lock:
        recording = traffic.current(key, user['id'])
        if recording is not None and now < recording.end_time():
            g.traffic_request = (key, user['id'], now, datetime.now().astimezone())


def search_detail():
    """录制只展示短的普通搜索词，不保存原始异常输入。"""
    if request.endpoint != 'search.index':
        return '—'
    query = request.args.get('q', '').strip()
    if not query:
        return 'q＝（空）'
    if len(query) > 80 or SQL_SIGNAL.search(query) or not all(
            character.isalpha() or character == ' ' for character in query):
        return 'q＝（已隐藏）'
    return f'q＝{query}'


def record_response(response):
    capture = g.get('traffic_request')
    if capture is None:
        return response
    key, user_id, started, timestamp = capture
    done = monotonic()
    traffic = store()
    with traffic.lock:
        recording = traffic.current(key, user_id)
        if recording is not None and recording.finished is None and done < recording.end_time():
            recording.entries.append((
                started, timestamp, ENDPOINTS[request.endpoint],
                response.status_code, round((done - started) * 1000, 1), search_detail(),
            ))
    return response


def discard_recording():
    """注销或清空登录会话时撤销录制标识。"""
    key = session.pop('traffic_recording', None)
    if key is not None:
        traffic = store()
        with traffic.lock:
            traffic.recordings.pop(key, None)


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
            recording = traffic.current(key, user_id)
            active = recording is not None and now < recording.end_time()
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
    with traffic.lock:
        traffic.prune(now)
        recording = traffic.current(key, user_id)
        active = recording is not None and now < recording.end_time()
        entries = sorted(recording.entries) if recording is not None else []
    routes = Counter(entry[2] for entry in entries)
    buckets = Counter(
        int((entry[0] - recording.started) // 5) * 5
        for entry in entries if entry[5] != 'q＝（已隐藏）'
    )
    activity = [
        (seconds, count, '低' if count == 1 else ('中' if count < 4 else '高'))
        for seconds, count in sorted(buckets.items())
    ]
    response = current_app.make_response(render_template(
        'patient/traffic.html', active=active, has_recording=recording is not None,
        entries=entries, routes=routes.most_common(), buckets=activity,
        token=session['traffic_form_token'],
    ))
    response.headers['Cache-Control'] = 'no-store'
    return response
