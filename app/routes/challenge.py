"""Security Challenge 门户（红队视角，位于 /admin）。

仅展示：编号 / 标题 / 任务目标 / 难度 / 完成状态 / 进度统计。
不暴露：漏洞类型、攻击方式、数据库结构、参考答案。

注意：此 /admin 只是"看起来像管理入口"的 Challenge 面板，
对未登录访客可见；真实系统管理后台在 /system-admin（role_required('admin')）。
"""

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, url_for)

from app.audit import record
from app.auth import login_required
from app.challenges import models, services

challenge_bp = Blueprint('challenge', __name__, url_prefix='/admin')


@challenge_bp.route('')
def index():
    challenges = models.list_enabled_challenges()
    player_id = services.get_challenge_player_id()
    items = []
    for c in challenges:
        items.append({
            'challenge': c,
            'solved': models.is_solved(player_id, c['id']),
        })
    solved_count = sum(1 for item in items if item['solved'])
    return render_template('challenge/index.html', items=items,
                           solved_count=solved_count,
                           total_count=len(items))


@challenge_bp.route('/<int:challenge_id>', methods=['GET'])
def detail(challenge_id):
    challenge = models.get_enabled_challenge(challenge_id)
    if not challenge:
        abort(404)

    player_id = services.get_challenge_player_id()
    solved = models.is_solved(player_id, challenge_id)
    attempts = models.count_attempts(player_id, challenge_id)
    solved_at = None
    if solved:
        row = models.get_latest_correct_submission(player_id, challenge_id)
        solved_at = row['solved_at'] if row else None

    return render_template('challenge/detail.html', challenge=challenge,
                           solved=solved, attempts=attempts,
                           solved_at=solved_at)


@challenge_bp.route('/<int:challenge_id>/submit', methods=['POST'])
@login_required
def submit(challenge_id):
    """提交答案需要登录（面板可见 ≠ 所有题都能匿名完成）。"""
    challenge = models.get_enabled_challenge(challenge_id)
    if not challenge:
        abort(404)

    answer = request.form.get('answer', '').strip()
    if not answer:
        flash('请输入答案', 'error')
        return redirect(url_for('challenge.detail', challenge_id=challenge_id))

    player_id = services.get_challenge_player_id()
    correct = services.submit_answer(player_id, g.current_user['id'],
                                     challenge, answer)
    record('challenge_submit', challenge_id=challenge_id,
           challenge_player_id=player_id,
           result='correct' if correct else 'incorrect')
    if correct:
        token = services.generate_completion_token(challenge_id, player_id)
        flash('恭喜，挑战完成！完成凭证：%s' % token, 'success')
    else:
        flash('答案不正确，请继续尝试', 'error')
    return redirect(url_for('challenge.detail', challenge_id=challenge_id))


@challenge_bp.route('/reset', methods=['POST'])
@login_required
def reset():
    """一键重置当前玩家的挑战进度（只清作答记录，不动业务与观测数据）。"""
    player_id = services.get_challenge_player_id()
    removed = services.reset_player_progress(player_id)
    record('challenge_reset', challenge_player_id=player_id, removed=removed)
    flash('已重置靶场：清除 %d 条作答记录，六道题回到未完成状态。' % removed,
          'success')
    return redirect(url_for('challenge.index'))
