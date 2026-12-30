"""Same-origin FastAPI service for the Mocktrics workspace."""

from tempfile import TemporaryFile

import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from mocktrics.accounts.database import settings
from mocktrics.config import Runtime

from . import (
    accounts,
    admin_ops,
    bank,
    coding,
    council,
    grading,
    interviews,
    plans,
    practice,
    profiles,
    questions,
    quick_practice,
)

app = FastAPI(title="Mocktrics", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(accounts.router, prefix="/api")
app.include_router(plans.router, prefix="/api")
app.include_router(questions.router, prefix="/api")
app.include_router(bank.router, prefix="/api")
app.include_router(admin_ops.router, prefix="/api")
for router in (
    coding.router,
    council.router,
    grading.router,
    interviews.router,
    profiles.router,
    practice.router,
    quick_practice.router,
):
    app.include_router(
        router, prefix="/api", dependencies=[Depends(accounts.require_candidate)]
    )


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
    if request.method == "POST" and request.url.path.rstrip("/") in {
        "/api/profiles",
        "/api/profiles/infer",
        "/api/profiles/prepare",
        "/api/profiles/cvs",
        "/api/profiles/jobs",
    }:
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size) > 8 or int(size) > 8 * 1024 * 1024:
            return JSONResponse(
                {"detail": "Tệp vượt giới hạn tải lên."}, status_code=413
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


@app.get("/api/ready")
def ready():
    with settings().connect() as db:
        db.execute("SELECT id,role FROM staff LIMIT 0")
    directory = Runtime().mocktrics_runtime_dir
    try:
        directory.mkdir(exist_ok=True, parents=True)
        with TemporaryFile(dir=directory) as probe:
            probe.write(b"ready")
            probe.flush()
    except OSError:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ready"}
