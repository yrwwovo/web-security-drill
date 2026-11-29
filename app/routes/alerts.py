"""F14 应用层旁路告警：规则外置 + 同源去重 + 证据模式可切换。

边界（与项目计划一致）：
- 只检测、不拦截。检测在 after_request 里执行，响应已经生成，异常也不会改变结果。
- 只保留管理员可见的摘要；证据是否展示原文由 evidence 模式决定。
- 告警存内存（进程内 deque），随重启清空，不写库、不影响预约业务。
"""

from collections import OrderedDict, Counter, deque
from dataclasses import dataclass, field
from datetime import datetime
from hashlib import sha256
from hmac import digest
from threading import RLock
from time import monotonic

from flask import Blueprint, current_app, g, render_template, request

from app.auth import role_required
from app.security import evidence, rules as rule_config

alerts_bp = Blueprint('alerts', __name__, url_prefix='/system-admin/alerts')

REQUEST_TIMES_LIMIT = 50


@dataclass
class Alert:
    """一条聚合后的告警。同一来源 + 同一规则 + 同一入口在窗口内只留一条。"""

    first_time: str
    last_time: str
    category: str
    rule_id: str
    rule_name: str
    severity: str
    endpoint: str
    explanation: str
    evidence: str
    request_times: list = field(default_factory=list)
    hits: int = 1
    last_seen: float = 0.0


def timestamp():
    return datetime.now().astimezone().strftime('%H:%M:%S.%f')[:-3]


def stamp():
    return datetime.now().astimezone().strftime('%m-%d %H:%M:%S')


def _source_key(source):
    """来源只以散列参与去重，不以明文出现在页面上（raw 模式除外，由证据函数决定）。"""
    return sha256(str(source or '-').encode('utf-8')).hexdigest()[:16]


class Detector:
    def __init__(self, rules=None):
        self.rules = rules or rule_config.get_rules()
        self.alerts = deque(maxlen=self.rules.alert_capacity)
        self.index = {}
        self.counters = OrderedDict()
        self.lock = RLock()

    # ---------- 告警写入 ----------
    def emit(self, rule, explanation, evidence_text, source='', count=None, times=None):
        """写入或合并一条告警。

        times 用于计数型规则：窗口内被计入的请求时间，首次生成告警时作为明细；
        之后的累计只更新次数与证据，不重复追加时间，避免明细被后续请求稀释。
        """
        now = monotonic()
        now_stamp = timestamp()
        key = (rule.id, _source_key(source), rule.endpoint)
        with self.lock:
            alert = self.index.get(key)
            if alert is not None and now - alert.last_seen <= self.rules.dedup_seconds:
                # count 显式给出时（如爆破次数）直接覆盖，否则累加命中次数
                alert.hits = count if count is not None else alert.hits + 1
                alert.last_time = now_stamp
                alert.last_seen = now
                alert.evidence = evidence_text
                if times is None:
                    if len(alert.request_times) >= REQUEST_TIMES_LIMIT:
                        alert.request_times.pop(0)
                    alert.request_times.append(now_stamp)
                return alert

            if self.alerts.maxlen and len(self.alerts) == self.alerts.maxlen:
                self._forget(self.alerts[0])
            alert = Alert(
                first_time=now_stamp, last_time=now_stamp, category=rule.category,
                rule_id=rule.id, rule_name=rule.name, severity=rule.severity,
                endpoint=rule.endpoint, explanation=explanation, evidence=evidence_text,
                request_times=list(times) if times else [now_stamp], last_seen=now,
                hits=count if count is not None else 1,
            )
            self.alerts.append(alert)
            self.index[key] = alert
            return alert

    def _forget(self, alert):
        for key, value in tuple(self.index.items()):
            if value is alert:
                del self.index[key]

    def _tally(self, rule, source, marker, bucket=None):
        """滑动窗口计数：返回 (窗口内总次数, 窗口内不同标记数, 明细时间)。

        一个 (规则, 桶) 一个计数器，桶默认按来源区分；
        口令爆破这类规则按“来源 + 账号”的摘要另开桶，避免不同账号互相累加。
        marker 是账号名、资源编号、路径这类区分维度。
        """
        now = monotonic()
        key = (rule.id, bucket or _source_key(source))
        with self.lock:
            bucket = self.counters.get(key)
            if bucket is None:
                if len(self.counters) >= self.rules.source_capacity:
                    self.counters.popitem(last=False)
                bucket = OrderedDict()
                self.counters[key] = bucket
            marks = bucket.setdefault(str(marker or '-'), deque())
            marks.append((now, timestamp()))
            while marks and now - marks[0][0] >= rule.window:
                marks.popleft()
            for name in [name for name, times in bucket.items() if not times]:
                del bucket[name]
            total = sum(len(times) for times in bucket.values())
            detail = [stamp for times in bucket.values() for _, stamp in times]
            return total, len(bucket), detail

    def counted(self, rule_id, source='', marker='-', sample=None):
        """跑一条计数规则；到阈值才生成（或累加）告警。"""
        rule = self.rules.counter(rule_id)
        if rule is None:
            return None
        total, distinct, detail = self._tally(rule, source, marker)
        if rule.kind in ('distinct_resources', 'distinct_paths', 'failure_distinct_account'):
            value = distinct
        else:
            value = total
        if value < rule.threshold:
            return None
        if self.rules.mode == 'raw':
            text = evidence.counter_raw(rule.kind, value, sample if sample else marker,
                                        rule.endpoint, self.rules.max_chars)
        else:
            text = evidence.counter_masked(rule.kind, value)
        return self.emit(rule, rule.explanation or ('%s 触发' % rule.name), text, source,
                         count=value, times=detail)

    # ---------- 观测入口 ----------
    def search(self, query, source=''):
        match = self.rules.primary(self.rules.match_search(query))
        if match is None:
            return None
        if self.rules.mode == 'raw':
            detail = evidence.search_raw(query, self.rules.max_chars)
        else:
            detail = evidence.search_masked(query)
        return self.emit(match, '搜索输入命中 SQL 关键字组合：%s' % match.name, detail, source)

    def auth_attempt(self, username, source=''):
        match = self.rules.primary(self.rules.match_auth(username))
        if match is None:
            return None
        detail = (evidence.auth_raw(username, self.rules.max_chars)
                  if self.rules.mode == 'raw' else evidence.auth_masked())
        return self.emit(match, '登录账号字段命中注入特征：%s' % match.name, detail, source)

    def inspect(self, path, values, source='', method='GET'):
        """通用入口检查：按请求路径 + 字段名匹配 YAML 里的任意分组规则。"""
        candidates = []
        for rule in self.rules.detectors:
            if rule.endpoint != path or not rule.field:
                continue
            value = values.get(rule.field) or ''
            if value and rule.matches(str(value)):
                candidates.append((rule, value))
        if not candidates:
            return None
        match = self.rules.primary(tuple(rule for rule, _ in candidates))
        value = next(text for rule, text in candidates if rule is match)
        # 搜索框规则（YAML 里 http.search 分组）用“查询字段”口径的证据，
        # 其余字段规则用通用字段口径，避免同一请求两种措辞混用。
        is_search = match in self.rules.search_rules
        if self.rules.mode == 'raw':
            if match.id.startswith('AUTH-'):
                detail = evidence.auth_raw(value, self.rules.max_chars)
            elif is_search:
                detail = evidence.search_raw(value, self.rules.max_chars)
            else:
                detail = evidence.field_raw(method, match.field, value, self.rules.max_chars)
        else:
            if match.id.startswith('AUTH-'):
                detail = evidence.auth_masked()
            elif is_search:
                detail = evidence.search_masked(value)
            else:
                detail = evidence.field_masked(match.field, value)
        return self.emit(match, '请求字段命中%s特征：%s' % (match.category, match.name), detail, source)

    def failed_login(self, group, username='', source=''):
        """同来源 + 同账号的失败计数；窗口内达到阈值后每次失败更新计数与证据。"""
        rule = self.rules.counter('AUTH-002') or self.rules.failure_rule
        if rule is None:
            return None
        # 桶按“来源 + 账号”的摘要区分：不同账号各自计数，互不累加
        total, _, detail = self._tally(rule, source, username or '-',
                                       bucket=_source_key(group))
        if total < self.rules.failure_threshold:
            return None
        text = (evidence.login_raw(username, total, source, self.rules.max_chars)
                if self.rules.mode == 'raw' else evidence.login_masked(total))
        return self.emit(rule, '同一来源对同一账号的短时连续登录失败达到阈值',
                         text, source, count=total, times=detail)

    def login_probe(self, username, source=''):
        """同来源短时试了多个不同账号：撞库特征。"""
        return self.counted('AUTH-003', source, marker=username or '-', sample=username)

    def legacy_attempt(self, source=''):
        """已下线的旧管理入口被连续提交。"""
        return self.counted('AUTH-004', source, marker='-')

    def resource_access(self, resource_id, foreign, source=''):
        """访问非本人资源时计入越权遍历。"""
        if not foreign:
            return None
        return self.counted('IDOR-001', source, marker=str(resource_id),
                            sample='#%s' % resource_id)

    def missing_path(self, path, source=''):
        """探测敏感路径（后台、备份、配置文件）时计入目录扫描。"""
        rule = self.rules.counter('SCAN-001')
        if rule is None or not rule.path_hits(path):
            return None
        return self.counted('SCAN-001', source, marker=path, sample=path)

    def request_seen(self, source=''):
        """全站请求计数：单源频率过高说明是脚本在抓。"""
        return self.counted('RATE-001', source, marker='-')

    # ---------- 读取 ----------
    def recent(self):
        with self.lock:
            return tuple(reversed(self.alerts))

    def summary(self):
        with self.lock:
            hits = sum(alert.hits for alert in self.alerts)
            severity = Counter(alert.severity for alert in self.alerts)
            categories = Counter(alert.category for alert in self.alerts)
            return {'alerts': len(self.alerts), 'hits': hits,
                    'high': severity.get('高', 0), 'medium': severity.get('中', 0),
                    'low': severity.get('低', 0),
                    'categories': categories.most_common()}


def init_app(app):
    app.extensions['defensive_alerts'] = Detector()
    app.register_blueprint(alerts_bp)
    app.after_request(observe_response)


def observe_response(response):
    """业务已生成响应，检测异常时直接返回原响应（fail-open）。"""
    try:
        detector = current_app.extensions['defensive_alerts']
        source = request.remote_addr or ''
        path = request.path

        # 1) 全站频率：单源请求过快说明是脚本（静态资源不计）
        if request.endpoint != 'static':
            detector.request_seen(source)

        # 2) 敏感路径探测：只有 404 的路径才算扫描，正常页面访问不计
        if response.status_code == 404:
            detector.missing_path(path, source)

        # 3) 字段类规则：按“路径 + 字段名”匹配 YAML 里的任意分组
        #    （搜索框注入、账号字段注入、脚本站点、下载参数穿越等）
        if request.method in ('GET', 'POST'):
            detector.inspect(path, request.values, source, request.method)

        # 4) 登录失败：同账号口令爆破 + 跨账号撞库
        if request.method == 'POST' and (g.get('failed_login_observed')
                                         or request.endpoint == 'auth.login'):
            if g.get('failed_login_observed'):
                username = request.form.get('username', '')
                secret = current_app.secret_key
                key = secret.encode() if isinstance(secret, str) else secret
                group = digest(key, ('%s\0%s' % (source, username.strip().casefold()[:128])).encode(),
                               sha256)
                detector.failed_login(group, username=username, source=source)
                detector.login_probe(username, source)

        # 5) 已下线的旧管理入口被连续提交
        if request.method == 'POST' and path == '/old_-adm1n/login':
            detector.legacy_attempt(source)

        # 6) 预约详情：访问了不属于自己的记录
        foreign = g.get('foreign_resource')
        if foreign is not None:
            detector.resource_access(foreign, True, source)
    except Exception:  # noqa: BLE001 - 旁路组件不得影响业务
        current_app.logger.warning('F14 告警观测处理失败')
    return response


@alerts_bp.get('')
@role_required('admin')
def index():
    detector = current_app.extensions['defensive_alerts']
    response = current_app.make_response(render_template(
        'admin/alerts.html', alerts=detector.recent(), summary=detector.summary(),
        rules=detector.rules, samples=request.args.get('view') == 'sample',
    ))
    response.headers['Cache-Control'] = 'no-store'
    return response
