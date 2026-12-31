"""本机核对要点与「沿用原话」（移植自参考实现 ReviewGuide.swift）。

核对要点只是辅助：不产生额外请求，也不把推断出的指令写进正文。
"""
from __future__ import annotations

from . import integrity
from .advice import Advice, Question
from .ctx import Request
from .textkit import compile_pattern, has_any, matches

_RETRY_WORDS = [
    "重试", "重发", "重提", "再次提交", "重复提交", "再次导入", "重新发送", "重复写入", "重复扣款",
    "等待超时", "请求超时",
]
_RETRY_ACTIONS = ["写入", "提交", "请求", "导入", "回执", "扣款", "发出", "超时"]

_QUALIFY = ["通过", "合格", "入围", "达标", "及格", "验收", "淘汰", "判定", "晋级"]
_QUALIFY_SCOPE = compile_pattern(r"(?:每|各|单个|逐个|每个|至少|最多|方可|才算|必须|本轮|任一|任意)")

_RATIO = [
    "占比", "百分比", "比例", "增长率", "完成率", "通过率", "领取率", "转化率", "同比", "环比", "怎么算",
    "下降了", "上升了",
]
_DIGIT = compile_pattern(r"[0-9０-９]")

_PREFERENCE_NEG = ["不喜欢", "不偏好", "没有偏好", "不太喜欢", "谈不上喜欢", "不怎么喜欢"]
_PREFERENCE = ["偏爱", "更希望", "喜欢", "最希望", "我倾向", "最想保留", "偏好"]


def prompts(r: Request) -> list[str]:
    if r.kind != "compose" or integrity.literal_task(r):
        return []
    s = r.input + "\n" + r.facts
    points: list[str] = []
    if has_any(s, _RETRY_WORDS) and has_any(s, _RETRY_ACTIONS):
        points.append(
            "复现时记下版本和操作入口。先查操作前已有的记录，再分别核对首次请求是否生效、重试是否又写入。"
            "界面超时不能证明操作失败。"
        )
    if has_any(s, _QUALIFY) and matches(s, _QUALIFY_SCOPE.pattern):
        points.append("短结论也要让人能照着判断。单件怎样算合格、整体按什么规则决定，适用时都要写明。")
    if has_any(s, _RATIO) and matches(s, _DIGIT.pattern):
        points.append("先用已给数字回答，分清总量和比例。若口径存在歧义，说明假设并给出能算的结果。确实缺数字时再问。")
    if not has_any(s, _PREFERENCE_NEG) and has_any(s, _PREFERENCE):
        points.append("核对明说的喜好是否落在具体选择上。没说必须时，保留为偏好。")
    return points[:3]


def original(r: Request, questions: list[Question]) -> Advice:
    """沿用原话：保留原文、材料和已确认选择，不做任何改写。"""
    parts = [r.input]
    if r.facts.strip():
        parts.append("本次材料（仅作参考）\n" + r.facts)
    if r.decisions:
        choices: list[str] = []
        for key in sorted(r.decisions):
            value = r.decisions[key]
            q = next((item for item in questions if item.id == key), None)
            if q is None:
                choices.append("- " + value)
            else:
                choices.append("- " + q.text + "\n  " + value)
        parts.append("本次已确认\n" + "\n".join(choices))
    notes: list[str] = []
    unresolved = [q for q in questions if q.id not in r.decisions and q.id not in r.skipped]
    if r.skipped or unresolved:
        parts.append("仍未确认的事项不代为决定。")
        notes.append("只附上已确认的选择，未采用建议答案。")
    if r.language != "chinese":
        notes.append("沿用原话会保留原语言。")
    return Advice(
        "\n\n".join(parts),
        explanation=(
            "沿用原话，上一版仍可从时钟图标找回。"
            if len(parts) == 1
            else "只保留原话、已有材料和本次决定。可以切回上一版。"
        ),
        interpretation=r.input,
        notes=notes,
        questions=questions,
    )
