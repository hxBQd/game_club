"""Пароли: SHA-256, hex, нижний регистр, 64 символа, без соли.

Совпадает с T-SQL из fill-скрипта:
    LOWER(CONVERT(VARCHAR(64), HASHBYTES('SHA2_256', 'пароль'), 2))
(литерал БЕЗ префикса N: VARCHAR для ASCII даёт те же байты, что и UTF-8 в Python;
с N'…' SQL Server хешировал бы UTF-16LE и хеши не совпали бы).
"""
import hashlib
import hmac

HASH_LEN = 64


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(password: str, stored: str) -> bool:
    """True, если SHA-256(password) равен сохранённому хешу. Любой иной формат хеша — False."""
    if not isinstance(password, str) or not isinstance(stored, str):
        return False
    stored = stored.strip().lower()
    if len(stored) != HASH_LEN:
        return False
    return hmac.compare_digest(hash_password(password).encode("ascii"), stored.encode("utf-8"))
