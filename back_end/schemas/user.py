"""用户路由的模型类"""
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


"""用户登录模型类（用户名登录，兼容旧客户端的邮箱登录）"""
class Login(BaseModel):
    # 注册时设置的用户名，前端目前只发送该字段
    username: str | None = Field(default=None, max_length=50)
    # 兼容仍按邮箱登录的旧客户端
    user_email: str | None = Field(default=None, max_length=100)
    password: str = Field(min_length=1, max_length=64)
    # 浏览器/App 计算出的设备指纹，用于判断是否为新设备
    device_fingerprint: str | None = Field(default=None, max_length=128)
    device_name: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _require_identifier(self):
        identifier = (self.username or self.user_email or "").strip()
        if not identifier:
            raise ValueError("用户名不能为空")
        self.username = identifier
        email = (self.user_email or "").strip()
        self.user_email = email or None
        return self

"""发送验证码模型类"""
class SendCodeRequest(BaseModel):
    user_email:EmailStr
    captcha_id:str = Field(min_length=1, max_length=64)
    captcha_code:str = Field(min_length=1, max_length=8)

"""用户注册模型类"""
class Register(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    student_id: str = Field(min_length=9, max_length=9)
    email: EmailStr
    code: str = Field(
        min_length=6,
        max_length=6,
        pattern=r"^[0-9]{6}$",
    )
    password: str = Field(min_length=6, max_length=64)
    device_fingerprint: str | None = Field(default=None, max_length=128)
    device_name: str | None = Field(default=None, max_length=100)


"""新设备登录：发送邮箱验证码"""
class DeviceCodeRequest(BaseModel):
    verify_ticket: str = Field(min_length=1, max_length=128)
    email: EmailStr


"""新设备登录：校验邮箱验证码"""
class DeviceVerifyRequest(BaseModel):
    verify_ticket: str = Field(min_length=1, max_length=128)
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")

"""刷新token / 退出登录模型类"""
class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=128)

"""重置密码模型类"""
class ResetPassword(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")
    new_password: str = Field(min_length=6, max_length=64)

    @field_validator("new_password")
    @classmethod
    def _check_bytes(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:   # bcrypt 只取前 72 字节
            raise ValueError("密码过长")
        return v
