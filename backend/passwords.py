# 密码工具：使用带随机盐的 PBKDF2 哈希保存密码，并验证登录输入。
import hashlib
import hmac
import secrets


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000)
    return f"{salt}:{key.hex()}"


def password_matches(password, stored):
    salt, separator, _ = stored.partition(":")
    if not salt or not separator:
        return False
    try:
        return hmac.compare_digest(password_hash(password, salt), stored)
    except ValueError:
        return False
