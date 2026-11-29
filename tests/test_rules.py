"""F14 规则与告警聚合的单元测试（不依赖数据库）。

覆盖三件事：
1. 五条典型 payload 各自命中预期规则，正常搜索词不误报；
2. 同来源 + 同规则 + 同入口在去重窗口内合并为一条，次数累加；
3. 证据模式切换：raw 保留原文，masked 只给摘要。
"""

from dataclasses import replace

from app.routes.alerts import Detector
from app.security import rules


PAYLOADS = [
    ("内科' OR '1'='1", 'SQLI-001', '布尔恒真'),
    ("内科' OR 1=1 --", 'SQLI-001', '布尔恒真'),
    ("1' AND (SELECT 1 FROM (SELECT SLEEP(5))a) --", 'SQLI-003', '时间盲注'),
    ("1' UNION SELECT username,password FROM users --", 'SQLI-004', '联合查询'),
    ("admin' --", 'SQLI-002', '注释截断'),
]

BENIGN = ['内科预约', '高血压怎么治', 'SLEEP 呼吸监测', 'union 是一个英文单词']


def test_rule_file_loads():
    rule_set = rules.load_rules()
    assert rule_set.search_rules, '搜索规则不应为空'
    assert rule_set.auth_rules, '登录规则不应为空'
    assert rule_set.failure_rule.id == 'AUTH-002'
    assert rule_set.failure_threshold >= 1
    assert rule_set.dedup_seconds > 0


def test_payloads_hit_expected_rule():
    rule_set = rules.load_rules()
    for payload, rule_id, rule_name in PAYLOADS:
        matched = rule_set.primary(rule_set.match_search(payload))
        assert matched is not None, payload
        assert (matched.id, matched.name) == (rule_id, rule_name), payload


def test_benign_queries_are_not_flagged():
    rule_set = rules.load_rules()
    for query in BENIGN:
        assert rule_set.match_search(query) == (), query


def test_auth_field_injection():
    rule_set = rules.load_rules()
    matched = rule_set.primary(rule_set.match_auth("admin' --"))
    assert matched is not None and matched.id == 'AUTH-001'
    assert rule_set.match_auth('patient1') == ()


def test_same_source_is_deduplicated():
    rule_set = replace(rules.load_rules(), dedup_seconds=3600)
    detector = Detector(rule_set)
    for _ in range(3):
        detector.search("内科' OR '1'='1", source='127.0.0.1')
    alerts = detector.recent()
    assert len(alerts) == 1
    assert alerts[0].hits == 3
    assert alerts[0].rule_id == 'SQLI-001'
    assert len(alerts[0].request_times) == 3


def test_different_payloads_are_separate_alerts():
    rule_set = replace(rules.load_rules(), dedup_seconds=3600)
    detector = Detector(rule_set)
    detector.search("内科' OR '1'='1", source='127.0.0.1')
    detector.search("1' UNION SELECT username,password FROM users --", source='127.0.0.1')
    assert {alert.rule_id for alert in detector.recent()} == {'SQLI-001', 'SQLI-004'}


def test_evidence_mode_raw_keeps_payload():
    rule_set = replace(rules.load_rules(), mode='raw')
    detector = Detector(rule_set)
    detector.search("内科' OR '1'='1", source='127.0.0.1')
    assert "OR '1'='1" in detector.recent()[0].evidence


def test_evidence_mode_masked_hides_payload():
    rule_set = replace(rules.load_rules(), mode='masked')
    detector = Detector(rule_set)
    detector.search("内科' OR '1'='1", source='127.0.0.1')
    proof = detector.recent()[0].evidence
    assert "OR '1'='1" not in proof
    assert '原文已隐藏' in proof


def test_failed_login_threshold_and_evidence():
    rule_set = replace(rules.load_rules(), mode='raw', failure_threshold=3)
    detector = Detector(rule_set)
    for count in range(1, 3):
        assert detector.failed_login(b'same-source', username='patient1',
                                     source='127.0.0.1') is None
        assert not detector.recent()
    detector.failed_login(b'same-source', username='patient1', source='127.0.0.1')
    alerts = detector.recent()
    assert len(alerts) == 1 and alerts[0].rule_id == 'AUTH-002'
    assert 'patient1' in alerts[0].evidence
    assert '密码字段不记录' in alerts[0].evidence
