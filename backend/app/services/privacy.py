"""隐私分级（移植自参考实现 Privacy.swift）。

三级：normal / internal_data / credential。
- credential：出现密钥、口令、令牌赋值等 → 不外发、不留历史
- internal_data：出现「不要外发 / 仅限本地 / 无痕」、内部资料、身份证、手机号、邮箱、内网 IP 等
  → 本次不外发、不写新历史
- 未写完的私密字段（正在输入手机号 / 邮箱 / 凭据）单独判断，用于暂停保存与外发

这些都是辅助识别，不等于零泄漏保证。
"""
from __future__ import annotations

import re
from enum import Enum

from .textkit import HAN, ZERO_WIDTH, ZS, compile_pattern, find, has_any

_CREDENTIALS = compile_pattern(
    r"""(?:api[_-]?(?:key|token)|\btoken|password|passwd|client[_-]?secret|access[_-]?token|refresh[_-]?token|private[_-]?key|authorization|口令|密码|秘钥|密钥|验证码)["']?\s*[:：=]\s*["']?[^,\s"'}]+|(?:^|\s)(?:AKIA|ASIA)[A-Z0-9]{16}\b"""
)

_SECRETS = compile_pattern(
    r"""(?:-----BEGIN (?:[A-Z]+ )?PRIVATE KEY|(?:sk|ghp|gho|xox[baprs]|github_pat)[_-][a-z0-9_-]{10,}|(?:password|secret|access[_ -]?token|api[_ -]?key|authorization|口令|密码|密钥|验证码)\s*(?:[：:=]|为|是)\s*\S+|bearer\s+\S{8,}|https?://[^/\s:]+:[^/\s]+@)"""
)

_RESTRICTIONS = compile_pattern(
    r"""(?:请勿|不要|不准|不许|不允许|禁止|严禁|不能|不可|不得|不必|切勿|勿|别|不)\s*(?:再|自动|将本次内容|把内容|向外|对外|传到|发送到|提交给)?\s*(?:上传|联网|上网|外传|外发|传给模型|传给大模型|发给模型|发到云端|发送到云端|保存到历史|保存历史|留记录|存入历史|记录历史|留存|留痕|保存|写入历史)|(?:仅限|只在|仅在|限于|只限)(?:本地|本机|离线)|(?:本地|本机|离线)处理|不出本地|无痕(?:模式|处理)|do not (?:upload|save|retain|send to the cloud)|local only"""
)

_NO_TRANSFER = compile_pattern(
    r"""(?:不得|严禁|禁止|不能|避免|不准|不要|不可|不许|不同意|不允许|切勿|不希望|不应|无需|请勿|不对外|勿|别|不要再|不必|拒绝|不再|别再|不向|不传)[^。；，,;！!？?\n]{0,28}(?:上[传云]|外[发传]|发往|联网|上网|传到|传给|同步到|传至|发至|提供给|交给|(?:发|传|送|提交|提供|同步|交|交由)[^。；，,;！!？?\n]{0,10}(?:模型|第三方|云|外部|平台|ai\b|服务器|网络)|(?:记|存|写|留|保存|加入|进|添加)[^。；，,;！!？?\n]{0,8}(?:历史|记录|磁盘|硬盘|日志|档案|记忆)|落盘|留存|留痕|保存)|(?:不要|别|不|免)(?:记|存|写|留)(?:到|入|进)?(?:本地)?(?:历史|记录|日志)|(?:do not|don['’]t|never|must not|no)\s+(?:[\w-]+\s+){0,4}(?:send|upload|store|log|retain|transmit|share|save|forward|sync|record|keep)\b"""
)

_NEGATIVE = (
    r"(?:不用|不要|不想|不应|不准|不可以|不许|不要再|请勿|不能|不得|不可|不希望|不同意|不同意再|不允许|禁止|严禁|切勿|避免|无需|拒绝|不必|甭|莫|勿|别|不再|绝不|不愿意|不(?=存|发|传|留|写|记|对外|向外))"
)
_SCOPE = (
    r"(?:历史(?:记录)?|记录里|日志|本地文件|档案|记忆库?|硬盘|磁盘|聊天记录|云(?:端|上)|外网|网络|外面|外部|服务器|平台|模型|第三方|其他(?:人|应用)|别人)"
)
_HANDLING = (
    r"(?:发(?:送|出|给|到|往|出去|上|向|走|过去)|外发|转发|外传|公开|分享给|泄露|传(?:输|到|出|送|给|走|播|上)|上传|联网|同步|上云|保存|留存|留底|保留副本|留档|存(?:下|入|到|档|盘|储|放|在|进)|保存|落盘|留痕|归档|写入(?:磁盘|记忆|文件|历史)|记录(?:下来|在|到|进|入)|记(?:住|下|入|到|进)|缓存|备份到云|离开(?:本机|本地|电脑|这台|当前)|留下(?:底稿|任何|记录|副本|痕迹)|留下来)"
)
_GAP = r"[^。；，,;！!？?\n]{0,40}"
_LOCAL = (
    r"(?:只|仅|限)(?:能|允许|要|留|许|需|可以|用|保留|在|放在){0,3}(?:本地|本机|本次|离线|这台(?:机器|电脑)|当前设备)(?:处理|使用|可见|保存|保留|运行|对话|会话|内|看|上|$)|阅后即焚|阅后即删|不要外流|别让.{0,8}(?:别人看|别人知道|离开本机|离开电脑)"
)
_VERB = r"(?:发|传|寄|存|留|放|写|记|交|上|送|进|给|看|共享|同步|连接|使用|调用)"

_HANDLING_INTENT = compile_pattern(
    "|".join(
        [
            _NEGATIVE + _GAP + "(?:" + _HANDLING + "|" + _VERB + r"[^。；，,;！!？?\n]{0,10}" + _SCOPE + "|" + _SCOPE + r".{0,8}(?:留|存|记|写))",
            _SCOPE + _GAP + _NEGATIVE + r"(?:再|往外|给我|把它|被|给人|给别人|向外|去|自动|做|有|继续){0,3}" + _VERB,
            r"(?:请勿|不要|别|不得|勿|禁止|不许|不准|严禁|甭)(?:再|自动|把它|往外|给我|帮我|向外){0,3}(?:发|传|存|留|记|保存|外泄)(?=$|[了下啊哦吧，。；、,;！!\s])",
            _LOCAL,
        ]
    )
)

_HANDLING_CUE = compile_pattern(r"[不禁勿避无拒甭莫别只仅限阅]", ignore_case=False)

_LOCAL_TERMS = [
    "保密", "客户名单", "内部资料", "公司内部", "不得外传", "内部文件", "不外传", "仅限内部", "底价",
    "商业机密", "内部配方", "未公开配方", "身份证", "内部报价", "真实配方", "病历", "confidential",
    "/Users/", "仅本机", "只在本机", "不要外传", "不许外传", "不可外传", "商业秘密", "个人资料",
    "私人信息", "内部数据", "涉密", "隐私", "不要上传", "禁止上传", "不要联网", "不出本机", "不发云端",
]
_LOCAL_TERMS_RE = compile_pattern("|".join(re.escape(t) for t in _LOCAL_TERMS))

_PRIVATE_IP = compile_pattern(
    r"(?:\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b|\b192\.168\.\d{1,3}\.\d{1,3}\b|\b172\.(?:1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}\b)"
)

_SENSITIVE_ID_PHONE = compile_pattern(
    r"(?:\b\d{17}[\dx]\b|(?<!\d)[1１][3-9３-９](?:[ \-‐‑–—]?\d){9}(?!\d))"
)

_EMAIL = compile_pattern(r"[\w.+-]@[\w.-]+\.\w{2,}")

_PARTIAL_CONTACT = compile_pattern(
    r"""(?:(?:手机|座机|联系(?:电话|人|方式|号码)|电话|证件|身份证|护照|银行卡|信用卡|社保卡|验证[码碼]|手机短信|移动电话)(?:联系|手机|座机|电话|号|码|编号|尾号|前缀|是|为|改为|开头|如下){0,5}|(?:tel(?:ephone)?|phone|mobile|cell)\b(?:[ \t]+(?:phone|number|no\.?)){0,2})[\s+＋(（:：=“"'\-]*\d|(?:邮箱|电子邮件|e-?mail\b)(?:地址|账号|帐号|是|为)?\s*[:：=]\s*[\w.+-]+|(?<!\d)[1１][3-9３-９](?:[ \-]?\d){5,9}(?=$|[\s，。；、,;！!])"""
)

_PARTIAL_EMAIL = compile_pattern(r"[\w.+-]@[\w.-]*(?=$|[^\w.-])")

_PARTIAL_SECRET = compile_pattern(
    r"""(?:手机|联系电话|电话|身份证号|验证[码碼])\s*[：:=]?\s*[\d -]{2,}(?=$|[^\d -])|(?:api[_-]?(?:key|token)|\btoken|password|passwd|client[_-]?secret|access[_-]?token|refresh[_-]?token|private[_-]?key|authorization|口令|密码|密钥|验证码)["']?\s*[:：=]\s*["']?\s*(?=$|[\n，。；、,;])""",
    ignore_case=True,
)
_PARTIAL_SECRET = re.compile(_PARTIAL_SECRET.pattern, re.IGNORECASE | re.MULTILINE)

_HAS_SPACING = compile_pattern(rf"[{ZS}\t{ZERO_WIDTH}]", ignore_case=False)
_SPACING = compile_pattern(rf"(?:[{ZERO_WIDTH}]+|(?<=[{HAN}])[{ZS}\t]+(?=[{HAN}]))", ignore_case=False)

_DIGIT = re.compile(r"\d")


class Privacy(str, Enum):
    NORMAL = "normal"
    INTERNAL_DATA = "internal_data"
    CREDENTIAL = "credential"

    @property
    def message(self) -> str:
        if self is Privacy.NORMAL:
            return ""
        if self is Privacy.INTERNAL_DATA:
            return "材料可能敏感或要求本地处理。本次不外发、不写新历史，已有记录不变。"
        return "疑似包含密钥或口令。请移除后再继续，不留历史。"


def _for_scanning(text: str) -> str:
    if _HAS_SPACING.search(text) is None or _SPACING.search(text) is None:
        return text
    return _SPACING.sub("", text)


def _handling_restriction(text: str, start: int = 0, end: int | None = None) -> bool:
    """处理「不要保存/别外传」这类语序灵活的表达；长文本按窗口扫描。"""
    end = len(text) if end is None else end
    if end - start <= 512:
        return _HANDLING_INTENT.search(text, start, end) is not None

    def found(a: int, b: int) -> bool:
        return _HANDLING_INTENT.search(text, a, b) is not None

    window: tuple[int, int] | None = None
    for m in _HANDLING_CUE.finditer(text, start, end):
        hit = m.start()
        lo = max(hit - 160, start)
        hi = min(hit + 161, end)
        if window is not None:
            if lo <= window[1]:
                window = (window[0], max(window[1], hi))
                continue
            if found(*window):
                return True
        window = (lo, hi)
    return window is not None and found(*window)


def unfinished_private_field(text: str) -> bool:
    """正在输入手机号 / 邮箱 / 凭据时返回 True：此时不保存、不外发。"""
    if not text:
        return False
    has_at = "@" in text
    if not (
        has_at
        or ":" in text
        or "=" in text
        or "：" in text
        or _DIGIT.search(text) is not None
    ):
        return False
    source = _for_scanning(text)
    if has_at and _PARTIAL_EMAIL.search(source) is not None:
        return True
    return (
        _PARTIAL_CONTACT.search(source) is not None
        or _PARTIAL_SECRET.search(source) is not None
    )


def assess(text: str) -> Privacy:
    if not text:
        return Privacy.NORMAL
    scanned = _for_scanning(text)

    def hit(pattern: re.Pattern[str]) -> bool:
        return pattern.search(scanned) is not None

    if hit(_CREDENTIALS) or hit(_SECRETS):
        return Privacy.CREDENTIAL
    if (
        hit(_RESTRICTIONS)
        or hit(_LOCAL_TERMS_RE)
        or hit(_NO_TRANSFER)
        or _handling_restriction(scanned)
    ):
        return Privacy.INTERNAL_DATA
    if "@" in text and hit(_EMAIL):
        return Privacy.INTERNAL_DATA
    if _DIGIT.search(text) is not None and (hit(_SENSITIVE_ID_PHONE) or hit(_PRIVATE_IP)):
        return Privacy.INTERNAL_DATA
    return Privacy.NORMAL


def _has_non_ip_internal(text: str) -> bool:
    scanned = _for_scanning(text)
    if (
        _RESTRICTIONS.search(scanned) is not None
        or _LOCAL_TERMS_RE.search(scanned) is not None
        or _NO_TRANSFER.search(scanned) is not None
        or _handling_restriction(scanned)
    ):
        return True
    if "@" in text and _EMAIL.search(scanned) is not None:
        return True
    if _DIGIT.search(text) is not None and _SENSITIVE_ID_PHONE.search(scanned) is not None:
        return True
    return False


def is_private_ip_only(text: str) -> bool:
    """仅命中内网 IP、未命中任何其他内部敏感词或联系方式时返回 True。"""
    if not text or unfinished_private_field(text):
        return False
    if assess(text) is not Privacy.INTERNAL_DATA:
        return False
    scanned = _for_scanning(text)
    return _PRIVATE_IP.search(scanned) is not None and not _has_non_ip_internal(text)


def reasons(text: str) -> list[str]:
    """返回可读的隐私命中原因标签，供前端展示。"""
    if not text:
        return []
    out: list[str] = []
    scanned = _for_scanning(text)
    if _CREDENTIALS.search(scanned) is not None or _SECRETS.search(scanned) is not None:
        out.append("凭据/密钥")
    if (
        _RESTRICTIONS.search(scanned) is not None
        or _NO_TRANSFER.search(scanned) is not None
        or _handling_restriction(scanned)
    ):
        out.append("禁止外发/本地限制词")
    if _LOCAL_TERMS_RE.search(scanned) is not None:
        out.append("内部敏感词")
    if "@" in text and _EMAIL.search(scanned) is not None:
        out.append("邮箱地址")
    if _DIGIT.search(text) is not None and _SENSITIVE_ID_PHONE.search(scanned) is not None:
        out.append("手机号/身份证号")
    if _DIGIT.search(text) is not None and _PRIVATE_IP.search(scanned) is not None:
        out.append("内网 IP 地址")
    if unfinished_private_field(text):
        out.append("未写完的联系方式或凭据")
    return out


def can_share(
    text: str,
    *,
    allow_private_ip: bool = False,
    allow_internal: bool = False,
) -> bool:
    if unfinished_private_field(text):
        return False
    level = assess(text)
    if level is Privacy.CREDENTIAL:
        return False
    if level is Privacy.NORMAL:
        return True
    if allow_internal:
        return True
    if allow_private_ip and is_private_ip_only(text):
        return True
    return False


def sensitive_fields(fields: list[str]) -> bool:
    """任一字段敏感或未写完即视为敏感（用于版本、选择记录等元数据）。"""
    return any(assess(f) is not Privacy.NORMAL or unfinished_private_field(f) for f in fields if f)


__all__ = [
    "Privacy",
    "assess",
    "can_share",
    "is_private_ip_only",
    "reasons",
    "unfinished_private_field",
    "sensitive_fields",
    "has_any",
    "find",
]
