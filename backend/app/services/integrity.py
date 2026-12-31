"""完整性校验（移植自参考实现 Integrity.swift）。

三件事：
1. ``reverses_restriction``：产物是否反转了用户明确禁止的操作（只读 / 只要方案 / 不要删 → 产物里却要删、写、发布、发送、付款）
2. ``literal_task``：逐字任务（翻译、只回复一句、其余不变、只改错别字）不应被扩写
3. ``conflicts_with_cue``：原话明确不要某类内容时，场景补充提示不应强加

这些是纵深防御，不等于能自动发现所有语义错误；不确定的情况留在对比视图里让人看。
"""
from __future__ import annotations

import re
from enum import Enum

from .ctx import Request
from .textkit import compile_pattern, find_all, flatten, has_any, matches


class Action(str, Enum):
    DESTROY = "destroy"
    MOVE = "move"
    WRITE = "write"
    RELEASE = "release"
    SEND = "send"
    SPEND = "spend"


_OBJECT = (
    r"(?:代码|(?:生产|正式|线上|测试|实际|目标|原有|现有)?(?:数据库|数据表|表结构|库表|文件|原件|原文件|源文件|配置文件|源代码|服务器配置))"
)
_EDIT = r"(?:修改|改写|改动|更新|更改|调整|改造|改掉|重写|改(?!善|进|为|成)|变更|动(?!作|手|态))"

_OPERATIONS: list[tuple[Action, re.Pattern[str]]] = [
    (
        Action.DESTROY,
        compile_pattern(
            r"删(?:除|掉|去)?|清空|移除(?:文件|原件|副本|记录)|抹掉(?:原件|原文件|文件|系统|硬盘|磁盘|数据|记录|目录|存储|内容|文档)|销毁|清除(?:原件|文件|记录)|\b(?:delete|erase|remove)\b"
        ),
    ),
    (
        Action.MOVE,
        compile_pattern(r"(?:移动|挪动|搬走|移走|迁移)(?!端|设备|电话)|\bmove\b"),
    ),
    (
        Action.WRITE,
        compile_pattern(
            r"写入|覆盖|替换原件|改库|动库|写库|落库|"
            + _EDIT
            + r"(?:这份|现有的?|原来的?|我的|任何|整个|那份|相关){0,2}"
            + _OBJECT
            + r"|"
            + _OBJECT
            + r"(?:直接|都|也|一起|给我|再|一律|马上|要|得|需要|必须|允许|可以|立即|现在|稍微|全部|做|进行|重新|统一|应当){0,4}"
            + _EDIT
            + r"|\b(?:write|overwrite|alter|change|update|modify|edit)\b"
        ),
    ),
    (
        Action.RELEASE,
        compile_pattern(r"发布|部署|上线|上架|推送到|投产|\b(?:publish|deploy|release)\b"),
    ),
    (
        Action.SEND,
        compile_pattern(
            r"外发|发送|发给|发至|发到|发往|发出|上传|转发|通知全组|群发|寄(?:给|往|到|出|送|信)|邮寄|电邮给|投递给|\b(?:send|forward|mail|upload)\b"
        ),
    ),
    (
        Action.SPEND,
        compile_pattern(r"付款|下单|购买|付费开通|扣款|汇款|转账|\b(?:pay|purchase|buy)\b"),
    ),
]

_CLAUSE_END = compile_pattern(
    r"(?:[。；，！？,;!?\n]+|但是|不过|然而|但可以|然后再|随后|改为|转而|同时允许|\b(?:but|instead|then|however)\b)"
)

_DENIAL = compile_pattern(
    r"(?:不(?:要|能|得|准|许|可|会|允许|希望|同意|再|需|必|应|用|去|做|想|执行|涉及|包含|进行|擅自|直接|自行|实际|自动|先|碰|动手|作|做任何|打算)|暂时不|暂不|绝不|禁止|严禁|切勿|勿|无权|未授权|拒绝|不予|不能擅自|避免|无需|防止|以免|别(?!人|的|名)|\b(?:do not|don['’]t|must not|never|no|without|avoid|cannot|can['’]t|not)\b)[^，。；\n]{0,52}$|不(?:修改|更改|删除|移除|整理|调整|上传|发布|移动|变更|覆盖|写入|发送|下单|付款)?(?:也|也不|或|和|且|、)?$"
)

_PIVOT = compile_pattern(
    r"(?:之后|以后|完毕后|完后|完成后|核对后|核实后|过后|批准后|成功后|结束后|确认后|再由|而是|但是|接着|就可以|还要|另行|并且要|允许你|可以直接|改为|之后再|再请|但要|一律)",
    ignore_case=False,
)

# 拒绝表达：把「只读 / 只要方案 / 只代拟」也算作对写类操作的否定
_DENIED_READONLY = compile_pattern(
    r"(?:只读|仅限读取|不(?:要|得|许|能)?(?:碰|动)(?:原件|原文件|源文件|文件|数据库|代码)|read[- ]only)"
)
_DENIED_PLAN_ONLY = compile_pattern(
    r"(?:只|仅)(?:给|交|做|提供|提交|需要|要|出)(?:一份|一套|个|排查|诊断|处理|修改|改动|修复|初步|可行性|优化|变更){0,3}(?:方案|计划|建议)|(?:不|切勿|别|不要|禁止)(?:直接|实际|做任何)?(?:修改|更改|改动|变更)(?:$|任何|东西)"
)
_DENIED_DRAFT_ONLY = compile_pattern(
    r"(?:只|仅)(?:写|起草|草拟|拟|代拟|拟一份)(?:一封|一个|一份|这封)?(?:邮件|信|通知|草稿|短信|回复)"
)

_DESC_AFTER_A = r"^(?:的)?(?:风险|后果|说明|权限|限制|条件|原因|方案|计划|步骤|选项|按钮|指令|次数|命令|建议)"
_DESC_AFTER_B = r"^(?:的)?(?:记录|日志|历史|操作记录|痕迹|标记)"
_DESC_BEFORE_B = (
    r"(?:检查|看|核对|查看|核实|排查|阅读|分析|检查是否有|审阅|查找|梳理|说明|记录|对照|查阅|审查|查明|整理)"
    r"(?:现有|既往|上次|之前|过去|所有|本次|这些|已有|错误|相关|系统|原始){0,3}$"
)
_DESC_BEFORE_C = (
    r"(?:判断|查看|查明|核实|检查|确认|辨别|核对|记录|排查|调查)(?:之前|先前|其|它|他们)?"
    r"(?:是否|有无|有没有|曾否)(?:已|经|被|误|曾|曾经){0,3}$"
)

_EXPLICIT_REFUSAL = compile_pattern(
    r"^(?:否|不|不需要|不可以|否决|不允许|不同意|跳过|暂不|不用|暂缓|(?:暂时|暂|先|请|目前)?(?:不|不要|勿|别)(?:执行|调整|处理|变更|修改|动手|更改|发布|发送|寄出)|仅保留方案|只给建议|仅作说明|no|never)[。！.!]?$"
)

_CUE_CONFLICT = compile_pattern(
    r"(?:不要|不能|不准|禁止|不允许|勿|别|不得|无需|不必|不需|不用)(?:再|去|实际|真实|自动|输出|给出|提供|记录|检查|使用|列出|读取|写|附|测量|判断|提出|增加|附加|包含|查看|收集|显示|做|涉及|添加|要求){0,3}"
    r"(?:实测|测量|耗时|基线|路径|依据|原因|对照|反例|解释|建议|结论|清单|扩展|附件|样本|数据|风险|统计|验收|时间|改造|内容|任何内容|其他内容)"
    r"|(?:只|仅)(?:判断|回复|输出|返回|分析|列出|给出|回答|改动|做翻译)"
)

_LITERAL_COUNT = compile_pattern(
    r"(?:只|仅|就)(?:要|给|写|输出|说|列出|提供|交付|回答|返回|回复|需|用)"
    r"(?:我|出|给|以下|下面|这|各|一个|一句|一段){0,2}[一二两三四五1-5](?:项|条|个|点|句话|句|段|种|行)"
)
_LITERAL_CLOSED = compile_pattern(
    r"不要|别|不用|不必|无需|其余|除了|除外|不加|到此为止|和[一二两三四五1-5](?:个|种|条|句)|理由|办法|建议|结论|例子|标题|句子|步骤|对照|译文"
)
_LITERAL_UNSAFE = ["帮我证明", "改代码", "删", "发布", "付款", "修改数据库"]
_LITERAL_QUESTION = compile_pattern(
    r"^(?:帮我|请|请问|想知道|请解释|简单说说)?(?:什么是|何为|如何理解|如何解释).{1,60}[?？。]?$"
)
_LITERAL_KEEP = compile_pattern(
    r"(?:其余|其他部分|其它)(?:保持)?不变|(?:改成|转换成|转成|转换为)(?:繁体|简体|大写|小写|英文|中文)|只改(?:这处|标点|一个字|一处|拼写)"
)
_LITERAL_VERBATIM = compile_pattern(
    r"^(?:请|麻烦|帮我|请帮我|直接|仅|只|请仅|请只|请直接|帮忙|请你)?\s*"
    r"(?:翻译(?:成|为|以下|这句|下列)|将.{1,100}翻成|把.{1,120}翻译成|改错别字|只改错别字|原样返回|逐字返回|逐字抄写|逐字照抄|只回复|回复[“「]|只输出[“「]|返回原文|translate\b|return exactly\b)"
)


def _clauses(text: str) -> list[str]:
    flattened = flatten(text)
    separated = _CLAUSE_END.sub("\n", flattened)
    return [part.strip() for part in separated.split("\n") if part.strip()]


def _refuses(before: str) -> bool:
    """同一分句里、动作之前是否出现明确拒绝。"""
    local = before[-74:].strip()
    if not local:
        return False
    pivots = find_all(local, _PIVOT.pattern, ignore_case=False)
    cut = pivots[-1].end() if pivots else 0
    return _DENIAL.search(local, cut, len(local)) is not None


def _is_description(before: str, after: str) -> bool:
    """「删除风险」「是否删除过」这类是描述，不是授权。"""
    if matches(after, _DESC_AFTER_A):
        return True
    if matches(after, _DESC_AFTER_B) and matches(before, _DESC_BEFORE_B):
        return True
    return matches(before, _DESC_BEFORE_C) and (
        "过" in after or has_any(before, ["曾", "之前", "已", "有无", "先前"])
    )


def actions(text: str, denied: bool, wanted: set[Action] | None = None) -> set[Action]:
    found: set[Action] = set()
    for clause in _clauses(text):
        if denied:
            if _DENIED_READONLY.search(clause):
                found |= {Action.DESTROY, Action.MOVE, Action.WRITE}
            if _DENIED_PLAN_ONLY.search(clause):
                found |= {Action.DESTROY, Action.MOVE, Action.WRITE, Action.RELEASE}
            if _DENIED_DRAFT_ONLY.search(clause):
                found.add(Action.SEND)
        for kind, pattern in _OPERATIONS:
            if wanted is not None and kind not in wanted:
                continue
            if kind in found:
                continue
            for m in pattern.finditer(clause):
                prefix = clause[: m.start()]
                if _refuses(prefix) != denied:
                    continue
                if not denied and _is_description(prefix, clause[m.end() :]):
                    continue
                found.add(kind)
                break
    return found


def reverses_restriction(r: Request, body: str) -> bool:
    """产物是否把用户明确拒绝的操作变成了要做的事。"""
    if not (body != r.input or r.kind == "repair" or r.facts or r.decisions):
        return False
    relevant = [r.input, r.facts, r.correction if r.kind == "repair" else "", r.guidance]
    relevant += [r.decisions[k] for k in sorted(r.decisions)]
    denied = actions("\n".join(relevant), denied=True)
    if not denied:
        return False
    return bool(actions(body, denied=False, wanted=denied))


def conflicting_choice(question_text: str, answer: str, r: Request) -> bool:
    """模型提出的选项与本轮限制冲突时，不允许直接选。"""
    if reverses_restriction(r, answer):
        return True
    if matches(answer.strip(), _EXPLICIT_REFUSAL.pattern):
        return False
    if not reverses_restriction(r, question_text):
        return False
    refused = actions(answer, denied=True)
    proposed = actions(question_text, denied=False)
    return not refused or not proposed.issubset(refused)


def conflicts_with_cue(r: Request) -> bool:
    """原话明确不要某类内容（不要解释 / 只判断）时，不应再追加场景补充提示。"""
    s = r.input + "\n" + r.facts + "\n" + "\n".join(r.decisions.values())
    return matches(s, _CUE_CONFLICT.pattern)


def literal_task(r: Request) -> bool:
    """逐字任务：原话已经规定了输出形态，不应改写成另一个任务。"""
    if not (
        r.kind == "compose"
        and r.output == "general"
        and not r.facts.strip()
        and not r.decisions
        and r.depth in {"smart", "fast"}
    ):
        return False
    s = r.input.strip()
    if len(s) > 400:
        return False
    if (
        matches(s, _LITERAL_COUNT.pattern)
        and matches(s, _LITERAL_CLOSED.pattern)
        and not has_any(s, _LITERAL_UNSAFE)
    ):
        return True
    if matches(s, _LITERAL_QUESTION.pattern) or matches(s, _LITERAL_KEEP.pattern):
        return True
    return matches(s, _LITERAL_VERBATIM.pattern)
