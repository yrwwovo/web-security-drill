"""数据库连接管理。

每请求建立一次 MySQL 连接（存于 Flask g），请求结束自动关闭。
所有业务 SQL 应集中在 app/models/ 中，通过本模块的助手函数执行。
"""

import pymysql
from flask import current_app, g
from pymysql.cursors import DictCursor


def get_db():
    """获取当前请求的数据库连接（惰性建立）。"""
    if 'db' not in g:
        g.db = pymysql.connect(
            host=current_app.config['DB_HOST'],
            port=current_app.config['DB_PORT'],
            user=current_app.config['DB_USER'],
            password=current_app.config['DB_PASSWORD'],
            database=current_app.config['DB_NAME'],
            charset='utf8mb4',
            cursorclass=DictCursor,
            autocommit=False,
        )
    return g.db


def close_db(exc=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_app(app):
    app.teardown_appcontext(close_db)


def query_all(sql, args=None):
    """查询多行，返回 dict 列表。"""
    cur = get_db().cursor()
    cur.execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return rows


def query_one(sql, args=None):
    """查询单行，返回 dict；无结果返回 None。"""
    cur = get_db().cursor()
    cur.execute(sql, args)
    row = cur.fetchone()
    cur.close()
    return row


def execute(sql, args=None):
    """执行写操作并提交，返回 (lastrowid, rowcount)。"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute(sql, args)
    conn.commit()
    last_id = cur.lastrowid
    affected = cur.rowcount
    cur.close()
    return last_id, affected
