"""管理后台校区请求模型。"""

from pydantic import BaseModel, Field


class CampusCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    sort_order: int = 0
    is_active: bool = True


class CampusUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    sort_order: int | None = None
    is_active: bool | None = None
