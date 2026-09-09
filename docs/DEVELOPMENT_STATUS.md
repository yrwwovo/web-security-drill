# 开发状态记录（DEVELOPMENT STATUS）

> 更新日期：2026-09-09
> 项目：MedSecure —— 北京工商大学医院预约管理系统（Web 安全攻防演练平台）

## 1. 当前版本

- 版本阶段：**Phase 2.2 — Q01-Q06 Challenge Implementation 已完成**
- 阶段完成记录：Phase 1 ✅；Phase 2.0 ✅；Phase 2.1 ✅；Phase 2.2 Q01-Q06 ✅。
- 正式测试基线：pytest **93/93 ✅**（2026-09-09 接手实测，经用户确认为新正式基线）。
- 分支/基线：本地 Docker 隔离环境（`D:\web-security-drill`）
- 技术栈：Python Flask + MySQL 8 + Docker Compose
- 一键启动：`docker compose up --build`
- 一键重置：`docker compose down -v && docker compose up --build`

## 2. 已实现模块

### Phase 1（正常医院业务系统）
- 用户系统（patient / doctor / admin 三角色 + 权限隔离）
- 科室（15）/ 医生（15）/ 排班 / 预约全流程（事务号源控制）
- 医疗信息综合搜索（医生 / 科室 / 疾病 32 / 症状 22）
- 管理员后台 CRUD
- Light / Dark 双主题 + 北工商蓝色校徽品牌
- 难度分层框架（easy / medium / insane 配置与切换，`/lab/difficulty`）

### Phase 2.0（Security Challenge Framework）
- challenges / challenge_submissions 数据模型
- 隐藏入口 `/challenge`（红队视图，仅展示任务目标）
- 管理后台 `/admin/challenges`（完整元数据 + CRUD + 启用/禁用 + 提交记录）
- Answer Resolver 抽象与注册表（static / 动态数据库 / 沙箱文件）
- 完成凭证 `MS{...}`（服务器端生成）

### Phase 2.1

- ✅ 已完成（阶段状态同步；当前交付已纳入 Phase 2.2 基线）。

### Phase 2.2（Q01–Q06 攻击路径）

| 题号 | 名称 | 难度 | 漏洞类型 | 答案来源 |
| --- | --- | --- | --- | --- |
| Q01 | 遗忘的测试账户 | Easy | 遗留开发工件信息泄露 | 静态哈希（test 邮箱） |
| Q02 | 废弃的旧管理门户 | Easy | Legacy 客户端身份信任缺陷 | 静态哈希（Verification Code） |
| Q03 | 越权的预约详情 | Easy | 水平越权 IDOR（只读） | 动态（医生工号 BTBU-D-1003） |
| Q04 | 历史预约归档 | Medium | SQL 注入（数据库级隔离） | 动态（身份证后六位 154216） |
| Q05 | 医生账户恢复 | Medium | 密码重置业务逻辑缺陷 | 动态（医生工号 BTBU-D-1015） |
| Q06 | 医生端内部文件 | Medium | 路径穿越（沙箱内） | 动态（迁移批次 MED-2026-0713） |

攻击链：游客 → Q01 test 立足点 → Q02 Legacy 门户 → Q03 越权读 → Q04 隔离域注入 → Q05 接管 doctor15 → Q06 沙箱文件。

## 3. 关键安全边界

- **Q01**：仅教学 test 患者账号的遗留工件信息泄露，无额外权限。
- **Q02**：Legacy 模拟门户与真实 `/admin` 隔离，不使用 Flask session、不连接业务数据库、无真实管理能力。
- **Q03**：指定预约详情的水平越权限于读取；取消、修改他人预约仍被拒绝，无垂直提权。
- **Q04**：独立数据库 `challenge_q04` + 最小权限只读用户 `q04_search_user`（仅 `SELECT challenge_q04.*`）；UNION 读主库/框架表被权限拒绝；唯一拼接参数为 doctor_name，其余参数参数化。
- **Q05**：admin 与其他医生禁止在线重置；患者仅可重置与已验证身份一致的账号；仅指定 Challenge 医生 doctor15 可被接管；不涉及角色字段修改。
- **Q06**：文件沙箱 `/app/challenge_archive`；normpath 最终硬边界阻止逃逸（源码 / .env / /etc / 宿主机不可达）。
- **红队/管理员视图分离**：玩家页面不出现漏洞类型、target_key、答案、payload；仅管理员可见。
- **正常业务安全**：业务 SQL 全参数化、权限体系未动；Challenge 漏洞仅存在于指定代码路径。
- 真实 admin（admin/admin123）不属于任何 Challenge。

## 4. 测试状态

- 正式 pytest 基线：**93/93 全部通过**。
- 测试运行方式：**Test Environment Isolation**（2026-09-09 建立，唯一入口 `.\scripts\test.ps1`）

  ```text
  正常开发/演示：docker compose up -d
      web → db（正式 seed / 演示状态，pytest 禁止写入）

  自动化测试：.\scripts\test.ps1
      test-runner → db-test（独立 MySQL 8 + 同一份 database/init.sql，含 challenge_q04 隔离模型）
      测试结束后整个测试栈与数据卷销毁，下轮从干净 seed 开始
  ```

  - `docker-compose.test.yml`（project `medsecure-test`）定义 db-test / test-runner；test-runner 复用现有 Dockerfile 镜像
  - 防误跑保护：`tests/conftest.py::pytest_sessionstart` 要求 `APP_ENV=test` + `TEST_DATABASE_ISOLATED=1` + `DB_HOST=db-test` 三者齐备，否则在写库前 fail fast（exit 1）：
    `Refusing to run destructive tests against development database.`
  - **禁止**再使用 `docker compose exec web python -m pytest tests/`（Challenge 测试为有状态/破坏性安全测试，会污染开发/演示数据库）

- 最近实测（2026-09-09，独立测试栈）：
  - 第一轮 `.\scripts\test.ps1`：`93 passed in 10.89s`（exit 0，测试栈自动销毁）
  - 第二轮 `.\scripts\test.ps1`：`93 passed in 10.54s`（exit 0，重复可运行）
  - 第三轮 `.\scripts\test.ps1`：`93 passed in 10.91s`；第三轮前后开发数据库状态逐项比对一致（challenge_submissions 行数、test/patient1 完成状态、doctor15 密码哈希、业务数据均未变化）

- 覆盖范围：
  - 正常业务回归（预约/搜索/权限/后台 CRUD/并发）
  - 每题的攻击路径缺陷存在性与利用结果
  - 影响边界拦截（越权只读、Q04 权限拒绝、Q05 边界、Q06 逃逸 404）
  - Resolver 正确/错误答案、完成凭证、提交历史
  - 权限前置条件、disabled Challenge 不可用、admin 管理受保护
  - 页面零泄露断言
- 历史记录：此前记录重置后连续两遍测试及六题完整 HTTP 手工链路验证通过；本次未重新执行这些历史验证。

## 5. 当前后续计划（未开始）

**WAF / Blue Team / 自动化红队脚本 / 新 Challenge 均尚未开始。** 以下仅为后续计划，未经用户明确授权不得启动；任何 Agent 不得擅自重构 Challenge Framework / Resolver / Registry。

1. 红队：编写自动化攻击脚本（Python requests），逐题演示攻击链
2. 蓝队：自研 WAF / 恶意流量检测
3. 攻防演示：限时赛制、统一日志、演示脚本
4. 由设计者评审 Q01–Q06 的难度与线索强度，必要时调整
5. 可选：排行榜 / 计分（框架已预留 completion 记录）
