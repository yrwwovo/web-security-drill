"""Challenge 数据访问（全部参数化 SQL）。"""

from app.db import execute, query_all, query_one


def list_challenges():
    return query_all('SELECT * FROM challenges ORDER BY id')


def list_enabled_challenges():
    return query_all('SELECT * FROM challenges WHERE enabled = 1 ORDER BY id')


def get_challenge(challenge_id):
    return query_one('SELECT * FROM challenges WHERE id = %s', (challenge_id,))


def get_enabled_challenge(challenge_id):
    return query_one('SELECT * FROM challenges WHERE id = %s AND enabled = 1',
                     (challenge_id,))


def create_challenge(title, description, difficulty, enabled, category,
                     vulnerability_type, target_type, target_key, answer_type,
                     resolver_type, resolver_config, points):
    return execute(
        'INSERT INTO challenges '
        '(title, description, difficulty, enabled, category, vulnerability_type, '
        ' target_type, target_key, answer_type, resolver_type, resolver_config, points) '
        'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
        (title, description, difficulty, enabled, category, vulnerability_type,
         target_type, target_key, answer_type, resolver_type, resolver_config,
         points))


def update_challenge(challenge_id, title, description, difficulty, enabled,
                     category, vulnerability_type, target_type, target_key,
                     answer_type, resolver_type, resolver_config, points):
    return execute(
        'UPDATE challenges SET title = %s, description = %s, difficulty = %s, '
        'enabled = %s, category = %s, vulnerability_type = %s, '
        'target_type = %s, target_key = %s, answer_type = %s, '
        'resolver_type = %s, resolver_config = %s, points = %s '
        'WHERE id = %s',
        (title, description, difficulty, enabled, category, vulnerability_type,
         target_type, target_key, answer_type, resolver_type, resolver_config,
         points, challenge_id))


def set_challenge_enabled(challenge_id, enabled):
    return execute('UPDATE challenges SET enabled = %s WHERE id = %s',
                   (enabled, challenge_id))


def add_submission(player_id, user_id, challenge_id, result):
    """记录一次提交（不记录答案内容本身）。

    player_id：红队玩家稳定身份；user_id：审计字段（当时使用的账号）。
    """
    if result == 'correct':
        return execute(
            'INSERT INTO challenge_submissions '
            '(challenge_player_id, user_id, challenge_id, result, solved_at) '
            'VALUES (%s, %s, %s, %s, NOW())',
            (player_id, user_id, challenge_id, result))
    return execute(
        'INSERT INTO challenge_submissions '
        '(challenge_player_id, user_id, challenge_id, result, solved_at) '
        'VALUES (%s, %s, %s, %s, NULL)',
        (player_id, user_id, challenge_id, result))


def is_solved(player_id, challenge_id):
    row = query_one(
        "SELECT id FROM challenge_submissions "
        "WHERE challenge_player_id = %s AND challenge_id = %s "
        "AND result = 'correct' LIMIT 1",
        (player_id, challenge_id))
    return row is not None


def count_attempts(player_id, challenge_id):
    row = query_one(
        'SELECT COUNT(*) AS c FROM challenge_submissions '
        'WHERE challenge_player_id = %s AND challenge_id = %s',
        (player_id, challenge_id))
    return row['c']


def get_latest_correct_submission(player_id, challenge_id):
    return query_one(
        "SELECT solved_at FROM challenge_submissions "
        "WHERE challenge_player_id = %s AND challenge_id = %s "
        "AND result = 'correct' "
        'ORDER BY id DESC LIMIT 1',
        (player_id, challenge_id))


def list_submissions_by_challenge(challenge_id):
    return query_all(
        'SELECT s.id, s.user_id, s.result, s.submitted_at, s.solved_at, '
        '       u.username, u.name '
        'FROM challenge_submissions s '
        'JOIN users u ON u.id = s.user_id '
        'WHERE s.challenge_id = %s ORDER BY s.id DESC',
        (challenge_id,))


def count_solvers(challenge_id):
    row = query_one(
        "SELECT COUNT(DISTINCT user_id) AS c FROM challenge_submissions "
        "WHERE challenge_id = %s AND result = 'correct'",
        (challenge_id,))
    return row['c']


def reset_player_submissions(player_id):
    """删除某个玩家（player_id）的全部作答记录，返回删除行数。"""
    _, affected = execute(
        'DELETE FROM challenge_submissions WHERE challenge_player_id = %s',
        (player_id,))
    return affected
