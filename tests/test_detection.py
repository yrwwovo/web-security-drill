"""多类异常流量检测的单元测试（不依赖数据库）。

覆盖：
1. 跨站脚本 / 路径穿越两类正则规则，以及良性输入的误报检查；
2. 五类计数规则（口令爆破、撞库、废弃入口、越权遍历、目录扫描、高频）；
3. 不同类别的告警互不覆盖，各自独立成条。
"""

from dataclasses import replace

from app.routes.alerts import Detector
from app.security import rules


def make_detector(**changes):
    rule_set = replace(rules.load_rules(), mode='raw', **changes)
    return Detector(rule_set)


def test_counters_are_loaded():
    rule_set = rules.load_rules()
    ids = {rule.id for rule in rule_set.counters}
    assert ids == {'AUTH-002', 'AUTH-003', 'AUTH-004',
                   'IDOR-001', 'SCAN-001', 'RATE-001'}, ids
    assert rule_set.counter('AUTH-002').threshold == 5
    assert rule_set.counter('SCAN-001').path_hits('/.git/config')


def test_extra_detectors_are_loaded():
    rule_set = rules.load_rules()
    endpoints = {rule.endpoint for rule in rule_set.detectors}
    assert '/search' in endpoints and '/doctor/report/download' in endpoints
    assert {rule.id for rule in rule_set.rules_for('/doctor/report/download')} == {
        'PATH-001', 'PATH-002'}


def test_xss_payloads_hit_expected_rule():
    rule_set = rules.load_rules()
    for payload in ['<script>alert(1)</script>', '<img src=x onerror=alert(1)>',
                    'javascript:alert(document.cookie)']:
        matched = rule_set.primary(rule_set.match_for('/search', 'q', payload))
        assert matched is not None and matched.id == 'XSS-001', payload


def test_path_traversal_payloads_hit_expected_rule():
    rule_set = rules.load_rules()
    for payload in ['../../../etc/passwd', '..%2f..%2finternal/report.pdf',
                    'report.pdf']:
        matched = rule_set.primary(rule_set.match_for('/doctor/report/download', 'file', payload))
        if payload == 'report.pdf':
            assert matched is None, '正常文件名不该命中'
        else:
            assert matched is not None and matched.id in ('PATH-001', 'PATH-002'), payload


def test_benign_inputs_are_not_flagged():
    rule_set = rules.load_rules()
    for query in ['内科预约', '<3 天就好', 'javascript 入门', '血压 120/80']:
        assert rule_set.primary(rule_set.match_for('/search', 'q', query)) is None, query


def test_bruteforce_triggers_after_threshold():
    detector = make_detector()
    for _ in range(4):
        assert detector.failed_login(b'k', username='patient1', source='10.0.0.9') is None
    detector.failed_login(b'k', username='patient1', source='10.0.0.9')
    alerts = detector.recent()
    assert len(alerts) == 1
    assert alerts[0].rule_id == 'AUTH-002'
    assert alerts[0].category == '疑似密码爆破'
    assert alerts[0].hits == 5
    assert '密码字段不记录' in alerts[0].evidence


def test_distinct_accounts_trigger_credential_stuffing():
    detector = make_detector()
    for index in range(5):
        detector.login_probe('user%d' % index, source='10.0.0.9')
    alerts = detector.recent()
    assert [alert.rule_id for alert in alerts] == ['AUTH-003']
    assert '5 个不同账号' in alerts[0].evidence


def test_same_account_twice_does_not_trigger_stuffing():
    detector = make_detector()
    for _ in range(6):
        detector.login_probe('patient1', source='10.0.0.9')
    assert detector.recent() == ()


def test_legacy_portal_attempts_are_counted():
    detector = make_detector()
    for _ in range(5):
        detector.legacy_attempt(source='10.0.0.9')
    alerts = detector.recent()
    assert [alert.rule_id for alert in alerts] == ['AUTH-004']


def test_idor_traversal_counts_foreign_resources():
    detector = make_detector()
    for resource in (101, 102, 103, 104):
        detector.resource_access(resource, True, source='10.0.0.9')
    assert detector.recent() == ()
    detector.resource_access(105, True, source='10.0.0.9')
    alerts = detector.recent()
    assert [alert.rule_id for alert in alerts] == ['IDOR-001']
    assert alerts[0].category == '疑似越权访问'
    assert '5 条非本人记录' in alerts[0].evidence


def test_own_resource_is_not_counted():
    detector = make_detector()
    for resource in range(10):
        detector.resource_access(resource, False, source='10.0.0.9')
    assert detector.recent() == ()


def test_path_scanning_counts_distinct_paths():
    detector = make_detector()
    for path in ['/.git/config', '/backup.zip', '/phpmyadmin/', '/wp-admin/',
                 '/config.php']:
        detector.missing_path(path, source='10.0.0.9')
    assert detector.recent() == ()
    detector.missing_path('/db.sql', source='10.0.0.9')
    alerts = detector.recent()
    assert [alert.rule_id for alert in alerts] == ['SCAN-001']
    assert alerts[0].category == '疑似目录扫描'


def test_normal_404_is_not_counted_as_scan():
    detector = make_detector()
    for index in range(10):
        detector.missing_path('/departments/%d' % index, source='10.0.0.9')
    assert detector.recent() == ()


def test_request_rate_triggers_on_high_frequency():
    rule_set = replace(rules.load_rules(), mode='raw')
    fast = replace(rule_set.counter('RATE-001'), threshold=12)
    rule_set = replace(rule_set, counters=tuple(
        fast if rule.id == 'RATE-001' else rule for rule in rule_set.counters))
    detector = Detector(rule_set)
    for _ in range(11):
        detector.request_seen(source='10.0.0.9')
    assert detector.recent() == ()
    detector.request_seen(source='10.0.0.9')
    assert [alert.rule_id for alert in detector.recent()] == ['RATE-001']


def test_categories_stay_separate():
    detector = make_detector(dedup_seconds=3600)
    detector.inspect('/search', {'q': "<script>alert(1)</script>"}, source='10.0.0.9')
    detector.inspect('/search', {'q': "内科' OR '1'='1"}, source='10.0.0.9')
    detector.missing_path('/.env', source='10.0.0.9')
    for path in ['/.git/config', '/backup', '/phpmyadmin', '/wp-admin', '/config', '/dump']:
        detector.missing_path(path, source='10.0.0.9')
    categories = {alert.category for alert in detector.recent()}
    assert '疑似跨站脚本' in categories
    assert '疑似 SQL 注入' in categories
    assert '疑似目录扫描' in categories
    assert len(detector.recent()) >= 3
