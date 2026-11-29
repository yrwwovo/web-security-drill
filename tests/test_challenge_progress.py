"""挑战面板进度统计（SRS v1.1.0 4.3：挑战面板提供进度统计）。"""

import re


def test_challenge_index_shows_progress(client, app):
    resp = client.get('/admin')
    assert resp.status_code == 200
    text = resp.get_data(as_text=True)

    match = re.search(r'已完成\s*(\d+)\s*/\s*(\d+)', text)
    assert match, '挑战面板应显示“已完成 x / y”进度统计'

    solved, total = int(match.group(1)), int(match.group(2))
    with app.app_context():
        from app.db import query_one
        enabled = query_one('SELECT COUNT(*) AS c FROM challenges WHERE enabled = 1')['c']
    assert total == enabled, '进度统计分母应等于启用题目数'
    assert 0 <= solved <= enabled
