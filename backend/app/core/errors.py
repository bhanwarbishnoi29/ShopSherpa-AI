"""One error type for business rules, one JSON shape for every error response."""
import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

log = logging.getLogger("shopsherpa.errors")


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None,
                 field: str | None = None, problem: str | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details or {}
        self.fields = [{"name": field, "problem": problem or message}] if field else []


def not_found(what: str) -> AppError:
    return AppError(404, "NOT_FOUND", f"{what} not found")


def forbidden(message: str = "You do not have permission to do this") -> AppError:
    return AppError(403, "FORBIDDEN", message)


def conflict(code: str, message: str, details: dict | None = None) -> AppError:
    return AppError(409, code, message, details)


def invalid(code: str, message: str, field: str | None = None, details: dict | None = None) -> AppError:
    """422: well formed, but it breaks a business rule."""
    return AppError(422, code, message, details, field)


def _body(request: Request, code: str, message: str, details=None, fields=None) -> dict:
    return {"error": {"code": code, "message": message, "fields": fields or [], "details": details or {},
                      "request_id": getattr(request.state, "request_id", None)}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError):
        headers = {"Retry-After": "60"} if exc.status == 429 else None
        return JSONResponse(jsonable_encoder(_body(request, exc.code, exc.message, exc.details, exc.fields)),
                            exc.status, headers=headers)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return JSONResponse(_body(request, "HTTP_ERROR", str(exc.detail)), exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Leave the rejected input out: it may contain a password.
        broken = any(e["type"] == "json_invalid" for e in exc.errors())
        fields = [{"name": ".".join(str(p) for p in e["loc"] if p != "body"), "problem": e["msg"]}
                  for e in exc.errors()]
        message = "; ".join(f"{f['name']}: {f['problem']}" if f["name"] else f["problem"] for f in fields)
        return JSONResponse(_body(request, "BAD_REQUEST" if broken else "VALIDATION_ERROR", message, fields=fields),
                            400 if broken else 422)

    @app.exception_handler(IntegrityError)
    async def integrity_error(request: Request, exc: IntegrityError):
        log.warning("integrity error: %s", type(exc.orig).__name__)
        return JSONResponse(_body(request, "CONFLICT", "This conflicts with data that already exists"), 409)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        log.exception("unhandled error")
        return JSONResponse(_body(request, "INTERNAL_ERROR", "Something went wrong on the server"), 500)
