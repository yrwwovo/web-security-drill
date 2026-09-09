"""用户相关数据访问。"""

from werkzeug.security import check_password_hash, generate_password_hash

from app.db import execute, query_all, query_one


def create_user(username, password, role='patient', name=None,
                gender=None, phone=None, email=None):
    password_hash = generate_password_hash(password, method='pbkdf2:sha256')
    return execute(
        'INSERT INTO users (username, password_hash, role, name, gender, phone, email) '
        'VALUES (%s, %s, %s, %s, %s, %s, %s)',
        (username, password_hash, role, name, gender, phone, email))


def get_user_by_id(user_id):
    return query_one('SELECT * FROM users WHERE id = %s', (user_id,))


def get_user_by_username(username):
    return query_one('SELECT * FROM users WHERE username = %s', (username,))


def verify_user(username, password):
    user = get_user_by_username(username)
    if user and check_password_hash(user['password_hash'], password):
        return user
    return None


def update_user(user_id, name, gender, phone, email):
    return execute(
        'UPDATE users SET name = %s, gender = %s, phone = %s, email = %s WHERE id = %s',
        (name, gender, phone, email, user_id))


def set_user_password(user_id, password):
    password_hash = generate_password_hash(password, method='pbkdf2:sha256')
    return execute('UPDATE users SET password_hash = %s WHERE id = %s',
                   (password_hash, user_id))


def list_users():
    return query_all('SELECT id, username, role, name, gender, phone, email, created_at '
                     'FROM users ORDER BY id')


def list_users_by_role(role):
    return query_all('SELECT id, username, name FROM users WHERE role = %s ORDER BY id',
                     (role,))


def delete_user(user_id):
    if query_one('SELECT id FROM doctors WHERE user_id = %s', (user_id,)):
        raise ValueError('该用户关联医生档案，请先在「医生管理」中删除')
    if query_one('SELECT id FROM appointments WHERE patient_id = %s', (user_id,)):
        raise ValueError('该用户存在预约记录，无法删除')
    return execute('DELETE FROM users WHERE id = %s', (user_id,))
