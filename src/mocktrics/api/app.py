"""Same-origin FastAPI service for the Mocktrics workspace."""

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from mocktrics.accounts.database import settings

from . import accounts, profiles, questions

app = FastAPI(title="Mocktrics", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(accounts.router, prefix="/api")
app.include_router(profiles.router, prefix="/api")
app.include_router(questions.router, prefix="/api")


@app.middleware("http")
async def browser_boundary(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        if request.headers.get("origin") != settings().web_origin:
            return JSONResponse(
                {"detail": "Nguồn yêu cầu không hợp lệ."}, status_code=403
            )
        if (
            request.method != "DELETE"
            and request.headers.get("content-type", "").split(";")[0]
            != "application/json"
        ):
            return JSONResponse({"detail": "Yêu cầu phải dùng JSON."}, status_code=415)
    if request.url.path.rstrip("/") == "/api/profiles":
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size) > 8 or int(size) > 8 * 1024 * 1024:
            return JSONResponse(
                {"detail": "CV vượt giới hạn tải lên."}, status_code=413
            )
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    return JSONResponse(
        {"detail": "Dữ liệu chưa hợp lệ. Vui lòng kiểm tra lại."}, status_code=422
    )


@app.exception_handler(psycopg.Error)
async def database_unavailable(request, exc):
    return JSONResponse(
        {"detail": "Dịch vụ dữ liệu tạm thời không khả dụng."}, status_code=503
    )


@app.get("/api/health")
def health():
    with settings().connect() as db:
        db.execute("SELECT 1 FROM staff LIMIT 1")
    return {"status": "ok"}
