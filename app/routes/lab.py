"""Web Security Lab 难度设置接口（Phase 1 预留）。"""

from flask import Blueprint, jsonify, redirect, render_template, request, url_for

from app.security.difficulty import (
    DIFFICULTIES,
    DIFFICULTY_LABELS,
    get_difficulty,
    set_difficulty,
)

lab_bp = Blueprint('lab', __name__, url_prefix='/lab')


@lab_bp.route('/difficulty', methods=['GET'])
def difficulty_page():
    current = get_difficulty()
    return render_template(
        'lab/difficulty.html',
        current=current,
        current_label=DIFFICULTY_LABELS[current],
        levels=[(value, DIFFICULTY_LABELS[value]) for value in DIFFICULTIES],
    )


@lab_bp.route('/difficulty', methods=['POST'])
def difficulty_switch():
    """切换难度。支持表单提交与 JSON 请求。

    TODO: 用户系统完成后，此接口应限制为 admin 角色访问。
    """
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        new_value = payload.get('difficulty')
    else:
        new_value = request.form.get('difficulty')

    new_value = str(new_value or '').strip().lower()
    if new_value not in DIFFICULTIES:
        if request.is_json:
            return jsonify({'ok': False, 'error': 'invalid difficulty'}), 400
        return '无效的难度值', 400

    set_difficulty(new_value)

    if request.is_json:
        return jsonify({'ok': True, 'difficulty': new_value})
    return redirect(url_for('lab.difficulty_page'))
