import hashlib
import secrets

from pwdlib import PasswordHash


class SecurityService:
    def __init__(self, password_hasher: PasswordHash) -> None:

        self.password_hasher = password_hasher
        self.dummy_password_hash = self.hash_password(secrets.token_urlsafe(32))

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """проверка хеша с паролем"""
        return self.password_hasher.verify(plain_password, hashed_password)

    def hash_password(self, password: str) -> str:
        """получение хешированного пароля"""
        return self.password_hasher.hash(password)

    def generate_token(self) -> str:
        return secrets.token_urlsafe(32)

    def hash_token(self, token: str) -> str:
        hash_object = hashlib.sha256(token.encode())
        return hash_object.hexdigest()


security_service = SecurityService(
    password_hasher=PasswordHash.recommended(),
)
