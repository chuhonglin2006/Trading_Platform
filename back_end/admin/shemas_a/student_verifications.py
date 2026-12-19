"""管理员审核本校学生认证的请求模型"""
from pydantic import BaseModel, Field


class StudentVerificationRejectRequest(BaseModel):
    """驳回认证申请时必填的原因。"""

    reason: str = Field(min_length=1)
