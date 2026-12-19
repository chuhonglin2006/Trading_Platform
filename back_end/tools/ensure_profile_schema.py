"""启动时补齐个人资料与校区功能所需的表结构（只做加法，幂等）。"""

from database.mysql_config import async_engine
from sqlalchemy import text

from tools.logger import get_logger

logger = get_logger(__name__, "mysql")

DEFAULT_CAMPUSES = [("关山校区", 1), ("鲁巷校区", 2)]

CREATE_CAMPUSES_SQL = """
CREATE TABLE IF NOT EXISTS campuses (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(50) NOT NULL COMMENT '校区名称',
    is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
    sort_order INT NOT NULL DEFAULT 0 COMMENT '排序值，越小越靠前',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uk_campuses_name (name)
) COMMENT='校区表'
"""

CREATE_USER_DEVICES_SQL = """
CREATE TABLE IF NOT EXISTS user_devices (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT UNSIGNED NOT NULL,
    fingerprint VARCHAR(128) NOT NULL COMMENT '设备指纹哈希',
    device_name VARCHAR(100) NULL COMMENT '设备名称',
    user_agent VARCHAR(255) NULL,
    last_ip VARCHAR(45) NULL,
    trusted TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_user_device_fingerprint (user_id, fingerprint),
    KEY idx_user_devices_fingerprint (fingerprint),
    CONSTRAINT fk_user_devices_user
        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) COMMENT='用户信任设备表'
"""


async def ensure_profile_schema() -> None:
    async with async_engine.begin() as connection:
        columns = (
            await connection.execute(
                text(
                    """
                    SELECT COLUMN_NAME
                    FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'users'
                      AND COLUMN_NAME IN (
                          'avatar_url', 'profile_picture_url',
                          'last_device_fingerprint'
                      )
                    """
                )
            )
        ).scalars().all()
        column_names = set(columns)

        if "avatar_url" not in column_names:
            if "profile_picture_url" in column_names:
                # 兼容历史上已经手工加过的同义列，保留已有数据
                await connection.execute(
                    text(
                        "ALTER TABLE users CHANGE COLUMN profile_picture_url "
                        "avatar_url VARCHAR(255) NULL"
                    )
                )
                logger.info("users.profile_picture_url 已重命名为 avatar_url")
            else:
                await connection.execute(
                    text(
                        "ALTER TABLE users ADD COLUMN avatar_url VARCHAR(255) NULL "
                        "AFTER campus"
                    )
                )
                logger.info("users 表已新增 avatar_url 列")

        if "last_device_fingerprint" not in column_names:
            await connection.execute(
                text(
                    "ALTER TABLE users ADD COLUMN last_device_fingerprint "
                    "VARCHAR(128) NULL AFTER avatar_url"
                )
            )
            logger.info("users 表已新增 last_device_fingerprint 列")

        await connection.execute(text(CREATE_USER_DEVICES_SQL))
        await connection.execute(text(CREATE_CAMPUSES_SQL))

        campus_count = (
            await connection.execute(text("SELECT COUNT(*) FROM campuses"))
        ).scalar_one()
        if not campus_count:
            for name, sort_order in DEFAULT_CAMPUSES:
                await connection.execute(
                    text(
                        "INSERT INTO campuses (name, sort_order, is_active) "
                        "VALUES (:name, :sort_order, 1)"
                    ),
                    {"name": name, "sort_order": sort_order}
                )
            logger.info("校区表已写入默认校区 %s 条", len(DEFAULT_CAMPUSES))
