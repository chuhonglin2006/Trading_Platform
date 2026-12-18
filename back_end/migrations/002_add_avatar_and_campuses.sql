-- 002：用户头像 + 校区表
-- 后端启动时会由 tools/ensure_profile_schema.py 自动补齐下面结构；
-- 本文件用于不方便自动迁移时手工执行。

-- 1) 用户头像字段
--    如果库里已经有同义的 profile_picture_url 列，请使用 CHANGE 保留已有数据；
--    否则直接 ADD。
ALTER TABLE users CHANGE COLUMN profile_picture_url avatar_url VARCHAR(255) NULL;
-- 若不存在 profile_picture_url，改用：
-- ALTER TABLE users ADD COLUMN avatar_url VARCHAR(255) NULL AFTER campus;


-- 2) 校区表
CREATE TABLE IF NOT EXISTS campuses (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(50) NOT NULL COMMENT '校区名称',
    is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否启用',
    sort_order INT NOT NULL DEFAULT 0 COMMENT '排序值，越小越靠前',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uk_campuses_name (name)
) COMMENT='校区表';


-- 3) 默认校区（仅在表为空时执行）
INSERT INTO campuses (name, sort_order, is_active)
SELECT '关山校区', 1, 1
WHERE NOT EXISTS (SELECT 1 FROM campuses);

INSERT INTO campuses (name, sort_order, is_active)
SELECT '鲁巷校区', 2, 1
WHERE NOT EXISTS (SELECT 1 FROM campuses WHERE name = '鲁巷校区');
