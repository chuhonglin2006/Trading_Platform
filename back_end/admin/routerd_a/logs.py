"""管理员日志查看接口：应用日志 + 服务器日志（文件优先 + journalctl 兜底）。

兼容 Ubuntu/Debian 与 Alibaba Cloud Linux/RHEL/CentOS 的日志路径：
- 系统综合日志：/var/log/syslog -> /var/log/messages -> journalctl
- 认证日志：/var/log/auth.log -> /var/log/secure -> journalctl
- 内核日志：/var/log/kern.log -> journalctl -k
"""

import shutil
import subprocess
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
JOURNAL_TIMEOUT_SECONDS = 10

# 只暴露白名单内的服务器日志，避免任意文件读取。
# paths 按优先级排列：取第一个存在且非空的文件；全部为空/缺失时用 journalctl 兜底。
SERVER_LOGS = [
    {
        "key": "system",
        "name": "系统日志",
        "paths": ["/var/log/syslog", "/var/log/messages"],
    },
    {
        "key": "auth",
        "name": "认证日志",
        "paths": ["/var/log/auth.log", "/var/log/secure"],
    },
    {
        "key": "kern",
        "name": "内核日志",
        "paths": ["/var/log/kern.log"],
    },
    {
        "key": "nginx-error",
        "name": "Nginx 错误日志",
        "paths": ["/www/wwwlogs/chuhlblog.top.error.log"],
    },
    {
        "key": "nginx-access",
        "name": "Nginx 访问日志",
        "paths": ["/www/wwwlogs/chuhlblog.top.log"],
    },
    {
        "key": "dpkg",
        "name": "软件包日志",
        "paths": ["/var/log/dpkg.log", "/var/log/dnf.log"],
    },
]
SERVER_LOG_MAP = {item["key"]: item for item in SERVER_LOGS}

# 文件为空或不存在时用 journald 兜底
JOURNAL_LOGS: dict[str, list[str]] = {
    "system": [
        "journalctl", "--no-pager", "-o", "short-iso", "-n", "{lines}"
    ],
    "auth": [
        "journalctl", "--no-pager", "-o", "short-iso", "-n", "{lines}",
        "-t", "sshd", "-t", "sudo", "-t", "login", "-t", "su",
    ],
    "kern": [
        "journalctl", "--no-pager", "-o", "short-iso", "-n", "{lines}", "-k"
    ],
}


def _journalctl_available() -> bool:
    return shutil.which("journalctl") is not None


def _candidate_paths(item: dict[str, Any]) -> list[Path]:
    values = item.get("paths")
    if not values:
        single = item.get("path")
        values = [single] if single else []
    return [Path(value) for value in values]


def _first_nonempty_path(item: dict[str, Any]) -> Path | None:
    """返回第一个存在、是普通文件且大小大于 0 的候选日志路径。"""
    for path in _candidate_paths(item):
        try:
            if path.is_file() and path.stat().st_size > 0:
                return path
        except OSError:
            continue
    return None


def _first_existing_path(item: dict[str, Any]) -> Path | None:
    for path in _candidate_paths(item):
        try:
            if path.is_file():
                return path
        except OSError:
            continue
    return None


def _file_item(name: str, key: str, source: str, path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "name": name,
        "key": key,
        "source": source,
        "via": "file",
        "path": str(path),
        "size": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
    }


def _journal_item(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": f"{item['name']}（journalctl）",
        "key": f"server:{item['key']}",
        "source": "server",
        "via": "journalctl",
        "path": None,
        "size": None,
        "modified_at": datetime.now().isoformat(),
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


def _count_lines(content: str) -> int:
    """统计实际行数：以换行结尾的内容不额外算一行。"""
    if not content:
        return 0
    return content.count("\n") + (0 if content.endswith("\n") else 1)


def _read_journal(server_key: str, lines: int) -> str:
    """读取 journalctl 最后 lines 行；失败时抛出可读错误。"""
    template = JOURNAL_LOGS.get(server_key)
    if template is None:
        raise HTTPException(status_code=404, detail="该日志不支持 journalctl 读取")
    command = [part.replace("{lines}", str(lines)) for part in template]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=JOURNAL_TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError:
        raise HTTPException(
            status_code=500,
            detail="服务器没有安装 journalctl，无法读取系统日志",
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=504,
            detail="读取 journalctl 日志超时，请稍后重试",
        )
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"读取 journalctl 日志失败：{exc}")

    if completed.returncode != 0:
        raw_detail = (completed.stderr or "").strip()
        lowered = raw_detail.lower()
        if (
            "insufficient permissions" in lowered
            or "not seeing messages from other users" in lowered
            or "permission denied" in lowered
        ):
            raise HTTPException(
                status_code=403,
                detail=(
                    "当前后端运行用户没有读取系统日志的权限。请把运行后端的用户加入 "
                    "adm 和 systemd-journal 组（usermod -aG adm,systemd-journal <后端运行用户>），"
                    "然后重启后端服务；可用 ps -eo user,cmd | grep -E 'uvicorn|gunicorn' 查看运行用户"
                ),
            )
        detail = raw_detail[:300]
        raise HTTPException(
            status_code=500,
            detail=f"读取 journalctl 日志失败：{detail or '未知错误'}",
        )
    return completed.stdout or ""


def _journal_data(item: dict[str, Any], server_key: str, lines: int) -> dict[str, Any]:
    content = _read_journal(server_key, lines)
    show_lines = _count_lines(content)
    return {
        "source": "server",
        "via": "journalctl",
        "name": f"{item['name']}（journalctl）",
        "path": None,
        "size": len(content.encode("utf-8")),
        "modified_at": datetime.now().isoformat(),
        "total_lines": show_lines,
        "show_lines": show_lines,
        "content": content,
    }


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


def _server_log_item(server_key: str) -> dict[str, Any]:
    item = SERVER_LOG_MAP.get(server_key)
    if item is None:
        raise HTTPException(status_code=404, detail="服务器日志不存在")
    return item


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

    journal_available = _journalctl_available()
    for item in SERVER_LOGS:
        path = _first_nonempty_path(item)
        if path is not None:
            files.append(
                _file_item(item["name"], f"server:{item['key']}", "server", path)
            )
            continue
        # 非空文件不存在或为空：journalctl 可用时用 journalctl 兜底
        if journal_available and item["key"] in JOURNAL_LOGS:
            files.append(_journal_item(item))
            continue
        # 没有 journalctl 时，仍然列出存在的空文件
        existing = _first_existing_path(item)
        if existing is not None:
            files.append(
                _file_item(item["name"], f"server:{item['key']}", "server", existing)
            )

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
    via = "file"
    server_key: str | None = None
    server_item: dict[str, Any] | None = None

    if key:
        if key.startswith("app:"):
            display_name = key[len("app:"):]
            file_path = _app_log_file(display_name)
        elif key.startswith("server:"):
            source = "server"
            server_key = key[len("server:"):]
            server_item = _server_log_item(server_key)
            path = _first_nonempty_path(server_item)

            if path is not None:
                display_name = server_item["name"]
                file_path = path
            elif server_key in JOURNAL_LOGS and _journalctl_available():
                # syslog/messages/secure 等文件为空或不存在时，用 journalctl 兜底
                return {
                    "code": 200,
                    "message": "获取日志内容成功",
                    "data": _journal_data(server_item, server_key, lines),
                }
            else:
                existing = _first_existing_path(server_item)
                if existing is None:
                    raise HTTPException(
                        status_code=404, detail=f"{server_item['name']}不存在"
                    )
                display_name = server_item["name"]
                file_path = existing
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
    except PermissionError:
        # 文件存在但当前后端用户无读取权限：服务器日志尝试 journalctl 兜底
        if (
            server_item is not None
            and server_key is not None
            and server_key in JOURNAL_LOGS
            and _journalctl_available()
        ):
            try:
                return {
                    "code": 200,
                    "message": "获取日志内容成功",
                    "data": _journal_data(server_item, server_key, lines),
                }
            except HTTPException:
                pass
        raise HTTPException(
            status_code=403,
            detail=(
                f"后端运行用户没有读取日志文件 {file_path} 的权限，也无法读取 journalctl。"
                "请把运行后端的用户加入 adm 和 systemd-journal 组"
                "（usermod -aG adm,systemd-journal <后端运行用户>），然后重启后端服务"
            ),
        )
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"读取日志失败：{exc}")

    stat = file_path.stat()
    return {
        "code": 200,
        "message": "获取日志内容成功",
        "data": {
            "source": source,
            "via": via,
            "name": display_name or file_path.name,
            "path": str(file_path),
            "size": stat.st_size,
            "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "total_lines": total_lines,
            "show_lines": _count_lines(content),
            "content": content,
        },
    }
