"""请求上下文（对应参考实现的 Request）。

所有规则模块只依赖这个结构，方便离线规则与精修链路共用同一套判断。
"""
from __future__ import annotations

from dataclasses import dataclass, field

MAX_CONTENT = 16000
MAX_LOCK_SPAN = 300


@dataclass
class Request:
    """第一个字段必须是 input：``Request("原话")`` 与参考实现的构造方式一致。"""

    input: str = ""
    kind: str = "compose"  # compose | repair
    facts: str = ""  # 补充材料
    previous: str = ""  # 纠偏：上一版
    correction: str = ""  # 纠偏：本次纠正
    depth: str = "smart"  # fast | smart | deep | grill
    output: str = "general"  # general | agent | transfer | stages
    scenario: str = "auto"  # auto | software | science | innovation | office | handoff | life
    voice: str = "natural"  # natural | professional | concise | engineering
    target: str = "any"
    language: str = "chinese"  # chinese | english | both
    decisions: dict[str, str] = field(default_factory=dict)
    skipped: set[str] = field(default_factory=set)
    guidance: str = ""  # 表达偏好
    locked_spans: list[str] = field(default_factory=list)

    # ---------------------------------------------------------------- 派生

    @property
    def content(self) -> str:
        parts = [self.input, self.facts]
        if self.kind == "repair":
            parts += [self.previous, self.correction]
        parts += [self.decisions[k] for k in sorted(self.decisions)]
        parts.append(self.guidance)
        return "\n".join(p for p in parts if p)

    @property
    def valid(self) -> bool:
        if not self.input.strip():
            return False
        if self.kind == "repair":
            return bool(self.correction.strip() and self.previous.strip())
        return True

    @property
    def issue(self) -> str | None:
        if not self.valid:
            return "先写下想做的事。" if self.kind == "compose" else "请补齐原需求、上次结果和希望修正的地方。"
        for span in self.locked_spans:
            if not span.strip() or len(span) > MAX_LOCK_SPAN:
                return "锁定的原句需为 1 至 300 字的连续原文。"
            if span not in self.input:
                return "锁定的原句与当前需求不一致，请解除锁定后重选。"
        if len(self.content) > MAX_CONTENT:
            return "这段材料较长。请先截取与本轮有关的 16,000 字以内内容。"
        return None

    @property
    def title(self) -> str:
        first = self.input.strip().splitlines()
        return (first[0][:48] if first else "").strip()

    def respects_lock(self, body: str) -> bool:
        return all(span in body for span in self.locked_spans)

    @property
    def active_scenario(self) -> str:
        if self.scenario != "auto":
            return self.scenario
        from . import rules  # 延迟导入避免循环依赖

        return rules.classify(self.input + "\n" + self.facts)
