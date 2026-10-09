"""Q04 历史预约归档查询（Challenge 指定缺陷路径）。

注意：doctor_name 参数为 Q04 指定的唯一漏洞参数（SQL 字符串拼接），
其余条件（患者归属）保持参数化；全部查询仅在
只读隔离数据域 challenge_q04（用户 q04_search_user）执行。

查询固定 7 列（供玩家通过 UNION 判断列数），页面只渲染其中
doctor_name / visit_date / status 三列；id_card 等敏感列
只能通过正确构造的 UNION 映射到可见列中提取。
"""

from app.db_q04 import q04_query_all


def search_records(doctor_name=None, patient_name=None):
    sql = ('SELECT patient_name, id_card, account_no, doctor_name, '
           'doctor_staff_no, visit_date, status '
           'FROM search_records WHERE 1=1')
    params = []
    if doctor_name:
        # Q04 指定漏洞参数：字符串拼接（仅此一处，仅此一参数）。
        # 注意 %% 为 PyMySQL mogrify 的字面 % 转义，执行时为普通 LIKE 通配符。
        sql += " AND doctor_name LIKE '%%" + doctor_name + "%%'"
    # 正常业务边界：只允许查询当前患者自己的归档记录（参数化，
    # 位于注入点之后，注入可用 # 注释掉以绕过——这正是 Q04 的利用目标）。
    if patient_name:
        sql += ' AND patient_name = %s'
        params.append(patient_name)
    return q04_query_all(sql, params)
