"""
Web Security Lab 难度分层机制（Phase 1 仅预留配置与切换，不含任何漏洞实现）。

三档难度：
- easy   ：入门场景，防护弱 / 漏洞易利用
- medium ：进阶场景，部分防护
- insane ：地狱场景，强防护 / 漏洞极难利用

全局配置：
- 默认难度取自环境变量 LAB_DIFFICULTY（未设置时为 easy）
- 运行期可通过接口 /lab/difficulty 切换（进程内全局，重启容器后恢复默认值）

后续扩展方式（Phase 2+）：
每个漏洞针对不同 difficulty 实现不同安全场景与防护强度，例如：

    scenarios = {'easy': ..., 'medium': ..., 'insane': ...}
    handler = scenarios[get_difficulty()]
"""

import os
from threading import Lock

DIFFICULTY_EASY = 'easy'
DIFFICULTY_MEDIUM = 'medium'
DIFFICULTY_INSANE = 'insane'

DIFFICULTIES = [DIFFICULTY_EASY, DIFFICULTY_MEDIUM, DIFFICULTY_INSANE]

DIFFICULTY_LABELS = {
    DIFFICULTY_EASY: 'Easy（入门）',
    DIFFICULTY_MEDIUM: 'Medium（进阶）',
    DIFFICULTY_INSANE: 'Insane（地狱）',
}

_default = os.getenv('LAB_DIFFICULTY', DIFFICULTY_EASY).strip().lower()
if _default not in DIFFICULTIES:
    _default = DIFFICULTY_EASY

_current = _default
_lock = Lock()


def get_difficulty():
    """返回当前难度（easy / medium / insane）。"""
    with _lock:
        return _current


def set_difficulty(value):
    """切换当前难度。非法值抛出 ValueError。"""
    global _current
    value = str(value).strip().lower()
    if value not in DIFFICULTIES:
        raise ValueError(f'无效的难度值: {value!r}，可选: {DIFFICULTIES}')
    with _lock:
        _current = value
    return _current


def reset_difficulty():
    """重置为环境变量默认难度。"""
    return set_difficulty(_default)
