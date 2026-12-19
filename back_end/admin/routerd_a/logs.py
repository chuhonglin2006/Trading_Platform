"""管理员日志查看接口：应用日志 + Ubuntu 服务器日志。"""

from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from admin.curd_a.admins import get_supper_admin_info

admin_logs = APIRouter()

BASE_DIR = Path(__file__).resolve().parents[2]
LOG_DIR = BASE_DIR / "Log"
MAX_LINES = 5000

# 只暴露白名单内的服务器日志，避免任意文件读取
SERVER_LOGS = [
    ("system", "系统日志", "/var/log/syslog"),
    ("auth", "认证日志", "/var/log/auth.log"),
    ("kern", "内核日志", "/var/log/kern.log"),
    ("nginx-error", "Nginx 错误日志", "/www/wwwlogs/chuhlblog.top.error.log"),
    ("nginx-access", "Nginx 访问日志", "/www/wwwlogs/chuhlblog.top.log"),
    ("dpkg", "软件包日志", "/var/log/dpkg.log"),
]
SERVER_LOG_MAP = {item[0]: item for item in SERVER_LOGS}


def _file_item(name: str, key: str, source: str, path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "name": name,
        "key": key,
        "source": source,
        "size": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
    }


def _read_tail(path: Path, lines: int) -> tuple[str, int]:
    """只保留最后 lines 行，避免大日志占满内存。"""
    tail: deque[str] = deque(maxlen=lines)
    total = 0
    with open(path, "r", encoding="utf-8", errors="replace") as file:
        for line in file:
            total += 1
            tail.append(line)
    return "".join(tail), total


def _app_log_file(filename: str) -> Path:
    safe_name = Path(filename).name
    if safe_name != filename:
        raise HTTPException(status_code=400, detail="非法日志文件名")
    if Path(safe_name).suffix.lower() != ".log":
        raise HTTPException(status_code=403, detail="只允许查看日志文件")
    file_path = LOG_DIR / safe_name
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="日志文件不存在")
    return file_path


def _server_log_file(key: str) -> tuple[str, Path]:
    item = SERVER_LOG_MAP.get(key)
    if item is None:
        raise HTTPException(status_code=404, detail="服务器日志不存在")
    label, raw_path = item[1], Path(item[2])
    if not raw_path.exists() or not raw_path.is_file():
        raise HTTPException(status_code=404, detail=f"{label}不存在")
    return label, raw_path


@admin_logs.get("/api/admin/logs")
async def get_log_files(
    current_admin: dict = Depends(get_supper_admin_info),
) -> dict[str, Any]:
    """应用日志 + 服务器日志。仅超级管理员可访问。"""
    files: list[dict[str, Any]] = []

    if LOG_DIR.exists():
        for file_path in LOG_DIR.iterdir():
            if file_path.is_file() and file_path.suffix.lower() == ".log":
                files.append(
                    _file_item(
                        file_path.name,
                        f"app:{file_path.name}",
                        "app",
                        file_path,
                    )
                )

    for key, label, raw_path in SERVER_LOGS:
        path = Path(raw_path)
        if path.exists() and path.is_file():
            files.append(_file_item(label, f"server:{key}", "server", path))

    files.sort(key=lambda item: item["modified_at"], reverse=True)
    return {"code": 200, "message": "获取日志文件成功", "data": files}


@admin_logs.get("/api/admin/logs/content")
async def get_log_content(
    key: str | None = Query(default=None),
    filename: str | None = Query(default=None),
    lines: int = Query(1000, ge=1, le=MAX_LINES),
    current_admin: dict = Depends(get_supper_admin_info),
) -> dict[str, Any]:
    """读取日志内容。key 形如 app:xxx.log 或 server:system。"""
    source = "app"
    display_name = ""
    file_path: Path

    if key:
        if key.startswith("app:"):
            display_name = key[len("app:"):]
            file_path = _app_log_file(display_name)
        elif key.startswith("server:"):
            source = "server"
            display_name, file_path = _server_log_file(key[len("server:"):])
        else:
            raise HTTPException(status_code=400, detail="非法日志标识")
    elif filename:
        # 兼容旧前端的 filename 参数
        display_name = filename
        file_path = _app_log_file(filename)
    else:
        raise HTTPException(status_code=400, detail="缺少日志文件名")

    try:
        content, total_lines = _read_tail(file_path, lines)
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"读取日志失败：{exc}")

    stat = file_path.stat()
    return {
        "code": 200,
        "message": "获取日志内容成功",
        "data": {
            "source": source,
            "name": display_name or file_path.name,
            "size": stat.st_size,
            "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "total_lines": total_lines,
            "show_lines": content.count("\n") + (1 if content else 0),
            "content": content,
        },
    }
