"""本校学生认证材料私有存储。

两张学生证照片只保存在 image_data/images 之外的私有目录中，
不会通过 /images 静态目录对外暴露，只能由管理员鉴权接口读取。
"""

import asyncio
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from tools.image_processor import (
    STUDENT_VERIFICATION_MAX_DIMENSION,
    STUDENT_VERIFICATION_QUALITY,
    ImageProcessingError,
    process_image_to_webp,
)
from tools.logger import get_logger

logger = get_logger(__name__, "image")


BACKEND_DIR = Path(__file__).resolve().parent.parent
STUDENT_VERIFICATION_DIR = (
    BACKEND_DIR / "private_data" / "student_verifications"
)

# 单张学生证照片上限 5MB
STUDENT_VERIFICATION_MAX_FILE_SIZE = 5 * 1024 * 1024

IMAGE_MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _detect_extension(head: bytes) -> str | None:
    """只根据文件头判断真实格式，不信任上传的文件名。"""
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return None


async def _read_and_validate(
    file: UploadFile | None,
    label: str,
) -> tuple[bytes, str]:
    if file is None:
        raise _bad_request(f"请上传{label}")
    # 最多读 5MB+1，避免超大文件整块读入内存
    data = await file.read(STUDENT_VERIFICATION_MAX_FILE_SIZE + 1)
    if not data:
        raise _bad_request(f"{label}文件为空")
    if len(data) > STUDENT_VERIFICATION_MAX_FILE_SIZE:
        raise _bad_request(f"{label}大小不能超过5MB")
    extension = _detect_extension(data[:16])
    if extension is None:
        raise _bad_request(f"只允许上传 JPG、PNG、WEBP 格式的{label}")
    return data, extension


async def save_student_verification_images(
    cover_image: UploadFile | None,
    first_page_image: UploadFile | None,
) -> tuple[str, str]:
    """校验、去除 EXIF 并压缩保存封面与第一页，返回两个随机文件名。"""
    cover_data, _ = await _read_and_validate(cover_image, "学生证封面")
    first_data, _ = await _read_and_validate(
        first_page_image, "学生证第一页内容"
    )

    try:
        cover_webp, _ = await asyncio.to_thread(
            process_image_to_webp,
            cover_data,
            max_dimension=STUDENT_VERIFICATION_MAX_DIMENSION,
            quality=STUDENT_VERIFICATION_QUALITY,
            label="学生证封面",
        )
        first_webp, _ = await asyncio.to_thread(
            process_image_to_webp,
            first_data,
            max_dimension=STUDENT_VERIFICATION_MAX_DIMENSION,
            quality=STUDENT_VERIFICATION_QUALITY,
            label="学生证第一页内容",
        )
    except ImageProcessingError as exc:
        raise _bad_request(str(exc))

    cover_name = f"{uuid.uuid4().hex}.webp"
    first_name = f"{uuid.uuid4().hex}.webp"

    def _write() -> None:
        STUDENT_VERIFICATION_DIR.mkdir(parents=True, exist_ok=True)
        cover_path = STUDENT_VERIFICATION_DIR / cover_name
        cover_path.write_bytes(cover_webp)
        try:
            (STUDENT_VERIFICATION_DIR / first_name).write_bytes(first_webp)
        except Exception:
            cover_path.unlink(missing_ok=True)
            raise

    try:
        await asyncio.to_thread(_write)
    except OSError:
        logger.exception(
            "学生认证图片保存失败 cover=%s first_page=%s",
            cover_name,
            first_name,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="学生证照片保存失败，请稍后重试",
        )

    logger.info(
        "学生认证材料保存成功 cover=%s first_page=%s",
        cover_name,
        first_name,
    )
    return cover_name, first_name


async def delete_student_verification_images(
    *file_names: str | None,
) -> None:
    """删除认证图片（用于提交失败时清理），失败只记录日志。"""
    valid_names = [
        name for name in file_names
        if name and Path(name).name == name
    ]
    if not valid_names:
        return

    def _delete() -> None:
        for name in valid_names:
            (STUDENT_VERIFICATION_DIR / name).unlink(missing_ok=True)

    try:
        await asyncio.to_thread(_delete)
    except Exception:
        logger.exception(
            "学生认证图片清理失败 file_names=%s",
            valid_names,
        )


def get_student_verification_image_path(file_name: str) -> Path:
    """按数据库中的随机文件名取得私有文件路径，拒绝任何路径穿越。"""
    if not file_name or Path(file_name).name != file_name:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="认证材料图片不存在",
        )
    path = STUDENT_VERIFICATION_DIR / file_name
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="认证材料图片不存在",
        )
    return path


def get_student_verification_media_type(file_name: str) -> str:
    return IMAGE_MEDIA_TYPES.get(
        Path(file_name).suffix.lower(),
        "application/octet-stream",
    )
