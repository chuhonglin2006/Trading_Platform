"""用户接口"""
from typing import Any
from crud.users import (
    get_seller_public_info,
    get_user_info,
    list_user_devices,
    remove_user_device,
    remove_user_avatar,
    refresh_tokens,
    request_device_login_code,
    revoke_all_user_sessions,
    revoke_refresh_token,
    send_code,
    set_user_avatar,
    user_login,
    user_register,
    user_reset_password,
    send_reset_code,
    verify_device_login,
)
from database.redis_config import get_redis
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Request,
    Response,
    UploadFile,
)
from schemas.user import (
    DeviceCodeRequest,
    DeviceVerifyRequest,
    Login,
    RefreshRequest,
    Register,
    ResetPassword,
    SendCodeRequest,
)
from tools.client_ip import get_client_ip
from tools.image_captcha import create_image_captcha, verify_image_captcha
from tools.limit import ip_rate_limit

user = APIRouter()


"""用户登录接口"""
@user.post("/api/auth/login",dependencies=[Depends(ip_rate_limit("login", 60, 300))])
async def login(data:Login,request:Request,redis = Depends(get_redis)) -> dict[str,Any]:
    login_ip = get_client_ip(request)
    result = await user_login(
        redis,
        data.username,
        data.password,
        login_ip,
        device_fingerprint=data.device_fingerprint,
        device_name=data.device_name,
        user_agent=request.headers.get("user-agent"),
    )
    return result


"""新设备登录：发送邮箱验证码"""
@user.post(
    "/api/auth/login/send-device-code",
    dependencies=[Depends(ip_rate_limit("login_device_code", 30, 600))]
)
async def send_device_code(
    data: DeviceCodeRequest,
    request: Request,
    redis = Depends(get_redis)
) -> dict[str, Any]:
    return await request_device_login_code(
        redis,
        data.verify_ticket,
        str(data.email),
        get_client_ip(request),
    )


"""新设备登录：校验邮箱验证码并签发 token"""
@user.post(
    "/api/auth/login/verify-device",
    dependencies=[Depends(ip_rate_limit("login_device_verify", 30, 600))]
)
async def verify_device(
    data: DeviceVerifyRequest,
    request: Request,
    redis = Depends(get_redis)
) -> dict[str, Any]:
    return await verify_device_login(
        redis,
        data.verify_ticket,
        str(data.email),
        data.code,
        get_client_ip(request),
    )


"""上传 / 更换当前用户头像接口"""
@user.post("/api/users/me/avatar")
async def upload_my_avatar(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_user_info),
    redis = Depends(get_redis)
) -> dict[str, Any]:
    return await set_user_avatar(redis, current_user["id"], file)


"""移除当前用户头像接口"""
@user.delete("/api/users/me/avatar")
async def delete_my_avatar(
    current_user: dict = Depends(get_user_info),
    redis = Depends(get_redis)
) -> dict[str, Any]:
    return await remove_user_avatar(redis, current_user["id"])


"""获取当前用户已信任设备列表"""
@user.get("/api/users/me/devices")
async def get_my_devices(
    current_user: dict = Depends(get_user_info),
    redis = Depends(get_redis)
) -> dict[str, Any]:
    return await list_user_devices(redis, current_user["id"])


"""移除当前用户的一个信任设备"""
@user.delete("/api/users/me/devices/{device_id}")
async def delete_my_device(
    device_id: int,
    current_user: dict = Depends(get_user_info),
    redis = Depends(get_redis)
) -> dict[str, Any]:
    return await remove_user_device(redis, current_user["id"], device_id)

"""刷新token接口"""
@user.post("/api/auth/refresh",dependencies=[Depends(ip_rate_limit("refresh", 60, 60))])
async def refresh(data:RefreshRequest,redis = Depends(get_redis)) -> dict[str,str]:
    return await refresh_tokens(redis,data.refresh_token)

"""退出登录接口 让 refresh token 失效"""
@user.post("/api/auth/logout")
async def logout(data:RefreshRequest,redis = Depends(get_redis)) -> dict[str,Any]:
    await revoke_refresh_token(redis,data.refresh_token)
    return {"code": 200, "message": "已退出"}

"""退出所有设备接口 让该用户全部 refresh token 与 access token 失效"""
@user.post("/api/auth/logout-all")
async def logout_all(current_user: dict = Depends(get_user_info), redis = Depends(get_redis)) -> dict[str,Any]:
    await revoke_all_user_sessions(redis, current_user["id"])
    return {"code": 200, "message": "已退出所有设备，请重新登录"}

"""获取当前用户信息接口"""
@user.get("/api/auth/me")
async def get_info(user_info:dict = Depends(get_user_info)) -> dict[str,Any]:
    return user_info

"""获取图片验证码接口"""
@user.get("/api/captcha",dependencies=[Depends(ip_rate_limit("captcha", 60, 60))])
async def get_captcha(response: Response, redis = Depends(get_redis)) -> dict[str,Any]:
    response.headers["Cache-Control"] = "no-store"
    return await create_image_captcha(redis)

"""发送验证码接口"""
@user.post("/api/auth/send-code")
async def send_register_code(
    data: SendCodeRequest,
    request: Request,
        redis=Depends(get_redis)
) -> dict[str, int | str]:
    client_ip = get_client_ip(request)
    # 先校验图片验证码
    await verify_image_captcha(redis, data.captcha_id, data.captcha_code)
    await send_code(redis,str(data.user_email), client_ip)
    return {
        "code": 200,
        "message": "验证码发送成功"
    }

"""用户注册接口"""
@user.post("/api/auth/register",dependencies=[Depends(ip_rate_limit("register",30,3600))])
async def register(data:Register,request:Request,redis = Depends(get_redis)) -> dict[Any, Any]:
    register_ip = get_client_ip(request)
    result = await user_register(
        redis,
        data.username,
        data.student_id,
        str(data.email),
        data.password,
        data.code,
        register_ip,
        device_fingerprint=data.device_fingerprint,
        device_name=data.device_name,
        user_agent=request.headers.get("user-agent"),
    )
    return result

"""获取其他卖家公共信息接口"""
@user.get("/api/users/{user_id}",dependencies=[Depends(ip_rate_limit("seller_info", 60, 60))])
async def get_other_seller_info(user_id: int, redis=Depends(get_redis)) -> dict[str, Any]:
    result = await get_seller_public_info(redis,user_id)
    return result

"""重置密码发送验证码接口"""
@user.post("/api/auth/forgot-password/send-code")
async def forgot_send_code(data: SendCodeRequest, request: Request,background: BackgroundTasks, redis=Depends(get_redis)):
    ip = get_client_ip(request)
    await verify_image_captcha(redis, data.captcha_id, data.captcha_code)
    await send_reset_code(redis, str(data.user_email), ip, background)
    return {"code": 200,
            "message": "如果该邮箱已注册,验证码已发送,请查收"
        }

"""重置密码接口"""
@user.post("/api/auth/reset-password",dependencies=[Depends(ip_rate_limit("reset_pwd", 20, 600))])
async def reset_password(data: ResetPassword, request: Request, redis=Depends(get_redis)):
    await user_reset_password(redis, str(data.email), data.code, data.new_password,get_client_ip(request))
    return {"code":200,
            "message":"密码重置成功,请使用新密码登录"
        }
