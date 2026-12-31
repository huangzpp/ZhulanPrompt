"""文本工具：正则缓存、包含判断、中日韩空白处理。

移植自参考实现（逐岚·明意）的 String 扩展，语义保持一致：
- ``matches`` 大小写不敏感（对应 Swift 的 .caseInsensitive）
- ``has_any`` 大小写不敏感的包含判断
- ``flatten`` 去掉汉字之间的空白与零宽字符（参考实现用它在分句前归一化）
"""
from __future__ import annotations

import re
from functools import lru_cache

# Swift 的 \p{Han} / \p{Zs} 在 Python 标准 re 中没有对应写法，这里用显式范围
HAN = r"\u4e00-\u9fff\u3400-\u4dbf"
ZS = r"\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000"
ZERO_WIDTH = r"\u200b-\u200d\ufeff\u2060"


@lru_cache(maxsize=4096)
def _compile(pattern: str, ignore_case: bool) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE if ignore_case else 0)


def compile_pattern(pattern: str, ignore_case: bool = True) -> re.Pattern[str]:
    return _compile(pattern, ignore_case)


def matches(text: str, pattern: str, ignore_case: bool = True) -> bool:
    return _compile(pattern, ignore_case).search(text) is not None


def find(text: str, pattern: str, ignore_case: bool = True) -> re.Match[str] | None:
    return _compile(pattern, ignore_case).search(text)


def find_all(text: str, pattern: str, ignore_case: bool = True) -> list[re.Match[str]]:
    return list(_compile(pattern, ignore_case).finditer(text))


def has_any(text: str, terms: list[str] | tuple[str, ...]) -> bool:
    if not terms:
        return False
    low = text.lower()
    return any(term.lower() in low for term in terms)


def trim(text: str) -> str:
    return text.strip()


_FLAT = re.compile(rf"(?<=[{HAN}])[{ZS}\t{ZERO_WIDTH}]+(?=[{HAN}])")


def flatten(text: str) -> str:
    """去掉汉字之间的空白与零宽字符。"""
    return _FLAT.sub("", text)


def strip_zero_width(text: str) -> str:
    return re.sub(rf"[{ZERO_WIDTH}]+", "", text)
