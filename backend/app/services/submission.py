"""发送预览与字段省略（移植自参考实现 Submission.swift）。

预览文本与真正发给模型的 payload 由同一份投影生成：
- 省略的字段既不出现在预览里，也不出现在发送内容里
- 预览后原话或选择发生变化，``matches`` 会失败，必须重新确认
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from copy import deepcopy

from . import integrity, modelwriter, rules
from .advice import Advice, Question
from .ctx import Request


@dataclass
class Submission:
    source: Request
    request: Request
    custom: list[Question] = field(default_factory=list)

    @classmethod
    def build(
        cls,
        source: Request,
        questions: list[Question],
        material: bool = True,
        preference: bool = True,
        decisions: bool = True,
    ) -> "Submission":
        # 必须深拷贝：预览之后原话/选择可能被改动，matches 要能发现这种变化
        projected = replace(source)
        projected.decisions = dict(source.decisions)
        projected.skipped = set(source.skipped)
        projected.locked_spans = list(source.locked_spans)
        if not material:
            projected.facts = ""
        if not preference:
            projected.guidance = ""
        if not decisions:
            projected.decisions = {}
            projected.skipped = set()
        custom = [q for q in questions if q.id.startswith("ai.")] if decisions else []
        return cls(source=deepcopy(source), request=projected, custom=custom)

    # ---------------------------------------------------------------- 校验

    def matches(self, current: Request, questions: list[Question]) -> bool:
        if self.source != current:
            return False
        if not self.request.decisions and not self.request.skipped:
            return True
        return self.custom == [q for q in questions if q.id.startswith("ai.")]

    @property
    def omitted(self) -> list[str]:
        fields: list[str] = []
        if self.request.facts != self.source.facts:
            fields.append("补充材料")
        if self.request.decisions != self.source.decisions or self.request.skipped != self.source.skipped:
            fields.append("选择记录")
        if self.request.guidance != self.source.guidance:
            fields.append("表达偏好")
        return fields

    def reviewed(self, response: Advice) -> Advice:
        if not self.omitted:
            return response
        # 省略字段不能被当作授权：产物若因此扩大范围，同样拦下
        if integrity.reverses_restriction(self.source, response.body):
            raise modelwriter.ModelError(modelwriter.ModelProblem.REVERSED_SCOPE)
        note = "本次未发送" + "、".join(self.omitted) + "。请对照原话核对。"
        return Advice(
            response.body,
            explanation=note + " " + response.explanation,
            interpretation=response.interpretation,
            notes=[note] + list(response.notes),
            model=response.model,
            usage=response.usage,
            questions=list(response.questions),
        )

    # ---------------------------------------------------------------- 预览

    @property
    def message(self) -> str | None:
        try:
            return modelwriter.prepare(self.request, self.custom).user
        except modelwriter.ModelError:
            return None

    @property
    def sections(self) -> list[dict]:
        r = self.request
        rows: list[dict] = [{"label": "原话", "text": r.input.strip()}]
        if r.locked_spans:
            rows.append({"label": "逐字保留的原句", "text": "\n".join(r.locked_spans)})
        if r.kind == "repair":
            rows.append({"label": "上一版", "text": r.previous.strip()})
            rows.append({"label": "本次纠正", "text": r.correction.strip()})
        if r.facts.strip():
            rows.append({"label": "补充材料", "text": r.facts.strip()})
        if r.decisions or r.skipped:
            all_questions = rules.questions(r) + self.custom
            lines: list[str] = []
            for key in sorted(r.decisions):
                q = next((item for item in all_questions if item.id == key), None)
                if q:
                    lines.append(q.text)
                lines.append("· " + r.decisions[key])
            lines += ["跳过 · " + q.text for q in all_questions if q.id in r.skipped]
            if lines:
                rows.append({"label": "选择记录", "text": "\n".join(lines)})
        if r.guidance.strip():
            rows.append({"label": "表达偏好", "text": r.guidance.strip()})
        rows.append(
            {
                "label": "本次设置",
                "text": " · ".join(
                    [
                        modelwriter.SCENARIO_LABEL.get(r.active_scenario, r.active_scenario),
                        modelwriter.DEPTH_LABEL.get(r.depth, r.depth),
                        modelwriter.OUTPUT_LABEL.get(r.output, r.output),
                        modelwriter.TARGET_LABEL.get(r.target, r.target),
                        modelwriter.VOICE_LABEL.get(r.voice, r.voice),
                        modelwriter.LANGUAGE_LABEL.get(r.language, r.language),
                    ]
                ),
            }
        )
        return rows

    @property
    def preview(self) -> str:
        return "\n\n".join(row["label"] + "\n" + row["text"] for row in self.sections)
