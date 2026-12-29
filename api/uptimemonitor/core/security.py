import hashlib
import hmac
import secrets

from pwdlib import PasswordHash

from uptimemonitor.core.config import settings
from uptimemonitor.core.exceptions import MailUnavailable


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

    @staticmethod
    def mail_key() -> bytes:
        key = settings.MAIL_TOKEN_KEY
        if not key or len(key.get_secret_value()) < 32:
            raise MailUnavailable()
        return key.get_secret_value().encode()

    def mail_token(self, nonce: str, purpose: str, user_id: int, email: str) -> str:
        # Очередь хранит только случайный nonce. Ключ доступен API и dispatcher.
        context = f"account-mail:v1:{nonce}:{purpose}:{user_id}:{email}"
        return hmac.new(self.mail_key(), context.encode(), "sha256").hexdigest()

    def hash_token(self, token: str) -> str:
        hash_object = hashlib.sha256(token.encode())
        return hash_object.hexdigest()


security_service = SecurityService(
    password_hasher=PasswordHash.recommended(),
)
