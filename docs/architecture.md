# MedSecure Phase 2.2 架构

> 当前实现为 Phase 2.2。后续路线按项目计划书 v1.2.0 同步（2026-10-23），规划详见 [project_plan.md](project_plan.md)；RedTeamAgent、镜像、回放与旁路检测尚未实现。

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
├── docker-compose.yml          # db + web（后续计划：全流量镜像与旁路检测）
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
│   │   ├── patient/            # profile.html profile_edit.html history.html 等
│   │   ├── doctor/             # dashboard.html schedule.html appointments.html
│   │   └── admin/              # dashboard.html + 各实体列表 / 表单页
│   └── static/
│       ├── css/style.css
│       └── js/legacy_compat.js
├── database/
│   └── init.sql                # schema + 种子数据（唯一数据来源，支持一键重置）
├── docs/
│   ├── requirements.md
│   ├── architecture.md
│   └── database.md
└── tests/                     # 业务、Challenge、安全边界与页面回归测试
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
  1. 安全课程需要 SQL 可见、可控；Q04 指定拼接查询位于独立只读数据域，不影响正常业务
  2. `database/init.sql` 是 schema 唯一来源，避免 ORM 模型与 init.sql 双轨漂移
- 正常业务 SQL 集中在 `app/models/` 并参数化；Challenge 数据访问位于 `app/challenges/`（Q04 经 `app/db_q04.py` 访问 `challenge_q04`），路由层不接触 SQL 字符串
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
- **后续部署规划（未实现）**：按计划书 v1.2.0 采用蜜罐式部署、全流量镜像与旁路检测。演练请求继续到达靶场，流量副本用于识别、标注和回放；不再按旧 WAF 路线引入真实拦截或 IP 封禁。采集组件与镜像方式须在专项设计时确定，当前 Compose 仍仅包含 db / web。

## 6. 后续安全阶段扩展点

| 扩展点 | 用途 |
| --- | --- |
| 现有 HTTP 入口与会话 | RedTeamAgent 黑盒适配 Q01-Q06；限制目标主机/端口，记录证据，关键动作确认 |
| compose 拓扑 | 规划隔离的蜜罐式部署、全流量镜像与会话回放，不改变攻击落地语义 |
| 流量副本与检测规则 | 旁路识别 SQL 注入、密码爆破；只检测、不拦截，不封禁 IP |
| `database/init.sql` | 保持唯一初始化来源，重置即还原数据状态 |
| `scripts/test.ps1` | 独立测试栈验证，144 项基线不回退；新增模块另行补充测试 |
| `scripts/demo_rehearsal.py` | 答辩/演示前的 15 项端到端自检（会话内 test_client，不改库状态） |
| `app/security/rules.py` + `config/detection_rules.yaml` | 旁路检测规则（9 条结构匹配 + 6 条计数窗口），示例接入 F13/F14 |

这些扩展均为待开发计划，不授权扩大 Q01-Q06 边界或重构 Framework / Resolver / Registry。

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
- 预留扩展示例（未接入现有 Challenge；不得据此擅自改变题目或防护边界）：

```python
scenarios = {'easy': ..., 'medium': ..., 'insane': ...}
handler = scenarios[get_difficulty()]
```

- 当前实现：该模块仅包含配置与切换接口，未按 difficulty 改变 Q01-Q06 场景。`/lab/difficulty` 仍未限制 admin，路由保留权限收敛 TODO；不能将该接口描述为已受管理员保护。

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

## 学员个人流量摘要原型

第 13 周的「我的流量」使用应用层请求摘要。患者登录后从顶部导航进入，通过带会话令牌校验的表单开始或停止录制。Flask 请求前后钩子只观察首页、科室列表、医生列表的 GET 请求，记录路由固定值、开始时间、响应状态及处理耗时。按当前登录身份和浏览器录制标识隔离，只在页面展示本人当前会话。

录制五分钟后结束，注销时撤销，最多保留最近 100 条摘要。服务端内存可保留 128 个录制条目，结束 15 分钟后在下次管理读取或操作时回收。个人页按 5 秒聚合已保留的记录。原型基于单个 Flask 应用进程运行，重启清空。采集略过查询参数、Cookie、请求与响应正文及身份凭据。本原型用于课堂正常浏览对照，F13 的全流量镜像与完整会话回放仍待验收。


## F14 应用层旁路告警

F14 原型在应用生成响应后观察正常站内搜索的规则信号和登录失败信号。按来源与账号的派生标识统计短时失败，同一统计窗口仅提示一次。仅保留最近 100 条告警摘要，来源统计有容量上限，容器重启清空。原始搜索内容、账号、凭据与来源标识不进入告警视图。检测异常时原业务响应照常返回。

管理后台在 /system-admin/alerts 提供实时摘要和明确标记的演示样例，均要求管理员权限。原型只观测指定应用入口，全流量镜像接入与跨会话旁路联调仍待验收。

### 请求详情与告警证据

个人流量录制增加站内搜索，仅展示当前登录会话提交的普通词语。搜索值最多展示 80 字符，允许字母和空格。包含其他字符、命中检测规则或过长的输入仅显示已隐藏；其他路由仍只采集摘要。管理员告警附带脱敏证据：搜索显示字段名与输入长度；登录失败显示失败次数与本组关联请求时间。认证字段值、原始可疑输入和请求头不保存。

个人流量页同时展示每 5 秒正常请求的密集程度。一条为低、两到三条为中、四条及以上为高，仅统计已保留的正常浏览记录。搜索内容被隐藏的条目仍留在时间线，但不计入密集程度。分档与管理员检测规则无关。
