-- 003：用户信任设备表 + 最近设备指纹
-- 后端启动时会由 tools/ensure_profile_schema.py 自动补齐，本文件用于手工执行。

ALTER TABLE users
    ADD COLUMN last_device_fingerprint VARCHAR(128) NULL AFTER avatar_url;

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
) COMMENT='用户信任设备表';
