"""F14 检测规则：外置 YAML → 运行时 RuleSet。

设计取舍：
1. 规则与代码解耦。改 `config/detection_rules.yaml` 就能调整口径，不用改 Python，
   课堂演示时可以现场加一条规则、下一个请求立刻生效（按文件 mtime 热加载）。
2. 匹配是纯函数，不依赖 Flask 请求上下文，方便单测；
   输入先截断到 `MATCH_LIMIT` 字符，避免超长输入拖慢正则。
3. 加载失败可降级。YAML 缺失或写错时退回内置最小规则集，
   检测能力下降但不影响业务请求（旁路组件不得阻断主流程）。
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

logger = logging.getLogger(__name__)

MATCH_LIMIT = 512
SEVERITY_RANK = {'高': 3, '中': 2, '低': 1}
EVIDENCE_MODES = ('raw', 'masked')
DEFAULT_RULES_PATH = Path(__file__).resolve().parents[2] / 'config' / 'detection_rules.yaml'


@dataclass(frozen=True)
class Rule:
    """一条检测规则。"""

    id: str
    name: str
    severity: str
    category: str
    endpoint: str
    field: str
    patterns: tuple[re.Pattern, ...] = ()

    def matches(self, text: str) -> bool:
        return any(pattern.search(text) for pattern in self.patterns)


@dataclass(frozen=True)
class CounterRule:
    """计数型规则：单条请求正常，短时累计到阈值才告警。

    kind 决定用哪个计数口径：
    - failure_by_account     同来源 + 同账号的失败次数
    - failure_distinct_account 同来源失败涉及的不同账号数
    - distinct_resources     同来源访问的不同资源数
    - distinct_paths         同来源探测的不同敏感路径数
    - request_count          同来源的请求次数
    """

    id: str
    name: str
    severity: str
    category: str
    kind: str
    endpoint: str
    window: float
    threshold: int
    explanation: str
    path_pattern: re.Pattern | None = None

    def path_hits(self, path: str) -> bool:
        return self.path_pattern is not None and bool(self.path_pattern.search(path or ''))


COUNTER_KINDS = (
    'failure_by_account', 'failure_distinct_account',
    'distinct_resources', 'distinct_paths', 'request_count',
)


@dataclass(frozen=True)
class RuleSet:
    """一次加载得到的完整规则集。"""

    version: str
    mode: str
    max_chars: int
    alert_capacity: int
    dedup_seconds: float
    failure_threshold: int
    failure_window: float
    source_capacity: int
    search_rules: tuple[Rule, ...] = ()
    auth_rules: tuple[Rule, ...] = ()
    failure_rule: Rule | None = None
    detectors: tuple[Rule, ...] = ()
    counters: tuple[CounterRule, ...] = ()
    source: str = ''

    def match_search(self, text: str) -> tuple[Rule, ...]:
        return _match(self.search_rules, text)

    def match_auth(self, text: str) -> tuple[Rule, ...]:
        return _match(self.auth_rules, text)

    def match_for(self, endpoint: str, field: str, text: str) -> tuple[Rule, ...]:
        """按入口 + 字段匹配任意分组的规则（搜索、登录、下载等通用）。"""
        target = [rule for rule in self.detectors
                  if rule.endpoint == endpoint and rule.field == field]
        return _match(tuple(target), text)

    def rules_for(self, endpoint: str) -> tuple[Rule, ...]:
        return tuple(rule for rule in self.detectors if rule.endpoint == endpoint)

    def counter(self, counter_id: str) -> CounterRule | None:
        for rule in self.counters:
            if rule.id == counter_id:
                return rule
        return None

    def counters_by_kind(self, kind: str) -> tuple[CounterRule, ...]:
        return tuple(rule for rule in self.counters if rule.kind == kind)

    def primary(self, matches: tuple[Rule, ...]) -> Rule | None:
        """同一请求命中多条规则时，只取严重度最高的一条作为告警主体。"""
        if not matches:
            return None
        return max(matches, key=lambda rule: SEVERITY_RANK.get(rule.severity, 0))


def _match(rules: tuple[Rule, ...], text: str) -> tuple[Rule, ...]:
    if not text:
        return ()
    sample = str(text)[:MATCH_LIMIT]
    return tuple(rule for rule in rules if rule.matches(sample))


def _rules_from(items, endpoint, field_name, category) -> tuple[Rule, ...]:
    result = []
    for item in items or ():
        patterns = []
        for raw in _pattern_list(item):
            try:
                patterns.append(re.compile(raw))
            except re.error as exc:  # 单条规则写错不影响其它规则
                logger.warning('检测规则 %s 的正则无效，已跳过：%s', item.get('id'), exc)
        if not patterns:
            continue
        result.append(Rule(
            id=str(item.get('id', '')).strip() or 'RULE',
            name=str(item.get('name', '')).strip() or '未命名规则',
            severity=str(item.get('severity', '中')).strip() or '中',
            category=str(item.get('category') or category).strip(),
            endpoint=endpoint,
            field=field_name,
            patterns=tuple(patterns),
        ))
    return tuple(result)


def _pattern_list(item) -> list[str]:
    patterns = []
    if item.get('pattern'):
        patterns.append(str(item['pattern']))
    for raw in item.get('any_of') or ():
        patterns.append(str(raw))
    return patterns


def _positive_int(value, default):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def _counter_rules(items) -> tuple[CounterRule, ...]:
    """解析计数型规则；kind 不认识或阈值无效的整条跳过。"""
    result = []
    for item in items or ():
        if not isinstance(item, dict):
            continue
        kind = str(item.get('kind') or '').strip()
        if kind not in COUNTER_KINDS:
            logger.warning('计数规则 %s 的 kind 无效（%s），已跳过', item.get('id'), kind)
            continue
        pattern = None
        raw_pattern = str(item.get('path_pattern') or '').strip()
        if raw_pattern:
            try:
                pattern = re.compile(raw_pattern)
            except re.error as exc:
                logger.warning('计数规则 %s 的路径正则无效，已跳过：%s', item.get('id'), exc)
                continue
        result.append(CounterRule(
            id=str(item.get('id', '')).strip() or 'COUNT',
            name=str(item.get('name', '')).strip() or '未命名计数规则',
            severity=str(item.get('severity', '中')).strip() or '中',
            category=str(item.get('category', '')).strip() or '疑似异常流量',
            kind=kind,
            endpoint=str(item.get('endpoint') or '*').strip(),
            window=float(item.get('window_seconds') or 60),
            threshold=_positive_int(item.get('threshold'), 5),
            explanation=str(item.get('explanation') or '').strip(),
            path_pattern=pattern,
        ))
    return tuple(result)


def _build(raw: dict, source: str = '') -> RuleSet:
    evidence_opt = raw.get('evidence') or {}
    limits = raw.get('limits') or {}
    http = raw.get('http') or {}
    search = http.get('search') or {}
    auth = http.get('auth') or {}

    mode = str(os.getenv('LAB_EVIDENCE_MODE') or evidence_opt.get('mode') or 'masked').strip().lower()
    if mode not in EVIDENCE_MODES:
        mode = 'masked'

    search_endpoint = str(search.get('endpoint') or '/search')
    search_field = str(search.get('field') or 'q')
    search_category = str(search.get('category') or '疑似 SQL 注入')
    auth_endpoint = str(auth.get('endpoint') or '/login')
    auth_field = str(auth.get('field') or 'username')
    auth_category = str(auth.get('category') or '疑似登录绕过')

    search_rules = _rules_from(search.get('rules'), search_endpoint, search_field, search_category)
    auth_rules = _rules_from(auth.get('rules'), auth_endpoint, auth_field, auth_category)

    # 其它入口（跨站脚本、路径穿越等）按分组逐个解析
    extra_rules: list[Rule] = []
    for group in http.get('detectors') or ():
        if not isinstance(group, dict):
            continue
        endpoint = str(group.get('endpoint') or '').strip()
        field_name = str(group.get('field') or '').strip()
        category = str(group.get('category') or '疑似异常请求').strip()
        if not endpoint or not field_name:
            logger.warning('检测分组缺少 endpoint/field，已跳过：%s', group)
            continue
        extra_rules.extend(
            _rules_from(group.get('rules'), endpoint, field_name, category))

    counters = _counter_rules(http.get('counters'))

    # failure_rule 供“当前规则”摘要展示；旧配置没有 counters 时按 auth.failure 兜底
    failure = auth.get('failure') or {}
    matched = next((rule for rule in counters if rule.kind == 'failure_by_account'), None)
    if matched is not None:
        failure_rule = Rule(
            id=matched.id, name=matched.name, severity=matched.severity,
            category=matched.category, endpoint=matched.endpoint, field=auth_field,
        )
        failure_threshold = matched.threshold
        failure_window = matched.window
    else:
        failure_rule = Rule(
            id=str(failure.get('id') or 'AUTH-002'),
            name=str(failure.get('name') or '短时多次登录失败'),
            severity=str(failure.get('severity') or '中'),
            category=str(failure.get('category') or '疑似密码爆破'),
            endpoint=auth_endpoint,
            field=auth_field,
        )
        failure_threshold = _positive_int(limits.get('failure_threshold'), 5)
        failure_window = float(limits.get('failure_window_seconds') or 60)

    return RuleSet(
        version=str(raw.get('version') or '1'),
        mode=mode,
        max_chars=_positive_int(evidence_opt.get('max_chars'), 200),
        alert_capacity=_positive_int(limits.get('alert_capacity'), 200),
        dedup_seconds=float(limits.get('dedup_seconds') or 60),
        failure_threshold=failure_threshold,
        failure_window=failure_window,
        source_capacity=_positive_int(limits.get('source_capacity'), 512),
        search_rules=search_rules,
        auth_rules=auth_rules,
        failure_rule=failure_rule,
        detectors=search_rules + auth_rules + tuple(extra_rules),
        counters=counters,
        source=source,
    )


def _fallback() -> RuleSet:
    """YAML 不可用时的最小规则集（保证旁路检测仍然工作）。"""
    search = [
        {'id': 'SQLI-001', 'name': '布尔恒真', 'severity': '高',
         'pattern': r"(?i)['\"]\s*(?:or|and)\s+['\"]?[\w()]+['\"]?\s*=\s*['\"]?[\w()]+"},
        {'id': 'SQLI-002', 'name': '注释截断', 'severity': '高',
         'pattern': r"(?i)['\"][^\n]*(?:--|#|/\*)\s*$"},
        {'id': 'SQLI-003', 'name': '时间盲注', 'severity': '高',
         'pattern': r"(?i)\b(?:sleep|benchmark|pg_sleep)\s*\("},
        {'id': 'SQLI-004', 'name': '联合查询', 'severity': '中',
         'pattern': r"(?i)\bunion\s+(?:all\s+)?select\b"},
    ]
    auth = [{'id': 'AUTH-001', 'name': '账号字段注入', 'severity': '高',
             'any_of': [r"(?i)['\"][^\n]*(?:--|#|/\*)\s*$",
                        r"(?i)['\"]\s*(?:or|and)\s+['\"]?[\w()]+['\"]?\s*="]}]
    return _build({'http': {
        'search': {'rules': search},
        'auth': {'rules': auth},
    }}, source='builtin')


_cache: dict = {'mtime': None, 'key': None, 'rules': None}
_lock = Lock()


def rules_path() -> Path:
    return Path(os.getenv('LAB_RULES_PATH') or DEFAULT_RULES_PATH)


def load_rules(path=None) -> RuleSet:
    """读取并编译规则文件；任何异常都退回内置规则集。"""
    target = Path(path or rules_path())
    try:
        import yaml
    except ImportError:
        logger.warning('未安装 PyYAML，F14 使用内置最小规则集')
        return _fallback()

    try:
        raw = yaml.safe_load(target.read_text(encoding='utf-8')) or {}
    except (OSError, ValueError, yaml.YAMLError) as exc:
        logger.warning('检测规则文件不可用（%s），F14 使用内置最小规则集', exc)
        return _fallback()

    if not isinstance(raw, dict):
        logger.warning('检测规则文件结构异常，F14 使用内置最小规则集')
        return _fallback()
    return _build(raw, source=str(target))


def get_rules() -> RuleSet:
    """按文件 mtime 缓存；规则文件改了下一次请求自动重新加载。"""
    target = rules_path()
    try:
        mtime = target.stat().st_mtime
    except OSError:
        mtime = None
    key = str(target)
    with _lock:
        if _cache['rules'] is not None and _cache['mtime'] == mtime and _cache['key'] == key:
            return _cache['rules']
        rules = load_rules(target)
        _cache.update(mtime=mtime, key=key, rules=rules)
        return rules


def reset_cache() -> None:
    """测试或运行期改规则后强制重新加载。"""
    with _lock:
        _cache.update(mtime=None, key=None, rules=None)
