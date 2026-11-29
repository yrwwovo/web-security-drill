"""把 F13 / F14 演示流量一次性打出去（只发请求，不负责截图）。

用途：课堂展示前跑一遍，保证"个人流量"和"旁路告警"两页有同一批可复现的数据，
不用现场手打 URL。跑完按提示打开两个页面截图即可。

覆盖的类别（对应 config/detection_rules.yaml）：
- SQL 注入：恒真、注释截断、时间盲注、联合查询
- 跨站脚本：script 标签、img onerror
- 路径穿越：../ 与 URL 编码形式
- 水平越权：连续访问不属于自己的预约编号
- 敏感路径扫描：/.git、/backup、/phpmyadmin 等
- 口令爆破：同账号连续失败
- 跨账号撞库：同来源试多个不同账号
- 废弃入口：旧管理后台登录连续提交

用法（在项目根目录、容器已启动的前提下）：

    python scripts/capture_demo.py
    python scripts/capture_demo.py --base http://localhost:5000 --user patient1 --password patient123

只访问本机地址，避免误打到外部站点。
"""

import argparse
import http.cookiejar
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

BENIGN_QUERIES = ['内科预约', '高血压', '湿疹']
SQLI_PAYLOADS = [
    "内科' OR '1'='1",
    "内科' OR 1=1 --",
    "1' AND (SELECT 1 FROM (SELECT SLEEP(5))a) --",
    "1' UNION SELECT username,password FROM users --",
]
XSS_PAYLOADS = [
    '<script>alert(document.cookie)</script>',
    '<img src=x onerror=alert(1)>',
]
TRAVERSAL_PAYLOADS = ['../../../etc/passwd', '..%2f..%2finternal/report.pdf']
SCAN_PATHS = ['/.git/config', '/backup.zip', '/phpmyadmin/', '/wp-admin/',
              '/config.php', '/db.sql']
FAILED_LOGIN_ATTEMPTS = 5
STUFFING_ACCOUNTS = ['patient1', 'patient2', 'patient3', 'patient4', 'patient5']
LEGACY_ATTEMPTS = 5


class Client:
    def __init__(self, base):
        self.base = base.rstrip('/')
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar))

    def open(self, path, data=None):
        encoded = urllib.parse.urlencode(data).encode() if data is not None else None
        try:
            with self.opener.open(self.base + path, encoded, timeout=10) as response:
                return response.status, response.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as error:
            # 403 / 404 也是有效结果：请求已经发出去，检测侧会记到
            return error.code, error.read().decode('utf-8', 'replace')

    def login(self, username, password):
        return self.open('/login', {'username': username, 'password': password})

    def search(self, query):
        return self.open('/search?' + urllib.parse.urlencode({'q': query}))


def traffic_token(html):
    match = re.search(r'name="token" value="([^"]+)"', html)
    if match is None:
        raise RuntimeError('个人流量页没有找到录制表单 token，确认已用患者账号登录')
    return match.group(1)


def own_appointment_ids(html):
    return [int(number) for number in
            re.findall(r'/patient/appointments/(\d+)', html)]


def run(base, username, password, admin_user, admin_password):
    learner = Client(base)
    status, _ = learner.login(username, password)
    if status >= 400:
        raise RuntimeError('患者登录失败：HTTP %s' % status)

    _, page = learner.open('/patient/traffic')
    status, _ = learner.open('/patient/traffic',
                             {'action': 'start', 'token': traffic_token(page)})
    if status >= 400:
        raise RuntimeError('开始记录失败：HTTP %s' % status)

    # 1) 正常浏览
    learner.open('/')
    learner.open('/departments')
    learner.open('/doctors')
    for query in BENIGN_QUERIES:
        learner.search(query)

    # 2) 正常访问自己的一条预约（用于对比后面的越权）
    _, appointments = learner.open('/patient/appointments')
    mine = own_appointment_ids(appointments)
    if mine:
        learner.open('/patient/appointments/%d' % mine[0])
        foreign_ids = [mine[0] + offset for offset in range(1, 6)]
    else:
        foreign_ids = [1, 2, 3, 4, 5]

    # 3) SQL 注入
    for payload in SQLI_PAYLOADS:
        learner.search(payload)

    # 4) 跨站脚本
    for payload in XSS_PAYLOADS:
        learner.search(payload)

    # 5) 水平越权：连续访问不属于自己的预约
    for appointment_id in foreign_ids:
        learner.open('/patient/appointments/%d' % appointment_id)

    # 6) 路径穿越（患者身份会被 403，但请求已被记录）
    for payload in TRAVERSAL_PAYLOADS:
        learner.open('/doctor/report/download?' + urllib.parse.urlencode({'file': payload}))

    # 7) 敏感路径扫描
    for path in SCAN_PATHS:
        learner.open(path)

    _, page = learner.open('/patient/traffic')
    learner.open('/patient/traffic', {'action': 'stop', 'token': traffic_token(page)})

    # 8) 同账号口令爆破（未登录会话才会走到失败分支）
    attacker = Client(base)
    for _ in range(FAILED_LOGIN_ATTEMPTS):
        attacker.login(username, 'wrong-pass')

    # 9) 跨账号撞库
    for account in STUFFING_ACCOUNTS:
        attacker.login(account, 'wrong-pass')

    # 10) 已下线的旧管理入口
    for _ in range(LEGACY_ATTEMPTS):
        attacker.open('/old_-adm1n/login', {'username': 'admin', 'password': 'x'})

    admin = Client(base)
    admin.login(admin_user, admin_password)

    print('完成。本次发出的流量：')
    print('  正常浏览与搜索        %d 条' % (3 + len(BENIGN_QUERIES) + (1 if mine else 0)))
    print('  SQL 注入              %d 条' % len(SQLI_PAYLOADS))
    print('  跨站脚本              %d 条' % len(XSS_PAYLOADS))
    print('  越权遍历              %d 条' % len(foreign_ids))
    print('  路径穿越              %d 条' % len(TRAVERSAL_PAYLOADS))
    print('  敏感路径扫描          %d 条' % len(SCAN_PATHS))
    print('  同账号爆破            %d 次' % FAILED_LOGIN_ATTEMPTS)
    print('  跨账号撞库            %d 个账号' % len(STUFFING_ACCOUNTS))
    print('  旧管理入口尝试        %d 次' % LEGACY_ATTEMPTS)
    print()
    print('按顺序打开这两页截图：')
    print('  1. %s/patient/traffic           （个人流量，判定列 + 汇总）' % base)
    print('  2. %s/system-admin/alerts       （旁路告警，类别 + 次数 + 原文证据）' % base)
    print('提示：告警页需管理员账号；如页面为空，确认容器里的 LAB_EVIDENCE_MODE=raw。')


def main():
    parser = argparse.ArgumentParser(description='MedSecure F13/F14 多类演示流量')
    parser.add_argument('--base', default='http://localhost:5000')
    parser.add_argument('--user', default='patient1')
    parser.add_argument('--password', default='patient123')
    parser.add_argument('--admin', default='admin')
    parser.add_argument('--admin-password', default='admin123')
    args = parser.parse_args()
    if not re.match(r'^http://(localhost|127\.0\.0\.1)(:\d+)?$', args.base):
        parser.error('--base 只允许本机地址，避免误打外部站点')
    try:
        run(args.base, args.user, args.password, args.admin, args.admin_password)
    except (urllib.error.URLError, RuntimeError) as exc:
        print('失败：%s' % exc)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
