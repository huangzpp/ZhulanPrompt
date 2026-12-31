"""数字与单位保真（移植自参考实现 RevisionDiff.missingMeasures）。

只做字面核对：原话里出现的「数字 + 单位」如果在产物里没有原样出现，就提示复核。
这是提示，不是语义判断。
"""
from __future__ import annotations

import re

from .textkit import compile_pattern

_MEASURES = compile_pattern(
    r"(?<![0-9.])(?:(?:至少|最多|至多|不少于|不超过|不高于|不低于|低于|高于|大于|小于|≥|≤|<|>)[ \t]{0,8})?"
    r"[+−-]?(?:[0-9]{1,2}[:：][0-9]{2}(?::[0-9]{2})?"
    r"|[0-9]+(?:\.[0-9]+)?[ \t]*(?:°C|℃|%|％|毫升|毫克|千克|公斤|厘米|毫米|小时|分钟|万元|元|字|人|组|件|份|本|张|天|周|秒|次|条|页|段|行|批|克"
    r"|(?:mg|kg|ml|mm|cm|g|μl|μm|µm|ppm|rpm)(?![a-z])))"
)


def _tokens(text: str) -> list[str]:
    return [m.group(0).strip() for m in _MEASURES.finditer(text)]


def _key(token: str) -> str:
    return (
        re.sub(r"\s+", "", token.lower())
        .replace("：", ":")
        .replace("％", "%")
        .replace("℃", "°c")
    )


def missing_measures(source: str, draft: str) -> list[str]:
    """返回原话里有、产物里没有原样出现的数字/单位（去重，保持原顺序）。"""
    seen = {_key(t) for t in _tokens(draft)}
    missing: list[str] = []
    for token in _tokens(source):
        k = _key(token)
        if k in seen:
            continue
        seen.add(k)
        missing.append(token)
    return missing
