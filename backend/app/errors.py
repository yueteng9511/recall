from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    """An error the frontend can show: a stable code plus a Chinese message."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


class NotFound(AppError):
    def __init__(self, what: str):
        super().__init__("NOT_FOUND", f"找不到{what}", 404)


async def app_error_handler(_req: Request, exc: AppError):
    return JSONResponse(status_code=exc.status,
                        content={"error": {"code": exc.code, "message": exc.message}})
