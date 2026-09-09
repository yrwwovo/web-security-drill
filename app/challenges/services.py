"""Challenge 业务服务：提交验证、完成记录、完成凭证。"""

import hashlib

from flask import current_app

from app.challenges import models
from app.challenges.registry import get_resolver


def verify_answer(challenge, submission):
    """通过注册的 Resolver 在服务器端验证答案。"""
    resolver = get_resolver(challenge['resolver_type'])
    if resolver is None:
        return False
    return resolver.verify(challenge, submission)


def submit_answer(user_id, challenge, submission):
    """验证并记录一次提交，返回是否答对。"""
    correct = verify_answer(challenge, submission)
    models.add_submission(user_id, challenge['id'],
                          'correct' if correct else 'incorrect')
    return correct


def generate_completion_token(user_id, challenge_id):
    """生成完成凭证（服务器端；Flag 生成规则留待后续阶段设计）。

    不依赖前端、不暴露在页面源代码中，仅在答对后生成并展示给用户。
    """
    secret = current_app.config['SECRET_KEY']
    raw = '%d:%d:%s' % (challenge_id, user_id, secret)
    digest = hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]
    return 'MS{%s}' % digest
