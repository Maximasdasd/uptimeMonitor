from pydantic import BaseModel


class ValidationIssue(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ValidationIssue] | None


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str | None
