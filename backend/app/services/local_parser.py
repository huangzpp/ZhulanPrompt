"""离线规则预处理引擎。

零网络调用、毫秒级。负责：
1. 显式约束词识别（范围 / 否定 / 时序 / 强制）
2. 数值与条件项提取（数字 + 紧邻对象/单位/时间）
3. [[...]] 锁定原句识别
4. 缺项启发式扫描（交付物形态 / 目标读者 / 停止边界）
5. 产出可编辑的结构化草稿骨架

设计原则：只做"提取"与"指出缺口"，绝不替用户编造内容。
"""
from __future__ import annotations

import re
import time
from typing import Iterable

from ..schemas import (
    ConstraintItem,
    LocalParseResult,
    LockedSpan,
    MissingItem,
    NumericItem,
)
from . import lock_shield

# ---------------------------------------------------------------- 约束词

# (正则, 类别)。顺序即优先级，长词在前避免被短词截断。
_CONSTRAINT_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"等我确认|等我说|确认之后|确认后|我确认后|等我回复|先别动|先不要动"), "temporal"),
    (re.compile(r"暂时|暂不|先不|目前先|临时"), "temporal"),
    (re.compile(r"严禁|禁止|不得|不许|不能|不要|不用|无需|别动|不要动|千万别|切勿"), "negation"),
    (re.compile(r"仅限|仅限于|只限|只要|只需|只需要|只管|只给|只做|只改|只保留|只输出|只写"), "scope"),
    (re.compile(r"必须|务必|一定|确保|保证|至少|最多|不超过|不得少于|一定要"), "mandatory"),
    (re.compile(r"先|然后|之后|再|最后|第一步|第二步|接着"), "sequence"),
    (re.compile(r"只|仅"), "scope"),
]

_CONTEXT_RADIUS = 14


def _context(text: str, start: int, end: int) -> str:
    left = max(0, start - _CONTEXT_RADIUS)
    right = min(len(text), end + _CONTEXT_RADIUS)
    snippet = text[left:right].replace("\n", " ").strip()
    prefix = "…" if left > 0 else ""
    suffix = "…" if right < len(text) else ""
    return f"{prefix}{snippet}{suffix}"


def extract_constraints(text: str) -> list[ConstraintItem]:
    items: list[ConstraintItem] = []
    occupied: list[tuple[int, int]] = []
    for pattern, kind in _CONSTRAINT_RULES:
        for m in pattern.finditer(text):
            span = (m.start(), m.end())
            # 已被更长规则覆盖的位置跳过，避免"只需要"再拆出"只"
            if any(s <= span[0] and span[1] <= e for s, e in occupied):
                continue
            occupied.append(span)
            items.append(
                ConstraintItem(
                    word=m.group(0),
                    kind=kind,  # type: ignore[arg-type]
                    context=_context(text, m.start(), m.end()),
                )
            )
    items.sort(key=lambda i: text.find(i.word))
    return items


# ---------------------------------------------------------------- 数值与条件

_UNIT_CJK = "毫秒|秒|分钟|小时|工作日|个月|天|周|月|年|轮|次|遍|个|条|行|字|字符|页|张|份|元|块|万|千|倍|折|度"
_UNIT_ASCII = "KB|MB|GB|TB|ms|min|rem|px|em|s|h|k|K|M|G|%|％"

_NUMERIC_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # 日期 / 时间点
    (re.compile(r"20\d{2}\s*[-/年]\s*\d{1,2}\s*[-/月]\s*\d{1,2}\s*日?"), "日期"),
    (re.compile(r"20\d{2}\s*年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?"), "日期"),
    (re.compile(r"20\d{2}\s*年底前?|今年年底前?|明年底前?|月底前?|本周内|下周内|今天内|今晚"), "时间范围"),
    (re.compile(r"\d{1,2}\s*[:：]\s*\d{2}"), "时间点"),
    # 数字 + 拉丁单位（单位后不能再跟字母，避免把 "3s" 从 "3second" 里切出来）
    (re.compile(rf"(?<![\w.])(\d+(?:[.,]\d+)?)\s*({_UNIT_ASCII})(?![\w])"), "数值"),
    # 数字 + 中文单位（后面常接"内/前/以内"，不加字母边界限制）
    (re.compile(rf"(?<![\w.])(\d+(?:[.,]\d+)?)\s*({_UNIT_CJK})"), "数值"),
    # 版本号 / 编号（容易在精修中被改写，需提示核对）
    (re.compile(r"(?<![\w.])v?\d+\.\d+(?:\.\d+)?(?![\w.])"), "版本号"),
    # 端口 / IP
    (re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?::\d{2,5})?(?![\w.])"), "地址"),
    (re.compile(r"(?<![\w.:])(\d{2,5})\s*端口"), "端口"),
]

_UNIT_SPLIT = re.compile(rf"^(\d+(?:[.,]\d+)?)\s*({_UNIT_ASCII}|{_UNIT_CJK})$")


def extract_numerics(text: str) -> list[NumericItem]:
    items: list[NumericItem] = []
    seen: set[str] = set()
    occupied: list[tuple[int, int]] = []
    for pattern, label in _NUMERIC_PATTERNS:
        for m in pattern.finditer(text):
            span = (m.start(), m.end())
            # 已被更长模式覆盖的区间跳过，避免 "2026年底前" 又拆出 "2026年"
            if any(s < span[1] and span[0] < e for s, e in occupied):
                continue
            raw = m.group(0).strip()
            if raw in seen:
                continue
            occupied.append(span)
            seen.add(raw)
            value, unit = raw, ""
            if label == "数值":
                parts = _UNIT_SPLIT.match(raw.replace(" ", ""))
                if parts:
                    value, unit = parts.group(1), parts.group(2)
            note = {
                "数值": "请核对数字对应的对象与单位",
                "日期": "请核对时间点与时区/是否含当天",
                "时间范围": "请核对起止边界（是否含当天/含周末）",
                "时间点": "请核对是本地时间还是 UTC",
                "版本号": "版本号极易被改写，建议用 [[ ]] 锁定",
                "地址": "地址/端口请核对是否需要脱敏或保持原样",
                "端口": "端口号请核对是否需要锁定",
            }.get(label, "")
            items.append(
                NumericItem(
                    raw=raw,
                    value=value,
                    unit=unit,
                    context=_context(text, m.start(), m.end()),
                    note=note,
                )
            )
    items.sort(key=lambda i: text.find(i.raw))
    return items


# ---------------------------------------------------------------- 缺项扫描

_DELIVERABLE_WORDS = re.compile(
    r"报告|文档|表格|脚本|代码|清单|列表|方案|邮件|周报|日报|总结|汇总|PPT|幻灯|页面|网页|"
    r"接口|API|提示词|说明|手册|指南|流程图|脑图|思维导图|图表|大纲|摘要|翻译|改写|润色|"
    r"命令|配置|模板|规范|计划|排期|分析|对比|评审|注释|单元测试|正则|查询|SQL"
)
_AUDIENCE_WORDS = re.compile(
    r"给.{0,8}(?:看|用|读|发|审)|用于|面向|发给|发给谁|读者|老板|领导|客户|甲方|团队|同事|"
    r"下属|自己看|自用|内部|对外|公开|上线|演示|汇报|评审|交付给|接手"
)
_STOP_WORDS = re.compile(
    r"做到.{0,10}(?:就够|即可|就行)|只要.{0,20}(?:就够|即可|就行)|不需要|不用管|不用写|"
    r"到此为止|先到.{0,8}为止|先不做|暂不做|不要写|不要展开|别展开|够了|做完.{0,6}就停|"
    r"只做.{0,12}(?:就行|即可)|不用继续|先给.{0,8}就行"
)


def scan_missing(text: str, reference_material: str = "") -> list[MissingItem]:
    combined = f"{text}\n{reference_material}"
    missing: list[MissingItem] = []
    if not _DELIVERABLE_WORDS.search(combined):
        missing.append(
            MissingItem(
                key="deliverable",
                label="缺少明确的交付物形态",
                hint="说明要交什么：报告 / 表格 / 脚本 / 清单 / 提示词…以及大致篇幅或格式",
            )
        )
    if not _AUDIENCE_WORDS.search(combined):
        missing.append(
            MissingItem(
                key="audience",
                label="缺少目标读者或使用场景",
                hint="说明给谁看、用在哪：老板决策 / 同事接手 / 自己存档 / 对外发布",
            )
        )
    if not _STOP_WORDS.search(combined):
        missing.append(
            MissingItem(
                key="stop_boundary",
                label="缺少停止边界",
                hint="说明做到哪一步就够了：只要方案不要实现 / 只列缺项 / 先出草稿",
            )
        )
    return missing


# ---------------------------------------------------------------- 草稿骨架


def build_draft_skeleton(
    masked_input: str,
    constraints: Iterable[ConstraintItem],
    numerics: Iterable[NumericItem],
    missing: Iterable[MissingItem],
    reference_material: str = "",
) -> str:
    lines: list[str] = ["# 需求（用户原话）", "", masked_input.strip(), ""]

    if reference_material.strip():
        lines += ["## 已提供的材料", "", "见「补充材料」区，精修时会作为只读参考数据传入。", ""]

    lines += ["## 不可动约束", ""]
    constraint_list = list(constraints)
    if constraint_list:
        for c in constraint_list:
            lines.append(f"- `{c.word}`（{_KIND_LABEL.get(c.kind, c.kind)}）— {c.context}")
    else:
        lines.append("- （未识别到显式约束词；如有限制请补充「只 / 不要 / 先 / 必须」等表述）")
    lines.append("")

    lines += ["## 数值与条件（需核对）", ""]
    numeric_list = list(numerics)
    if numeric_list:
        for n in numeric_list:
            unit = f" {n.unit}" if n.unit else ""
            lines.append(f"- `{n.raw}` → 值 {n.value}{unit}｜{n.note}")
    else:
        lines.append("- （未识别到数值或时间条件）")
    lines.append("")

    lines += ["## 待确认项", ""]
    missing_list = list(missing)
    if missing_list:
        for m in missing_list:
            lines.append(f"- [待确认: {m.label}] {m.hint}")
    else:
        lines.append("- （本机扫描未发现明显缺项）")
    lines.append("")

    lines += [
        "## 停止边界",
        "",
        "- [待确认: 做到哪一步就够] 例如「只要方案不要实现」「只列缺项就交清单」",
        "",
        "> 本草稿由本机规则引擎生成（未联网、未调用模型），可自行编辑后复制，或点击「模型精修」继续。",
    ]
    return "\n".join(lines)


_KIND_LABEL = {
    "scope": "范围限定",
    "negation": "否定/禁止",
    "sequence": "时序",
    "temporal": "暂缓/待确认",
    "mandatory": "强制",
}


# ---------------------------------------------------------------- 入口


def parse(raw_input: str, reference_material: str = "", mode: str = "clarify") -> LocalParseResult:
    started = time.perf_counter()

    masked, lock_map = lock_shield.mask(raw_input)
    constraints = extract_constraints(masked)
    numerics = extract_numerics(masked)
    missing = scan_missing(masked, reference_material)
    locked = [LockedSpan(placeholder=ph, original=orig) for ph, orig in lock_map.spans.items()]
    skeleton = build_draft_skeleton(masked, constraints, numerics, missing, reference_material)

    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    return LocalParseResult(
        constraints=constraints,
        numerics=numerics,
        locked_spans=locked,
        missing=missing,
        masked_input=masked,
        draft_skeleton=skeleton,
        elapsed_ms=elapsed_ms,
        offline=True,
    )
