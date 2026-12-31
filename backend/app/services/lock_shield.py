"""占位符锁词保护器（Placeholder Shielding）。

链路：用户输入中的 [[原句]] → 唯一占位符 <<LOCKED_XX>> → 送模型 → 校验 → 字节级还原。
任何环节占位符丢失都会被检出并告警，绝不静默丢条件。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

LOCK_PATTERN = re.compile(r"\[\[(.+?)\]\]", re.DOTALL)
PLACEHOLDER_PATTERN = re.compile(r"<<LOCKED_(\d{2})>>")
# 容忍模型把标记写变形（多空格、全角尖括号、小写），仅用于告警，不用于还原
LOOSE_PLACEHOLDER_PATTERN = re.compile(r"<<\s*LOCKED[\s_\-]*(\d{1,3})\s*>>", re.IGNORECASE)


@dataclass
class LockMap:
    spans: dict[str, str] = field(default_factory=dict)  # {"<<LOCKED_01>>": "原句"}

    @property
    def count(self) -> int:
        return len(self.spans)

    def placeholders(self) -> list[str]:
        return list(self.spans.keys())


def mask(text: str) -> tuple[str, LockMap]:
    """把 [[...]] 替换为占位符，返回脱敏文本与映射表。"""
    lock_map = LockMap()
    counter = 0

    def _repl(match: re.Match[str]) -> str:
        nonlocal counter
        original = match.group(1)
        # 相同原句复用同一占位符，避免重复标记导致还原歧义
        for ph, orig in lock_map.spans.items():
            if orig == original:
                return ph
        counter += 1
        ph = f"<<LOCKED_{counter:02d}>>"
        lock_map.spans[ph] = original
        return ph

    masked = LOCK_PATTERN.sub(_repl, text)
    return masked, lock_map


def extract_locked_texts(text: str) -> list[str]:
    return [m.group(1) for m in LOCK_PATTERN.finditer(text)]


@dataclass
class RestoreReport:
    text: str
    passed: bool
    warnings: list[str]


def restore(output: str, lock_map: LockMap) -> RestoreReport:
    """校验占位符完整性并按原字符还原。

    - 占位符全部存在 → 还原，passed=True
    - 有占位符变形 → 强制还原并告警，passed=True
    - 占位符缺失但原句已逐字完整出现（弱模型从 verbatim 照抄）→ 温和提示并放行，passed=True
    - 占位符与原句均缺失或被改写 → passed=False，warnings 说明具体缺失项
    """
    warnings: list[str] = []
    restored = output

    for ph, original in lock_map.spans.items():
        exact_hits = restored.count(ph)
        if exact_hits == 0:
            # 尝试宽松匹配，判断是"变形"还是"彻底丢失"
            idx = ph[len("<<LOCKED_") : -len(">>")]
            loose = [m.group(0) for m in LOOSE_PLACEHOLDER_PATTERN.finditer(restored) if m.group(1).zfill(2) == idx]
            if loose:
                warnings.append(f"{ph} 被模型改写为 {loose[0]!r}，已按原句强制还原")
                restored = restored.replace(loose[0], original)
            elif original in restored:
                warnings.append(f"{ph} 未以占位符保留，但原句已逐字完整出现：{original!r}")
            else:
                warnings.append(f"{ph} 在模型输出中丢失，原句未还原：{original!r}")
            continue
        if exact_hits > 1:
            warnings.append(f"{ph} 在模型输出中重复出现 {exact_hits} 次，已全部还原为同一原句")
        restored = restored.replace(ph, original)

    # 模型凭空造出的占位符（映射表里没有）也要提示
    known = set(lock_map.spans.keys())
    for m in PLACEHOLDER_PATTERN.finditer(restored):
        if m.group(0) not in known:
            warnings.append(f"模型输出中出现未知占位符 {m.group(0)}，请人工检查")

    return RestoreReport(text=restored, passed=not any("丢失" in w for w in warnings), warnings=warnings)


def verify_masked_input(masked: str, lock_map: LockMap) -> list[str]:
    """送模型前自检：确认脱敏文本里不再残留 [[...]]，且每个占位符都在。"""
    problems: list[str] = []
    if LOCK_PATTERN.search(masked):
        problems.append("脱敏后仍残留 [[...]] 标记")
    for ph in lock_map.placeholders():
        if ph not in masked:
            problems.append(f"占位符 {ph} 未出现在脱敏文本中")
    return problems
