"""聊天内容安全：识别个人联系方式与站外引流内容，并替换为星号。

设计目标：
- 只依赖标准库，方便在发送消息的同步路径中快速调用；
- 识别结果同时给出分类，前端据此提示发送方或接收方；
- 一旦命中，整条消息内容全部变成 *，原始内容不落库、不写日志。

规则集中在 CONTACT_KEYWORDS / OFF_PLATFORM_KEYWORDS 中，后续可按运营需要增删。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

MASK_CHAR = "*"

# 消息类型沿用 chat_messages.message_type，不新增数据库字段：
#   text / masked_contact / masked_off_platform / masked_mixed
MESSAGE_TYPE_BY_CATEGORY = {
    "contact": "masked_contact",
    "off_platform": "masked_off_platform",
    "mixed": "masked_mixed",
}
CATEGORY_BY_MESSAGE_TYPE = {value: key for key, value in MESSAGE_TYPE_BY_CATEGORY.items()}

# 匹配前会做 NFKC、转小写，并去掉空白和常见分隔符，因此这里写紧凑小写形式。
CONTACT_KEYWORDS = (
    # 微信 / WX / VX / V
    "微信",
    "威信",
    "薇信",
    "维信",
    "徽信",
    "微❤",
    "微♥",
    "微芯",
    "薇芯",
    "v芯",
    "绿泡泡",
    "v信",
    "vx",
    "wx",
    "weixin",
    "wechat",
    "v号",
    "加v",
    "加个v",
    "加微",
    "加个微",
    "微我",
    "v我",
    "加q",
    "加个q",
    "留q",
    "留个q",
    # QQ / 扣扣
    "qq",
    "扣扣",
    "企鹅",
    "q号",
    # 手机 / 电话 / 座机
    "手机号",
    "手机号码",
    "电话号码",
    "联系电话",
    "电话联系",
    "打我电话",
    "给我电话",
    "打电话",
    "致电",
    "留个电话",
    "电话多少",
    "手机联系",
    "手机同号",
    "同号",
    "call我",
    # 联系意图 / 添加好友
    "联系方式",
    "联系我",
    "加我",
    "加好友",
    "加个好友",
    "留个联系方式",
    "怎么联系",
    "私聊",
    "私信",
    "私我",
    "滴滴我",
    "戳我",
    # 二维码 / 名片
    "二维码",
    "收款码",
    "扫码",
    "扫一扫",
    "扫我",
    "名片",
    # 其他社交 / 支付账号
    "微博",
    "抖音",
    "快手",
    "小红书",
    "支付宝",
    "闲鱼",
    "钉钉",
    "飞书",
    "telegram",
    "电报",
    "whatsapp",
    "instagram",
    "facebook",
    "snapchat",
    "linkedin",
    "bilibili",
    "哔哩哔哩",
    "twitter",
    "推特",
    "discord",
    "line号",
    # 其他个人敏感信息
    "身份证",
    "银行卡",
    # 邮箱
    "邮箱",
    "email",
)

OFF_PLATFORM_KEYWORDS = (
    # 明确绕过平台
    "脱离平台",
    "离开平台",
    "平台外",
    "平台之外",
    "站外",
    "绕过平台",
    "绕开平台",
    "避开平台",
    "不走平台",
    "别走平台",
    "不要走平台",
    "不用走平台",
    "不用平台",
    "不在平台",
    "不通过平台",
    "不经过平台",
    # 私下交易 / 私下支付
    "私下交易",
    "私下付款",
    "私下转账",
    "私下支付",
    "私下聊",
    "私下联系",
    "私下说",
    "私下谈",
    "私底下",
    "私下转",
    "私单",
    "走私单",
    "走私下",
    # 线下绕开平台支付（注意：“面交”是平台正常流程，不在这里屏蔽）
    "线下交易",
    "线下付款",
    "线下支付",
    "线下转账",
    "线下打款",
    "线下结算",
    "走线下",
    # 直接转账 / 打款
    "直接转账",
    "转账给我",
    "转钱给我",
    "打款给我",
    "先转账",
    "先打款",
    "直接打钱",
    "打钱给我",
    "转我",
    # 引流到群
    "加群",
    "加个群",
    "加一下群",
    "加下群",
    "进群",
    "进个群",
    "qq群",
    "微信群",
    "群号",
    "拉你进群",
    "拉我进群",
    "拉群",
    "建群",
    # 绕开平台费用
    "省手续费",
    "免手续费",
    "绕开手续费",
    "避开手续费",
    # 站外链接
    "外部链接",
    "站外链接",
)


def _compact(text: str) -> str:
    """去掉空白、标点和零宽字符，保留中英文、数字与爱心符号。"""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff\u2764\u2665]+", "", text)


_COMPACT_CONTACT_KEYWORDS = tuple(_compact(item) for item in CONTACT_KEYWORDS)
_COMPACT_OFF_PLATFORM_KEYWORDS = tuple(_compact(item) for item in OFF_PLATFORM_KEYWORDS)

# 兼容直接用 V / Q 加冒号留账号的写法（避免匹配普通英文单词里的 v / q）。
_V_OR_Q_CONTACT_RE = re.compile(
    r"(?<![a-z])(?:v\s*[：:]\s*[a-z0-9_-]{4,}|q\s*[：:]\s*[0-9]{5,12})",
    re.IGNORECASE,
)
# “我电话是 12345” 这类短号码也要拦截（避免单独匹配“电话手表”等商品词）。
_PHONE_CONTEXT_RE = re.compile(
    r"(?:电话(?:号码)?|座机|固话)[是为：:]*[0-9]{5,12}"
)

# 邮箱 / 链接
_EMAIL_RE = re.compile(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}", re.IGNORECASE)
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_BARE_DOMAIN_RE = re.compile(
    r"(?<![a-z0-9@._-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"(?:com|cn|net|org|top|xyz|vip|cc|me|io|link|shop|club|site|online|info|"
    r"app|dev|tech|store|fun|icu|pro|biz|co|tv|im)(?![a-z0-9-])",
    re.IGNORECASE,
)

# 数字中的中文数字（含常见大写/谐音）统一转成 ASCII，便于识别“幺三八…”这类写法。
_CN_DIGIT_TRANS = str.maketrans(
    {
        "零": "0", "〇": "0", "○": "0",
        "一": "1", "壹": "1", "幺": "1",
        "二": "2", "贰": "2", "两": "2",
        "三": "3", "叁": "3",
        "四": "4", "肆": "4",
        "五": "5", "伍": "5",
        "六": "6", "陆": "6",
        "七": "7", "柒": "7",
        "八": "8", "捌": "8",
        "九": "9", "玖": "9",
    }
)

# 手机号：支持 +86 / 86 / 00 86 前缀，也允许数字之间夹空格、短横线等分隔。
_MOBILE_RE = re.compile(
    r"(?<![0-9])(?:(?:\+|00)?86[\s\-_.·]*)?1[3-9](?:[\s\-_.·]*[0-9]){9}(?![0-9])"
)
# 座机 / 400 / 800 号码
_LANDLINE_RE = re.compile(
    r"(?<![0-9])(?:0[0-9]{2,3}[\s\-]?[0-9]{7,8}|(?:400|800)[\s\-]?[0-9]{3}[\s\-]?[0-9]{4})(?![0-9])"
)
# 独立出现的 8~12 位数字（很可能是 QQ 号 / 学号等个人号码）
_LONG_NUMBER_RE = re.compile(r"(?<![0-9a-z])([1-9][0-9]{7,11})(?![0-9a-z])")
# 整条消息只有 5~12 位数字（或数字间只有分隔符），按 QQ 号处理
_PURE_LONG_NUMBER_RE = re.compile(r"[1-9][0-9]{4,11}")
_NUMBER_SEPARATOR_RE = re.compile(r"[\s\-_.·•*~`'\"|/+\\,，。！？!?、:：;；()（）\[\]【】{}<>《》]+")


@dataclass(frozen=True)
class ModerationResult:
    """一条聊天消息的审核结果。"""

    content: str
    is_masked: bool
    category: str | None = None  # contact / off_platform / mixed / None
    message_type: str = "text"

    @property
    def masked(self) -> bool:
        return self.is_masked


def _is_date_like_digits(value: str) -> bool:
    """判断 8 位数字是不是 YYYYMMDD 日期，避免把“2026-12-19”误判成 QQ 号。"""
    if len(value) != 8 or not value.isdigit():
        return False
    year = int(value[:4])
    month = int(value[4:6])
    day = int(value[6:8])
    return 1900 <= year <= 2100 and 1 <= month <= 12 and 1 <= day <= 31


def moderate_chat_content(content: str) -> ModerationResult:
    """判断内容是否包含联系方式或站外引流；命中时整条内容替换为等长 * 号。"""
    if not content:
        return ModerationResult(content=content, is_masked=False)

    text = unicodedata.normalize("NFKC", content).lower()
    compact = _compact(text)
    categories: set[str] = set()

    if (
        any(keyword and keyword in compact for keyword in _COMPACT_CONTACT_KEYWORDS)
        or _V_OR_Q_CONTACT_RE.search(text)
        or _EMAIL_RE.search(text)
    ):
        categories.add("contact")

    if (
        any(keyword and keyword in compact for keyword in _COMPACT_OFF_PLATFORM_KEYWORDS)
        or _URL_RE.search(text)
        or _BARE_DOMAIN_RE.search(text)
    ):
        categories.add("off_platform")

    digit_text = text.translate(_CN_DIGIT_TRANS)
    if (
        _MOBILE_RE.search(digit_text)
        or _LANDLINE_RE.search(digit_text)
        or _PHONE_CONTEXT_RE.search(digit_text)
    ):
        categories.add("contact")
    elif any(
        not _is_date_like_digits(match.group(1))
        for match in _LONG_NUMBER_RE.finditer(digit_text)
    ):
        categories.add("contact")
    else:
        numeric_only = _NUMBER_SEPARATOR_RE.sub("", digit_text)
        if _PURE_LONG_NUMBER_RE.fullmatch(numeric_only) and not _is_date_like_digits(numeric_only):
            categories.add("contact")

    if not categories:
        return ModerationResult(content=content, is_masked=False)

    category = "mixed" if len(categories) > 1 else next(iter(categories))
    return ModerationResult(
        content=MASK_CHAR * len(content),
        is_masked=True,
        category=category,
        message_type=MESSAGE_TYPE_BY_CATEGORY[category],
    )


def moderation_fields(message_type: str | None) -> dict[str, object]:
    """把数据库中的 message_type 转成接口返回的屏蔽元数据。"""
    category = CATEGORY_BY_MESSAGE_TYPE.get(message_type or "")
    return {
        "is_masked": category is not None,
        "mask_category": category,
    }
