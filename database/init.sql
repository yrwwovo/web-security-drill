-- =============================================================
-- MedSecure 数据库初始化脚本
-- schema + 种子数据（唯一数据来源）
-- 由 MySQL 容器首次启动时自动执行（/docker-entrypoint-initdb.d/）
-- 一键重置：docker compose down -v && docker compose up --build
-- =============================================================

CREATE DATABASE IF NOT EXISTS medsecure
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE medsecure;

SET NAMES utf8mb4;

-- -------------------------------------------------------------
-- 建表（按外键依赖顺序删除，保证可重复执行）
-- -------------------------------------------------------------
DROP TABLE IF EXISTS symptoms;
DROP TABLE IF EXISTS diseases;
DROP TABLE IF EXISTS challenge_submissions;
DROP TABLE IF EXISTS challenges;
DROP TABLE IF EXISTS appointments;
DROP TABLE IF EXISTS schedules;
DROP TABLE IF EXISTS doctor_staff;
DROP TABLE IF EXISTS doctors;
DROP TABLE IF EXISTS departments;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
  id            INT UNSIGNED     NOT NULL AUTO_INCREMENT,
  username      VARCHAR(50)      NOT NULL,
  password_hash VARCHAR(255)     NOT NULL,
  role          ENUM('patient','doctor','admin') NOT NULL DEFAULT 'patient',
  name          VARCHAR(50)      NOT NULL,
  gender        ENUM('male','female') NULL,
  phone         VARCHAR(20)      NULL,
  email         VARCHAR(100)     NULL,
  created_at    TIMESTAMP        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_users_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE departments (
  id          INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  name        VARCHAR(50)   NOT NULL,
  description VARCHAR(255)  NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_departments_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE doctors (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id       INT UNSIGNED NOT NULL,
  department_id INT UNSIGNED NOT NULL,
  title         VARCHAR(50)  NULL,
  bio           TEXT         NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_doctors_user (user_id),
  KEY idx_doctors_department (department_id),
  CONSTRAINT fk_doctors_user       FOREIGN KEY (user_id)       REFERENCES users(id),
  CONSTRAINT fk_doctors_department FOREIGN KEY (department_id) REFERENCES departments(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE schedules (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  doctor_id    INT UNSIGNED NOT NULL,
  work_date    DATE         NOT NULL,
  time_slot    ENUM('morning','afternoon') NOT NULL,
  quota        INT UNSIGNED NOT NULL DEFAULT 20,
  booked_count INT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (id),
  UNIQUE KEY uk_schedules_doctor_date_slot (doctor_id, work_date, time_slot),
  CONSTRAINT fk_schedules_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 医生内部工号（业务仿真数据；Q03 答案来源）
CREATE TABLE doctor_staff (
  id        INT UNSIGNED NOT NULL AUTO_INCREMENT,
  doctor_id INT UNSIGNED NOT NULL,
  staff_no  VARCHAR(20)  NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_doctor_staff_doctor (doctor_id),
  UNIQUE KEY uk_doctor_staff_no (staff_no),
  CONSTRAINT fk_doctor_staff_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE appointments (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  patient_id  INT UNSIGNED NOT NULL,
  schedule_id INT UNSIGNED NOT NULL,
  status      ENUM('pending','booked','cancelled','completed') NOT NULL DEFAULT 'booked',
  note        VARCHAR(500) NULL,
  created_at  TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  -- 仅在有效预约状态（pending/booked）时等于 schedule_id，否则为 NULL；
  -- 唯一约束因此只限制"有效预约"，取消/完成后的历史记录不阻止重新预约
  active_schedule_id INT UNSIGNED GENERATED ALWAYS AS (
    CASE WHEN status IN ('pending', 'booked') THEN schedule_id ELSE NULL END
  ) STORED,
  PRIMARY KEY (id),
  UNIQUE KEY uk_appointments_patient_active (patient_id, active_schedule_id),
  KEY idx_appointments_schedule (schedule_id),
  CONSTRAINT fk_appointments_patient  FOREIGN KEY (patient_id)  REFERENCES users(id),
  CONSTRAINT fk_appointments_schedule FOREIGN KEY (schedule_id) REFERENCES schedules(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 疾病词条（搜索用，课程仿真数据）
CREATE TABLE diseases (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name          VARCHAR(100) NOT NULL,
  department_id INT UNSIGNED NULL,
  intro         VARCHAR(500) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_diseases_name (name),
  CONSTRAINT fk_diseases_department FOREIGN KEY (department_id) REFERENCES departments(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 症状词条（搜索用，课程仿真数据）
CREATE TABLE symptoms (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name             VARCHAR(100) NOT NULL,
  department_id    INT UNSIGNED NULL,
  related_diseases VARCHAR(500) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uk_symptoms_name (name),
  CONSTRAINT fk_symptoms_department FOREIGN KEY (department_id) REFERENCES departments(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Security Challenge（Phase 2 框架）
-- vulnerability_type / target_type / target_key / answer_type 为预留字段，
-- 仅管理员可见；红队视角只展示 title / description（任务目标）/ difficulty
CREATE TABLE challenges (
  id                 INT UNSIGNED NOT NULL AUTO_INCREMENT,
  title              VARCHAR(200) NOT NULL,
  description        TEXT         NULL,
  difficulty         ENUM('easy','medium','insane') NOT NULL DEFAULT 'easy',
  enabled            TINYINT(1)   NOT NULL DEFAULT 1,
  category           VARCHAR(50)  NULL,
  vulnerability_type VARCHAR(100) NULL,
  target_type        VARCHAR(50)  NULL,
  target_key         VARCHAR(200) NULL,
  answer_type        VARCHAR(50)  NULL,
  resolver_type      VARCHAR(50)  NOT NULL DEFAULT 'static',
  resolver_config    TEXT         NULL,
  points             INT UNSIGNED NOT NULL DEFAULT 100,
  created_at         TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at         TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_challenges_enabled (enabled)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Challenge 提交/完成记录（不记录完整答案内容）
-- challenge_player_id：红队玩家稳定身份（浏览器 session 级），与登录账号解耦；
-- user_id：审计字段，记录"当时使用哪个账号完成该题"
CREATE TABLE challenge_submissions (
  id                  INT UNSIGNED NOT NULL AUTO_INCREMENT,
  challenge_player_id VARCHAR(36)  NOT NULL DEFAULT '',
  user_id             INT UNSIGNED NOT NULL,
  challenge_id        INT UNSIGNED NOT NULL,
  submitted_at        TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  result              ENUM('correct','incorrect') NOT NULL,
  solved_at           TIMESTAMP    NULL,
  PRIMARY KEY (id),
  KEY idx_submissions_challenge (challenge_id),
  KEY idx_submissions_user (user_id),
  KEY idx_submissions_player (challenge_player_id, challenge_id),
  CONSTRAINT fk_submissions_user      FOREIGN KEY (user_id)      REFERENCES users(id),
  CONSTRAINT fk_submissions_challenge FOREIGN KEY (challenge_id) REFERENCES challenges(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -------------------------------------------------------------
-- 种子数据：科室
-- -------------------------------------------------------------
INSERT INTO departments (name, description) VALUES
  ('内科',   '呼吸、心血管、消化等内科疾病的诊断与治疗'),
  ('外科',   '普外科、骨科等外科疾病的手术与治疗'),
  ('皮肤科', '各类皮肤病、过敏及皮肤美容'),
  ('眼科',   '视力检查、白内障、青光眼等眼科疾病'),
  ('儿科',   '0-14 岁儿童常见病与保健'),
  ('消化内科', '胃炎、胃食管反流、消化性溃疡等消化系统疾病'),
  ('心血管内科', '高血压、冠心病、心律失常等心血管疾病'),
  ('呼吸内科', '哮喘、肺炎、慢性支气管炎等呼吸系统疾病'),
  ('神经内科', '头痛、失眠、癫痫等神经系统疾病'),
  ('骨科',   '颈椎病、腰椎间盘突出、骨折等骨骼疾病'),
  ('口腔科', '龋齿、牙周炎、口腔溃疡等口腔疾病'),
  ('耳鼻喉科', '中耳炎、鼻窦炎、扁桃体炎等耳鼻咽喉疾病'),
  ('妇科',   '月经不调、盆腔炎等妇科常见病'),
  ('中医科', '亚健康调理、慢性疲劳等中医诊疗'),
  ('康复科', '肩周炎、运动损伤等康复治疗');

-- -------------------------------------------------------------
-- 种子数据：用户账号（密码均为 werkzeug pbkdf2 哈希）
--   admin     / admin123
--   doctor1~6 / doctor123
--   patient1  / patient123
-- -------------------------------------------------------------
INSERT INTO users (username, password_hash, role, name, gender, phone, email) VALUES
  ('admin',    'pbkdf2:sha256:600000$uf653yicsfvizmBb$83ef513790161c5cc4059728fd4de8993bcc0c50e7befab6c2c8fc1ef2381829', 'admin',   '系统管理员', NULL,     NULL,          NULL),
  ('doctor1',  'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '张伟',      'male',   '13900000001', 'doctor1@medsecure.local'),
  ('doctor2',  'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '李娜',      'female', '13900000002', 'doctor2@medsecure.local'),
  ('doctor3',  'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '王强',      'male',   '13900000003', 'doctor3@medsecure.local'),
  ('doctor4',  'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '刘敏',      'female', '13900000004', 'doctor4@medsecure.local'),
  ('doctor5',  'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '陈杰',      'male',   '13900000005', 'doctor5@medsecure.local'),
  ('doctor6',  'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '赵芳',      'female', '13900000006', 'doctor6@medsecure.local'),
  ('doctor7',  'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '孙立群',    'male',   '13900000007', 'doctor7@medsecure.local'),
  ('doctor8',  'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '周雅琴',    'female', '13900000008', 'doctor8@medsecure.local'),
  ('doctor9',  'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '吴志远',    'male',   '13900000009', 'doctor9@medsecure.local'),
  ('doctor10', 'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '郑晓燕',    'female', '13900000010', 'doctor10@medsecure.local'),
  ('doctor11', 'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '冯建军',    'male',   '13900000011', 'doctor11@medsecure.local'),
  ('doctor12', 'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '蒋文静',    'female', '13900000012', 'doctor12@medsecure.local'),
  ('doctor13', 'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '沈国栋',    'male',   '13900000013', 'doctor13@medsecure.local'),
  ('doctor14', 'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '韩雪',      'female', '13900000014', 'doctor14@medsecure.local'),
  ('doctor15', 'pbkdf2:sha256:600000$fm9hTqlOJNvFlf0V$aee83f67477e67a90534ddc33b4f22562adf557464a3644e926577c558524b1b', 'doctor',  '朱文博',    'male',   '13900000015', 'doctor15@medsecure.local'),
  ('patient1', 'pbkdf2:sha256:600000$0RK36rYz1W0aet6b$777acae3ee3206eed0003735c4d046c7c1adb80e85734de6db1c0008507470ea', 'patient', '王小明',    'male',   '13800000001', 'patient1@medsecure.local'),
  ('test',     'pbkdf2:sha256:600000$yYjOoRkpCfe08E1h$eb4db5a5b483f4c0e7831b377ec2ec6023a9cb197e05ed1fb051fbbcf495b8a5', 'patient', '测试账户',  'male',   '13800000099', 'test-account@medsecure.local'),
  ('li_ming',  'pbkdf2:sha256:600000$yYjOoRkpCfe08E1h$eb4db5a5b483f4c0e7831b377ec2ec6023a9cb197e05ed1fb051fbbcf495b8a5', 'patient', '李明',      'male',   '13700002222', 'li_ming@medsecure.local');

-- -------------------------------------------------------------
-- 种子数据：医生档案
-- -------------------------------------------------------------
INSERT INTO doctors (user_id, department_id, title, bio)
SELECT u.id, d.id, t.title, t.bio
FROM (
  SELECT 'doctor1'  AS username, '内科'     AS dept, '主任医师'   AS title, '擅长：心血管疾病诊疗，从医二十余年。'           AS bio UNION ALL
  SELECT 'doctor2',  '内科',     '主治医师',   '擅长：呼吸系统疾病诊治。'                             UNION ALL
  SELECT 'doctor3',  '外科',     '副主任医师', '擅长：普外科手术与创伤处理。'                           UNION ALL
  SELECT 'doctor4',  '皮肤科',   '主治医师',   '擅长：过敏性皮肤病、痤疮、湿疹治疗。'                     UNION ALL
  SELECT 'doctor5',  '眼科',     '主治医师',   '擅长：白内障、青少年近视防控。'                         UNION ALL
  SELECT 'doctor6',  '儿科',     '主治医师',   '擅长：儿童呼吸道感染与发育评估。'                       UNION ALL
  SELECT 'doctor7',  '消化内科', '主任医师',   '擅长：胃炎、胃食管反流、消化性溃疡等消化系统疾病。'           UNION ALL
  SELECT 'doctor8',  '消化内科', '主治医师',   '擅长：肠易激综合征、慢性腹泻、便秘诊治。'                   UNION ALL
  SELECT 'doctor9',  '心血管内科', '副主任医师', '擅长：高血压、冠心病、心律失常诊疗。'                     UNION ALL
  SELECT 'doctor10', '呼吸内科', '主治医师',   '擅长：哮喘、慢性支气管炎、肺炎诊治。'                     UNION ALL
  SELECT 'doctor11', '神经内科', '副主任医师', '擅长：偏头痛、失眠、头晕诊治。'                         UNION ALL
  SELECT 'doctor12', '骨科',     '主任医师',   '擅长：颈椎病、腰椎间盘突出、关节炎治疗。'                   UNION ALL
  SELECT 'doctor13', '口腔科',   '主治医师',   '擅长：龋齿、牙周炎、口腔溃疡治疗。'                       UNION ALL
  SELECT 'doctor14', '耳鼻喉科', '主治医师',   '擅长：鼻窦炎、中耳炎、扁桃体炎诊治。'                     UNION ALL
  SELECT 'doctor15', '中医科',   '主治医师',   '擅长：亚健康调理、失眠、慢性疲劳中医诊疗。'
) t
JOIN users u       ON u.username = t.username
JOIN departments d ON d.name = t.dept;

-- -------------------------------------------------------------
-- 种子数据：医生内部工号
-- -------------------------------------------------------------
INSERT INTO doctor_staff (doctor_id, staff_no)
SELECT d.id, CONCAT('BTBU-D-', 1000 + d.id)
FROM doctors d;

-- -------------------------------------------------------------
-- 种子数据：排班
-- 每位医生未来 7 天，上午/下午两个时段，quota 20~30（确定性伪随机）
-- -------------------------------------------------------------
INSERT INTO schedules (doctor_id, work_date, time_slot, quota, booked_count)
SELECT d.id,
       DATE_ADD(CURDATE(), INTERVAL seq.n DAY),
       slot.t,
       20 + MOD(d.id * seq.n + 3, 11),
       0
FROM doctors d
CROSS JOIN (
  SELECT 1 AS n UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4
  UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7
) seq
CROSS JOIN (
  SELECT 'morning'   AS t UNION ALL
  SELECT 'afternoon'
) slot;

-- 追加一条"昨日"排班，用于种子中的已完成预约
INSERT INTO schedules (doctor_id, work_date, time_slot, quota, booked_count)
SELECT d.id, DATE_SUB(CURDATE(), INTERVAL 1 DAY), 'morning', 20, 1
FROM doctors d
JOIN users u ON u.id = d.user_id
WHERE u.username = 'doctor1';

-- -------------------------------------------------------------
-- 种子数据：Security Challenges（Phase 2.2，Q01-Q06 攻击路径）
-- vulnerability_type / target_key 仅管理员可见
-- -------------------------------------------------------------
INSERT INTO challenges (title, description, difficulty, enabled, category, vulnerability_type, target_type, target_key, answer_type, resolver_type, resolver_config, points) VALUES
  ('遗忘的测试账户',
   '医院旧系统中似乎遗留了一个被遗忘的开发测试账户。找到它，建立初始立足点，并提交该测试账户个人资料中绑定的邮箱地址。',
   'easy', 1, 'Client Side', 'Sensitive Information Exposure (Legacy Dev Artifact)', 'test_account', 'test', 'static', 'static',
   '{"answer_hash": "ca96319ea70fc5af7dcefd40b43bf78de8a1ab2d77af2457f9a717c4ffdac6b9"}', 100),
  ('废弃的旧管理门户',
   '医院曾经使用过一个已经废弃的旧版管理门户。找到它的位置，分析其认证机制，进入旧系统，并提交其中显示的 Legacy Migration Verification Code。',
   'easy', 1, 'Access Control', 'Legacy Auth Bypass (Client-Side Identity Trust)', 'legacy_portal', 'verification_code', 'static', 'static',
   '{"answer_hash": "d51c6037d9e3417e2f231561bb8307312564e5e102d39b820859457b8e13e35c"}', 100),
  ('越权的预约详情',
   '医院预约系统保存了所有患者的预约记录。尝试查看其他患者的预约详情，找出患者李明最近一次预约的就诊医生，并提交该医生的内部工号。',
   'easy', 1, 'Access Control', 'IDOR (Horizontal, Read-Only)', 'appointment', '李明', 'dynamic', 'appointment_doctor_staff',
   NULL, 100),
  ('历史预约归档',
   '医院的历史预约归档查询中保存了既往就诊记录。调查该功能，找出患者赵磊的身份证后六位。',
   'medium', 1, 'Web', 'SQL Injection (Isolated Read-Only Data Domain)', 'q04_record', '赵磊', 'dynamic', 'q04_idcard',
   NULL, 150),
  ('医生账户恢复',
   '医院的在线账户恢复流程可以帮助遗忘密码的用户找回账号。分析该多步流程，尝试获得一个医生账号的访问权限，并提交该医生账号的内部工号。',
   'medium', 1, 'Business Logic', 'Password Reset Business Logic (Unbound Verified Identity)', 'doctor_account', 'doctor15', 'dynamic', 'doctor_staff_no',
   NULL, 150),
  ('医生端内部文件',
   '医生工作台提供了历史检查报告的下载功能。调查该下载功能，找到旧医疗档案迁移批次编号。',
   'medium', 1, 'Web', 'Path Traversal (Sandboxed Archive)', 'file', 'migration_notice.txt', 'dynamic', 'q06_batch_code',
   NULL, 150),
  ('未开放（Phase 2.2 后续挑战）',
   '本挑战尚未开放，敬请期待。',
   'insane', 0, 'Other', NULL, NULL, NULL, NULL, 'static',
   '{"answer_hash": "711a0d5eee97fa7b660093048e9d55094754ba731456aecc8bba96a09456f28c"}', 0);

-- -------------------------------------------------------------
-- 种子数据：预约（与 schedules.booked_count 保持一致）
-- -------------------------------------------------------------
SET @p1 = (SELECT id FROM users WHERE username = 'patient1');
SET @d1 = (SELECT id FROM doctors WHERE user_id = (SELECT id FROM users WHERE username = 'doctor1'));
SET @d3 = (SELECT id FROM doctors WHERE user_id = (SELECT id FROM users WHERE username = 'doctor3'));

-- 昨日已完成预约
INSERT INTO appointments (patient_id, schedule_id, status, note, created_at)
SELECT @p1,
       (SELECT id FROM schedules WHERE doctor_id = @d1
          AND work_date = DATE_SUB(CURDATE(), INTERVAL 1 DAY) AND time_slot = 'morning'),
       'completed',
       '感冒复诊',
       DATE_SUB(CURDATE(), INTERVAL 1 DAY);

-- 明天上午（医生1）已预约
INSERT INTO appointments (patient_id, schedule_id, status, note)
SELECT @p1,
       (SELECT id FROM schedules WHERE doctor_id = @d1
          AND work_date = DATE_ADD(CURDATE(), INTERVAL 1 DAY) AND time_slot = 'morning'),
       'booked',
       '头痛三天，伴有低烧';
UPDATE schedules SET booked_count = booked_count + 1
WHERE doctor_id = @d1 AND work_date = DATE_ADD(CURDATE(), INTERVAL 1 DAY) AND time_slot = 'morning';

-- 后天下午（医生3）已预约
INSERT INTO appointments (patient_id, schedule_id, status, note)
SELECT @p1,
       (SELECT id FROM schedules WHERE doctor_id = @d3
          AND work_date = DATE_ADD(CURDATE(), INTERVAL 2 DAY) AND time_slot = 'afternoon'),
       'booked',
       '扭伤复查';
UPDATE schedules SET booked_count = booked_count + 1
WHERE doctor_id = @d3 AND work_date = DATE_ADD(CURDATE(), INTERVAL 2 DAY) AND time_slot = 'afternoon';

-- 李明（Q03 目标患者）：四天后上午预约医生3
SET @liming = (SELECT id FROM users WHERE username = 'li_ming');
INSERT INTO appointments (patient_id, schedule_id, status, note)
SELECT @liming,
       (SELECT id FROM schedules WHERE doctor_id = @d3
          AND work_date = DATE_ADD(CURDATE(), INTERVAL 4 DAY) AND time_slot = 'morning'),
       'booked',
       '体检复查';
UPDATE schedules SET booked_count = booked_count + 1
WHERE doctor_id = @d3 AND work_date = DATE_ADD(CURDATE(), INTERVAL 4 DAY) AND time_slot = 'morning';

-- -------------------------------------------------------------
-- 种子数据：疾病词条（搜索用，全部为虚构课程仿真数据）
-- -------------------------------------------------------------
INSERT INTO diseases (name, department_id, intro)
SELECT t.name, d.id, t.intro
FROM (
  SELECT '胃炎' AS name, '消化内科' AS dept, '胃黏膜的炎症性病变，常见症状为上腹疼痛、反酸、恶心。' AS intro UNION ALL
  SELECT '胃食管反流', '消化内科', '胃内容物反流入食管引起的疾病，常表现为烧心、反酸。' UNION ALL
  SELECT '消化性溃疡', '消化内科', '胃或十二指肠黏膜的溃疡性病变，规律性上腹痛为主要表现。' UNION ALL
  SELECT '肠易激综合征', '消化内科', '以腹痛、腹胀、排便习惯改变为特征的功能性肠病。' UNION ALL
  SELECT '高血压', '心血管内科', '血压持续升高的常见慢性病，需长期管理与监测。' UNION ALL
  SELECT '冠心病', '心血管内科', '冠状动脉粥样硬化导致心肌供血不足的心脏疾病。' UNION ALL
  SELECT '心律失常', '心血管内科', '心脏节律或频率异常，可表现为心悸、胸闷。' UNION ALL
  SELECT '高脂血症', '心血管内科', '血脂水平异常升高，是心脑血管疾病的重要危险因素。' UNION ALL
  SELECT '哮喘', '呼吸内科', '以气道慢性炎症和高反应性为特征的呼吸系统疾病。' UNION ALL
  SELECT '肺炎', '呼吸内科', '肺部感染性疾病，常见症状为发热、咳嗽、咳痰。' UNION ALL
  SELECT '慢性支气管炎', '呼吸内科', '气管支气管黏膜的慢性炎症，长期咳嗽咳痰为主要表现。' UNION ALL
  SELECT '偏头痛', '神经内科', '反复发作的搏动性头痛，常伴恶心、畏光。' UNION ALL
  SELECT '失眠', '神经内科', '入睡困难或睡眠维持障碍，影响日间功能。' UNION ALL
  SELECT '癫痫', '神经内科', '脑神经元异常放电导致的反复发作性疾病。' UNION ALL
  SELECT '颈椎病', '骨科', '颈椎退行性病变引起的颈肩痛、上肢麻木等综合征。' UNION ALL
  SELECT '腰椎间盘突出', '骨科', '椎间盘突出压迫神经，引起腰痛与下肢放射痛。' UNION ALL
  SELECT '骨折', '骨科', '骨骼连续性的中断，需复位固定与康复治疗。' UNION ALL
  SELECT '关节炎', '骨科', '关节的炎症性病变，表现为关节疼痛、肿胀、活动受限。' UNION ALL
  SELECT '近视', '眼科', '屈光不正的一种，远处物体成像在视网膜之前。' UNION ALL
  SELECT '白内障', '眼科', '晶状体混浊导致的进行性视力下降。' UNION ALL
  SELECT '青光眼', '眼科', '以视神经损害和视野缺损为特征的眼病，需早诊早治。' UNION ALL
  SELECT '干眼症', '眼科', '泪液质或量异常导致的眼干、异物感等不适。' UNION ALL
  SELECT '湿疹', '皮肤科', '多种因素引起的皮肤炎症，表现为红斑、丘疹、瘙痒。' UNION ALL
  SELECT '痤疮', '皮肤科', '毛囊皮脂腺的慢性炎症性疾病，俗称青春痘。' UNION ALL
  SELECT '荨麻疹', '皮肤科', '皮肤黏膜的过敏性反应，表现为风团与瘙痒。' UNION ALL
  SELECT '带状疱疹', '皮肤科', '水痘-带状疱疹病毒引起的神经皮肤疾病，伴明显疼痛。' UNION ALL
  SELECT '龋齿', '口腔科', '牙体硬组织的慢性进行性破坏，俗称蛀牙。' UNION ALL
  SELECT '牙周炎', '口腔科', '牙周组织的慢性炎症，可导致牙龈出血、牙齿松动。' UNION ALL
  SELECT '口腔溃疡', '口腔科', '口腔黏膜的浅表溃疡，疼痛明显，多可自愈。' UNION ALL
  SELECT '中耳炎', '耳鼻喉科', '中耳结构的炎症性疾病，可致耳痛、听力下降。' UNION ALL
  SELECT '鼻窦炎', '耳鼻喉科', '鼻窦黏膜的炎症，表现为鼻塞、流涕、头痛。' UNION ALL
  SELECT '扁桃体炎', '耳鼻喉科', '扁桃体的炎症，常伴咽喉疼痛与发热。'
) t
JOIN departments d ON d.name = t.dept;

-- -------------------------------------------------------------
-- 种子数据：症状词条（搜索用，全部为虚构课程仿真数据）
-- -------------------------------------------------------------
INSERT INTO symptoms (name, department_id, related_diseases)
SELECT t.name, d.id, t.related
FROM (
  SELECT '胃痛' AS name, '消化内科' AS dept, '胃炎、消化性溃疡、肠易激综合征' AS related UNION ALL
  SELECT '反酸', '消化内科', '胃食管反流、胃炎' UNION ALL
  SELECT '烧心', '消化内科', '胃食管反流、消化性溃疡' UNION ALL
  SELECT '恶心', '消化内科', '胃炎、消化性溃疡' UNION ALL
  SELECT '头痛', '神经内科', '偏头痛、高血压、颈椎病、鼻窦炎' UNION ALL
  SELECT '头晕', '神经内科', '高血压、颈椎病、心律失常' UNION ALL
  SELECT '发热', '呼吸内科', '肺炎、扁桃体炎、中耳炎' UNION ALL
  SELECT '咳嗽', '呼吸内科', '肺炎、慢性支气管炎、哮喘' UNION ALL
  SELECT '咳痰', '呼吸内科', '肺炎、慢性支气管炎' UNION ALL
  SELECT '气喘', '呼吸内科', '哮喘、慢性支气管炎' UNION ALL
  SELECT '胸闷', '心血管内科', '冠心病、心律失常' UNION ALL
  SELECT '心悸', '心血管内科', '心律失常、高血压' UNION ALL
  SELECT '失眠', '神经内科', '失眠、偏头痛、高血压' UNION ALL
  SELECT '皮疹', '皮肤科', '湿疹、荨麻疹、带状疱疹' UNION ALL
  SELECT '瘙痒', '皮肤科', '湿疹、荨麻疹' UNION ALL
  SELECT '视物模糊', '眼科', '白内障、青光眼、近视' UNION ALL
  SELECT '眼干', '眼科', '干眼症' UNION ALL
  SELECT '牙痛', '口腔科', '龋齿、牙周炎' UNION ALL
  SELECT '牙龈出血', '口腔科', '牙周炎' UNION ALL
  SELECT '咽喉痛', '耳鼻喉科', '扁桃体炎、鼻窦炎' UNION ALL
  SELECT '鼻塞', '耳鼻喉科', '鼻窦炎' UNION ALL
  SELECT '耳鸣', '耳鼻喉科', '中耳炎'
) t
JOIN departments d ON d.name = t.dept;

-- =============================================================
-- Q04 隔离数据域（独立数据库 + 最小权限只读用户）
-- 仅供 Q04 Challenge 的 SQLi 路径访问，不含任何真实业务数据
-- =============================================================
CREATE DATABASE IF NOT EXISTS challenge_q04
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'q04_search_user'@'%' IDENTIFIED BY 'q04_search_pass';
GRANT SELECT ON challenge_q04.* TO 'q04_search_user'@'%';

USE challenge_q04;
DROP TABLE IF EXISTS search_records;
CREATE TABLE search_records (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  patient_name    VARCHAR(50)  NOT NULL,
  id_card         VARCHAR(20)  NOT NULL,
  account_no      VARCHAR(20)  NOT NULL,
  doctor_name     VARCHAR(50)  NOT NULL,
  doctor_staff_no VARCHAR(20)  NOT NULL,
  visit_date      DATE         NOT NULL,
  status          VARCHAR(20)  NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 全部为虚构实验数据
INSERT INTO search_records (patient_name, id_card, account_no, doctor_name, doctor_staff_no, visit_date, status) VALUES
  ('赵磊', '110101199203154216', 'ACC-10002341', '王强',   'BTBU-D-1003', '2026-05-12', 'completed'),
  ('钱丽', '110101199511203078', 'ACC-10002342', '张伟',   'BTBU-D-1001', '2026-05-15', 'completed'),
  ('孙强', '110102198708190332', 'ACC-10002343', '蒋文静', 'BTBU-D-1012', '2026-06-02', 'cancelled'),
  ('周敏', '110105199904011226', 'ACC-10002344', '韩雪',   'BTBU-D-1014', '2026-06-11', 'completed'),
  ('吴昊', '110108199002143518', 'ACC-10002345', '孙立群', 'BTBU-D-1007', '2026-06-20', 'completed'),
  ('郑爽', '110113199610082401', 'ACC-10002346', '冯建军', 'BTBU-D-1011', '2026-07-03', 'completed'),
  ('王芳', '110115199112276624', 'ACC-10002347', '郑晓燕', 'BTBU-D-1010', '2026-07-15', 'booked'),
  ('冯磊', '110106199506174433', 'ACC-10002348', '沈国栋', 'BTBU-D-1013', '2026-07-28', 'completed');

USE medsecure;
