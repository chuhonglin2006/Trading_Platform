"""用户上传图片的安全处理：解码校验、去 EXIF、压缩并转 WebP。

所有用户上传的图片都只把重新编码后的像素写入磁盘，不保存原始字节，
因此手机照片中的 GPS、设备型号等 EXIF 元数据不会泄露。
"""

import warnings
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

# 允许解码的最大像素数（约 6000 万像素），防止小文件解压后占用巨量内存
MAX_IMAGE_PIXELS = 60_000_000

# 各类图片的输出尺寸与质量配置
PRODUCT_IMAGE_MAX_DIMENSION = 1600
PRODUCT_THUMBNAIL_MAX_DIMENSION = 480
AVATAR_MAX_DIMENSION = 512
STUDENT_VERIFICATION_MAX_DIMENSION = 2400

WEBP_QUALITY = 82
THUMBNAIL_QUALITY = 75
AVATAR_QUALITY = 82
STUDENT_VERIFICATION_QUALITY = 88

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


class ImageProcessingError(ValueError):
    """图片无法安全解码或处理时抛出，由调用方转换为 400 错误。"""


def _to_rgb(image: Image.Image) -> Image.Image:
    """透明图片铺白底后转 RGB，避免透明区域在 WebP 中显示异常。"""
    if image.mode in ("RGBA", "LA") or (
        image.mode == "P" and "transparency" in image.info
    ):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def _open_and_decode(data: bytes, label: str) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as source:
                if source.format not in ALLOWED_FORMATS:
                    raise ImageProcessingError(
                        f"{label}格式不支持，只允许上传 JPG、PNG、WEBP 图片"
                    )
                width, height = source.size
                if width <= 0 or height <= 0:
                    raise ImageProcessingError(f"{label}尺寸无效，请重新选择图片")
                if width * height > MAX_IMAGE_PIXELS:
                    raise ImageProcessingError(
                        f"{label}分辨率过高（超过 6000 万像素），请压缩后再上传"
                    )
                source.load()
                # 按 EXIF Orientation 摆正图片；后续重新编码时不再写入任何 EXIF
                oriented = ImageOps.exif_transpose(source)
                return _to_rgb(oriented)
    except ImageProcessingError:
        raise
    except (
        Image.DecompressionBombError,
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
    ):
        raise ImageProcessingError(
            f"{label}文件损坏或无法识别，请重新选择图片"
        )


def _encode_webp(image: Image.Image, max_dimension: int, quality: int) -> bytes:
    width, height = image.size
    longest = max(width, height)
    if longest > max_dimension:
        ratio = max_dimension / longest
        new_size = (
            max(1, round(width * ratio)),
            max(1, round(height * ratio)),
        )
        image = image.resize(new_size, Image.Resampling.LANCZOS)

    output = BytesIO()
    # 不传 exif / icc_profile 等参数，保存时不会携带任何元数据
    image.save(output, format="WEBP", quality=quality, method=6)
    return output.getvalue()


def process_image_to_webp(
    data: bytes,
    *,
    max_dimension: int,
    quality: int = WEBP_QUALITY,
    thumbnail_max_dimension: int | None = None,
    thumbnail_quality: int = THUMBNAIL_QUALITY,
    label: str = "图片",
) -> tuple[bytes, bytes | None]:
    """把原始图片字节重新编码为 WebP，可选同时生成缩略图。

    返回 ``(主图字节, 缩略图字节或 None)``。
    图片损坏、格式不支持或像素数过大时抛出 ``ImageProcessingError``。
    """
    image = _open_and_decode(data, label)
    full_image = _encode_webp(image, max_dimension, quality)
    thumbnail = None
    if thumbnail_max_dimension:
        thumbnail = _encode_webp(
            image, thumbnail_max_dimension, thumbnail_quality
        )
    return full_image, thumbnail
