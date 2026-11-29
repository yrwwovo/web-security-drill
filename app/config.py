"""应用配置（全部来自环境变量，见 .env / docker-compose.yml）。"""

import os


class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-only-secret-change-me')

    DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
    DB_PORT = int(os.getenv('DB_PORT', '3306'))
    DB_USER = os.getenv('DB_USER', 'medsecure')
    DB_PASSWORD = os.getenv('DB_PASSWORD', '')
    DB_NAME = os.getenv('DB_NAME', 'medsecure')

    # Q04 隔离数据域（只读最小权限连接）
    Q04_DB_HOST = os.getenv('Q04_DB_HOST', '127.0.0.1')
    Q04_DB_PORT = int(os.getenv('Q04_DB_PORT', '3306'))
    Q04_DB_USER = os.getenv('Q04_DB_USER', 'q04_search_user')
    Q04_DB_PASSWORD = os.getenv('Q04_DB_PASSWORD', '')
    Q04_DB_NAME = os.getenv('Q04_DB_NAME', 'challenge_q04')

    # F13 / F14 观测组件
    # 证据模式与检测规则由 config/detection_rules.yaml 提供，
    # 可用 LAB_EVIDENCE_MODE（raw / masked）与 LAB_RULES_PATH 覆盖，详见 app/security/rules.py。
    EVIDENCE_MODE = os.getenv('LAB_EVIDENCE_MODE', '')
    RULES_PATH = os.getenv('LAB_RULES_PATH', '')

    # Q06 Challenge 文件沙箱目录
    CHALLENGE_ARCHIVE_DIR = os.getenv('CHALLENGE_ARCHIVE_DIR',
                                      '/app/challenge_archive')
