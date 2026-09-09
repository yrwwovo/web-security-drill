"""站内医疗信息综合搜索。"""

from flask import Blueprint, render_template, request

from app.models.search import search_all

search_bp = Blueprint('search', __name__)

HOT_KEYWORDS = ['胃炎', '高血压', '湿疹', '颈椎病', '失眠']


@search_bp.route('/search')
def index():
    q = request.args.get('q', '').strip()
    results = {}
    if q:
        results = search_all(q)
    return render_template('search/results.html', q=q, results=results,
                           hot_keywords=HOT_KEYWORDS)
