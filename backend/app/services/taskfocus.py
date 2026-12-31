"""任务形态识别（移植自参考实现 TaskFocus.swift）。"""
from __future__ import annotations

from .textkit import compile_pattern, has_any, matches

_WRITING_FROM_MATERIAL = compile_pattern(
    r"(?:整理成|写成|汇总成|提炼成|改成|编成|写一|写个|做成|撰写|起草|生成).{0,12}"
    r"(?:邮件|周报|月报|汇报|报告|摘要|纪要|短文|简报|通知|文案|总结|演示|PPT)"
)
_NOT_WRITING = ["去重", "补齐文件", "移动文件", "归档", "同步文件", "删除文件"]

_ROSTER = compile_pattern(
    r"(?:列出|列一下|统计|核对|整理|筛出|查一下|找出|给我|汇总).{0,60}"
    r"(?:名单|人员清单|谁没|谁还没|哪些人|缺交人员)"
)
_ROSTER_EXCLUDED = compile_pattern(
    r"(?:把|将).{0,40}(?:名单|清单).{0,12}(?:写成|做成|整理成|改成|汇总成).{0,12}(?:汇报|报告|邮件|周报|通知)"
)

_BOUNDED_EDIT = compile_pattern(
    r"(?:改成|改为|改写|压缩|缩短|润色|转成|删减).{0,40}(?:邮件|通知|消息|回复|简报|周报|文案|短文|报告)"
)
_BOUNDED_LIMIT = compile_pattern(
    r"(?:[0-9０-９一二三四五六七八九十百]+\s*(?:个?字|句|行|段)|原意不变|原样保留|保持原意|语气不变)"
)

_SPECIFIC_QUESTION = compile_pattern(
    r"(?:能不能|能否|是否|可不可以|有没有|是不是|会不会|哪[个种条一组]|为什么|如何判断|怎么判断|意味着什么|说明什么|能说明|比.{1,15}更)"
)

_CONTINUATION = compile_pattern(
    r"^(?:好[的啊]?[，,。 ]*)?(?:就|还是|那就|请|先)?"
    r"(?:按推荐|全部按推荐|按你说的|按之前的|接着上次|继续上一步|照上次|按上一版"
    r"|(?:选|用|按|采纳|换成|改用)第[一二三四五六七八九十0-9]+[版种个条项套步]|继续[吧。！! ]*$)"
)

_TRIAL_WORDS = [
    "试用", "自己用", "用一遍", "实际跑", "跑通", "走一遍", "亲自试", "实机", "试一下", "试一次", "试一遍",
    "实际操作", "自己先试",
]
_TRIAL_BLOCKED = compile_pattern(
    r"(?:不|别|勿|禁止|无需|不用|不要|不必|不想|暂缓).{0,8}(?:试|用|跑|操作|执行)|(?:只|仅|先).{0,7}(?:方案|计划|建议|思路|设计稿)"
)
_FIX_WORDS = compile_pattern(r"(?:修好|修完|修复|修正|改好|改完|解决掉|修一修|修一下|改掉|排错)")
_FIX_BLOCKED = compile_pattern(r"不.{0,3}(?:改|修)|等.{0,6}确认")

_UI_WORDS = ["首屏", "界面", "布局", "找东西", "信息太多", "找不到功能", "入口太多", "操作太多"]
_UI_GOALS = ["方案", "简洁", "简单", "好找", "精简", "更方便", "不好找", "难找", "太麻烦", "改版"]
_UI_EXCLUDED = ["启动慢", "很慢", "卡顿", "闪退", "加载慢", "只列问题"]


def writing_from_material(text: str) -> bool:
    return matches(text, _WRITING_FROM_MATERIAL.pattern) and not has_any(text, _NOT_WRITING)


def is_roster(text: str) -> bool:
    return matches(text, _ROSTER.pattern) and not matches(text, _ROSTER_EXCLUDED.pattern)


def bounded_edit(text: str) -> bool:
    return matches(text, _BOUNDED_EDIT.pattern) and matches(text, _BOUNDED_LIMIT.pattern)


def specific_question(text: str) -> bool:
    return matches(text, _SPECIFIC_QUESTION.pattern)


def is_continuation(text: str) -> bool:
    s = text.strip()
    return len(s) <= 60 and matches(s, _CONTINUATION.pattern)


def software_cue(text: str) -> tuple[str, str] | None:
    if has_any(text, _TRIAL_WORDS) and not matches(text, _TRIAL_BLOCKED.pattern):
        if matches(text, _FIX_WORDS.pattern) and not matches(text, _FIX_BLOCKED.pattern):
            return (
                "选一个日常任务，从输入一直试到拿到可用结果。记录卡在哪一步、预期和实际表现。"
                "修好后用同一份输入重试，说明哪些问题已解决，哪些还没验证。",
                "把“好用”落到同一次操作的修复前后对比。",
            )
        return (
            "用一条有代表性的输入走到最终结果，指出具体在哪一步卡住、预期和实际有什么差别。没有跑到的步骤单独说明。",
            "区分实际试过的步骤和未验证的部分。",
        )
    if (
        has_any(text, _UI_WORDS)
        and has_any(text, _UI_GOALS)
        and not has_any(text, _UI_EXCLUDED)
    ):
        return (
            "用同一个常用操作说明入口在哪里、要经过几步。分清首屏直接显示的内容和展开后才能看到的内容，指出取舍。",
            "让界面方案能按操作步骤和信息可见性比较。",
        )
    return None
