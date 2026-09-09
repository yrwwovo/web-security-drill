"""Q06 Challenge 文件沙箱（医生历史检查报告归档）。"""

import os

from flask import current_app


def archive_dir():
    return current_app.config['CHALLENGE_ARCHIVE_DIR']


def list_reports():
    reports_dir = os.path.join(archive_dir(), 'reports')
    if not os.path.isdir(reports_dir):
        return []
    return sorted(
        f for f in os.listdir(reports_dir)
        if os.path.isfile(os.path.join(reports_dir, f)))
