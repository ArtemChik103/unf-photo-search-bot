from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Base application exception with HTTP status and machine-readable code."""

    def __init__(self, message: str, *, code: str = "app_error", status_code: int = 500) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class ValidationBadRequestError(AppError):
    def __init__(self, message: str, *, code: str = "bad_request") -> None:
        super().__init__(message, code=code, status_code=400)


class UnrecognizedImageError(AppError):
    def __init__(self, message: str, *, code: str = "unrecognized_image") -> None:
        super().__init__(message, code=code, status_code=422)


class NotFoundError(AppError):
    def __init__(self, message: str, *, code: str = "not_found") -> None:
        super().__init__(message, code=code, status_code=404)


class VisionError(AppError):
    def __init__(self, message: str, *, code: str = "vision_error", status_code: int = 502) -> None:
        super().__init__(message, code=code, status_code=status_code)


class GigaChatError(VisionError):
    def __init__(self, message: str, *, code: str = "gigachat_error", status_code: int = 502) -> None:
        super().__init__(message, code=code, status_code=status_code)


class OneCServiceError(AppError):
    def __init__(self, message: str, *, code: str = "onec_error", status_code: int = 502) -> None:
        super().__init__(message, code=code, status_code=status_code)


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global JSON exception handlers to the FastAPI app."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.code, "detail": exc.message, "status_code": exc.status_code},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={
                "error": "internal_server_error",
                "detail": str(exc) or "Unexpected server error",
                "status_code": 500,
            },
        )
