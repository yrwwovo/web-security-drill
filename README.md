# MedSecure

医院/诊所在线预约管理系统 —— Web 安全攻防演练平台（Phase 2.2）

## 项目简介

课程项目《题 4：Web 安全攻防演练平台》的红蓝攻防靶场底座：

- 后续目标（计划书 v1.2.0）：接入 RedTeamAgent（AI Agent 驱动，与软件需求课程联动），自动复现 Q01-Q06 并生成证据报告；采用蜜罐式部署、全流量镜像与旁路检测，**只检测、不拦截、不封禁 IP**，支持会话回放与综合演示。
- 当前阶段：**Phase 2.2 — Q01-Q06 Challenge Implementation 已完成**；已具备医院预约业务、Challenge 管理框架与六个教学场景。F13（个人流量复盘）与 F14（多类旁路告警）以原型形态实现：15 条检测规则（9 条结构匹配 + 6 条计数窗口）、规则外置于 `config/detection_rules.yaml`、告警只记录不拦截。
- 阶段状态：Phase 1、Phase 2.0、Phase 2.1、Phase 2.2 均已完成；v1.0 两轮黑盒验收修复已完成（2026-09-11）；正式 pytest 基线为 **144/144 全部通过**（2026-11-29 独立测试栈复验，20.65 秒；历史 105/105 于 2026-10-23）。

> 教学项目：全部为模拟数据，不连接真实医疗服务，仅在本地 Docker 环境运行。

## 技术栈

Python + Flask · MySQL 8 · Flask Templates + HTML/CSS/JS · Docker + Docker Compose

## 快速开始

```bash
docker compose up --build
```

启动后浏览器访问：http://localhost:5000

### 默认账号

| 角色 | 账号 | 密码 |
| --- | --- | --- |
| 管理员 | admin | admin123 |
| 医生 | doctor1 ~ doctor15 | doctor123 |
| 患者 | patient1 | patient123 |

### 一键重置（还原数据库）

```bash
docker compose down -v
docker compose up --build
```

`-v` 删除 MySQL 数据卷，容器再次启动时 `database/init.sql` 自动重新执行。

### 运行测试（独立测试环境）

```powershell
.\scripts\test.ps1
```

自动化测试包含有状态 / 破坏性的安全 Challenge 测试（提交记录写入、Q05 密码重置、接管 doctor15 等），**禁止**在开发/演示容器内直接运行 `docker compose exec web python -m pytest tests/`。

- pytest 内置防误跑保护：检测到开发数据库时立即拒绝执行（fail fast，写库前终止）
- 测试在独立 Docker 测试栈（`docker-compose.test.yml`，project `medsecure-test`）中运行：
  `test-runner` → 独立 `db-test`（MySQL 8 + 同一份 `database/init.sql`，challenge_q04 隔离模型原样复刻）
- 每轮从干净 seed 开始，结束后整个测试栈（含数据卷）自动销毁
- 不影响 `docker compose up` 的开发/演示环境及其数据

## F13 / F14 观测组件（第 13 周原型）

- **F13 个人流量**：患者主动开启录制，记录本人会话对首页 / 科室 / 医生 / 搜索的请求，
  每条请求按 F14 同一套规则打"判定"标签，并提供汇总条、规则分布、可疑请求筛选与 CSV 导出。
- **F14 旁路告警**：响应后置检测，规则写在 `config/detection_rules.yaml`（可热加载），
  同一来源 + 同一规则 + 同一入口在窗口内合并为一条并累加次数；证据列支持原文 / 摘要两种模式。
- 两者都只观测、不拦截，内存存储，重启即清空。

设计说明与演示步骤见 [docs/observability.md](docs/observability.md)。

## 当前能力与边界

已实现：用户系统（患者/医生/管理员）、科室/医生/排班浏览、预约（创建/查看/取消/完成）、医疗信息综合搜索、管理员后台 CRUD、双主题、难度配置切换与 Docker 化部署。

Challenge 能力：任务面板入口 `/admin`（对匿名可见，仅展示编号/标题/任务目标/难度/完成状态；提交答案需登录）、真实系统管理后台 `/system-admin`（含 Challenge 管理 `/system-admin/challenges`，仅 admin）、答案 Resolver / Registry、完成凭证与提交记录，以及 Q01-Q06 六个教学场景。Challenge 进度按红队玩家身份（`challenge_player_id`）记录：从匿名访客阶段即建立，同一玩家在攻击链中切换账号（patient → doctor）后进度保持连续，`user_id` 仅作审计字段。个人资料页为只读展示 + 独立编辑页；历史预约页初始为空且正常查询只返回本人记录；Q05 接管的医生账号可在工作台自然看到自己的工号。正常业务路径应保持安全，故意漏洞仅限指定 Challenge 路径；真实管理员、Q04 独立只读数据域与 Q06 文件沙箱保持既定隔离边界。

已实现（本阶段新增原型）：F13 个人流量复盘 `/patient/traffic`（本人会话内主动录制，记录首页/科室/医生/搜索/预约详情/报告下载与敏感路径探测，按 5 秒密度分档，支持 CSV 导出）；F14 管理员旁路告警 `/system-admin/alerts`（`after_request` 收口检测、只记录不拦截，同来源+同规则+同入口 60 秒内合并计数，证据原文/脱敏双存）。

尚未开始：RedTeamAgent 接入与自动编排、蜜罐式部署、全流量镜像与会话回放（F13 只回放本人录制的请求序列）、压力测试数据集。新 Challenge 为可选进阶项，未经专项批准不新增；真实流量拦截、IP 封禁、复杂计分与排行榜不在当前计划范围内。

## 最新项目计划

当前计划版本为 **v1.2.0（2026-10-15，立项评审整改版）**，代码阶段仍为 Phase 2.2。

- [最新版项目计划书 Word 原件](deliverables/MedSecure项目计划书_v1.2.0.docx)
- [项目计划摘要、五人分工、最低验收线与进度](docs/project_plan.md)
- [交付材料版本说明](deliverables/README.md)

最低交付要求：AI 复现 Q01-Q06 完整攻击链并出报告；靶场全流量镜像与会话回放；SQL 注入与密码爆破旁路检测；独立测试栈基线不回退（当前 144 项）。旁路检测与本人会话复盘已具备原型，其余为后续计划。

## 文档

| 文档 | 内容 |
| --- | --- |
| [docs/DEVELOPMENT_STATUS.md](docs/DEVELOPMENT_STATUS.md) | 当前阶段、正式测试基线与后续计划 |
| [docs/challenges.md](docs/challenges.md) | Q01-Q06 实现状态与边界（仅开发者 / 管理员） |
| [AGENTS.md](AGENTS.md) | Agent 开发约束与 Challenge 边界 |
| [docs/project_plan.md](docs/project_plan.md) | v1.2.0 计划摘要、分工、验收线与里程碑 |
| [docs/requirements.md](docs/requirements.md) | 项目背景、当前范围与 Phase 1 业务需求 |
| [docs/architecture.md](docs/architecture.md) | 系统架构、Flask 模块划分、Docker 拓扑 |
| [docs/database.md](docs/database.md) | 数据库表设计、关系、种子数据 |
