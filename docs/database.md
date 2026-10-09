# MedSecure 数据库设计

## 1. 概述

- MySQL 8，数据库名 `medsecure`，字符集 `utf8mb4`
- Schema 唯一来源：`database/init.sql`（含建表 + 种子数据）
- 由 MySQL 容器首次启动时通过 `/docker-entrypoint-initdb.d/` 自动执行
- 一键重置：`docker compose down -v && docker compose up`

## 2. 表结构

### users（用户 / 账号）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT UNSIGNED PK AUTO_INCREMENT | |
| username | VARCHAR(50) UNIQUE NOT NULL | 登录名 |
| password_hash | VARCHAR(255) NOT NULL | werkzeug pbkdf2 哈希 |
| role | ENUM('patient','doctor','admin') NOT NULL DEFAULT 'patient' | 角色 |
| name | VARCHAR(50) NOT NULL | 姓名 |
| gender | ENUM('male','female') NULL | 性别 |
| phone | VARCHAR(20) NULL | 手机号 |
| email | VARCHAR(100) NULL | 邮箱 |
| created_at | TIMESTAMP DEFAULT CURRENT_TIMESTAMP | 注册时间 |

### departments（科室）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT UNSIGNED PK AUTO_INCREMENT | |
| name | VARCHAR(50) UNIQUE NOT NULL | 科室名 |
| description | VARCHAR(255) NULL | 科室简介 |

### doctors（医生档案）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT UNSIGNED PK AUTO_INCREMENT | |
| user_id | INT UNSIGNED UNIQUE NOT NULL → users.id | 与医生账号一对一 |
| department_id | INT UNSIGNED NOT NULL → departments.id | 所属科室 |
| title | VARCHAR(50) NULL | 职称（主任/副主任/主治/住院医师） |
| bio | TEXT NULL | 简介 |

### schedules（排班）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT UNSIGNED PK AUTO_INCREMENT | |
| doctor_id | INT UNSIGNED NOT NULL → doctors.id | |
| work_date | DATE NOT NULL | 出诊日期 |
| time_slot | ENUM('morning','afternoon') NOT NULL | 上午 / 下午 |
| quota | INT UNSIGNED NOT NULL DEFAULT 20 | 号源总数 |
| booked_count | INT UNSIGNED NOT NULL DEFAULT 0 | 已预约数 |

约束：UNIQUE (doctor_id, work_date, time_slot) —— 同一医生同一天同一时段只有一条排班
剩余号源 = quota - booked_count

### appointments（预约）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT UNSIGNED PK AUTO_INCREMENT | |
| patient_id | INT UNSIGNED NOT NULL → users.id | 患者 |
| schedule_id | INT UNSIGNED NOT NULL → schedules.id | 所约排班 |
| status | ENUM('pending','booked','cancelled','completed') NOT NULL DEFAULT 'booked' | 状态 |
| note | VARCHAR(500) NULL | 病情描述 |
| created_at | TIMESTAMP DEFAULT CURRENT_TIMESTAMP | 创建时间 |
| active_schedule_id | INT UNSIGNED 生成列（STORED） | 仅 pending/booked 时等于 schedule_id，否则 NULL |

约束：UNIQUE (patient_id, active_schedule_id) —— 同一患者同一排班只能存在**一条有效预约**；
取消/完成后的历史记录 active_schedule_id 为 NULL，不阻止患者再次预约同一排班。

### diseases（疾病词条，搜索用）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT UNSIGNED PK AUTO_INCREMENT | |
| name | VARCHAR(100) UNIQUE NOT NULL | 疾病名称 |
| department_id | INT UNSIGNED NULL → departments.id | 推荐科室 |
| intro | VARCHAR(500) NULL | 疾病简介 |

### symptoms（症状词条，搜索用）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT UNSIGNED PK AUTO_INCREMENT | |
| name | VARCHAR(100) UNIQUE NOT NULL | 症状名称 |
| department_id | INT UNSIGNED NULL → departments.id | 推荐科室 |
| related_diseases | VARCHAR(500) NULL | 相关疾病（文本列表） |

### challenges（Security Challenge，Phase 2 框架）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT UNSIGNED PK AUTO_INCREMENT | challenge_id |
| title | VARCHAR(200) NOT NULL | 标题（红队可见） |
| description | TEXT NULL | 任务目标（红队可见） |
| difficulty | ENUM('easy','medium','insane') | 与现有 Difficulty 框架一致 |
| enabled | TINYINT(1) | 是否对红队开放 |
| category | VARCHAR(50) NULL | Web / Business Logic / Access Control / Client Side / Other |
| vulnerability_type | VARCHAR(100) NULL | 漏洞类型（仅管理员可见） |
| target_type / target_key | VARCHAR | 预留（动态 Resolver 定位目标数据） |
| answer_type | VARCHAR(50) NULL | 预留（static / dynamic） |
| resolver_type | VARCHAR(50) | 答案验证器类型（当前 static） |
| resolver_config | TEXT NULL | JSON 配置（static：answer_hash） |
| points | INT UNSIGNED | 分值 |
| created_at / updated_at | TIMESTAMP | |

### challenge_submissions（提交/完成记录）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT UNSIGNED PK AUTO_INCREMENT | |
| challenge_player_id | VARCHAR(36) NOT NULL | 红队玩家稳定身份，与登录账号解耦 |
| user_id | INT UNSIGNED NOT NULL → users.id | 提交时使用的账号，仅作审计 |
| challenge_id | INT UNSIGNED NOT NULL → challenges.id | 挑战 |
| submitted_at | TIMESTAMP | 提交时间 |
| result | ENUM('correct','incorrect') | 结果（不记录答案内容） |
| solved_at | TIMESTAMP NULL | 首次答对时间 |

Challenge 完成状态按 `challenge_player_id` 归属；同一浏览器会话中的玩家切换 patient / doctor 账号后进度保持连续，`user_id` 不作为进度归属键。

## 3. 关系

```text
departments 1 ──── N doctors 1 ── 1 users(role=doctor)
      │               │
      │               │ 1
      │               │
      │               N
      │            schedules 1 ──── N appointments N ──── 1 users(role=patient)
      │
      ├──── N diseases（疾病 → 推荐科室）
      └──── N symptoms（症状 → 推荐科室）
```

- 医生：users（role='doctor'）与 doctors 一对一，医生档案挂科室
- 患者：users（role='patient'）直接预约，无额外档案表
- 管理员：users（role='admin'）

## 4. 状态流转（Phase 1）

```text
创建预约 ──→ booked ──→ completed（医生标记就诊完成）
                 │
                 └──→ cancelled（患者取消）
```

- pending 为预留状态，Phase 1 不使用
- 创建：事务内 `SELECT ... FOR UPDATE` 检查号源 → 检查无有效预约 → 插入预约 → `booked_count + 1`
- 取消：booked → cancelled，`booked_count - 1`（取消后可再次预约同一排班）
- 完成：booked → completed（号源不返还）

## 5. 种子数据

| 数据 | 内容 |
| --- | --- |
| 科室 | 15 个（内科、外科、皮肤科、眼科、儿科、消化内科、心血管内科、呼吸内科、神经内科、骨科、口腔科、耳鼻喉科、妇科、中医科、康复科） |
| 管理员 | admin / admin123 |
| 医生 | 15 名（doctor1~doctor15 / doctor123） |
| 演示患者 | patient1 / patient123 |
| Challenge 测试账户 | test / test12345（Q01 立足点，权限等同普通患者） |
| 排班 | 每位医生未来 7 天，上午 / 下午两个时段，quota 10~30 |
| 疾病词条 | 32 条（diseases 表，含推荐科室与简介） |
| 症状词条 | 22 条（symptoms 表，含相关疾病与推荐科室） |
| Security Challenges | Q01~Q06（全部启用）+ 占位（禁用）；见 docs/challenges.md |
| Q04 隔离数据域 | challenge_q04.search_records（8 条虚构记录）+ 只读用户 q04_search_user |
| 密码 | 均为 werkzeug pbkdf2 哈希，写入 init.sql |

## 6. 预约号源规则

- 剩余号源 = quota - booked_count
- 创建预约时号源不足 → 拒绝并提示
- 同一患者对同一排班存在**有效预约（pending/booked）**时 → 拒绝；
  取消/完成后的历史记录不阻止重新预约
