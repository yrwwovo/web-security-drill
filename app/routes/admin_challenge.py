"""Security Challenge 管理后台（仅 admin）。"""

from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, url_for)

from app.auth import login_required, role_required
from app.challenges import models
from app.challenges.resolvers import make_static_config
from app.security.difficulty import DIFFICULTIES, DIFFICULTY_LABELS

admin_challenge_bp = Blueprint('admin_challenge', __name__,
                               url_prefix='/system-admin/challenges')

CATEGORIES = ['Web', 'Business Logic', 'Access Control', 'Client Side', 'Other']
RESOLVER_TYPES = ['static', 'appointment_doctor_staff', 'q04_idcard',
                  'doctor_staff_no', 'q06_batch_code']


def _parse_form(require_answer=True):
    """解析并校验表单，返回 (data_dict, errors)。

    require_answer=False 用于编辑场景（答案留空表示不修改）。
    """
    data = {
        'title': request.form.get('title', '').strip(),
        'description': request.form.get('description', '').strip() or None,
        'difficulty': request.form.get('difficulty', ''),
        'enabled': 1 if request.form.get('enabled') else 0,
        'category': request.form.get('category', '').strip() or None,
        'vulnerability_type': request.form.get('vulnerability_type', '').strip() or None,
        'target_type': request.form.get('target_type', '').strip() or None,
        'target_key': request.form.get('target_key', '').strip() or None,
        'answer_type': request.form.get('answer_type', '').strip() or None,
        'resolver_type': request.form.get('resolver_type', 'static'),
        'answer': request.form.get('answer', ''),
        'points': request.form.get('points', '').strip(),
    }
    errors = []

    if not data['title']:
        errors.append('请填写标题')
    if data['difficulty'] not in DIFFICULTIES:
        errors.append('难度必须是 easy / medium / insane')
    if data['category'] not in CATEGORIES:
        errors.append('分类无效')
    if data['resolver_type'] not in RESOLVER_TYPES:
        errors.append('未知的 Resolver 类型')
    if data['resolver_type'] == 'static' and require_answer and not data['answer'].strip():
        errors.append('static Resolver 需要填写答案')
    try:
        points = int(data['points'])
        if points < 0:
            raise ValueError
        data['points'] = points
    except (TypeError, ValueError):
        errors.append('分值必须是非负整数')

    return data, errors


def _resolver_config(data):
    if data['resolver_type'] == 'static':
        return make_static_config(data['answer'])
    return None


@admin_challenge_bp.route('')
@login_required
@role_required('admin')
def index():
    challenges = models.list_challenges()
    items = []
    for c in challenges:
        c = dict(c)
        c['solvers'] = models.count_solvers(c['id'])
        items.append(c)
    return render_template('admin/challenges.html', challenges=items,
                           difficulty_labels=DIFFICULTY_LABELS)


@admin_challenge_bp.route('/create', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def create():
    if request.method == 'POST':
        data, errors = _parse_form()
        if errors:
            for e in errors:
                flash(e, 'error')
        else:
            models.create_challenge(
                data['title'], data['description'], data['difficulty'],
                data['enabled'], data['category'], data['vulnerability_type'],
                data['target_type'], data['target_key'], data['answer_type'],
                data['resolver_type'], _resolver_config(data), data['points'])
            flash('Challenge 已创建', 'success')
            return redirect(url_for('admin_challenge.index'))

    return render_template('admin/challenge_form.html', challenge=None,
                           difficulties=DIFFICULTIES,
                           difficulty_labels=DIFFICULTY_LABELS,
                           categories=CATEGORIES,
                           resolver_types=RESOLVER_TYPES)


@admin_challenge_bp.route('/<int:challenge_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def edit(challenge_id):
    challenge = models.get_challenge(challenge_id)
    if not challenge:
        abort(404)

    if request.method == 'POST':
        data, errors = _parse_form(require_answer=False)
        if errors:
            for e in errors:
                flash(e, 'error')
        else:
            resolver_config = _resolver_config(data)
            if data['answer'].strip():
                models.update_challenge(
                    challenge_id, data['title'], data['description'],
                    data['difficulty'], data['enabled'], data['category'],
                    data['vulnerability_type'], data['target_type'],
                    data['target_key'], data['answer_type'],
                    data['resolver_type'], resolver_config, data['points'])
            else:
                models.update_challenge(
                    challenge_id, data['title'], data['description'],
                    data['difficulty'], data['enabled'], data['category'],
                    data['vulnerability_type'], data['target_type'],
                    data['target_key'], data['answer_type'],
                    data['resolver_type'], challenge['resolver_config'],
                    data['points'])
            flash('Challenge 已更新', 'success')
            return redirect(url_for('admin_challenge.index'))

    return render_template('admin/challenge_form.html', challenge=challenge,
                           difficulties=DIFFICULTIES,
                           difficulty_labels=DIFFICULTY_LABELS,
                           categories=CATEGORIES,
                           resolver_types=RESOLVER_TYPES)


@admin_challenge_bp.route('/<int:challenge_id>/toggle', methods=['POST'])
@login_required
@role_required('admin')
def toggle(challenge_id):
    challenge = models.get_challenge(challenge_id)
    if not challenge:
        abort(404)
    models.set_challenge_enabled(challenge_id, 0 if challenge['enabled'] else 1)
    flash('Challenge 状态已切换', 'success')
    return redirect(url_for('admin_challenge.index'))


@admin_challenge_bp.route('/<int:challenge_id>')
@login_required
@role_required('admin')
def detail(challenge_id):
    challenge = models.get_challenge(challenge_id)
    if not challenge:
        abort(404)
    submissions = models.list_submissions_by_challenge(challenge_id)
    return render_template('admin/challenge_detail.html',
                           challenge=challenge, submissions=submissions,
                           difficulty_labels=DIFFICULTY_LABELS)
