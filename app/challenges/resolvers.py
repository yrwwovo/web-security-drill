"""Answer Resolver：答案验证抽象。

验证链路（框架设计）：

    Challenge → Resolver → 当前数据库 → Expected Answer → 用户提交 → Correct/Incorrect

StaticAnswerResolver 用于固定答案（sha256 哈希存 resolver_config）；
动态 Resolver 从当前数据库 / 沙箱文件计算正确答案。
"""

import hashlib
import json
import os
import re


class BaseResolver:
    resolver_type = 'base'

    def verify(self, challenge, submission):
        raise NotImplementedError


class StaticAnswerResolver(BaseResolver):
    """静态答案校验：resolver_config 中存 {"answer_hash": sha256(答案)}。"""

    resolver_type = 'static'

    def verify(self, challenge, submission):
        config = json.loads(challenge['resolver_config'] or '{}')
        answer_hash = config.get('answer_hash', '')
        if not answer_hash:
            return False
        candidate = (submission or '').strip()
        digest = hashlib.sha256(candidate.encode('utf-8')).hexdigest()
        return digest == answer_hash


def make_static_config(answer):
    """生成静态答案的 resolver_config（只存哈希，不存明文）。"""
    digest = hashlib.sha256((answer or '').strip().encode('utf-8')).hexdigest()
    return json.dumps({'answer_hash': digest}, ensure_ascii=False)


class AppointmentDoctorStaffResolver(BaseResolver):
    """Q03：查询目标患者最近一次预约的就诊医生工号（动态答案）。"""

    resolver_type = 'appointment_doctor_staff'

    def verify(self, challenge, submission):
        from app.db import query_one
        patient_name = challenge.get('target_key') or ''
        row = query_one(
            'SELECT ds.staff_no AS answer FROM doctor_staff ds '
            'JOIN doctors d ON d.id = ds.doctor_id '
            'JOIN schedules s ON s.doctor_id = d.id '
            'JOIN appointments a ON a.schedule_id = s.id '
            'JOIN users u ON u.id = a.patient_id '
            'WHERE u.name = %s ORDER BY s.work_date DESC, a.id DESC LIMIT 1',
            (patient_name,))
        if not row:
            return False
        return (submission or '').strip() == row['answer']


class Q04IdCardResolver(BaseResolver):
    """Q04：查询隔离数据域中目标患者的身份证后六位（动态答案）。"""

    resolver_type = 'q04_idcard'

    def verify(self, challenge, submission):
        from app.db_q04 import q04_query_one
        patient_name = challenge.get('target_key') or ''
        row = q04_query_one(
            'SELECT id_card FROM search_records WHERE patient_name = %s',
            (patient_name,))
        if not row:
            return False
        return (submission or '').strip() == row['id_card'][-6:]


class DoctorStaffNoResolver(BaseResolver):
    """Q05：查询指定医生账号的内部工号（动态答案）。"""

    resolver_type = 'doctor_staff_no'

    def verify(self, challenge, submission):
        from app.db import query_one
        username = challenge.get('target_key') or ''
        row = query_one(
            'SELECT ds.staff_no AS answer FROM doctor_staff ds '
            'JOIN doctors d ON d.id = ds.doctor_id '
            'JOIN users u ON u.id = d.user_id '
            'WHERE u.username = %s',
            (username,))
        if not row:
            return False
        return (submission or '').strip() == row['answer']


class Q06BatchCodeResolver(BaseResolver):
    """Q06：从沙箱内部文件读取迁移批次编号（动态答案）。"""

    resolver_type = 'q06_batch_code'

    def verify(self, challenge, submission):
        from flask import current_app
        path = os.path.join(current_app.config['CHALLENGE_ARCHIVE_DIR'],
                            'internal', 'migration_notice.txt')
        try:
            with open(path, encoding='utf-8') as f:
                content = f.read()
        except OSError:
            return False
        match = re.search(r'MED-\d{4}-\d{4}', content)
        if not match:
            return False
        return (submission or '').strip() == match.group(0)
