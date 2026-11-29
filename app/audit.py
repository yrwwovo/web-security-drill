"""审计留痕（SRS v1.1.0 G10-01 / G10-02 / UC-07 要求的最小实现）。

以 JSON 行写入服务端日志（`docker compose logs web` 可见），供评审抽查与后续
旁路检测/证据模块消费。只记录事件与最小上下文，绝不记录密码、答案明文。

事件约定：
- role_field_ignored  注册请求携带角色字段被忽略（G10-01）
- forbidden           角色不符导致越权访问被拒绝（G10-01）
- challenge_submit    挑战答案提交与校验结果（UC-07，作为证据链的补充）
"""

import json
import logging

from flask import g, request, session

logger = logging.getLogger("medsecure.audit")


def _client_ip():
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "-"


def record(event, **fields):
    """记录一条审计事件；任何异常都不影响业务主流程。"""
    try:
        payload = {
            "event": event,
            "ip": _client_ip(),
            "method": request.method,
            "path": request.path,
        }
        user = getattr(g, "current_user", None)
        if user:
            payload["user_id"] = user["id"]
            payload["username"] = user["username"]
            payload["role"] = user["role"]
        else:
            payload["user_id"] = session.get("user_id")
        payload["player_id"] = session.get("challenge_player_id")
        payload.update(fields)
        logger.warning("[AUDIT] %s", json.dumps(payload, ensure_ascii=False, sort_keys=True))
    except Exception:  # noqa: BLE001 - 审计不得影响业务
        return
