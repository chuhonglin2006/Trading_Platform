"""校园二手交易平台主文件"""
import os
import time
import uuid
from pathlib import Path
from admin.routerd_a.logs import admin_logs
import uvicorn
from admin.routerd_a.admins import admin
from admin.routerd_a.announcements import admin_announcement
from admin.routerd_a.campuses import admin_campuses
from admin.routerd_a.feedbacks import admin_feedbacks
from admin.routerd_a.orders import admin_order
from admin.routerd_a.overview import admin_overview
from admin.routerd_a.products import admin_product
from admin.routerd_a.reports import admin_reports
from admin.routerd_a.student_verifications import admin_student_verifications
from admin.routerd_a.system import admin_system
from admin.routerd_a.users import admin_user
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from routers.announcements import announcements
from routers.chat import chat
from routers.feedbacks import feedbacks
from routers.orders import order
from routers.products import products
from routers.reports import report
from routers.reviews import review
from routers.student_verifications import student_verifications
from routers.user import user
from tools.client_ip import get_client_ip
from tools.image_storage import IMAGE_DIR
from tools.lifespan import lifespan
from tools.logger import configure_uvicorn_logging, get_logger
import os

logger = get_logger(__name__, "python")
configure_uvicorn_logging("python")




ENABLE_DOCS = os.getenv("ENABLE_DOCS", "").lower() in ("1", "true", "yes")
app = FastAPI(
    lifespan=lifespan,
    docs_url="/docs" if ENABLE_DOCS else None,
    redoc_url="/redoc" if ENABLE_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_DOCS else None,
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    """为 API 响应补充基础安全响应头。"""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    started_at = time.perf_counter()

    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "请求处理失败 request_id=%s method=%s path=%s client=%s",
            request_id,
            request.method,
            request.url.path,
            get_client_ip(request)
        )
        raise

    duration_ms = (time.perf_counter() - started_at) * 1000
    log_method = logger.warning if response.status_code >= 400 else logger.info
    log_method(
        "HTTP请求 request_id=%s method=%s path=%s status=%s duration_ms=%.1f client=%s",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        get_client_ip(request)
    )

    # 统计前台访问量 按天去重 IP + 请求数 后台和图片请求不计入
    try:
        redis = getattr(request.app.state, "redis", None)
        if (
            redis is not None
            and request.method == "GET"
            and request.url.path.startswith("/api/")
            and not request.url.path.startswith("/api/admin")
        ):
            day = time.strftime("%Y%m%d")
            visit_key = f"stats:visit:{day}"
            if await redis.sadd(visit_key, get_client_ip(request)):
                await redis.incr("stats:visit:total")
            await redis.expire(visit_key, 40 * 86400)

            pv_key = f"stats:pv:{day}"
            await redis.incr(pv_key)
            await redis.expire(pv_key, 40 * 86400)
    except Exception:
        # 统计失败不能影响业务请求
        pass

    response.headers.setdefault("X-Request-ID", request_id)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault(
        "Referrer-Policy",
        "strict-origin-when-cross-origin"
    )
    return response

"""添加中间件"""

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "https://chuhlblog.top,"
        "https://www.chuhlblog.top,"
        "http://localhost,"
        "https://localhost,"
        "capacitor://localhost,"
        "http://tauri.localhost,"
        "http://localhost:5173,"
        "http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware, # type: ignore[arg-type]
    allow_origins=allowed_origins, # type: ignore[arg-type]
    allow_credentials=False, # type: ignore[arg-type]
    allow_methods=["*"], # type: ignore[arg-type]
    allow_headers=["*"], # type: ignore[arg-type]
)

"""挂载管理员后台界面"""
ADMIN_STATIC = (
    Path(__file__).resolve().parent
    / "admin"
    / "static"
)

@app.get("/admin", include_in_schema=False)
async def admin_redirect():
    return RedirectResponse("/admin/login.html")
app.mount("/admin",StaticFiles(directory=str(ADMIN_STATIC),html=True),name="admin_static")
app.mount("/images",StaticFiles(directory=str(IMAGE_DIR)),name="image_static")


"""添加路由"""
app.include_router(user)
app.include_router(products)
app.include_router(announcements)
app.include_router(order)
app.include_router(report)
app.include_router(feedbacks)
app.include_router(student_verifications)
app.include_router(review)
app.include_router(chat)
app.include_router(admin)
app.include_router(admin_user)
app.include_router(admin_product)
app.include_router(admin_order)
app.include_router(admin_overview)
app.include_router(admin_reports)
app.include_router(admin_feedbacks)
app.include_router(admin_student_verifications)
app.include_router(admin_announcement)
app.include_router(admin_campuses)
app.include_router(admin_system)
app.include_router(admin_logs)




if __name__ == '__main__':
    uvicorn.run(app,
        host="127.0.0.1",
        port=8000,
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
        access_log=False,
        log_config=None
    )
