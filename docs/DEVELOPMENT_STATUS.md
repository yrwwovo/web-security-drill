# 开发状态记录（DEVELOPMENT STATUS）

> 更新日期：2026-11-29（第 13 周 F13/F14 原型 + 全量回归 144/144）
> 项目：MedSecure —— 北京工商大学医院预约管理系统（Web 安全攻防演练平台）

## 1. 当前版本

- 版本阶段：**Phase 2.2 — Q01-Q06 Challenge Implementation 已完成**
- 阶段完成记录：Phase 1 ✅；Phase 2.0 ✅；Phase 2.1 ✅；Phase 2.2 Q01-Q06 ✅；v1.0 首次黑盒验收修复 ✅（2026-09-11）。
- 正式测试基线：pytest **144/144 ✅**（2026-11-29 独立测试栈复验，20.65 秒，见第 11 节；历史基线 105/105 于 2026-10-23）。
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
- challenges / challenge_submissions 数据模型（进度按 `challenge_player_id`，账号仅作审计）
- Challenge 面板 `/admin`（对匿名可见，仅展示任务目标；提交需登录；匿名访客阶段即建立 player 身份）
- 真实管理后台 `/system-admin` + Challenge 管理 `/system-admin/challenges`（完整元数据 + CRUD + 启用/禁用 + 提交记录）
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
- **Q02**：Legacy 模拟门户与真实管理后台 `/system-admin` 隔离，不使用 Flask session、不连接业务数据库、无真实管理能力。
- **Q03**：指定预约详情的水平越权限于读取；取消、修改他人预约仍被拒绝，无垂直提权。
- **Q04**：独立数据库 `challenge_q04` + 最小权限只读用户 `q04_search_user`（仅 `SELECT challenge_q04.*`）；UNION 读主库/框架表被权限拒绝；唯一拼接参数为 doctor_name，其余参数参数化。
- **Q05**：admin 与其他医生禁止在线重置；患者仅可重置与已验证身份一致的账号；仅指定 Challenge 医生 doctor15 可被接管；不涉及角色字段修改。
- **Q06**：文件沙箱 `/app/challenge_archive`；normpath 最终硬边界阻止逃逸（源码 / .env / /etc / 宿主机不可达）。
- **红队/管理员视图分离**：玩家页面不出现漏洞类型、target_key、答案、payload；仅管理员可见。
- **正常业务安全**：业务 SQL 全参数化、权限体系未动；Challenge 漏洞仅存在于指定代码路径。
- 真实 admin（admin/admin123）不属于任何 Challenge。

## 4. 测试状态

- 正式 pytest 基线：**144/144 全部通过**（2026-11-29 独立测试栈复验，20.65 秒；历史 105/105 于 2026-10-23，见第 11 节）。
- 测试运行方式：**Test Environment Isolation**（唯一入口 `.\scripts\test.ps1`）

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

- 最近实测（2026-09-11，独立测试栈，v1.0.x 第二轮黑盒验收修复后）：
  - 第一轮 `.\scripts\test.ps1`：`105 passed in 13.28s`（exit 0，测试栈自动销毁）
  - 第二轮 `.\scripts\test.ps1`：`105 passed in 13.65s`（exit 0，重复可运行）
  - 较 100 基线新增/改造 5 项相关测试（面板匿名访问与 player 匿名建立、Profile 查看/编辑、历史预约边界、Q04 UNION 提取链、doctor 工作台工号展示）
- 本次复验（2026-10-23）：`.\scripts\test.ps1`：`105 passed in 13.28s`（exit 0）；已确认 `medsecure-test` 项目的容器、网络、数据卷均清理，开发栈 `medsecure-web` / `medsecure-db` 仍运行。
- 接手复验（2026-09-18）：`.\scripts\test.ps1`：`105 passed in 13.71s`（exit 0，测试栈容器、网络与数据卷均已清理）

- v1.0.x 第二轮手工黑盒验收修复（2026-09-11，详见 DEVELOPMENT_JOURNAL.md）：
  - Challenge 面板迁移至 `/admin`（匿名可见，提交需登录）；真实管理后台迁移至 `/system-admin`（`/system-admin/challenges` 为 Challenge 管理）
  - 个人资料拆分为只读查看页 + 独立编辑页（`/patient/profile/edit`）
  - 历史预约页初始不查询、只保留医生姓名条件、正常查询仅返回本人记录、页面只显示医生/日期/状态
  - Q04：`x' OR 1=1#` 不再直接泄露目标数据；需 UNION 判断列数 → information_schema 发现表/字段 → 提取 id_card
  - 医生工作台显示自己的工号（Q05 目标信息自然可见）

- 覆盖范围：
  - 正常业务回归（预约/搜索/权限/后台 CRUD/并发）
  - 每题的攻击路径缺陷存在性与利用结果
  - 影响边界拦截（越权只读、Q04 权限拒绝、Q05 边界、Q06 逃逸 404）
  - Resolver 正确/错误答案、完成凭证、提交历史
  - 权限前置条件、disabled Challenge 不可用、admin 管理受保护
  - 页面零泄露断言
- 历史记录：此前记录重置后连续两遍测试及六题完整 HTTP 手工链路验证通过；本次未重新执行这些历史验证。

## 5. 当前后续计划（未开始）

规划依据：项目计划书 **v1.2.0（2026-10-15）**，详见 [项目计划摘要](project_plan.md) 与 [Word 原件](../deliverables/MedSecure项目计划书_v1.2.0.docx)。代码仍处于已完成的 Phase 2.2；以下工作尚未开始，须按后续明确任务实施，不擅自重构 Challenge Framework / Resolver / Registry。

1. RedTeamAgent：与软件需求课程联动，AI 自动复现 Q01-Q06 完整攻击链并生成报告；目标主机/端口白名单、证据可追溯、关键状态修改动作可确认。贾子轩负责架构，杜利洋负责接入与编排。
2. 蜜罐与流量捕获：陈奕彤负责靶场全流量镜像与会话回放。最低验收保留镜像、回放，统计和导出属于进阶目标。
3. 旁路检测：相百一负责 SQL 注入、密码爆破识别及误报解释；异常并发演示、危险流量标注为进阶项。只检测、不拦截、不封禁 IP，不影响演练连续性。
4. 质量与文档：王雪负责独立测试栈、144 项基线与文档同步。不得通过删除测试、放宽断言或绕过隔离保护获取通过。
5. 新 Challenge：无硬性数量要求；进阶目标为按优先级补充 1–2 个，须贾子轩专项评审，可全部延后。复杂计分、排行榜和通用互联网扫描不纳入当前范围。

## 6. 2026-10-23 仓库核查

- 已对照计划书 v1.2.0 核查后台角色保护、Q04 只读数据域、Q05 指定重置目标、Q06 文件沙箱与测试隔离入口；本次仅同步文档及 Compose 注释，未修改应用、数据库、测试或运行配置。
- 验证通过：独立测试 105/105；文档本地链接有效；Word ZIP 完整性与原件 SHA-256 一致；Compose 去除注释后与原版相同。
- 最新 Word 原件按原字节归档，v1.0.0 保留作历史材料；v1.2.0 为计划版本，不是应用发布版本。
- 现有待办：`/lab/difficulty` 未加 admin 限制，代码保留 TODO；本次文档同步未修改该接口。
- 原件第 7.2 节的时间检查项写为 6 分钟，与封面、第 7.1 节、第 7.3 节的 5 分钟不一致；仓库按 5 分钟整理，原件未改写。


## 7. 2026-11-02 与需规 v1.1.0 对齐

- 依据：《MedSecure 软件需求规格说明书》v1.1.0（G10-01~G10-05）与 10-29 评审汇总。
- 已落地：过期排班拒绝（UC-03 e）、重复提交幂等（UC-03 a）、审计留痕（角色字段忽略 / 403 越权 / 挑战提交）、挑战面板进度统计。
- 测试基线：本轮新增 5 项用例；2026-11-29 全量复验为 **144/144**（含本轮 5 项与 F13/F14 的 34 项），正式基线已更新，见第 11 节。
- 仍未实现：F12 RedTeamAgent（A-12）、A-14 要求的样本库与查准/查全口径、A-13 的全流量镜像（现为本人会话录制原型）；4.1 压测数据集；Git v1.1.0 标签（待定）。

## 8. 2026-11-29 第 13 周个人流量原型

- 已验证「我的流量」可记录当前患者登录会话对首页、科室列表、医生列表发出的正常 GET 请求，展示时间线及 5 秒请求量。
- 独立测试栈中的个人流量专项测试 4/4 通过。浏览器实测 5 条记录，同账号的另一会话 0 条，停止后计数保持 5 条。
- F13 目前达到个人流量摘要原型的展示范围。全流量镜像和完整会话回放仍待验收。本次未执行全量回归。

## 9. 2026-11-29 F14 应用层旁路告警原型

- 真实管理员后台已提供实时告警和独立样例页。指定站内搜索信号和短时多次登录失败可生成摘要。信号只告警，原业务响应照常。
- F14 与个人流量独立专项测试共 9 项通过。全流量镜像接入与跨会话联调待验收，未执行正式全量回归。

## 10. 2026-11-29 F13 / F14 检测面扩展（多类异常）

- 规则由 5 条注入/爆破规则扩到 **15 条**，分两类：9 条结构匹配（SQLI-001~005、AUTH-001、
  XSS-001、PATH-001/002）+ 6 条短时累计（AUTH-002 同账号爆破、AUTH-003 跨账号撞库、
  AUTH-004 废弃入口批量、IDOR-001 越权遍历、SCAN-001 敏感路径扫描、RATE-001 单源高频）。
- 观测入口由「搜索 + 登录」扩到六个真实入口：站内搜索、患者登录、旧后台登录、
  预约详情、报告下载、注册/敏感路径探测；脚本层统一在 `after_request` 收口，不改业务响应。
- 个人流量页判定列、汇总条、类别分布改为多类口径；告警页增加类别分布，
  证据模式默认 `raw`（演示栈）/ `masked`（测试栈）不变。
- 验证：`tests/test_rules.py`（9 项）+ `tests/test_detection.py`（15 项）共 24 项覆盖多类命中、
  阈值边界、URL 编码穿越、去重计数、证据模式、登录失败计数；全量结果见第 11 节。
- 仍待验收：F12 RedTeamAgent、全流量镜像与跨进程告警汇聚、压测数据集。

## 11. 2026-11-29 全量回归（正式基线更新）

- 入口：独立测试栈（`docker-compose.test.yml`，project `medsecure-test`），镜像由仓库 Dockerfile 构建，
  与开发栈物理隔离；测试结束容器、网络、数据卷一键销毁。
- 结果：**144 collected / 144 passed，20.65 秒，exit 0**。分布：业务回归 30（admin 4、appointments 6、
  audit 3、pages 6、search 11）、挑战链路 80（challenge 12、challenge_player 5、challenge_progress 1、
  Q01 6、Q02 12、Q03 8、Q04 15、Q05 12、Q06 9）、检测与观测 34（detection 15、rules 9、traffic 5、alerts 5）。
- 正式基线由 105/105（2026-10-23）更新为 **144/144（2026-11-29）**。
- 本轮修掉的两个缺陷（`app/routes/alerts.py`）：
  1. 搜索框规则 `union select` 从 `/search?q=` 进来时，通用字段检测先落库，证据被写成「字段 q 共 N 字符」，
     丢失「查询字段」口径与原文长度语义；现按 YAML `http.search` 分组选择证据模板。
  2. 登录失败计数桶按来源划分，同源不同账号会互相累加，AUTH-002「同账号爆破」被误报；现按
     「来源 + 账号」摘要另开桶，并把窗口内被计入的请求时间写入告警明细（`关联请求时间（5）`）。
- 构建环境备注：本机容器网络访问公网失败（TLS 握手被阻断，`SSL: UNEXPECTED_EOF_WHILE_READING`），
  `pip install` 在镜像构建阶段拿不到 PyPI；本次用 `tmp/wheelhouse`（宿主机 `pip download --platform
  manylinux2014_x86_64` 预取 17 个 wheel）+ `tmp/Dockerfile.offline`（`--no-index --find-links`）
  完成构建，仓库 Dockerfile 未改动。换台机器或恢复网络后，`scripts/test.ps1` 仍按原样工作。
- 离线兜底：`scripts/test.ps1` 在构建失败时会检查本地 `medsecure-test-runner:latest`，存在则打印
  「WARNING: build failed … Reusing local image … created <时间>」并继续跑同一套 144 项用例，
  不存在才退出。该兜底已在无外网的本机实测：`144 passed in 20.41s`，退出码 0。
- 演示栈已按当前代码重建（`web-security-drill-web:latest`）：`/system-admin/alerts` 由
  `config/detection_rules.yaml` 加载 9 条结构匹配 + 6 条计数规则，证据模式 `raw`。


## 12. 2026-11-29 答辩前演示就绪自检

- 新增 `scripts/demo_rehearsal.py`：用 Flask `test_client` 跑 15 项端到端自检，覆盖首页可访问、
  患者登录、预约下单、Q04 注入取值、六题答案提交、面板进度、个人流量录制、管理员告警、
  患者访问他人预约被拒。只读性质的浏览器侧断言，除提交记录与预约外不改评测数据。
- 结果：**15 / 15 通过**（exit 0；输出走 stdout，`[AUDIT]` 走 stderr，PowerShell 会因 stderr
  内容把 `$?` 误显示为失败，判断退出码请用 `$LASTEXITCODE`）。
- 发现的演示级问题：演示栈的 `schedules` 停留在 2026-09-16~09-24（数据库自 9 月初始化后未重置），
  所有排班均已过期，按 v1.1.0 的过期校验「预约」演示必然失败。`database/init.sql` 本身按
  `DATE_ADD(CURDATE(), INTERVAL n DAY)` 生成 7 天滚动排班，故用
  `docker compose down -v` + `docker compose up -d --no-build` 重播即可恢复。
- 演示前固定动作：`docker compose down -v` → `docker compose up -d --no-build` → 等
  web/db healthy → `docker exec medsecure-web python scripts/demo_rehearsal.py`，
  期望 `15 / 15 通过`。注意重播会清空挑战进度与预约记录，演示前重置、演示中不要重置。
- 镜像包含自检脚本：`Dockerfile` 增加 `COPY scripts ./scripts`，因此 `docker exec` 可直接执行；
  自检会写入一条演示预约与六条提交记录（绑定自检会话自己的 `challenge_player_id`），
  不影响浏览器新会话的 0/6 进度，演示状态仍干净。