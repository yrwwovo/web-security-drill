"""pytest 公共夹具。

测试针对真实 MySQL（独立测试栈内运行，入口：scripts/test.ps1）。
假设数据库处于种子状态（database/init.sql），测试尽量自清理、可重复运行。

防误跑保护：本套测试包含有状态/破坏性安全 Challenge 测试
（challenge_submissions 写入、Q05 密码重置等），禁止在开发/演示数据库上运行。
pytest_sessionstart 会检查测试环境标识，不满足则 fail fast。
"""

import os
import uuid

import pytest

from app import create_app


def pytest_sessionstart(session):
    """防误跑保护：必须在独立测试栈（db-test）中运行。

    三个标识缺一不可（docker-compose.test.yml 的 test-runner 会注入）：
      APP_ENV=test
      TEST_DATABASE_ISOLATED=1
      DB_HOST=db-test
    不满足则立即终止（在任何测试写入数据库之前）。
    """
    app_env = os.getenv('APP_ENV', '')
    isolated = os.getenv('TEST_DATABASE_ISOLATED', '')
    db_host = os.getenv('DB_HOST', '')
    if app_env != 'test' or isolated != '1' or db_host != 'db-test':
        pytest.exit(
            'Refusing to run destructive tests against development database. '
            'Use the isolated test command instead: scripts/test.ps1',
            returncode=1)


@pytest.fixture()
def app():
    app = create_app()
    app.config['TESTING'] = True
    return app


@pytest.fixture()
def client(app):
    with app.test_client() as c:
        yield c


def login(client, username, password, follow=True):
    return client.post('/login', data={'username': username, 'password': password},
                       follow_redirects=follow)


def register(client, username='', password='testpass123', name='Test User',
             gender='male'):
    if not username:
        username = 't_%s' % uuid.uuid4().hex[:10]
    return client.post('/register', data={
        'username': username, 'password': password, 'confirm': password,
        'name': name, 'gender': gender,
    }, follow_redirects=True)


@pytest.fixture()
def patient_client(client):
    """注册并登录一个全新的随机患者。"""
    register(client)
    return client
