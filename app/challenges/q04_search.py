"""Q04 历史预约归档查询（Challenge 指定缺陷路径）。

注意：doctor_name 参数为 Q04 指定的唯一漏洞参数（SQL 字符串拼接），
其余参数（visit_date / status）保持参数化；全部查询仅在
只读隔离数据域 challenge_q04（用户 q04_search_user）执行。
"""

from app.db_q04 import q04_query_all


def search_records(doctor_name=None, visit_date=None, status=None):
    sql = ('SELECT patient_name, id_card, account_no, doctor_name, '
           'doctor_staff_no, visit_date, status '
           'FROM search_records WHERE 1=1')
    params = []
    if doctor_name:
        # Q04 指定漏洞参数：字符串拼接（仅此一处，仅此一参数）。
        # 注意 %% 为 PyMySQL mogrify 的字面 % 转义，执行时为普通 LIKE 通配符。
        sql += " AND doctor_name LIKE '%%" + doctor_name + "%%'"
    if visit_date:
        sql += ' AND visit_date = %s'
        params.append(visit_date)
    if status:
        sql += ' AND status = %s'
        params.append(status)
    return q04_query_all(sql, params)
