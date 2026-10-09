# MedSecure Phase 2.2 架构

## 1. 总体架构

```text
浏览器（宿主机）
    ↓ http://localhost:5000
web 容器（Flask）
    ↓ 内部网络 :3306
db 容器（MySQL 8）
```

## 2. 目录结构

```text
D:\web-security-drill\
├── README.md
├── Dockerfile                  # web 镜像构建
├── docker-compose.yml          # db + web（预留 waf service 位置）
├── .env                        # compose 变量（DB 密码、SECRET_KEY 等）
├── .env.example                # 变量样例
├── .gitignore
├── app/
│   ├── run.py                  # 容器入口：app.run(host=0.0.0.0)
│   ├── __init__.py             # create_app() 应用工厂，注册蓝图、错误处理
│   ├── config.py               # 配置类，全部从环境变量读取
│   ├── db.py                   # MySQL 连接管理（每请求一个连接）+ 查询助手
│   ├── auth.py                 # login_required / role_required 装饰器、current_user
│   ├── models/                 # 正常业务数据访问层（纯函数 + 参数化 SQL）
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── department.py
│   │   ├── doctor.py
│   │   ├── schedule.py
│   │   └── appointment.py
│   ├── challenges/             # Challenge Framework / Resolver / Registry 与指定查询
│   ├── routes/                 # 正常业务、Challenge、Legacy、恢复流程等蓝图
│   │   ├── __init__.py
│   │   ├── auth.py             # 注册 / 登录 / 登出
│   │   ├── main.py             # 首页 / 科室 / 医生（公开页）
│   │   ├── patient.py          # 个人资料 / 预约
│   │   ├── doctor.py           # 医生视图
│   │   ├── admin.py            # 真实系统管理后台（/system-admin）
│   │   ├── admin_challenge.py  # Challenge 管理（/system-admin/challenges）
│   │   ├── challenge.py        # Challenge 玩家面板（/admin）
│   │   ├── legacy.py           # Q02 Legacy 模拟门户
│   │   └── recovery.py         # 账户恢复与 Q05 指定路径
│   ├── templates/
│   │   ├── base.html
│   │   ├── auth/               # login.html register.html
│   │   ├── main/               # index.html departments.html department_detail.html doctors.html doctor_detail.html
│   │   ├── patient/            # profile.html book.html appointments.html
│   │   ├── doctor/             # dashboard.html schedule.html appointments.html
│   │   └── admin/              # dashboard.html + 各实体列表 / 表单页
│   └── static/
│       ├── css/style.css
│       └── js/main.js
├── database/
│   └── init.sql                # schema + 种子数据（唯一数据来源，支持一键重置）
├── docs/
│   ├── requirements.md
│   ├── architecture.md
│   └── database.md
└── tests/
    └── test_smoke.py           # 基本冒烟测试
```

## 3. Flask 模块划分

| 模块 | 职责 |
| --- | --- |
| `app/__init__.py` | create_app() 工厂：读配置、初始化 db、注册蓝图、错误处理 |
| `app/config.py` | 配置类（DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME / SECRET_KEY），全部来自环境变量 |
| `app/db.py` | 连接管理：每请求建立连接存于 Flask `g`，请求结束关闭；提供 query_all / query_one / execute 助手 |
| `app/auth.py` | 会话登录态：`login_required`、`role_required` 装饰器，`current_user` |
| `app/models/` | 正常业务数据访问层：SQL 集中于此并保持参数化 |
| `app/challenges/` | Challenge Framework、Resolver、Registry，以及 Q04 指定的隔离查询 |
| `app/routes/` | 视图层：解析请求、调用数据访问层并渲染模板；不直接写 SQL |

## 4. 数据库访问策略

- **不使用 ORM**，使用 PyMySQL + 手写 SQL（Phase 1 全部参数化）
- 原因：
  1. 安全课程需要 SQL 可见、可控，便于后续在指定函数中故意引入 SQLi
  2. `database/init.sql` 是 schema 唯一来源，避免 ORM 模型与 init.sql 双轨漂移
- 所有 SQL 集中在 `app/models/`，路由层不接触 SQL 字符串
- 数据库访问集中管理、业务逻辑与页面分离、配置与代码分离

## 5. Docker 拓扑

```yaml
services:
  db:        # mysql:8.0
    - named volume: mysql_data
    - healthcheck: mysqladmin ping（web 依赖其 healthy）
    - 挂载 ./database/init.sql → /docker-entrypoint-initdb.d/
  web:       # Flask（Dockerfile 构建）
    - depends_on: db (service_healthy)
    - ports: 5000:5000
    - env: DB_HOST=db 等
```

- 网络：compose 默认网络
- **重置机制**：`docker compose down -v`（删除 mysql_data 卷）→ 再 `up`，init.sql 自动重新执行，实现靶场一键还原
- **未来 WAF 预留**：后续新增 waf service，将端口映射从 web 迁移到 waf（host → waf → web），应用代码不受影响；当前 compose 按可插入结构编写

## 6. 后续安全阶段扩展点

| 扩展点 | 用途 |
| --- | --- |
| `app/models/` 各函数 | 针对指定功能引入故意漏洞（一处一漏洞，可单独演示与修复） |
| `app/db.py` | 预留请求记录位置（后续记录攻击流量） |
| compose 拓扑 | 插入 waf service |
| `database/init.sql` | 重置即还原数据状态 |
| `app/auth.py` | 后续攻防演示的权限相关点集中于此 |

## 7. 难度分层机制（Web Security Lab 预留）

三档难度：**easy / medium / insane**。

- 配置：环境变量 `LAB_DIFFICULTY`（默认 easy），运行期进程内全局切换，重启容器恢复默认
- 模块：`app/security/difficulty.py`（数据结构与读写，纯 Python 无依赖）
- 接口：`app/routes/lab.py` 蓝图（url_prefix=/lab）
  - `GET /lab/difficulty` 难度设置页面
  - `POST /lab/difficulty` 切换难度（支持表单与 JSON 两种提交方式）
- 切换方式：
  1. 环境变量：修改 `.env` 中 `LAB_DIFFICULTY` 后重启
  2. 运行时：访问 `/lab/difficulty` 页面切换，或 `POST /lab/difficulty`（JSON: `{"difficulty": "medium"}`）
- 后续扩展：每个漏洞针对不同 difficulty 实现不同场景与防护强度：

```python
scenarios = {'easy': ..., 'medium': ..., 'insane': ...}
handler = scenarios[get_difficulty()]
```

- Phase 1 状态：仅预留配置与切换接口，**不含任何漏洞场景**；待用户系统完成后该接口将限制为 admin 访问

## 8. Security Challenge Framework（Phase 2.0）

双层结构：第一层为正常医院预约系统，第二层为隐藏的 Security Challenge 系统（路由存在但不出现在导航，红队通过信息收集发现）。

- 模块：`app/challenges/`（models / resolvers / registry / services）
- 红队视图：`app/routes/challenge.py`（`/admin`、`/admin/<id>`、`POST /admin/<id>/submit`，面板对匿名可见、仅展示编号/标题/任务目标/难度/完成状态，提交需登录；与真实管理后台分离）
- 管理视图：`app/routes/admin_challenge.py`（`/system-admin/challenges`，仅 admin，完整元数据 + CRUD + 启用/禁用）
- 答案验证链路：Challenge → Resolver（registry 按 resolver_type 分发）→ 期望答案 → 用户提交 → Correct/Incorrect；StaticAnswerResolver（答案以 sha256 哈希存 resolver_config）与动态 Resolver（数据库 / 沙箱文件）并存
- 完成凭证：答对后由服务器端 `generate_completion_token()` 生成（Flag 规则后续设计）
- 提交记录：`challenge_submissions` 只记 result，不记答案内容
- 难度：Challenge 的 difficulty 属性，取值与现有 Difficulty 框架（easy/medium/insane）一致
- 安全边界：Challenge 管理全部 admin 权限 + 参数化 SQL；"隐藏入口"是设计元素，不是认证绕过
