class AppError(Exception):
    code = "app_error"
    message = "Ошибка приложения"


class InvalidCredentialsError(AppError):
    code = "invalid_credentials"
    message = "Неверный логин или пароль"


class EmailAlreadyExistsError(AppError):
    code = "email_already_exists"
    message = "Пользователь с такой почтой уже существует."


class UsernameAlreadyExistsError(AppError):
    code = "username_already_exists"
    message = "Это имя пользователя уже занято."


class AccountLoginLimitError(AppError):
    code = "account_login_limit_exceeded"
    message = "Превышен лимит попыток входа в аккаунт."


class IpLoginLimitError(AppError):
    code = "ip_login_limit_exceeded"
    message = "Превышен лимит попыток входа с этого IP-адреса."


class SessionNotFoundError(AppError):
    code = "authentication_required"
    message = "Требуется вход в аккаунт."


class UserNotFoundError(SessionNotFoundError):
    """Сессия без существующего пользователя также требует повторного входа."""


class InvalidOriginError(AppError):
    code = "invalid_origin"
    message = "Недопустимый Origin."


class InvalidCsrfTokenError(AppError):
    code = "invalid_csrf_token"
    message = "CSRF-токен отсутствует или неверен."


class ClientAddressError(AppError):
    code = "client_address_unavailable"
    message = "Не удалось определить IP-адрес клиента."


class InvalidActionToken(AppError):
    code = "invalid_account_token"
    message = "Ссылка недействительна или устарела."


class AlreadyVerified(AppError):
    code = "email_already_verified"
    message = "Почта уже подтверждена."


class MailLimit(AppError):
    code = "mail_limit_exceeded"
    message = "Повторите запрос позже."


class MailUnavailable(AppError):
    code = "mail_unavailable"
    message = "Отправка писем временно недоступна."
