"""Q04 隔离数据域连接（数据库用户 q04_search_user，仅 SELECT challenge_q04.*）。

与主业务数据库连接完全分离：即使 Q04 指定路径的 SQLi 被完整利用，
该连接也没有任何主库/其他数据库的读取权限。
"""

import pymysql
from flask import current_app, g
from pymysql.cursors import DictCursor


def get_q04_db():
    if 'q04_db' not in g:
        g.q04_db = pymysql.connect(
            host=current_app.config['Q04_DB_HOST'],
            port=current_app.config['Q04_DB_PORT'],
            user=current_app.config['Q04_DB_USER'],
            password=current_app.config['Q04_DB_PASSWORD'],
            database=current_app.config['Q04_DB_NAME'],
            charset='utf8mb4',
            cursorclass=DictCursor,
            autocommit=True,
        )
    return g.q04_db


def close_q04_db(exc=None):
    db = g.pop('q04_db', None)
    if db is not None:
        db.close()


def init_app(app):
    app.teardown_appcontext(close_q04_db)


def q04_query_all(sql, args=None):
    cur = get_q04_db().cursor()
    cur.execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return rows


def q04_query_one(sql, args=None):
    cur = get_q04_db().cursor()
    cur.execute(sql, args)
    row = cur.fetchone()
    cur.close()
    return row
