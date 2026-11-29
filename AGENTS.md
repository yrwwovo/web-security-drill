# MedSecure 项目开发规则

Web 安全攻防演练平台（课程题 4）—— 当前阶段：**Phase 2.2 — Q01-Q06 Challenge Implementation 已完成**（医院/诊所在线预约管理系统与教学 Challenge；v1.0 两轮黑盒验收修复已完成，2026-09-11）。

正式 pytest 基线：**144/144 全部通过**（2026-11-29，独立测试栈复验，20.65 秒；历史 105/105 于 2026-10-23，复验记录见开发状态文档）。Phase 1、Phase 2.0、Phase 2.1、Phase 2.2 均已完成；F13 个人流量复盘与 F14 多类旁路告警以原型形态完成（15 条检测规则、34 项检测用例），F12 RedTeamAgent 与压力测试数据集尚未开始。最新规划依据为 `deliverables/MedSecure项目计划书_v1.2.0.docx`，摘要与分工见 `docs/project_plan.md`。计划同步不代表已进入后续开发阶段。

## 项目结构

```text
D:\web-security-drill\
├── README.md                  # 项目说明、快速开始、默认账号
├── Dockerfile                 # web 镜像
├── docker-compose.yml         # db + web（后续计划：全流量镜像与旁路检测）
├── .env / .env.example        # compose 变量
├── app/                       # Flask 应用
│   ├── run.py                 # 入口
│   ├── __init__.py            # create_app() 工厂
│   ├── config.py              # 配置（环境变量）
│   ├── db.py                  # MySQL 连接管理
│   ├── auth.py                # 登录/角色装饰器
│   ├── security/              # Web Security Lab 难度分层（easy/medium/insane）
│   ├── models/                # 正常业务数据访问层
│   ├── challenges/            # Challenge Framework / Resolver / Registry 与指定查询
│   ├── routes/                # 业务、Challenge、Legacy、恢复流程等蓝图
│   ├── templates/             # base + auth/main/patient/doctor/admin
│   └── static/                # css / js
├── database/init.sql          # schema + 种子数据（唯一来源，重置即还原）
├── files/challenge_archive/   # Q06 沙箱种子文件
├── docs/                      # 需求、架构、数据库、Challenge 与开发状态
└── tests/                     # 测试
```

## 常用命令

```bash
# 启动（首次或代码变更后加 --build）
docker compose up --build

# 后台启动
docker compose up -d --build

# 停止（保留数据库数据）
docker compose down

# 一键重置（删除数据卷，init.sql 重新执行，还原种子数据）
docker compose down -v && docker compose up --build

# 查看日志
docker compose logs -f web
docker compose logs -f db

# 进入 web 容器
docker compose exec web sh

# 运行测试（独立测试环境，唯一入口）
.\scripts\test.ps1

# 禁止：在开发/演示容器内直接运行 pytest（会污染开发数据库，已被防误跑保护拒绝）
# docker compose exec web python -m pytest tests/   <- 不要这样做
```

## 开发规则（必须遵守）

1. **严格按 Phase 开发，不得擅自进入下一阶段。**
2. 当前已完成 Q01-Q06；未经用户明确授权，不得启动 RedTeamAgent、蜜罐式部署、旁路检测或新增 Challenge、漏洞场景、攻防赛制、复杂日志、计分系统。后续路线为 AI Agent 编排与证据报告、全流量镜像和会话回放、只检测不拦截的旁路告警；不得按旧 WAF 路线引入真实拦截或 IP 封禁。
3. 数据库 schema 唯一来源是 `database/init.sql`；不要依赖 Flask 启动时自动建表。
4. 正常业务 SQL 集中在 `app/models/` 并使用参数化查询；Challenge 数据访问保持现有 `app/challenges/` 划分，路由层不直接写 SQL。唯一已指定的 SQL 拼接例外是 Q04 隔离查询的 `doctor_name` 参数，不得扩散到其他参数或正常业务。
5. 每完成一个阶段先测试并汇报结果，不要一次性生成整个项目。
6. 设计变更先更新 `docs/` 下对应文档，再写代码。
7. 文档与注释使用中文。
8. 保持模块化与现有扩展点，不要过度工程化；**后续任何 Agent 未经用户明确授权，不得擅自重构 Challenge Framework / Resolver / Registry**。
9. Web Security Lab 难度分层（easy / medium / insane）保持现有配置与切换接口（`app/security/`、`/lab/difficulty`）；不得据此擅自扩展或改变 Challenge 设计。
10. **正常业务路径应保持安全，漏洞只存在于指定 Challenge 路径**；保留正常业务的参数化查询、身份认证、角色与操作归属校验。
11. **测试隔离（Test Environment Isolation）**：pytest 只能通过 `.\scripts\test.ps1` 在独立测试栈（`docker-compose.test.yml`，project `medsecure-test`，db-test + test-runner）中运行；`tests/conftest.py` 的防误跑保护要求 `APP_ENV=test`、`TEST_DATABASE_ISOLATED=1`、`DB_HOST=db-test` 三者齐备。禁止在开发/演示环境运行 pytest、禁止为绕过保护修改环境标识检查、禁止用重置开发数据库代替测试隔离。
12. **开发日志维护**：完成以下任一事项后，必须在 `docs/DEVELOPMENT_JOURNAL.md` 追加一条记录（统一模板：类型/背景/问题/分析/实现方案/关键修改/验证/结果/工程意义/后续）：新功能、新 Challenge、重要 Debug、架构修改、数据库修改、权限修改、测试架构修改、安全隔离修改、重要 UI 重构。不记录 typo、小 CSS 间距、无意义格式化、单纯 rename 等不影响设计的小改动；保持"少而有价值"。
13. **路径约定（v1.0.x 起）**：`/admin` 是 Challenge 玩家面板（对匿名可见，提交需登录），不是真实管理后台；真实系统管理后台在 `/system-admin`（含 `/system-admin/challenges` Challenge 管理），必须保持 `role_required('admin')` 保护。不要把真实管理功能放到 `/admin` 下，也不要给玩家面板任何真实管理能力。

## Q01-Q06 关键边界（必须保持）

| Challenge | 指定范围与边界 |
| --- | --- |
| Q01 | 遗留前端工件仅暴露教学 test 患者账号；其权限与普通 patient 一致，不涉及其他账号或提权。 |
| Q02 | Legacy 门户仅为模拟页面，不使用 Flask session、不连接业务数据库、不提供真实管理能力；Legacy 身份不能访问真实管理后台 `/system-admin`。 |
| Q03 | 指定预约详情读取存在水平越权；只读，不得允许取消、修改他人预约或垂直提权。 |
| Q04 | 仅 `doctor_name` 为指定拼接参数，`visit_date` / `status` 保持参数化；使用独立 `challenge_q04` 数据库及只读 `q04_search_user`，不得读取主业务库或框架表。 |
| Q05 | 仅指定 Challenge 医生 doctor15 可被跨账号重置；admin 与其他医生禁止在线重置；患者只能重置已验证身份对应账号，不修改角色字段。 |
| Q06 | 仅医生可访问报告下载；指定文件访问缺陷限于 `/app/challenge_archive` 沙箱，最终规范化路径校验必须阻止逃逸到源码、环境配置、系统文件或宿主机。 |

真实 admin 不属于任何 Challenge。玩家任务页面不得泄露答案、漏洞类型、`target_key` 或 payload；管理元数据仅管理员可见。答案由服务端 Resolver 验证，完成凭证由服务端生成，保持现有 Framework / Resolver / Registry 约定。
