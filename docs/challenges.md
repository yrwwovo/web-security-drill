# Security Challenges 开发文档（仅开发者 / 管理员可见）

> 内部文档：包含漏洞类型与实现细节，**不得**向红队页面泄露。

> 状态同步：2026-11-29。Phase 2.2 — Q01-Q06 均已实现，已核对当前代码与对应测试；正式 pytest 基线为 **144/144 全部通过**（独立测试栈复验，20.65 秒；历史 105/105 于 2026-10-23）。本次仅同步实际状态，不改变 Challenge 设计。

## 攻击路径总览（Q01 → Q06）

```text
游客
  ↓ Q01 发现遗留开发凭证（前端 JS 工件）→ 获得 test/patient 立足点
  ↓ Q02 信息收集（robots.txt）→ Legacy 旧管理门户 → 旧系统客户端身份缺陷
  ↓ Q03 patient 水平越权（只读 IDOR）→ 读取指定预约的医生工号
  ↓ Q04 patient 权限下 SQL Injection（独立只读数据域 challenge_q04）
  ↓ Q05 账户恢复业务逻辑缺陷 → 接管指定 Challenge doctor 账号
  ↓ Q06 doctor 权限下文件访问边界缺陷 → 读取 sandbox 内迁移批次编号
```

## 通用规则

- 真实 admin（admin/admin123）不属于任何 Challenge；不得泄露/重置/接管
- 漏洞只出现在指定 Challenge 代码路径，其余业务保持参数化与权限校验
- 每个 Challenge 有严格影响边界，见下表
- 玩家提交的是"业务信息答案"，服务器端 Resolver 验证；完成凭证 MS{...} 由服务端生成

---

## Q01 — Forgotten Test Account

| 项 | 内容 |
| --- | --- |
| 状态 | ✅ 已实现 |
| 场景 | 医院旧系统遗留开发测试账户 |
| 前置身份 | 游客 |
| 漏洞类型 | 敏感信息泄露（遗留开发工件） |
| 攻击目标 | 通过前端遗留 JS（`static/js/legacy_compat.js`，base.html 引用）发现 test / test12345，登录后从个人资料获取绑定邮箱 |
| 答案来源 | 静态：test 账户邮箱 `test-account@medsecure.local`（sha256 存 resolver_config） |
| 影响范围 | 仅 test 患者账户（权限与普通 patient 完全一致）；不涉及任何其他账户 |
| 防御方案 | 生产环境移除开发工件与测试账户；CI 扫描静态资源中的凭证模式 |
| 依赖关系 | 为 Q03 / Q04 / Q05 提供 patient 立足点 |

## Q02 — Legacy Administration Portal

| 项 | 内容 |
| --- | --- |
| 状态 | ✅ 已实现 |
| 场景 | 废弃旧管理门户，与真实管理后台 /system-admin 完全无关 |
| 前置身份 | 游客 |
| 漏洞类型 | 旧系统客户端身份信任缺陷（无完整性保护的 legacy Cookie） |
| 攻击目标 | robots.txt 发现 `/old_-adm1n/` → 旧登录页（页面源码无解题提示）→ POST 登录后经抓包 / DevTools 观察 Set-Cookie 下发 `legacy_role`（base64 编码的 guest 身份）→ 自行识别编码并伪造 `base64(admin)` → 读取 Legacy Migration Verification Code `LGC-2026-0417` |
| 答案来源 | 静态：Verification Code（sha256 存 resolver_config） |
| 影响范围 | 仅 `app/routes/legacy.py` 模拟页面；不使用 Flask session、不连业务库、无真实管理能力；不泄露真实 admin 凭证 |
| 防御方案 | 服务端会话 + 完整性校验（签名 Cookie/服务端状态）；下线废弃系统 |
| 依赖关系 | 独立（无需 Q01 前置） |

## Q03 — Appointment IDOR

| 项 | 内容 |
| --- | --- |
| 状态 | ✅ 已实现 |
| 前置身份 | patient（test） |
| 漏洞类型 | 水平越权（只读 IDOR） |
| 攻击目标 | 预约列表日期可进入 /patient/appointments/<id> 详情页；该读取函数仅校验登录角色、不校验归属 → test 可读李明最近一次预约的详情 → 提交医生工号 BTBU-D-1003（动态 Resolver：appointment_doctor_staff） |
| 影响范围 | 只读；取消/修改他人预约仍被拒绝；无垂直提权 |
| 防御方案 | 服务端校验预约归属（patient_id == 当前用户） |

## Q04 — Historical Appointment SQL Injection

| 项 | 内容 |
| --- | --- |
| 状态 | ✅ 已实现 |
| 前置身份 | patient（test） |
| 漏洞类型 | SQL Injection（单参数，数据库级隔离） |
| 攻击目标 | `/patient/history` 历史预约查询：正常查询只返回本人记录且页面只显示医生/日期/状态三列；指定参数 `doctor_name` 存在 SQLi。`x' OR 1=1#` 可绕过患者归属但拿不到目标数据；需构造 UNION 判断列数（7 列，可见第 4/6/7 列）→ 经 `information_schema` 发现 `search_records` 表与 `id_card` 字段 → 将 `id_card` 映射到可见列提取赵磊身份证后六位 |
| 影响范围 | 专用只读 DB 用户 `q04_search_user` + 独立数据库 `challenge_q04`；不可读主库 users/admin/challenges/主业务表（information_schema 仅可见 q04 域对象）；除 `doctor_name` 外的条件（患者归属）保持参数化 |
| 防御方案 | 参数化查询；最小权限数据库账号；读写分离 |

## Q05 — Doctor Account Takeover

| 项 | 内容 |
| --- | --- |
| 状态 | ✅ 已实现 |
| 前置身份 | patient（test） |
| 漏洞类型 | 账户恢复业务逻辑缺陷（验证身份与重置目标未绑定） |
| 攻击目标 | /recovery 用 test 手机尾号（0099，来自 Q01 资料页）验证 → 重置页隐藏字段 username 可改为 doctor15 → 重置其密码 → 登录 Doctor Workbench，工作台个人信息区自然显示自己的医生工号 → 提交 BTBU-D-1015（动态 Resolver：doctor_staff_no） |
| 影响范围 | 硬边界：admin / 其他医生禁止在线重置；患者仅可重置已验证身份账号；仅指定 Challenge 医生 doctor15 可被接管 |
| 防御方案 | 服务端将已验证身份绑定到重置目标（session 服务器端状态）；重置 token 一次性使用 |

## Q06 — Doctor Internal File Exposure

| 项 | 内容 |
| --- | --- |
| 状态 | ✅ 已实现 |
| 前置身份 | doctor（doctor1~15 均可，Q05 接管的 doctor15 亦可） |
| 漏洞类型 | 路径穿越（沙箱内，弱清理 + 硬边界） |
| 攻击目标 | 工作台迁移公告给出 internal/migration_notice.txt 线索 → 下载接口 ?file=../internal/migration_notice.txt（仅单次移除 ../ 的弱清理可被利用）→ 读取批次编号 MED-2026-0713（动态 Resolver：q06_batch_code 读沙箱文件） |
| 影响范围 | 沙箱 /app/challenge_archive（构建时从 files/challenge_archive COPY 到镜像）；最终 normpath 硬边界阻止逃逸：源码/.env//etc/宿主机不可达 |
| 防御方案 | 白名单 + 规范化后路径校验；下载目录与内部文件物理隔离 |

---

## 难度分布

| Challenge | Difficulty |
| --- | --- |
| Q01 | Easy |
| Q02 | Easy |
| Q03 | Easy |
| Q04 | Medium |
| Q05 | Medium |
| Q06 | Medium |

## 测试要求（每 Challenge）

- 正常业务路径仍安全（旧测试全通过）
- Challenge 路径缺陷存在且边界正确
- 权限前置条件正确；Resolver 正确/错误答案行为正确
- disabled Challenge 不可用；admin 管理受保护
