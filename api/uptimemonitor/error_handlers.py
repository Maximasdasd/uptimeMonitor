from collections.abc import Mapping

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException

from uptimemonitor.core.exceptions import (
    AccountLoginLimitError,
    AlreadyVerified,
    AppError,
    ClientAddressError,
    EmailAlreadyExistsError,
    InvalidActionToken,
    InvalidCredentialsError,
    InvalidCsrfTokenError,
    InvalidOriginError,
    IpLoginLimitError,
    MailLimit,
    MailUnavailable,
    SessionNotFoundError,
    UsernameAlreadyExistsError,
    UserNotFoundError,
)
from uptimemonitor.schemas.errors import ErrorBody, ErrorResponse, ValidationIssue

ERROR_STATUS_CODES = {
    AlreadyVerified: 409,
    InvalidActionToken: 400,
    MailLimit: 429,
    MailUnavailable: 503,
    ClientAddressError: 400,
    InvalidCredentialsError: 401,
    SessionNotFoundError: 401,
    UserNotFoundError: 401,
    InvalidOriginError: 403,
    InvalidCsrfTokenError: 403,
    EmailAlreadyExistsError: 409,
    UsernameAlreadyExistsError: 409,
    AccountLoginLimitError: 429,
    IpLoginLimitError: 429,
}

HTTP_ERRORS = {
    400: ("bad_request", "Некорректный запрос."),
    401: ("authentication_required", "Требуется вход в аккаунт."),
    403: ("forbidden", "Доступ запрещён."),
    404: ("resource_not_found", "Ресурс не найден."),
    405: ("method_not_allowed", "Метод запроса не поддерживается."),
    409: ("conflict", "Запрос конфликтует с текущим состоянием ресурса."),
    422: ("validation_error", "Ошибка валидации."),
    429: ("rate_limit_exceeded", "Слишком много запросов."),
    500: ("internal_server_error", "Внутренняя ошибка сервера"),
    503: ("service_unavailable", "Сервис временно недоступен."),
}

VALIDATION_MESSAGES = {
    "missing": "Обязательное поле.",
    "string_type": "Ожидается строка.",
    "string_too_short": "Слишком короткое значение.",
    "string_too_long": "Слишком длинное значение.",
    "string_pattern_mismatch": "Недопустимый формат.",
    "json_invalid": "Некорректный JSON.",
}


def error_responses(*statuses: int) -> dict:
    """Схемы ошибок операции для OpenAPI."""
    return {
        status: {"model": ErrorResponse, "description": HTTP_ERRORS[status][1]}
        for status in statuses
    }


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    details: list[ValidationIssue] | None = None,
    headers: Mapping[str, str] | None = None,
    request: Request,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorBody(code=code, message=message, details=details),
        request_id=request.state.request_id,
    )
    response = JSONResponse(body.model_dump(mode="json"), status_code=status_code, headers=headers)
    response.headers["X-Request-ID"] = request.state.request_id
    return response


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    status_code = ERROR_STATUS_CODES.get(type(exc))
    if status_code is None:
        return error_response(500, *HTTP_ERRORS[500], request=request)
    return error_response(status_code, exc.code, exc.message, request=request)


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = []
    for issue in exc.errors():
        location = issue["loc"]
        field = ".".join(map(str, location[1:])) or "body"
        message = VALIDATION_MESSAGES.get(issue["type"], "Некорректное значение.")
        details.append(ValidationIssue(field=field, message=message))
    return error_response(422, *HTTP_ERRORS[422], details=details, request=request)


async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
    code, message = HTTP_ERRORS.get(exc.status_code, ("http_error", "Ошибка HTTP-запроса."))
    return error_response(exc.status_code, code, message, headers=exc.headers, request=request)


async def server_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, (ConnectionError, TimeoutError, PoolTimeout)) or (
        isinstance(exc, DBAPIError) and exc.connection_invalidated
    ):
        return error_response(503, *HTTP_ERRORS[503], request=request)
    return error_response(500, *HTTP_ERRORS[500], request=request)


exception_handlers = {
    AppError: app_error_handler,
    RequestValidationError: validation_error_handler,
    HTTPException: http_error_handler,
    Exception: server_error_handler,
}
