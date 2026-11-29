# MedSecure Development Journal

本文件用于记录 MedSecure 从普通医院预约系统逐步发展为 Web 安全攻防演练平台过程中的重要功能实现、Debug、架构决策、测试问题及解决方案。

定位：本文件不是 CHANGELOG，也不是文件修改列表，而是面向"问题 / 需求 → 分析 → 方案 → 实现 → 验证 → 收获"的工程决策与 Debug 过程记录，作为软件工程课程报告、项目答辩、PPT、项目总结与留学申请材料的原始素材。

## 记录约定

- 每条记录使用统一模板（类型 / 背景 / 问题 / 分析 / 实现方案 / 关键修改 / 验证 / 结果 / 工程意义 / 后续）
- 中文为主，安全术语保留英文
- 不夸张、不虚构；无法从仓库确定具体日期的条目，使用"Phase 1 / Phase 2.0 / Phase 2.2"等阶段标记代替日期
- 不记录 typo、小 CSS 间距、无意义格式化、单纯 rename 等不影响设计的小改动；目标是"少而有价值"
- 不记录真实密码、API Key 或个人敏感数据；Challenge 实验数据只描述设计，不罗列答案

---

## Phase 1 — 医院预约业务系统建立

### 类型
Feature / Architecture

### 背景
课程项目需要一个**正常运行**的医院/诊所在线预约业务系统作为红蓝攻防靶场的底座：正常业务保持安全，之后的安全 Challenge 只叠加在指定路径上。

### 问题 / 需求
实现 patient / doctor / admin 三角色系统、科室/医生/排班/预约全流程、管理员 CRUD，并保证环境可一键启动、一键还原。

### 分析
关键决策（当时面向后续安全教学目的的取舍）：

1. **不用 ORM，用 PyMySQL + 手写 SQL**：安全课程需要 SQL 可见、可控，便于之后在指定函数中故意引入 SQLi；同时 `database/init.sql` 作为 schema 唯一来源，避免 ORM 模型与 init.sql 双轨漂移。
2. **SQL 全部集中在 `app/models/`，路由层不写 SQL**：视图/数据访问分层，漏洞后续只落在指定模型函数中。
3. **自定义 session + RBAC**：`app/auth.py` 用 session 存 user_id，`before_request` 钩子载入 `g.current_user`，`login_required` / `role_required` 装饰器做角色校验。
4. **Docker Compose 拓扑**：db（named volume + healthcheck）→ web（depends_on healthy）；`down -v` 后 init.sql 自动重跑，实现靶场一键还原。

### 实现方案
- `create_app()` 应用工厂（`app/__init__.py`），配置全部来自环境变量（`app/config.py`）
- `app/db.py`：每请求建立一条 MySQL 连接存于 Flask `g`，请求结束关闭；`query_all / query_one / execute` 助手
- `app/models/`：user / department / doctor / schedule / appointment 各实体一个模块，全部参数化查询
- 科室 15 个、医生 15 个、排班（每位医生未来 7 天 × 上下午、quota 20~30）、预约全流程
- Dockerfile + docker-compose.yml + .env

### 关键修改
- 新增：`app/` 模块骨架、`database/init.sql`、`Dockerfile`、`docker-compose.yml`、`tests/`

### 验证
- pytest 覆盖注册/登录/登出、角色隔离、后台 CRUD、预约流程（容器内对真实 MySQL 执行）
- `docker compose up --build` 后 http://localhost:5000 可访问

### 结果
Phase 1 业务系统完成，后续 Phase 2 的安全 Challenge 全部建立在此底座上。

### 工程意义
- Modular Design：视图层 / 数据访问层 / 配置层分离
- Reproducible Environment：init.sql 单一数据来源 + Compose 一键重置
- RBAC：权限校验集中在装饰器，后续 Challenge 权限边界可复用

### 后续
为 Challenge Framework、WAF 插槽等预留扩展点（见 docs/architecture.md）。

---

## Phase 1 — Debug：预约唯一约束与"取消后无法重新预约"

### 类型
Debug

### 背景
业务要求：同一患者对同一排班时段最多只能有一个**有效**预约；取消或完成后的历史记录应当保留（用于就诊记录）。

### 问题 / 需求
最初的唯一约束直接建立在 `(patient_id, schedule_id)` 上。取消预约后记录仍保留（status='cancelled'），唯一约束依然生效，导致患者**取消后无法重新预约同一时段**。

### 分析
根因：需求表达的是"有效预约唯一"，而约束表达的是"历史唯一"，两者语义不一致。候选方案：

1. 取消时物理删除记录——丢失就诊历史，不可接受
2. 仅在应用层校验——存在并发竞态，违反数据库层兜底原则
3. **Generated Column**：让唯一索引只作用于"有效状态"的行

选择方案 3：利用 MySQL 唯一索引允许任意多个 NULL 的特性。

### 实现方案
在 `appointments` 表新增 STORED generated column：

```sql
active_schedule_id INT UNSIGNED GENERATED ALWAYS AS (
  CASE WHEN status IN ('pending', 'booked') THEN schedule_id ELSE NULL END
) STORED,
UNIQUE KEY uk_appointments_patient_active (patient_id, active_schedule_id)
```

有效预约（pending/booked）时该列等于 schedule_id，受唯一约束保护；取消/完成后该列为 NULL，不参与唯一约束，历史记录可共存且不阻止重新预约。

### 关键修改
- `database/init.sql`：appointments 表结构

### 验证
- `test_book_cancel_rebook_flow`：预约 → 取消 → 再次预约同一排班成功
- 数据库层唯一约束在并发场景下继续兜底（见下一条记录）

### 结果
问题解决：取消/完成后的历史记录保留，患者可重新预约同一时段；有效预约重复仍被数据库层拒绝。

### 工程意义
- 业务不变量编码进 schema：把"有效预约唯一"这条规则固化在数据库约束中，而不是只依赖应用代码
- 应用层校验 + 数据库层约束双保险（Defense in Depth）

### 后续
与事务 + 行锁组合解决并发场景（见下条）。

---

## Phase 1 — 并发预约与事务号源控制

### 类型
Feature / Debug

### 背景
排班有 quota 上限，两个患者可能同时抢最后一个号源。"先检查再插入"（check-then-act）在并发下存在竞态。

### 问题 / 需求
需要保证：同一排班号源不超卖；同一患者重复预约被拦截。

### 分析
- 行级锁比表级锁粒度更细：事务内 `SELECT ... FOR UPDATE` 锁定排班行，对同一排班的"读号源-插入-加计数"被串行化
- 唯一约束作为最后防线：即使应用逻辑存在竞态窗口，`IntegrityError` 仍会在数据库层拒绝重复有效预约

### 实现方案
- `create_appointment`：事务内 FOR UPDATE 锁排班行 → 校验重复预约 → 校验号源余额 → INSERT → booked_count+1 → commit；任何异常 rollback
- `cancel_appointment` / `complete_appointment` / `delete_appointment` 同样事务化，取消/删除时返还号源
- 路由层捕获两类异常：`ValueError`（业务错误，显示原因）、`pymysql.err.IntegrityError`（并发兜底，"您已预约过该时段"）

### 关键修改
- `app/models/appointment.py`：全部写操作事务化
- `app/routes/patient.py`：book 路由的异常分类处理

### 验证
- `test_concurrent_booking_single_slot`：两个线程并发预约同一仅剩 1 个号源的排班，恰好一人成功、号源计数正确
- `test_quota_full_rejected`：号源已满被拒绝

### 结果
并发预约安全：不超卖、不重复、计数一致。

### 工程意义
- Concurrency Control：事务 + 行锁 + 唯一约束三层保障
- 锁粒度权衡：按排班行锁定而非全表锁定

### 后续
保持现有实现，不引入额外复杂度。

---

## Phase 1 — UI / Design System

### 类型
Feature / UI

### 背景
课程展示需要一套像样的医院风格界面，同时要体现"北京工商大学医院"的主题。

### 问题 / 需求
Light / Dark 双主题、统一视觉规范、导航/表格/状态 Badge、登录页布局、校徽品牌。

### 分析
主题切换用 `html[data-theme]` 属性 + CSS Variables 实现，避免两套 CSS 文件；用户选择持久化到 localStorage。

### 实现方案
- `app/static/css/style.css`：`:root` 定义浅色 token（`--bg / --text / --primary / --border / --radius` 等），`html[data-theme='dark']` 覆盖为深色 token（GitHub Dark 风格色板）
- `app/templates/base.html`：主题切换按钮 + localStorage 读取/写入
- 医院蓝主色（浅色 `#1f6feb`、深色 `#4493f8`）、卡片/表格/状态 Badge/表单统一组件风格
- `app/templates/_logo.html` + `static/assets/btbu-emblem-blue.png`：北工商蓝色校徽品牌

### 关键修改
- `app/static/css/style.css`、`app/templates/base.html`、`_logo.html`、`btbu-emblem-blue.png`

### 验证
- 手工页面检查（两主题、各角色页面）
- `test_pages.py` 公共页面渲染测试

### 结果
双主题 + 品牌化 UI 完成，所有角色页面风格统一。

### 工程意义
- Design Token 化（CSS Variables）：主题切换只改 token 不改组件
- 可维护性：一套组件风格多处复用

### 后续
移动端适配、可访问性（对比度、键盘导航）可继续完善。

---

## Phase 1 — 医疗信息综合搜索

### 类型
Feature

### 背景
医院系统需要"综合搜索"能力：按医生、科室、疾病、症状查找信息。

### 问题 / 需求
多实体分组搜索；同时必须保持正常业务路径安全（后续 Challenge 不允许污染此入口）。

### 分析
四类实体的搜索 SQL 各自独立、全部参数化 LIKE + LIMIT，集中在 `app/models/search.py`。

### 实现方案
- `search_doctors / search_departments / search_diseases / search_symptoms` 四个查询函数 + `search_all` 分组聚合
- 疾病词条 32 条、症状词条 22 条（课程仿真数据）
- 首页顶部搜索框 + 结果页分组展示

### 关键修改
- `app/models/search.py`、`app/routes/search.py`、`app/templates/search/results.html`

### 验证
- `test_search.py` 11 项：医生/科室/疾病/症状查询、多组结果、无结果、特殊字符安全（`' OR '1'='1` 不产生注入行为）
- 后续 Q04 新增"历史预约归档"独立入口，`test_main_search_still_safe` 持续保证主搜索不被污染

### 结果
正常业务搜索功能完成且保持参数化安全。

### 工程意义
- Separation of Concerns：正常业务入口与后续 Challenge 入口物理分离（不同路由、不同数据域）
- 最小暴露面：每个查询独立、LIMIT 防大结果集

### 后续
搜索相关性排序、分页可继续完善（非优先项）。

---

## Phase 2.0 — Security Challenge Framework

### 类型
Feature / Architecture

### 背景
项目要在正常业务之上增加"隐藏的攻防演练层"，但必须先有框架，才能逐个放置漏洞。

### 问题 / 需求
需要：Challenge 元数据、提交/完成状态、管理员管理、答案验证、完成凭证，且红队视角不泄露解题信息。

### 分析
决策：**先做 Framework，再放漏洞**。框架先行保证每个 Challenge 的"定义/验证/展示/管理"四件事有统一机制，后续新增 Challenge 只需注册数据 + 指定漏洞代码路径 + Resolver。

### 实现方案
- 数据模型：`challenges`（title / description / difficulty / enabled / category / vulnerability_type / target_type / target_key / resolver_type / resolver_config / points）+ `challenge_submissions`（只记 result 与时间，**不记答案内容**）
- 红队视图 `/challenge`：仅展示编号/标题/任务目标/难度/完成状态；不暴露漏洞类型、target_key、答案
- 管理视图 `/admin/challenges`：完整元数据 + CRUD + 启用/禁用 + 提交记录，仅 admin
- Resolver 抽象：`StaticAnswerResolver`（resolver_config 只存 sha256 哈希）+ 动态 Resolver 注册表（`app/challenges/registry.py`），验证链路统一为 `Challenge → Resolver → 当前数据 → 比对`
- 完成凭证 `MS{...}` 服务端生成；玩家提交的是"利用漏洞获得的业务信息"，不是传统 FLAG{xxx}

### 关键修改
- `app/challenges/`（models / services / resolvers / registry）、`app/routes/challenge.py`、`app/routes/admin_challenge.py`
- `database/init.sql`：challenges / challenge_submissions 表

### 验证
- `test_challenge.py` 12 项：需登录、仅展示启用项、disabled 404、页面零泄露、admin 权限、CRUD、提交记录、错误/正确答案行为

### 结果
Challenge Framework 就绪，Q01-Q06 随后按统一机制接入。

### 工程意义
- 插件式可扩展设计：新 Challenge = 数据行 + Resolver 注册，不改框架
- 信息隐藏：答案只存哈希、页面零泄露断言进测试
- 审计：提交记录不存答案内容，减少敏感信息残留

### 后续
排行榜/计分（框架已预留 completion 记录）。

---

## Phase 2.2 — Q01：遗忘的测试账户（Forgotten Test Account）

### 类型
Security Design

### 背景
攻击链需要一个低权限初始立足点（Initial Foothold），让红队从"游客"变成"普通患者"。

### 问题 / 需求
设计一道 Easy 题：通过信息收集获得一个普通 patient 账号，但不能附带任何特殊权限。

### 分析
- 漏洞类型：遗留开发工件信息泄露
- 载体：`static/js/legacy_compat.js` 中的历史开发注释泄露 `test / test12345` 凭证
- 边界：test 与普通 patient 权限完全一致，无特殊 role，无管理能力

### 实现方案
- 种子数据加入 test 患者账号（普通 patient role）
- `app/static/js/legacy_compat.js` 保留"旧系统迁移遗留"的开发注释
- 答案 = test 账户个人资料中的绑定邮箱（业务信息，静态 sha256 校验）
- Challenge 页面本身不显示任何凭证

### 关键修改
- `database/init.sql`（test 种子用户）、`app/static/js/legacy_compat.js`

### 验证
- `test_challenge_q01.py` 6 项：test 可登录且权限与 patient 一致、凭证仅存在于 JS 工件、Challenge 页面无凭证泄露、完整解题流（发现→登录→读邮箱→提交）

### 结果
Q01 完成，为 Q03/Q04/Q05 提供 patient 立足点。

### 工程意义
- 攻击链编排：低权限立足点是后续水平/垂直攻击的起点
- 敏感信息最小化：Challenge 只泄露一个普通账号，不涉及 admin

### 后续
无。

---

## Phase 2.2 — Q02：废弃的旧管理门户（Legacy Administration Portal）

### 类型
Security Design / Debug

### 背景
设计一道独立旁路 Challenge：模拟真实企业常见的"废弃系统没有下线"场景，考查信息收集与旧系统认证缺陷。

### 问题 / 需求
- 入口：robots.txt 泄露难猜的旧后台路径 `/old_-adm1n/`
- 缺陷：旧系统登录后仅把 base64 编码的 `legacy_role`（guest）写入客户端 Cookie，无完整性保护；玩家伪造 `base64(admin)` 即可进入废弃页面读取 Legacy Migration Verification Code
- **硬边界**：与真实 /admin 完全无关——不使用 Flask session、不连接业务数据库、不提供任何真实管理能力

### 分析 / Debug：题目提示过明显
初版旧登录页的 HTML 注释直接写明了认证机制（如 "legacy authentication compatibility retained for migration"、base64 编码方式、无完整性校验等），玩家查看源码即可"阅读理解"过关，题目失去信息收集价值。

调整：删除登录页源码中**全部**直接解题提示（base64 / 完整性校验 / 修改 Cookie / 绕过 / legacy_role / migration 等字样），只保留"旧系统"的外观。玩家必须通过抓包观察 Set-Cookie、自行识别编码并伪造身份。

### 实现方案
- `app/routes/legacy.py`：Blueprint `/old_-adm1n`；`_legacy_role()` 读取并解码 Cookie，非法值一律回退 guest
- `robots.txt` 只泄露旧路径，不出现真实 `/admin`
- 答案 = Verification Code（静态 sha256 校验）

### 关键修改
- `app/routes/legacy.py`、`app/templates/legacy/*`、`app/routes/main.py`（robots.txt）

### 验证
- `test_challenge_q02.py` 11 项，其中 `test_legacy_page_no_solving_hints` 明确断言页面不含任何提示词；`test_legacy_portal_not_real_admin` 断言伪造 Cookie 不能访问真实 /admin

### 结果
Q02 完成：有信息收集、有认证缺陷利用、与真实管理后台严格隔离。

### 工程意义
- 难度设计：线索强度直接影响题目价值，过明显的提示等于废题
- Legacy System 风险：废弃系统不下线/不隔离是真实世界的常见隐患

### 后续
无。

---

## Phase 2.2 — Q03：越权的预约详情（Appointment IDOR）

### 类型
Security Design

### 背景
以 test 患者身份考查水平越权：能否读到其他患者的预约信息。

### 问题 / 需求
`/patient/appointments/<id>` 详情接口只校验登录角色、不校验预约归属，test 可读取李明最近一次预约的医生工号。

### 分析
- 漏洞类型：水平越权（IDOR），**只读**
- 严格边界：取消/修改他人预约的接口必须继续做 ownership 校验，不允许写操作、不允许垂直提权
- 答案：医生工号（动态 Resolver `appointment_doctor_staff` 从当前数据库计算）

### 实现方案
- `app/models/appointment.py` 的 `get_appointment_detail` 刻意缺失归属校验（指定缺陷路径）
- `app/routes/patient.py` 详情路由只做 login + role 校验
- 取消接口保持 `cancel_appointment(appointment_id, patient_id)` 双参数校验

### 关键修改
- `app/models/appointment.py`、`app/routes/patient.py`

### 验证
- `test_challenge_q03.py` 8 项：IDOR 可读他人预约详情、`test_idor_is_read_only` 断言取消他人预约被拒且状态不变、Resolver 正确/错误答案、页面零泄露

### 结果
Q03 完成：存在真实的只读越权，写操作路径保持安全。

### 工程意义
- 漏洞面控制：只开放 READ 缺陷，写入路径维持正常校验
- Challenge Isolation：一个漏洞只影响指定数据（李明预约），不扩散

### 后续
无。

---

## Phase 2.2 — Debug：Q03 Resolver 被误删并恢复

### 类型
Debug

### 背景
在 Q01-Q06 开发过程中，某次 Agent 协助开发时误删了 Q03 的动态 Resolver（`appointment_doctor_staff`）相关代码。

### 问题 / 需求
误删后 Q03 的答案验证链路断裂。

### 分析
`test_challenge_q03.py::test_resolver_dynamic` 立即失败——Resolver 注册表查不到该 resolver_type。自动化测试在第一时间暴露了问题。

### 实现方案
按原设计恢复 `AppointmentDoctorStaffResolver`（从当前数据库查询目标患者最近一次预约的就诊医生工号）并重新注册到 registry。

### 关键修改
- `app/challenges/resolvers.py`、`app/challenges/registry.py`（恢复，未改变设计）

### 验证
- 恢复后 `test_resolver_dynamic` 通过；全量 pytest 回归通过

### 结果
问题解决，Challenge 设计未受影响。

### 工程意义
- Regression Testing 的价值：破坏性修改被自动化测试第一时间捕获
- 教训沉淀：对 Resolver / Registry / Challenge Framework 的修改坚持最小修改原则，先跑测试再改

### 后续
该事件促使在 AGENTS.md 中加入"未经授权不得重构 Challenge Framework / Resolver / Registry"的长期规则。

---

## Phase 2.2 — Q04：历史预约归档 SQL 注入 + 数据库级隔离

### 类型
Security Design

### 背景
Medium 难度题：给 patient 一个真实可利用的 SQL Injection，但必须证明"漏洞真实存在"与"影响范围受控"可以同时成立。

### 问题 / 需求
新增"历史预约归档查询"业务功能（patient 专属），其中只有 `doctor_name` 一个参数存在 SQL 字符串拼接，其余参数参数化；即使注入被完整利用，也不能读到主业务库。

### 分析
关键设计决策：**数据库级隔离**（Data Domain Isolation）。

- 独立数据库 `challenge_q04`：只存放少量虚构 Challenge 数据
- 独立最小权限用户 `q04_search_user`：仅 `GRANT SELECT ON challenge_q04.*`
- 该连接与主库连接物理分离（`app/db_q04.py` 独立连接管理）
- 因此 UNION 跨库读取 `medsecure.users` / challenges / 主业务表全部被 MySQL 权限拒绝

### 实现方案
- `app/challenges/q04_search.py`：`doctor_name` 为唯一拼接参数（注释明确标注），visit_date/status 参数化
- `app/db_q04.py`：q04 专用连接（环境变量 Q04_DB_* 指向同实例）
- `database/init.sql`：创建 challenge_q04 库、q04_search_user 及其 GRANT、虚构种子数据
- 答案 = 虚构患者身份证后六位（动态 Resolver `q04_idcard` 从 q04 域读取）
- 首页综合搜索保持完全独立、继续参数化

### 关键修改
- `app/challenges/q04_search.py`、`app/db_q04.py`、`app/routes/patient.py`（/patient/history）、`database/init.sql`、`docker-compose.yml`（Q04 环境变量）

### 验证
- `test_challenge_q04.py` 10 项：
  - `test_q04_sqli_effective_on_designated_param`：`x' OR 1=1#` 绕过条件返回全部 8 条（注入真实有效）
  - `test_other_params_parameterized`：visit_date/status 注入无效（保持参数化）
  - `test_q04_sqli_cannot_read_main_db`：UNION 读 `medsecure.users` → 权限拒绝 → 页面提示查询失败、无数据泄露
  - `test_q04_db_user_isolation_direct`：q04 连接直接查主库 → OperationalError(1044/1142/1143)
  - `test_main_search_still_safe`：主搜索不受影响

### 结果
Q04 完成：SQLi 真实可打，但爆炸半径被数据库权限严格约束在 challenge_q04 虚构数据域内。

### 工程意义
本条目是本项目最重要的工程决策之一：

- **漏洞真实性与隔离性并存**：不为了教学把漏洞做成"假漏洞"，也不让真漏洞打穿系统
- Least Privilege：专用只读账号是权限最小化的直接应用
- Defense in Depth：应用层缺陷（拼接）之上有数据库层权限兜底
- 这也是真实世界"纵深防御"的直观教材：一层防护被突破，下一层继续生效

### 后续
q04 域数据与主库的访问边界已有测试固化，后续任何修改不得削弱该隔离。

---

## Phase 2.2 — Q05：医生账户接管（Doctor Account Takeover）

### 类型
Security Design

### 背景
Medium 难度题：patient → doctor 的垂直提权，考查密码重置/账户恢复流程的业务逻辑缺陷。

### 问题 / 需求
多步恢复流程（验证身份 → 设置新密码）中，"已验证账号"（session 记录）与"最终被重置账号"（表单字段）没有可靠绑定，玩家可修改隐藏 username 字段重置他人账号。

### 分析
缺陷本质：身份验证结果没有与重置目标绑定（Unbound Verified Identity）。同时必须设计**硬边界**，防止挑战失控：

- admin 不允许在线重置
- 非指定 Challenge 医生（doctor15 除外）不允许在线重置
- 患者账号只能重置与已验证身份一致的账号
- 不涉及数据库角色字段修改（不能直接 role=doctor）

### 实现方案
- `app/routes/recovery.py`：`start` 验证手机尾号并把已验证 username 存 session；`reset` 重置目标直接信任表单 username（指定缺陷），但目标账号命中硬边界规则时拒绝
- 目标账号限定为专门准备的 Challenge 医生 doctor15
- 答案 = doctor15 的医生工号（动态 Resolver `doctor_staff_no`）
- 测试在验证完缺陷后恢复 doctor15 原密码

### 关键修改
- `app/routes/recovery.py`（新增）、`app/templates/recovery/*`、`database/init.sql`（doctor15）

### 验证
- `test_challenge_q05.py` 11 项：正常重置本人成功、admin 重置被拒、doctor1 重置被拒、其他患者重置被拒、doctor15 可被接管并登录医生工作台但无法进 /admin、Resolver 正确/错误答案

### 结果
Q05 完成：可接管指定 doctor15 获得 doctor 权限，admin 与其他正式医生不受影响。

### 工程意义
- Business Logic 漏洞教学：缺陷不在代码语法而在流程设计
- 服务端状态绑定：修复方向是"已验证身份必须与重置目标绑定"（session 服务端状态 + 一次性 token）
- 白名单式边界：用"仅允许指定账号"而不是"禁止列表"来约束爆炸半径

### 后续
无。

---

## Phase 2.2 — Q06：医生端内部文件暴露（Internal File Exposure）

### 类型
Security Design

### 背景
Medium 难度题：获得 doctor 权限后，考查医生后台文件下载接口的路径处理缺陷。

### 问题 / 需求
下载接口 `?file=` 只对 `../` 做**一次**弱清理，玩家可经 `../internal/migration_notice.txt` 读取本不应开放的内部文件；但必须通过明确的页面/公告线索（迁移公告）推断文件，而不是盲猜服务器路径。

### 分析
两层设计：

1. **指定缺陷**：`filename.replace('../', '', 1)` 只移除第一次出现，可被单层 `../` 利用
2. **沙箱硬边界**：最终路径经 `os.path.normpath` 后必须仍在 `/app/challenge_archive` 内（`target.startswith(base + os.sep)`），否则 404

### 实现方案
- `app/routes/doctor.py` 的 `report_download`：弱清理（缺陷）+ normpath 硬边界
- `files/challenge_archive/`：`reports/`（可正常下载的报告）+ `internal/migration_notice.txt`（内部文件，含 Legacy Migration Batch 编号）
- 医生工作台显示迁移公告线索
- 答案 = 迁移批次编号（动态 Resolver `q06_batch_code` 读沙箱文件）
- 沙箱文件通过 Dockerfile COPY 进镜像，与宿主机源码物理隔离

### 关键修改
- `app/routes/doctor.py`、`app/challenges/q06_archive.py`、`files/challenge_archive/*`、`Dockerfile`

### 验证
- `test_challenge_q06.py` 9 项：
  - 正常报告可下载、`../internal/migration_notice.txt` 穿越成功
  - `test_traversal_cannot_escape_sandbox`：`../../app/config.py`、`/etc/passwd`、编码穿越 `..%2F..%2F`、多层 `../../../` 等全部 404
  - 游客/患者无权限；doctor15（Q05 接管产物）可用下载功能

### 结果
Q06 完成：文件读取缺陷真实存在且被限定在 Challenge 沙箱内，无法逃逸读取源码/.env/系统文件/宿主机。

### 工程意义
- Sandboxing：文件访问漏洞的爆炸半径用目录边界约束
- 路径规范化防御：normpath 后前缀校验是路径穿越的标准防线
- "线索驱动"而非"盲猜"：文件路径设计让解题有明确推理链，而不是扫描爆破

### 后续
沙箱边界测试已固化，任何修改不得扩大可读范围。

---

## Phase 2.2 — Q01-Q06 完整攻防链完成（MedSecure v1.0 Challenge Chain）

### 类型
Feature

### 背景
六个 Challenge 全部实现后，需要确认它们能串成一条完整的攻击链，而不是孤立题目。

### 问题 / 需求
构建"游客 → 立足点 → 水平 → 垂直 → 纵深"的渐进式攻击路径，并建立可重复验证的测试基线。

### 实现方案
攻击链设计：

```text
游客 → Q01（前端工件泄露）→ test patient 立足点
  → Q03（IDOR 只读越权）→ 读取他人预约医生工号
  → Q04（SQLi + 数据库隔离）→ 读取虚构归档数据
  → Q05（恢复流程业务逻辑）→ 接管 doctor15 获 doctor 权限
  → Q06（下载接口路径缺陷）→ 读取沙箱内迁移批次编号

旁路独立题：Q02（robots.txt → Legacy Portal → Legacy Auth）
```

### 关键修改
- 汇总阶段：无新功能代码，主要是测试固化与文档（docs/challenges.md 攻击路径总览、各题边界表）

### 验证
- 全量 pytest **93/93 通过**（正常业务回归 + Framework + Q01-Q06 + 各题边界 + 隔离测试）
- 六题完整 HTTP 攻击链路手工逐项验证

### 结果
MedSecure v1.0 初版攻防链路完成，可视为项目的第一个完整里程碑。

### 工程意义
- 渐进式难度设计：Easy（信息收集/越权）→ Medium（注入/逻辑缺陷）
- 攻击链编排：每题是下一题的前置（patient 立足点 → doctor 权限 → 文件访问）
- 可重复验证基线：93/93 是后续一切修改的回归底线

### 后续
红队自动化攻击脚本、蓝队 WAF、攻防演示等（见 DEVELOPMENT_STATUS.md 后续计划）。

---

## 2026-09-09 — 测试污染开发数据库问题与测试环境隔离（Test Environment Isolation）

### 类型
Debug / Testing / Architecture

### 背景
pytest 直接连接开发/演示数据库运行。Challenge 测试属于**有状态、破坏性**安全测试：提交正确答案会写入 `challenge_submissions`，Q05 测试会重置 test / doctor15 密码，CRUD 测试会遗留记录。

### 问题 / 需求
现象（实测）：每跑一轮全量测试，`challenge_submissions` 增长约 16 条（某次从 32 涨到 64）；test / patient1 等账号被测试自动标记为"已完成"Challenge；doctor15 密码哈希被重新生成。每次演示前都必须 `docker compose down -v` 重置数据库。

### 分析
根因：Test Environment 与 Development / Demo Environment 没有隔离。测试代码本身"尽量自清理"的设计在破坏性安全测试面前不可靠——Q05 恢复密码后哈希仍然变化（新盐），提交记录无法回滚。候选方案：

1. 测试后把真实库"删回去"——不可靠、有破坏风险，被否决
2. **独立 Docker 测试栈 + 独立 MySQL 实例**：db-test 使用同一份 init.sql，schema 名不变（medsecure / challenge_q04），但与开发库物理隔离，测试结束整个栈销毁
3. 防误跑保护：pytest 检测到自己在开发环境时 fail fast，杜绝"顺手跑一下又污染了"

### 实现方案
- `docker-compose.test.yml`（project `medsecure-test`）：`db-test`（mysql:8.0，独立 named volume，挂载同一份 init.sql，不暴露端口）+ `test-runner`（复用现有 Dockerfile 镜像，env 指向 db-test）
- `tests/conftest.py` 新增 `pytest_sessionstart` 防误跑检查：`APP_ENV=test` + `TEST_DATABASE_ISOLATED=1` + `DB_HOST=db-test` 三者齐备才允许运行，否则在写库前 exit 1：
  `Refusing to run destructive tests against development database.`
- `scripts/test.ps1`：清理残留 → build → 启动 db-test 并等待 healthy → run pytest → try/finally 保证无论成败都销毁测试栈与数据卷 → 返回 pytest 原始 exit code；只操作 medsecure-test project，不触碰开发栈

### 关键修改
- 新增：`docker-compose.test.yml`、`scripts/test.ps1`
- 修改：`tests/conftest.py`（防误跑保护）、`README.md` / `AGENTS.md` / `docs/DEVELOPMENT_STATUS.md`（测试方式说明）

### 验证
- 第一轮 `.\scripts\test.ps1`：`93 passed in 10.89s`，exit 0
- 第二轮：`93 passed in 10.54s`，exit 0（可重复，每轮从干净 seed 开始）
- 第三轮前后开发库逐项比对：challenge_submissions 行数、test/patient1 完成状态、doctor15 密码哈希、appointments 业务数据——全部一致
- 开发容器内误跑 pytest：被保护拒绝，exit 1，未执行任何测试
- Q04 隔离测试在 db-test 中原样通过（跨库读取仍被权限拒绝），Q06 逃逸测试不受影响

### 结果
问题解决：pytest 不再可能写入开发数据库；演示环境无需再因测试而重置。正常业务代码零改动。

### 工程意义
- Test Environment Isolation：测试环境与开发/演示环境的生命周期分离，是软件工程的基本实践；对安全靶场尤其重要，因为安全测试天然具有破坏性
- Fail Fast 保护：把"误操作"从"事后发现污染"变成"事前拒绝执行"
- 幂等可重复测试：每轮从相同种子开始，测试结果可对比、可审计
- 自动化生命周期管理：脚本保证失败时也清理资源（try/finally）

### 后续
- 项目尚未初始化 git 版本控制，建议尽快建立基线（当前无法用 git diff 审计变更）
- 若测试数量增长，可考虑 db-test 并行分片

---

## 近期 — Codex / Agent 开发环境问题（AI-Assisted Development Tooling）

### 类型
Tooling / Development Environment

### 背景
本项目大量借助 AI Agent（Codex / OpenCode）协作开发。实际开发过程中遇到若干 Windows 环境兼容问题。

### 问题 / 需求
在 Windows 主机上稳定运行 AI Agent 完成读代码、改代码、跑 Docker、跑测试的完整工作流。

### 分析
遇到的问题与尝试：

1. Codex Desktop 的 Windows Sandbox 无法访问 Docker named pipe，导致 Agent 无法操作 Docker（起容器、跑测试）
2. Codex Sandbox 的 read/patch 操作出现过 Setup refresh errors
3. 切换到 OpenCode + PowerShell 环境后，Docker 与测试流程正常
4. 后续计划尝试 Codex CLI / Terminal Agent 作为替代

### 实现方案
目前稳定的工作流：OpenCode + Windows PowerShell 5.1 + Docker Compose。注意 PowerShell 5.1 的兼容性细节（例如 .ps1 脚本需纯 ASCII 以避免 GBK 解析问题、原生命令 stderr 在严格错误策略下的处理）。

### 关键修改
- 无代码修改；沉淀为工作流经验

### 验证
- 在 OpenCode + PowerShell 环境下完成全量开发与 93/93 测试验证

### 结果
开发工作流稳定，Agent 可以独立完成"改代码 → 隔离测试 → 验证"闭环。

### 工程意义
- AI-assisted software development workflow 的真实案例（环境选型、工具链兼容性、人机协作边界）
- 可作为留学申请/CV 中 AI 工程协作能力的素材

### 后续
评估 Codex CLI / Terminal Agent；总结 Agent 协作规范（已有 AGENTS.md）。

---

## 2026-09-11 — v1.0 首次黑盒验收修复（3 项）

### 类型
Debug / Security Design

### 背景
v1.0.0 基线建立后进行了首次完整黑盒渗透验收（不读源码、不读文档，只以红队视角使用系统）。验收发现 3 个影响 Challenge 质量与攻击链体验的问题。

### 问题 / 需求

1. **Legacy Portal 登录失败提示泄露机制**：`/old_-adm1n` 输入任意凭据后页面显示"当前身份：guest（无管理权限）"。这不符合正常登录体验，且过早暗示玩家"系统按 Cookie 中的角色区分身份"，削弱 Q02 的信息收集与认证机制分析价值。
2. **Q04 正常页面直接泄露身份证**：历史预约归档查询页在正常查询时直接显示"身份证号 / 内部账号 / 医生工号"列。Q04 设计目标是身份证后六位必须通过 SQL Injection 才能获得，正常页面直出使 Challenge 失效。
3. **切换账号后 Challenge 进度丢失**：completion/submission 进度绑定 user_id。攻击链设计是 test 完成 Q01/Q03/Q04/Q05 → 接管 doctor15 → 退出 test 登录 doctor15 继续 Q06；但进度按账号存储，切换账号后之前完成的题目全部显示"未完成"，与"一个红队玩家贯穿攻击链"的设计冲突。

### 分析

1. 根因：旧登录页把"当前身份"当作普通提示显示，而该信息本质上是解题关键线索（Cookie 编码角色）。修复方向：登录失败只给通用提示，机制本身（POST 始终 Set-Cookie `legacy_role=guest`、无完整性保护）完全不动。
2. 根因：查询结果渲染层把 q04 数据域的敏感列直接输出。修复方向：渲染层隐藏敏感列；SQL 查询与数据域不动。玩家仍可通过注入获得目标数据——WHERE 拼接点虽不能改 SELECT 列表，但可 UNION 注入，把 `id_card` 投射到可见列（如"就诊人"列），从而保持"漏洞真实可利用"。
3. 根因：把"系统登录账号"（user_id）误当成了"红队玩家身份"。两者语义不同：攻击过程中账号会变（patient → doctor），玩家不变。修复方向：引入稳定的 Challenge Player Identity，与账号解耦。

### 实现方案

1. `legacy.py` 的 POST 登录重定向改为 `status=failed`；`legacy/login.html` 只显示"用户名或密码错误"，删除全部身份/角色显示。Cookie 机制、路径、robots.txt、Verification Code、与真实 /admin 的隔离全部不变。
2. `patient/history.html` 表格只保留"就诊人 / 医生 / 就诊日期 / 状态"四个业务列，移除身份证号、内部账号、医生工号列。`q04_search.py` 查询与 challenge_q04 / q04_search_user 隔离模型不变。
3. **Challenge Player Identity**：
   - `challenge_submissions` 新增 `challenge_player_id VARCHAR(36)` 列（+ 组合索引），`user_id` 保留为审计字段
   - `services.get_challenge_player_id()`：玩家首次进入 Challenge 系统时生成 UUID 存服务端 session
   - 登录/登出的 `session.clear()` 改为保留 `challenge_player_id`（`_clear_session_keep_player`）
   - `is_solved / count_attempts / get_latest_correct_submission` 全部按 `player_id + challenge_id` 查询；`add_submission` 同时记录 player_id（进度）与 user_id（审计）
   - 完成凭证 `generate_completion_token(challenge_id, player_id)` 也绑定玩家

### 关键修改
- `app/routes/legacy.py`、`app/templates/legacy/login.html`
- `app/templates/patient/history.html`
- `app/challenges/services.py`、`app/challenges/models.py`、`app/routes/challenge.py`、`app/routes/auth.py`
- `database/init.sql`（challenge_submissions 表结构）
- 测试：`tests/test_challenge_q02.py`、`tests/test_challenge_q04.py` 更新，新增 `tests/test_challenge_player.py`

### 验证
- 独立测试栈（`.\scripts\test.ps1`）连续两轮：**100/100 PASS**（原 93 + 新增 7 项）
  - Q02：错误凭据显示"用户名或密码错误"、页面无 guest/role/当前身份等提示、原完整攻击路径（伪造 Cookie → Verification Code）仍通过
  - Q04：正常查询页面不含身份证/内部账号数据；普通查询无法得到答案；`x' OR 1=1#` 仍返回全部 8 条；UNION 注入可将 id_card 投射到可见列取得目标数据；q04_search_user 跨库读取仍被拒绝；主搜索保持安全
  - Player Identity：同一 session 内 test 完成 Q01/Q03/Q04 → 接管 doctor15 → 切换账号后进度连续、Q06 未完成、完成 Q05/Q06 后全部正确；新 session 不继承进度；admin 新 session 无外来进度；审计记录仍含实际 user_id
- 开发环境冒烟：重建后首页 200；旧登录页无 guest 泄露、失败提示正常；test 登录后 /patient/history 正常页无身份证数据

### 结果
三个验收问题全部修复；Q01-Q06 攻击路径保持原设计不变；正常业务不受影响（认证体系、admin 权限模型未动）。

### 工程意义
- 线索强度控制：页面文案本身就是 Challenge 的一部分，泄露机制等于废题
- 数据暴露最小化：渲染层与数据层分离，正常路径只给合理业务字段，敏感字段留给攻击路径
- **身份模型分离**（Challenge Player ≠ Current User）：这是本次最重要的抽象——攻击链中账号会变、玩家不变；进度绑定玩家、审计记录账号，两者各司其职
- Union-based SQLi 的"投射"思路：WHERE 拼接点无法改 SELECT 列表时，UNION 注入仍可完成数据提取

### 后续
- 后续新增 Challenge 一律遵循"进度按 player、审计按 user"约定
- 若引入排行榜/计分，计分归属应使用 challenge_player_id

---

## 2026-09-11 — v1.0.x 第二轮手工黑盒验收修复（5 项）

### 类型
Debug / Security Design / Feature

### 背景
第一轮修复完成后，进行了第二轮完整手工黑盒测试。此轮验收从"拟真感"和"利用深度"两个角度发现了 5 个问题：Challenge 入口不够自然、患者资料页不像正常系统、历史预约页默认泄露他人数据、Q04 注入难度过低、Q05 工号获取不自然。

### 问题 / 需求

1. **Challenge 面板入口与匿名访问**：入口是 `/challenge`，目录枚举时不会让人联想到"管理入口"；且要求登录才能看列表，攻击链从"访客"开始的设计不完整。
2. **test 个人资料页不拟真**：登录后直接显示一堆可编辑 input，不像正常系统（正常系统是查看页 + 编辑入口）。
3. **历史预约页默认泄露**：不搜索就直接显示全部模拟患者记录，前端直接泄露数据，与 Q04 "接口存在注入"的本意不符。
4. **Q04 SQLi 难度过低**：`x' OR 1=1#` 直接 dump 全表并显示身份证列，Medium 题实际是 Easy。
5. **Q05 工号获取不自然**：接管 doctor15 后工作台不显示工号，答案只能靠"工号=1000+医生编号"的旁路规律推断，不合理。

### 分析

1. 需求是"面板像管理入口 + 访客可看 + 玩家身份从访客阶段建立"，同时真实管理后台必须迁移且保持 admin 保护。三者可以同时满足：面板搬到 `/admin` 并去掉列表/详情的 login 限制（提交仍需登录），真实后台搬到 `/system-admin`。
2. 查看/编辑拆分是常规 CRUD 交互：只读页展示 + "修改资料"按钮 → 独立编辑页 → 保存回跳。test 与普通 patient 走同一套逻辑。
3. 初始不执行查询 + 只保留医生姓名一个条件 + 正常查询按"当前患者本人"做参数化归属过滤。
4. 关键决策：**保留真实 SQLi，但把"可见列"与"数据列"分离**。查询固定 7 列（供 UNION 判断列数），页面只渲染医生/日期/状态三列；患者归属过滤参数化地追加在注入点之后。于是：
   - `x' OR 1=1#` 能绕过归属（证明注入有效）但拿不到 id_card（隐藏列）
   - 玩家必须 UNION 判断列数（可见第 4/6/7 列）→ 通过 `information_schema` 发现表/字段（MySQL 默认只向有权限的用户展示其可访问的对象，q04_search_user 恰好只能看到 challenge_q04 域，天然满足教学与隔离双重目标）→ 把 `id_card` 映射到可见列提取
5. 医生工作台个人信息区直接显示数据库中的工号（`get_doctor_profile` LEFT JOIN doctor_staff）。

### 实现方案
- 路由：`challenge_bp` url_prefix 改为 `/admin`（index/detail 公开、submit 保留 login_required）；`admin_bp` → `/system-admin`；`admin_challenge_bp` → `/system-admin/challenges`；模板全部经 `url_for` 自动跟随
- Profile：`/patient/profile` 只读展示（用户名/姓名/性别/手机号/邮箱 + "修改资料"按钮），新增 `/patient/profile/edit`（GET 表单 + POST 保存后 flash"资料修改成功"并回查看页）
- 历史预约：路由只读 doctor_name，`search_records(doctor_name, patient_name)` 恒追加参数化 `AND patient_name = %s`；模板删除日期/状态筛选，初始显示"请输入医生姓名查询历史预约"，表格只渲染 医生/就诊日期/状态
- 医生工作台：`get_doctor_profile` 增加 `ds.staff_no`，模板显示"医生工号"
- 测试全面更新 + 新增（详见验证）

### 关键修改
- `app/routes/challenge.py`、`app/routes/admin.py`、`app/routes/admin_challenge.py`
- `app/routes/patient.py`、`app/templates/patient/profile.html`（重写）、`app/templates/patient/profile_edit.html`（新增）
- `app/challenges/q04_search.py`、`app/templates/patient/history.html`（重写）
- `app/models/doctor.py`、`app/templates/doctor/dashboard.html`
- 测试：`test_challenge*.py` 全套路径迁移；`test_challenge_q04.py` 重写（8 → 15 项）；`test_challenge_player.py` 增加匿名阶段连续性；`test_pages.py` 资料页断言；`test_challenge_q05.py` 增加工作台工号断言
- 文档：README / AGENTS（新增路径约定规则）/ architecture / challenges / DEVELOPMENT_STATUS

### 验证
- 独立测试栈 `.\scripts\test.ps1` 连续两轮：**105/105 PASS**（13.28s / 13.65s）
  - 面板：匿名 GET /admin 200 且显示挑战列表；匿名 POST submit 302；匿名访问 /system-admin 302；admin/doctor/patient 对 /system-admin 的权限矩阵不变
  - player：匿名访问 /admin 即生成 challenge_player_id，登录/登出/换账号后保持不变；完整链 匿名→test→doctor15 进度连续
  - Profile：查看页无表单字段、有修改按钮；编辑页有表单；保存后回查看页并提示成功
  - 历史预约：初始空 + 提示语；只有医生姓名条件；正常查询只返回本人记录（test 无记录）；页面无身份证/内部账号/工号列
  - SQLi：`x' OR 1=1#` 返回全部行但无目标数据；UNION 判列（7 列，可见 4/6/7）；information_schema 发现 search_records/id_card；UNION 提取 `110101199203154216`；主库跨库读取仍被拒
  - Q05：doctor15 工作台显示"医生工号：BTBU-D-1015"
- 开发环境重建后冒烟：匿名 /admin 200、匿名 /system-admin 302

### 结果
5 个问题全部修复；Q01-Q06 攻击路径与边界保持原设计；正常业务（认证、权限、业务 SQL）未动。

### 工程意义
- **信息呈现即安全边界**：同样一份数据，正常路径的渲染层只暴露业务必需字段，攻击路径才能看到隐藏列——数据暴露面控制从"数据层"下沉到"渲染层"
- **真实 SQLi 与分步利用**：不削弱漏洞真实性，而是通过列可见性把"一步 dump"改造成"判列数 → 摸元数据 → 定点提取"的标准注入流程，教学价值与难度同步提升
- **MySQL 权限模型的自然利用**：information_schema 对最小权限用户恰好只展示可访问对象，隔离测试天然成立
- **面板与后台的命名分离**：/admin 是"蜜罐式"入口、/system-admin 才是真实后台——路径本身成为红队信息收集的教学元素

### 后续
- 若将来新增 Challenge，面板路由与匿名可见性保持现状
- Q04 的 information_schema 可见性依赖 MySQL 默认行为，升级 MySQL 版本时需回归验证


---

## 2026-10-23 — 项目计划 v1.2.0 与技术路线同步

### 类型
Planning / Architecture Documentation

### 背景
用户提供最新版项目计划书并要求核查本地项目、更新 GitHub。代码仍为 Phase 2.2，仓库文档沿用旧 WAF 拦截路线，交付目录仅有 v1.0.0 初稿。

### 问题
README、开发状态、需求、架构与 Compose 注释未体现 RedTeamAgent、蜜罐式部署和旁路检测；五人分工、最低验收线与功能减法缺少仓库入口。

### 分析
计划书是后续目标依据，不能将计划写成已实现功能。正常业务与 Q01-Q06 的既有边界及测试隔离继续保持。原件第 7.2 节 6 分钟与其余章节 5 分钟存在冲突。

### 实现方案
按原字节归档 v1.2.0 并保留历史初稿；增加可读摘要与材料索引，同步当前文档中的后续路线、分工和验收要求。原件不改写，摘要说明时间冲突并按 5 分钟整理。

### 关键修改
README、AGENTS、DEVELOPMENT_STATUS、requirements、architecture、project_plan、deliverables 材料索引及 v1.2.0 原件；Compose 仅调整注释，未改变服务定义。

### 验证
核对后台权限、Q04 隔离、Q05 重置边界、Q06 沙箱与测试防误跑入口。独立入口 `scripts/test.ps1` 返回 0：`105 passed in 13.28s`；确认测试专用容器、网络和卷已清理，开发容器正常运行。文档链接、Word ZIP 完整性、归档 SHA-256 与原件一致性均通过；Compose 除注释外与原版一致。详细测试记录见 DEVELOPMENT_STATUS。

### 结果
仓库说明与最新计划口径一致，明确区分已完成的 Phase 2.2 和未开始的 RedTeamAgent、流量镜像、回放、旁路检测。应用、数据库、测试及运行配置均未修改。

### 工程意义
将技术路线、负责人和最低交付标准同步入库，避免后续开发继续按旧 WAF 方案引入真实拦截。

### 后续
后续模块按明确任务开展设计与实现；正式修订 Word 时统一汇报时长。难度切换接口现有 admin 权限 TODO 在架构文档中如实保留，需后续专项处理。


## 2026-11-02 需求对齐：SRS v1.1.0 异常流与审计留痕（G10-01 / G10-02 / G10-03 部分）

- **类型**：业务规则 + 审计 + UI 统计
- **背景**：需规升级到 v1.1.0（2026-10-26 评审 + 10-29 评审汇总 G10-01~05），新增账号与角色创建约束、预约/取消异常流、F12~F14 最低验收线；4.6（5）要求现场可按异常流抽查。
- **问题**：代码缺少过期排班校验；重复提交返回错误提示而非幂等返回；被忽略的角色字段与越权调用无任何留痕；挑战面板无进度统计。四项均为"文档已承诺、实现未跟上"。
- **分析**：改动集中在预约数据访问、注册视图、授权装饰器、挑战面板四处，不触及 Challenge 边界与 Framework 结构。
- **实现方案**：
  1. `create_appointment` 增加数据库侧过期判定（日期已过或当日时段已结束）并抛 ValueError；
  2. 重复预约改为返回已存在的有效预约（返回值增加 created 标志），视图按幂等给出成功提示；
  3. 新增 `app/audit.py`，以 JSON 行输出去审计日志，接入角色字段被忽略、403 越权、挑战提交三处，不记录答案明文；
  4. 挑战面板显示"已完成 x / y"。
- **关键修改**：`app/models/appointment.py`、`app/routes/patient.py`、`app/routes/auth.py`、`app/auth.py`、`app/routes/challenge.py`、`app/templates/challenge/index.html`、`app/audit.py`（新增）、`tests/test_audit.py`（新增）、`tests/test_challenge_progress.py`（新增）、`tests/test_appointments.py`（改断言 + 新增过期用例）。
- **验证**：新增 5 项用例（过期拒绝、幂等重复提交断言、审计 3 例、进度统计），基线由 105 项增至 110 项；须在独立测试栈 `scripts/test.ps1` 复验。
- **结果**：待独立测试栈复验（本轮开发环境 Docker 守护进程未就绪，未执行）。
- **工程意义**：4.6（5）抽查项中"伪造角色字段注册""越权调用留痕""重复提交""过期排班"四项由口头承诺变为可断言行为。
- **后续**：F12~F14（A-12 RedTeamAgent、A-13 捕获回放、A-14 注入/爆破检测）尚未开始，按计划书 W13~W15 推进；压测数据集（医生 50 / 排班 5000 / 预约 10 万）需单独准备。

## 2026-11-29 学员个人流量摘要原型

- 类型：新功能、会话隔离与原型展示。
- 背景：第 13 周课堂展示需要让学员看见自己发出的正常浏览请求。
- 问题：现有预约与挑战页面缺少按当前浏览器会话查看的请求记录。
- 分析：三个公开浏览页面足以对比逐页访问与短时重复访问。只保存固定路由与响应摘要可以缩小采集范围。
- 实现方案：患者主动录制，按当前用户和浏览器录制标识隔离，在应用内存保留最近 100 条记录，按 5 秒汇总。
- 关键修改：新增个人流量页、请求前后钩子、录制表单校验、退出时撤销记录，以及隔离与保留范围测试。
- 验证：通过 scripts/test.ps1 独立测试栈定向运行 tests/test_traffic.py，4 项通过。使用本地浏览器实测正常请求、同账号双会话和停止录制。
- 结果：实拍会话共 5 条，两个 5 秒窗口分别为 1 条和 4 条。第二会话为 0 条，停止后保持 5 条。已更新第 13 周 PPT。
- 工程意义：在现有应用内提供可重复的流量复盘入口，无需新增数据库表。
- 后续：F13 全流量镜像与完整会话回放仍待验收。正式全量回归基线未重测。

## 2026-11-29 F14 应用层旁路告警原型

- 类型：新功能、安全观测。
- 背景：第 13 周展示补充管理员告警视图。
- 问题：已有个人流量页不提供管理员告警。
- 分析：以正常搜索和登录响应为有限观测范围，记录检测信号并控制数据留存。
- 实现方案：响应后置观测，搜索规则与短时登录失败聚合，内存保存有限摘要。
- 关键修改：接入正常搜索和登录失败观察，增加受管理员保护的实时告警和独立样例视图。
- 验证：通过 scripts/test.ps1 独立测试栈定向执行 F14 与个人流量专项测试，9 项通过。浏览器实测正常搜索未增加告警，管理员样例页可打开。
- 结果：两类告警规则与隔离测试通过，PPT 使用明确标记的模拟样例页面实拍，并增加结尾页。
- 工程意义：提供可单独验证的告警观察能力，观测失败时业务响应照常。
- 后续：全流量镜像接入和 F14 联调待验收，未执行正式全量回归。

## 2026-11-29 请求详情、告警证据与流量密度

- 类型：请求复盘与观测功能改进。
- 背景：学员需知道发送了哪些正常搜索词，管理员需判断告警依据。
- 问题：原有记录只有路由和状态，缺少内容或关联请求。
- 分析：仅白名单普通搜索词适合本人查看，管理员复核可基于字段、长度及关联时间。
- 实现方案：采集正常搜索词，隐藏其他输入。管理员显示脱敏证据，学员按 5 秒统计正常请求。
- 关键修改：增加请求内容列、告警证据列、关联请求时间与高、中、低三级密度。
- 验证：独立测试栈相关专项 10 项通过，浏览器确认本人搜索词和密度标签可见。
- 结果：搜索值在本人会话中展示，告警保留原因和证据。密度统计排除已隐藏的搜索。
- 工程意义：提高课堂复盘和管理员复核的可解释性。
- 后续：全流量镜像、完整回放和正式全量回归仍待验收。

## 2026-11-29 F13 / F14 从“脱敏原型”升级为可解释证据链

- 类型：功能改进、安全观测、配置化。
- 背景：第 13 周答辩材料里，个人流量只记录正常搜索词，管理员告警页固定显示“原文已隐藏”，
  与“本地靶场不做脱敏”的展示口径冲突，也无法解释判定依据。
- 问题：①异常输入在本人流量页被一刀切成“已隐藏”，看不到自己发了什么；
  ②检测规则硬编码在 `app/routes/alerts.py` 的正则里，改口径要改代码；
  ③同一 payload 重复发送会刷出多条相同告警，既看不出强度也撑爆内存；
  ④告警只有类别，没有规则编号、次数与首末时间，管理员无法复核。
- 分析：靶场数据全部自建，证据原文属于教学素材而非真实隐私，应可切换而不是写死；
  规则是易变项，应外置为配置；告警需要“聚合”而不是“流水”，才能体现攻击强度。
- 实现方案：
  1. 新增 `app/security/evidence.py`：raw / masked 两种证据策略，统一清洗（去控制字符、
     折叠空白、200 字符截断），由 YAML `evidence.mode` 或 `LAB_EVIDENCE_MODE` 切换；
  2. 新增 `app/security/rules.py` + `config/detection_rules.yaml`：规则外置，按 mtime 热加载，
     YAML 损坏时退回内置最小规则集，保证检测不中断；
  3. 告警按“规则 + 来源散列 + 入口”去重，窗口内累加次数、更新最近时间与证据，上限 200 条；
     同一输入命中多条规则时取严重度最高的一条（同级别按 YAML 顺序）；
  4. 个人流量页增加判定列、汇总条（条数 / 命中 / 异常状态 / 平均与最大耗时）、规则分布、
     `?only=suspicious` 筛选与 CSV 导出（UTF-8 BOM，防公式注入）。
- 关键修改：`app/routes/alerts.py`、`app/routes/traffic.py`、`app/templates/patient/traffic.html`、
  `app/templates/admin/alerts.html`、`app/static/css/style.css`、`app/config.py`、`Dockerfile`、
  `docker-compose.yml`、`docker-compose.test.yml`、`.env.example`、`requirements.txt`（新增 PyYAML）、
  新增 `tests/test_rules.py` 与 `scripts/capture_demo.py`、`docs/observability.md`。
- 验证：`tests/test_rules.py` 9 项通过（5 条 payload 命中预期规则、4 条正常词不误报、
  同源去重计数、raw / masked 证据、登录失败阈值）。模板在本地用 Flask 测试上下文渲染通过，
  告警页证据列按预期转义输出。**未执行** `scripts/test.ps1` 全量回归（本机无 Docker / MySQL），
  需要在独立测试栈复验后再更新基线。
- 结果：F14 页面现在能给出规则编号、严重度、命中次数、首末时间与原文证据；
  F13 页面能直接看出哪几条是注入流量，并能导出表格。测试栈固定 `LAB_EVIDENCE_MODE=masked`，
  原有断言（原文不出现在页面）保持不变。
- 工程意义：把“检测”从一段藏在路由里的正则，拆成“配置 → 规则引擎 → 聚合 → 展示”四层，
  规则可改、证据可控、强度可读，答辩时每一条告警都能对上具体触发条件。
- 后续：全流量镜像、会话回放与多进程告警汇聚仍未实现；正式基线需在独立测试栈重跑。

## 2026-11-29 F13 / F14 检测面从「SQL 注入」扩到多类异常

- 类型：功能扩展、检测规则、演示材料。
- 背景：第 13 周答辩第 7 页的流量与告警几乎全是 SQL 注入，展示面偏窄，
  也说不清"这个平台到底能发现什么"，与实际需求里的"多类异常检测"不符。
- 问题：①规则只挂了站内搜索和患者登录两条链路，其他真实入口（旧后台、预约详情、
  报告下载、敏感路径）完全没有观测；②引擎只能按输入结构匹配，表达不了
  "60 秒内失败 5 次"这类短时累计行为；③页面统计文案固定写"注入特征"，口径单一。
- 分析：靶场本来就存在可被越权、可被穿越、可被扫描的入口，检测面应当按**真实入口**铺，
  而不是围着一种 payload 堆规则；结构特征和累计特征要分开建模，
  前者命中即报，后者必须带窗口和阈值，否则正常业务会被刷成告警。
- 实现方案：
  1. 规则按 `endpoint + field` 归属：结构类 9 条（SQLI-001~005、AUTH-001、XSS-001、
     PATH-001/002），计数类 6 条（AUTH-002 同账号爆破、AUTH-003 跨账号撞库、
     AUTH-004 废弃入口批量、IDOR-001 越权遍历、SCAN-001 敏感路径、RATE-001 单源高频），
     窗口与阈值全部写在 YAML `counters` 段；
  2. 引擎新增 `CounterRule`（窗口、阈值、按账号 / 路径去重维度）与通用入口匹配
     `match_for(endpoint, field, text)`，未注册入口不参与匹配；
  3. 证据层补多类文案：登录只记用户名与次数、路径穿越记解码后的相对路径、
     扫描记"多入口"而不暴露内部路由；
  4. 页面：F13 判定列、汇总条与类别分布改为多类口径；F14 增加类别分布条，
     告警表按"类别 + 规则编号 + 次数 + 原文证据"展示；
  5. `scripts/capture_demo.py` 扩成一条命令打全 8 类流量（注入、XSS、穿越、越权、
     扫描、同账号爆破、跨账号撞库、旧后台批量），仍只允许本机与内网地址。
- 关键修改：`config/detection_rules.yaml`、`app/security/rules.py`、`app/security/evidence.py`、
  `app/routes/alerts.py`、`app/routes/traffic.py`、`app/templates/patient/traffic.html`、
  `app/templates/admin/alerts.html`、`app/static/css/style.css`、新增 `tests/test_detection.py`、
  `scripts/capture_demo.py`、`docs/observability.md`、`docs/DEVELOPMENT_STATUS.md`。
- 修过的两个坑：①URL 编码的 `..%2f..%2f` 一开始没被穿越规则命中，改成"解码后再匹配原文"；
  ②计数类规则首次建条时次数没写进去，导致页面上显示 0 次，改为建条即置 1。
- 验证：`tests/test_rules.py` + `tests/test_detection.py` 合计 24 项全过
  （多类命中、阈值边界、编码穿越、去重计数、证据模式、登录失败计数）；
  应用可启动，F13 / F14 两个页面用真实请求链路渲染通过并逐段核对。
  **未执行** `scripts/test.ps1` 全量回归（本机无 Docker / MySQL），正式基线仍记 105/105。
- 结果：告警页现在覆盖 6 个类别、10 条去重告警、44 次命中，SQL 注入不再是唯一一类；
  流量页 14 条请求里 8 条被判成注入 / 脚本 / 越权 / 穿越 / 扫描。
- 工程意义：检测面从"一条链路上的五条正则"变成"按真实入口铺开的十五条款式化规则"，
  结构与累计分治，规则改动只需改 YAML，答辩时可以逐条对上触发条件。
- 后续：跨进程告警汇聚、全流量镜像、解析层归一化（应对编码与分块变形）仍未实现。

## 2026-11-29 全量回归 144/144：修掉两处检测口径缺陷

- 类型：缺陷修复、回归测试、基线更新。
- 背景：第 13 周答辩前需要一次正式全量回归；此前 F13/F14 只跑过专项用例，正式基线仍停在 105/105（2026-10-23）。
- 问题：① 搜索框 payload 从 `/search?q=` 进来时，告警证据被写成「字段 q 共 N 字符」，丢了「查询字段」口径；
  ② AUTH-002 计数桶按来源划分，同源不同账号会互相累加，同账号爆破被误报。
- 分析：① 通用字段检测与搜索检测共用同一规则 ID，后者被前者的证据模板覆盖，应按规则所属分组选模板；
  ② 「同账号爆破」的天然隔离维度是「来源 + 账号」，来源只是其中一半。
- 实现方案：
  1. `inspect()` 按 `rules.search_rules` 判定是否属于搜索分组，命中则用 `search_raw` / `search_masked`；
  2. `_tally()` 增加 `bucket` 参数与明细时间返回，登录失败按「来源 + 账号」摘要另开桶；
  3. `emit()` 增加 `times` 参数：计数型规则首次建条时写入窗口内被计入的请求时间，后续累计只更新次数与证据，
     页面「关联请求时间（5）」与阈值一致。
- 关键修改：`app/routes/alerts.py`、`docs/DEVELOPMENT_STATUS.md`（新增第 11 节）。
- 验证：独立测试栈 `docker-compose.test.yml`（project `medsecure-test`）全量 **144 passed in 20.65s**（exit 0），
  容器、网络、数据卷已销毁；开发栈 `medsecure-web` / `medsecure-db` 未受影响。
- 环境备注：本机容器访问公网被阻断（`SSL: UNEXPECTED_EOF_WHILE_READING`），镜像构建改用
  `tmp/wheelhouse` 预取的 17 个 manylinux wheel + `tmp/Dockerfile.offline`（`--no-index --find-links`），
  仓库 `Dockerfile` 未改动；演示栈已用当前代码重建，告警页从 YAML 加载 9 条结构规则 + 6 条计数规则。
- 结果：正式基线 105/105 → **144/144**；两处缺陷修复后检测逻辑与「同账号」「查询字段」的措辞重新对齐。
- 工程意义：答辩时「105 项」的说法可以换成「144 项全绿、20.65 秒、独立测试栈可复验」。
- 后续：F12 RedTeamAgent、全流量镜像与跨进程告警汇聚、压测数据集仍待验收；Git v1.1.0 标签待定。
### 2026-11-29 答辩前演示就绪：环境自检、演示库重播、材料口径统一

- **动机**：第 13 周答辩次日进行，需要「打开就能演」，而不是「解释为什么演不了」。核对发现两个阻断级问题：一是演示栈 `schedules` 仍停留在 2026-09-16~09-24，排班全过期，按 UC-03 的过期校验点预约必然被拒；二是 PPT 第 4 页仍写「105 / 105 通过（10 月 23 日）」，与刚跑完的 144 项基线不一致。
- **新增** `scripts/demo_rehearsal.py`：用 `app.test_client` 跑 15 项端到端自检——首页可访问、患者登录、预约下单、Q04 注入取值（`x' UNION SELECT 1,2,3,CONCAT(patient_name,'|',id_card),5,6,7 FROM search_records#`）、六题答案提交、面板进度、个人流量录制、管理员告警、患者越权被拒。结果 **15 / 15 通过**（exit 0）。
- **演示库重播**：`docker compose down -v` + `docker compose up -d --no-build`，`init.sql` 按 `DATE_ADD(CURDATE(), INTERVAL n DAY)` 重新生成 7 天滚动排班；重播后 web / db 均 healthy，六个挑战进度归零（演示前应有的干净状态）。
- **材料口径**：用 python-pptx 把答辩用 PPT 与 `deliverables/` 下 5 份 pptx 的第 4 页改为「144 / 144 通过（11 月 29 日）」；同步 AGENTS.md、README.md、docs/architecture.md、docs/challenges.md、docs/project_plan.md、docs/requirements.md、docs/DEVELOPMENT_STATUS.md 的当前基线表述，历史条目（105 项的历史复验记录）保留原样不改，避免篡改历史。
- **经验**：PowerShell 里 `[System.IO.File]::AppendAllText` 写 UTF-8 中文时，控制台回显按 GBK 解码会显示乱码，但文件本身正确——用 `Get-Content -Encoding utf8` 或编辑器复核，不要据此重写文件；另外 `[System.IO.File]` 不认 PowerShell 的 `cd` 上下文之外的相对路径习惯，一律给绝对路径。