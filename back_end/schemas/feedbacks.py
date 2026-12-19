"""反馈接口请求模型"""

from pydantic import BaseModel, Field


class FeedbackCreate(BaseModel):
    content: str = Field(min_length=1, max_length=1000)
