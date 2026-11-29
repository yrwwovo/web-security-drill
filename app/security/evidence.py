"""证据展示策略（F13 个人流量 / F14 旁路告警共用）。

两种模式，由 `config/detection_rules.yaml` 的 `evidence.mode` 决定，
也可以用环境变量 `LAB_EVIDENCE_MODE` 覆盖：

- raw    ：保留原始输入，用于本地靶场与课堂演示（数据全部自建，不涉及真实用户）。
- masked ：只输出字段名、长度、次数等摘要，不落原文；接入真实数据时应使用该模式。

无论哪种模式，都会先做一次清洗：去掉控制字符、折叠空白、超长截断。
模板输出统一由 Jinja 自动转义，避免证据列本身变成注入点。
"""

import re

CONTROL_CHARS = re.compile(r'[\x00-\x1f\x7f]')
ELLIPSIS = '…'


def clean(value, limit=200):
    """清洗待展示文本：去控制字符、折叠空白、按字符上限截断。"""
    if value is None:
        return ''
    text = CONTROL_CHARS.sub(' ', str(value))
    text = ' '.join(text.split())
    if len(text) > limit:
        text = text[:limit] + ELLIPSIS
    return text


def search_raw(query, limit=200):
    """原始模式下的搜索证据。"""
    return 'GET 字段 q＝%s（共 %d 字符）' % (clean(query, limit), len(query or ''))


def search_masked(query):
    """摘要模式下的搜索证据，保持与旧版一致的措辞。"""
    return 'GET 查询字段 q，共 %d 字符，原文已隐藏' % len(query or '')


def login_raw(username, failures, source, limit=200):
    """原始模式下的登录失败证据；密码字段始终不记录。"""
    return ('POST 登录表单 username＝%s，%d 次失败，来源＝%s，密码字段不记录'
            % (clean(username, limit) or '（空）', failures, clean(source, 64) or '-'))


def login_masked(failures):
    """摘要模式下的登录失败证据，保持与旧版一致的措辞。"""
    return 'POST 表单字段 username / password，%d 次失败，字段值已隐藏' % failures


def auth_raw(username, limit=200):
    """原始模式下的登录绕过证据；密码字段始终不记录。"""
    return 'POST 登录表单 username＝%s，密码字段不记录' % (clean(username, limit) or '（空）')


def auth_masked():
    return 'POST 登录表单字段 username，字段值已隐藏'


def field_raw(method, field, value, limit=200):
    """正则类规则命中时的通用原文证据。"""
    return '%s 字段 %s＝%s（共 %d 字符）' % (
        method or 'GET', clean(field, 32), clean(value, limit), len(value or ''))


def field_masked(field, value):
    return '字段 %s 共 %d 字符，原文已隐藏' % (field or 'q', len(value or ''))


def counter_raw(kind, value, sample, endpoint='', limit=200):
    """计数类告警的原文证据；密码字段始终不记录。"""
    sample_text = clean(sample, limit) or '-'
    if kind == 'failure_by_account':
        return 'POST 登录表单 username＝%s，窗口内 %d 次失败，密码字段不记录' % (
            sample_text, value)
    if kind == 'failure_distinct_account':
        return 'POST 登录表单，窗口内试了 %d 个不同账号（首个 %s），密码字段不记录' % (
            value, sample_text)
    if kind == 'distinct_resources':
        return 'GET 预约详情，窗口内访问 %d 条非本人记录（首条编号 %s）' % (
            value, sample_text)
    if kind == 'distinct_paths':
        return 'GET 探测路径，窗口内 %d 个敏感路径（首个 %s）' % (value, sample_text)
    return '入口 %s，窗口内 %d 次请求' % (endpoint or '-', value)


def counter_masked(kind, value):
    if kind == 'failure_by_account':
        return 'POST 登录表单字段 username / password，窗口内 %d 次失败，字段值已隐藏' % value
    if kind == 'failure_distinct_account':
        return 'POST 登录表单字段 username，窗口内涉及 %d 个不同账号，字段值已隐藏' % value
    if kind == 'distinct_resources':
        return 'GET 资源详情，窗口内访问 %d 条非本人记录，标识已隐藏' % value
    if kind == 'distinct_paths':
        return 'GET 多个路径，窗口内 %d 个敏感路径，路径已隐藏' % value
    return '窗口内 %d 次请求，来源标识已隐藏' % value
