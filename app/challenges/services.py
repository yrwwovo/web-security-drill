"""Challenge 业务服务：玩家身份、提交验证、完成记录、完成凭证。"""

import hashlib
import uuid

from flask import current_app, session

from app.challenges import models
from app.challenges.registry import get_resolver


def get_challenge_player_id():
    """红队玩家稳定身份：首次进入 Challenge 系统时生成 UUID，存于服务端 session。

    与登录账号（user_id）解耦：同一玩家在攻击链中切换账号
    （patient → doctor）时，Challenge 进度保持连续；
    账号切换（login / logout）不清除该标识。
    """
    player_id = session.get('challenge_player_id')
    if not player_id:
        player_id = uuid.uuid4().hex
        session['challenge_player_id'] = player_id
    return player_id


def verify_answer(challenge, submission):
    """通过注册的 Resolver 在服务器端验证答案。"""
    resolver = get_resolver(challenge['resolver_type'])
    if resolver is None:
        return False
    return resolver.verify(challenge, submission)


def submit_answer(player_id, user_id, challenge, submission):
    """验证并记录一次提交（记录玩家身份 + 审计账号），返回是否答对。"""
    correct = verify_answer(challenge, submission)
    models.add_submission(player_id, user_id, challenge['id'],
                          'correct' if correct else 'incorrect')
    return correct


def generate_completion_token(challenge_id, player_id):
    """生成完成凭证（服务器端；Flag 生成规则留待后续阶段设计）。

    不依赖前端、不暴露在页面源代码中，仅在答对后生成并展示给用户。
    """
    secret = current_app.config['SECRET_KEY']
    raw = '%d:%s:%s' % (challenge_id, player_id, secret)
    digest = hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]
    return 'MS{%s}' % digest


def reset_player_progress(player_id):
    """重置当前玩家的全部挑战进度，返回删除的作答记录数。

    只影响 player_id 对应的会话身份，不触碰业务数据、告警与流量记录；
    重置后六道题重新回到“未完成”，可反复演练。
    """
    return models.reset_player_submissions(player_id)
