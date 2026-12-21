"""商品图片本地存储：与主服务同进程运行 """

import asyncio
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from tools.image_processor import (
    AVATAR_MAX_DIMENSION,
    AVATAR_QUALITY,
    PRODUCT_IMAGE_MAX_DIMENSION,
    PRODUCT_THUMBNAIL_MAX_DIMENSION,
    ImageProcessingError,
    process_image_to_webp,
)
from tools.logger import get_logger

logger = get_logger(__name__, "image")


BACKEND_DIR = Path(__file__).resolve().parent.parent
IMAGE_DIR = BACKEND_DIR / "image_data" / "images"
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

# 单张图片上限 10MB
MAX_FILE_SIZE = 10 * 1024 * 1024

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

# 头像单独存放，限制更严格：前端会裁剪成 512x512 JPEG，这里再兜底 5MB
AVATAR_MAX_FILE_SIZE = 5 * 1024 * 1024
AVATAR_SUBDIR = "avatars"
AVATAR_URL_PREFIX = f"/images/{AVATAR_SUBDIR}/"


def _detect_extension(head: bytes) -> str | None:
    """根据文件头判断真实格式，不信任用户上传的文件名。"""
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return None


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


async def upload_image(product_id: int, file: UploadFile) -> dict:
    """
    保存商品图片：校验后去除 EXIF、压缩转 WebP，并生成缩略图。
    返回结构在原有基础上增加 thumbnail_url / thumbnail_filename。
    """
    if product_id <= 0:
        raise _bad_request("商品ID无效")

    # 最多只读 上限+1 字节，超大文件不会被整个读进内存
    data = await file.read(MAX_FILE_SIZE + 1)
    if not data:
        raise _bad_request("图片文件为空")
    if len(data) > MAX_FILE_SIZE:
        raise _bad_request("图片大小不能超过10MB")

    extension = _detect_extension(data[:16])
    if extension is None:
        raise _bad_request("只允许上传 JPG、PNG、WEBP 图片")

    try:
        image_data, thumbnail_data = await asyncio.to_thread(
            process_image_to_webp,
            data,
            max_dimension=PRODUCT_IMAGE_MAX_DIMENSION,
            thumbnail_max_dimension=PRODUCT_THUMBNAIL_MAX_DIMENSION,
            label="图片",
        )
    except ImageProcessingError as exc:
        raise _bad_request(str(exc))

    filename = f"{uuid.uuid4().hex}.webp"
    thumbnail_filename = f"{uuid.uuid4().hex}_thumb.webp"
    product_dir = IMAGE_DIR / str(product_id)

    def _write() -> None:
        product_dir.mkdir(parents=True, exist_ok=True)
        (product_dir / filename).write_bytes(image_data)
        try:
            (product_dir / thumbnail_filename).write_bytes(thumbnail_data)
        except Exception:
            (product_dir / filename).unlink(missing_ok=True)
            raise

    try:
        # 磁盘写入放进线程，避免阻塞事件循环
        await asyncio.to_thread(_write)
    except OSError:
        logger.exception(
            "图片保存失败 product_id=%s filename=%s", product_id, filename
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="图片保存失败",
        )

    logger.info(
        "图片上传成功 product_id=%s filename=%s size=%s original_size=%s",
        product_id,
        filename,
        len(image_data),
        len(data),
    )
    return {
        "code": 200,
        "message": "图片上传成功",
        "data": {
            "filename": filename,
            "image_url": f"/images/{product_id}/{filename}",
            "thumbnail_filename": thumbnail_filename,
            "thumbnail_url": f"/images/{product_id}/{thumbnail_filename}",
            "product_id": product_id,
            "size": len(image_data),
        },
    }


async def delete_image(product_id: int, file_name: str) -> dict:
    """删除一张图片 文件已经不存在时视为成功"""
    if product_id <= 0:
        raise _bad_request("商品ID无效")
    # 防止路径穿越
    if not file_name or Path(file_name).name != file_name:
        raise _bad_request("非法文件名")
    if Path(file_name).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise _bad_request("非法图片格式")

    product_dir = IMAGE_DIR / str(product_id)

    def _delete() -> None:
        (product_dir / file_name).unlink(missing_ok=True)
        # 商品目录空了就顺手删掉
        try:
            product_dir.rmdir()
        except OSError:
            pass

    try:
        await asyncio.to_thread(_delete)
    except OSError:
        logger.exception(
            "图片删除失败 product_id=%s filename=%s", product_id, file_name
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="图片删除失败",
        )

    logger.info("图片删除成功 product_id=%s filename=%s", product_id, file_name)
    return {"code": 200, "message": "图片删除成功", "data": None}


async def save_avatar(file: UploadFile) -> str:
    """保存用户头像（去除 EXIF、压缩并转 WebP），返回可访问地址。"""
    data = await file.read(AVATAR_MAX_FILE_SIZE + 1)
    if not data:
        raise _bad_request("头像文件为空")
    if len(data) > AVATAR_MAX_FILE_SIZE:
        raise _bad_request("头像大小不能超过5MB")

    extension = _detect_extension(data[:16])
    if extension is None:
        raise _bad_request("只允许上传 JPG、PNG、WEBP 格式的头像")

    try:
        image_data, _ = await asyncio.to_thread(
            process_image_to_webp,
            data,
            max_dimension=AVATAR_MAX_DIMENSION,
            quality=AVATAR_QUALITY,
            label="头像",
        )
    except ImageProcessingError as exc:
        raise _bad_request(str(exc))

    filename = f"{uuid.uuid4().hex}.webp"
    avatar_dir = IMAGE_DIR / AVATAR_SUBDIR

    def _write() -> None:
        avatar_dir.mkdir(parents=True, exist_ok=True)
        (avatar_dir / filename).write_bytes(image_data)

    try:
        await asyncio.to_thread(_write)
    except OSError:
        logger.exception("头像保存失败 filename=%s", filename)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="头像保存失败",
        )

    logger.info(
        "头像上传成功 filename=%s size=%s original_size=%s",
        filename,
        len(image_data),
        len(data),
    )
    return f"{AVATAR_URL_PREFIX}{filename}"


async def delete_avatar_file(avatar_url: str | None) -> None:
    """删除头像文件；地址不合法或文件已不存在时静默跳过。"""
    if not avatar_url or not isinstance(avatar_url, str):
        return
    if not avatar_url.startswith(AVATAR_URL_PREFIX):
        return

    file_name = avatar_url[len(AVATAR_URL_PREFIX):].split("?", 1)[0]
    # 防止路径穿越
    if not file_name or Path(file_name).name != file_name:
        return
    if Path(file_name).suffix.lower() not in ALLOWED_EXTENSIONS:
        return

    def _delete() -> None:
        (IMAGE_DIR / AVATAR_SUBDIR / file_name).unlink(missing_ok=True)

    try:
        await asyncio.to_thread(_delete)
        logger.info("头像文件删除成功 filename=%s", file_name)
    except OSError:
        logger.exception("头像文件删除失败 filename=%s", file_name)
