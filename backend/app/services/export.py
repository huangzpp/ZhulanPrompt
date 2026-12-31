"""导出（移植自参考实现 Library.swift 的 Export）。

- ``stages``：只拆分格式完整、段数在 2~4 之间的分阶段稿；边界被改坏时返回空列表，
  原文可以整份保存
- ``handoff``：给下一位接手者的 Markdown；产物属于旧选择时不导出旧正文
"""
from __future__ import annotations

import re

from . import modelwriter
from .advice import Advice
from .ctx import Request
from .textkit import compile_pattern, has_any

_STAGE_HEAD = compile_pattern(
    r"^(?:#{1,4}\s*)?(?:0[1-4]\s{2,}|第[一二三四1-4]阶段[ 　：:·\-]|阶段[一二三四1-4][ 　：:·\-])"
)
_STAGE_HEAD = re.compile(_STAGE_HEAD.pattern, re.MULTILINE)

_IDENTIFIERS = ["一", "二", "三", "四"]
_INPUT_WORDS = ["输入", "材料", "依据"]
_OUTPUT_WORDS = ["交付", "产出", "输出"]


def stages(source: str) -> list[str]:
    hits = list(_STAGE_HEAD.finditer(source))
    if not 2 <= len(hits) <= 4:
        return []
    prefix = source[: hits[0].start()].strip()
    parts: list[str] = []
    for index, m in enumerate(hits):
        head = m.group(0)
        if str(index + 1) not in head and _IDENTIFIERS[index] not in head:
            return []
        end = hits[index + 1].start() if index + 1 < len(hits) else len(source)
        section = source[m.start() : end].strip()
        if not has_any(section, _INPUT_WORDS) or not has_any(section, _OUTPUT_WORDS) or "验收" not in section:
            return []
        parts.append("\n\n".join(x for x in [prefix, section] if x))
    return parts


def _section(heading: str, content: str) -> str:
    return "## " + heading + "\n\n" + content.strip()


def handoff(
    r: Request,
    advice: Advice | None,
    *,
    pending_revision: bool = False,
    include_input: bool = False,
) -> str:
    parts = [
        "# 明意 · 接续任务",
        "场景　{}　　接手方　{}".format(
            modelwriter.SCENARIO_LABEL.get(r.active_scenario, r.active_scenario),
            modelwriter.TARGET_LABEL.get(r.target, r.target),
        ),
    ]
    if include_input:
        parts.append(_section("原话", r.input))
    if advice is not None and not pending_revision:
        parts.append(_section("本轮指令", advice.body))
        undecided = [q.text for q in advice.questions if q.id not in r.decisions]
        if undecided:
            parts.append(_section("待确认", "\n".join("- " + t for t in undecided)))
    else:
        parts.append(_section("待整理的需求", r.input))
    parts.append(
        _section(
            "接手核对",
            "先核对版本、实际可用材料、权限及目标机器上的路径。缺失项保持待核，"
            "分开回报已验证结果、未决事项和下一步。",
        )
    )
    return "\n\n".join(parts) + "\n"
