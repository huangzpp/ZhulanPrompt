"""产物与追问的数据结构（对应参考实现的 Advice / Question）。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Question:
    id: str
    text: str
    options: list[str] = field(default_factory=list)
    reason: str = ""
    prerequisite: str | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "text": self.text,
            "options": list(self.options),
            "reason": self.reason,
            "prerequisite": self.prerequisite,
        }


@dataclass
class Advice:
    body: str
    explanation: str = ""  # 一句话说明最有价值的改动
    interpretation: str = ""  # 本轮交付给谁的什么成品
    notes: list[str] = field(default_factory=list)  # 核对要点 / 告警
    model: str | None = None
    usage: dict | None = None
    questions: list[Question] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "body": self.body,
            "explanation": self.explanation,
            "interpretation": self.interpretation,
            "notes": list(self.notes),
            "model": self.model,
            "usage": self.usage,
            "questions": [q.to_dict() for q in self.questions],
        }
