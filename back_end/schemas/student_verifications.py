"""本校学生认证接口请求模型"""

import re

from pydantic import BaseModel, field_validator


_ENROLLMENT_MONTH_RE = re.compile(r"^(19|20)\d{2}-(0[1-9]|1[0-2])$")


class StudentVerificationCreate(BaseModel):
    """用户提交学生认证申请时填写的文字信息（图片单独以文件上传）。"""

    name: str
    student_id: str
    enrollment_month: str

    @field_validator("name", mode="before")
    @classmethod
    def _validate_name(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("请填写姓名")
        value = value.strip()
        if len(value) > 50:
            raise ValueError("姓名不能超过50个字符")
        return value

    @field_validator("student_id", mode="before")
    @classmethod
    def _validate_student_id(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("请填写学号")
        value = value.strip()
        if len(value) > 30:
            raise ValueError("学号不能超过30个字符")
        return value

    @field_validator("enrollment_month", mode="before")
    @classmethod
    def _validate_enrollment_month(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("请选择入学时间")
        value = value.strip()
        if not _ENROLLMENT_MONTH_RE.fullmatch(value):
            raise ValueError("入学时间格式不正确，请选择年月（如 2024-09）")
        return value
