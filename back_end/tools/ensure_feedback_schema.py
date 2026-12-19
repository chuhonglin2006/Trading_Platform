"""启动时补齐用户反馈表结构（只做加法，幂等）。"""

from database.mysql_config import async_engine
from sqlalchemy import text

from tools.logger import get_logger

logger = get_logger(__name__, "mysql")

CREATE_FEEDBACKS_SQL = """
CREATE TABLE IF NOT EXISTS feedbacks (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY COMMENT '反馈ID',
    user_id BIGINT UNSIGNED NOT NULL COMMENT '反馈人用户ID',
    content VARCHAR(1000) NOT NULL COMMENT '反馈内容',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '反馈提交时间',
    KEY idx_feedbacks_user_id (user_id),
    KEY idx_feedbacks_created_at (created_at),
    CONSTRAINT fk_feedbacks_user
        FOREIGN KEY (user_id) REFERENCES users (id)
) COMMENT='用户反馈表'
"""


async def ensure_feedback_schema() -> None:
    """创建反馈表；表已存在时不做任何修改。"""
    async with async_engine.begin() as connection:
        await connection.execute(text(CREATE_FEEDBACKS_SQL))
    logger.info("feedbacks 表已就绪")
