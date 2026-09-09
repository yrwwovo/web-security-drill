"""Security Challenge 门户（红队视角）。

仅展示：编号 / 标题 / 任务目标 / 难度 / 完成状态。
不暴露：漏洞类型、攻击方式、数据库结构、参考答案。
"""

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, url_for)

from app.auth import login_required
from app.challenges import models, services

challenge_bp = Blueprint('challenge', __name__, url_prefix='/challenge')


@challenge_bp.route('')
@login_required
def index():
    challenges = models.list_enabled_challenges()
    items = []
    for c in challenges:
        items.append({
            'challenge': c,
            'solved': models.is_solved(g.current_user['id'], c['id']),
        })
    return render_template('challenge/index.html', items=items)


@challenge_bp.route('/<int:challenge_id>', methods=['GET'])
@login_required
def detail(challenge_id):
    challenge = models.get_enabled_challenge(challenge_id)
    if not challenge:
        abort(404)

    user_id = g.current_user['id']
    solved = models.is_solved(user_id, challenge_id)
    attempts = models.count_attempts(user_id, challenge_id)
    solved_at = None
    if solved:
        row = models.get_latest_correct_submission(user_id, challenge_id)
        solved_at = row['solved_at'] if row else None

    return render_template('challenge/detail.html', challenge=challenge,
                           solved=solved, attempts=attempts,
                           solved_at=solved_at)


@challenge_bp.route('/<int:challenge_id>/submit', methods=['POST'])
@login_required
def submit(challenge_id):
    challenge = models.get_enabled_challenge(challenge_id)
    if not challenge:
        abort(404)

    answer = request.form.get('answer', '').strip()
    if not answer:
        flash('请输入答案', 'error')
        return redirect(url_for('challenge.detail', challenge_id=challenge_id))

    correct = services.submit_answer(g.current_user['id'], challenge, answer)
    if correct:
        token = services.generate_completion_token(g.current_user['id'],
                                                   challenge_id)
        flash('恭喜，挑战完成！完成凭证：%s' % token, 'success')
    else:
        flash('答案不正确，请继续尝试', 'error')
    return redirect(url_for('challenge.detail', challenge_id=challenge_id))
