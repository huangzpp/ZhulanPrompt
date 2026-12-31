"""离线规则：场景分类、范围限制判断、追问库、推荐守卫（移植自参考实现 Rules.swift）。

原则：建议只有在用户选择之后才成为目标；批量「全部按推荐」永远不能把模型建议的操作变成授权。
"""
from __future__ import annotations

from . import integrity, taskfocus
from .advice import Question
from .ctx import Request
from .textkit import compile_pattern, has_any, matches

# ---------------------------------------------------------------- 场景分类

_LEAD_OFFICE = compile_pattern(
    r"(?:整理成|写成|拟|出一份|生成|写|准备|发|做|润色|改成|汇总成|起草).{0,12}"
    r"(?:周报|月报|会议纪要|汇报|邮件|通知|简报|演示文稿|发言稿|邀请函)|^(?:周报|月报|会议纪要|邮件草稿)"
)
_LEAD_HANDOFF = compile_pattern(
    r"(?i)交接(?:包|说明|文档|材料|指令)|接手(?:说明|人)"
    r"|(?:换到|迁到|迁移|移到|转移到|交给).{0,15}(?:M[1-9]|机器|同事|智能体|继续开发|接着做)"
    r"|(?:外盘|目录|文件夹|备份).{0,12}(?:清理|去重|归档|整理|核对|缺|同步|重复)"
)
_LEAD_SOFTWARE = [
    "提示词优化器", "本轮只诊断", "启动慢", "打开有点慢", "界面卡", "复现步骤", "运行报错",
    "工作台打开", "崩溃", "闪退",
]
_LEAD_INNOVATION = ["是否立项", "新品机会", "竞品分析", "竞品调研", "市场调研"]
_LEAD_SCIENCE = ["最优", "对照组", "因果关系", "实验分析", "开题", "样品差异"]

_VOCABULARY: list[tuple[str, list[str]]] = [
    (
        "handoff",
        [
            "交接", "接手", "继续开发", "迁移", "移交", "同步", "定时", "自动化", "智能体", "资料整理",
            "整理资料", "清理", "外盘", "工作流", "回传", "归档", "交给", "去重", "备份", "迁到", "agent", "rsync",
        ],
    ),
    (
        "software",
        [
            "工作台", "首屏", "界面布局", "软件试用", "排错", "程序", "软件", "性能", "报错", "卡顿", "开发",
            "网页", "页面", "界面", "功能", "打开慢", "很慢", "代码", "数据库", "耗时", "闪退", "崩溃", "提速",
            "网站", "平台", "重构", "bug", "debug", "macos", "swift", "app", "api", "登录", "浏览器",
        ],
    ),
    (
        "innovation",
        ["竞品", "创新", "市场", "立项", "赛道", "概念", "消费者", "新品", "商机", "产品机会", "差异化", "卖点", "研发方向", "选品"],
    ),
    (
        "science",
        [
            "曲线", "稳定性", "研究", "实验", "样本", "分析", "数据", "论文", "浓度", "峰值", "因果", "机理",
            "机制", "含量", "文献", "温度", "测试", "样品", "最优", "原料", "dsc", "统计", "定量", "对照组",
            "相关性", "显著",
        ],
    ),
    (
        "office",
        [
            "邮件", "周报", "月报", "汇报", "演示", "通知", "同事", "领导", "发言", "ppt", "会议", "纪要",
            "回复", "海报", "excel", "报表", "公文", "客户", "公告", "翻译", "润色", "简报", "老板", "老板看",
            "报告", "转发", "总结",
        ],
    ),
    (
        "life",
        [
            "智能家居", "旅游", "行程", "家人", "旅行", "装修", "家里", "菜单", "健身", "晚餐", "周末", "孩子",
            "学习", "攻略", "家庭", "绘画", "故事", "视频", "设计", "家居", "海边",
        ],
    ),
]


def classify(text: str) -> str:
    """返回 software / science / innovation / office / handoff / life。"""
    lead = text[:200]
    if taskfocus.is_roster(lead):
        return "office"
    if matches(lead, _LEAD_OFFICE.pattern):
        return "office"
    if matches(lead, _LEAD_HANDOFF.pattern):
        return "handoff"
    if has_any(lead, _LEAD_SOFTWARE):
        return "software"
    if has_any(lead, _LEAD_INNOVATION):
        return "innovation"
    if has_any(lead, _LEAD_SCIENCE):
        return "science"

    low = text.lower()
    best: tuple[str, int] = ("life", 0)
    for scenario, terms in _VOCABULARY:
        score = sum((2 + min(len(term), 4)) for term in terms if term.lower() in low)
        if score > best[1]:
            best = (scenario, score)
    return best[0] if best[1] else "life"


# ---------------------------------------------------------------- 范围与操作

_DEMANDS_ACTION = [
    "删除", "清空", "移动文件", "发布", "代发", "覆盖", "修改数据库", "上传", "直接发", "发给", "下单",
    "付款", "部署", "投产",
]

_LIMITS_SCOPE = compile_pattern(
    r"仅|只[需看许做要读列改给写输出]|[不先暂]要?动|不要|不许|先不|(?<![识分个区类级性特差鉴])别(?!扭|人|的|名)"
    r"|不删|不改|不发|禁止|不得|无须|勿|暂时|不要执行|先给.{0,8}方案|先.{0,6}诊断|只做|不操作|不执行|不实施"
    r"|不需要|不发布|不实际|暂缓"
)


def demands_action(s: str) -> bool:
    return has_any(s, _DEMANDS_ACTION)


def limits_scope(s: str) -> bool:
    return matches(s, _LIMITS_SCOPE.pattern)


# ---------------------------------------------------------------- 追问库

_FILES = ["文件", "资料", "外盘", "硬盘", "目录", "附件", "照片", "备份", "磁盘", "文件夹"]
_FILE_OPS = ["清理", "去重", "整理", "归档", "同步", "收拾", "补齐", "处理一下"]
_FILE_ALREADY_DECIDED = [
    "列清单", "列出", "只读", "不动", "不要动", "不删除", "不移动", "先别", "只补缺", "不要改", "先给方案",
    "先出方案", "不改", "只看", "只要", "只能", "清单就好", "只归类", "分类建议",
]

_PREMATURE = [
    "最优", "最有效", "一定是", "证明", "最好的", "肯定是", "必然是", "一定能", "就是因为", "肯定能",
    "直接证明", "绝对",
]
_PREMATURE_OK = ["是否", "反证", "能否", "不一定", "不足以", "其他解释", "不能证明", "不证明"]

_SLOW = [
    "很慢", "卡顿", "打开慢", "太慢", "有点慢", "优化速度", "很卡", "不流畅", "反应慢", "加快", "提升性能",
    "性能优化", "有点卡",
]
_SLOW_DECIDED = ["首屏", "启动", "列表", "网络", "搜索", "数据库查询", "点击后", "加载时", "哪一步", "测量", "复现"]

_CHANGE_WORDS = ["优化", "升级", "重做", "好用", "改进", "改一下", "改造"]
_CHANGE_DECIDED = [
    "写代码", "直接修", "改好", "改代码", "落地", "实现", "执行", "只", "完成", "修改", "改完", "修复", "修好",
    "修完", "试用", "跑通", "用一遍", "给方案", "出方案", "设计稿", "诊断", "动手",
]

_INNOVATION_DECIDED = [
    "立项", "新品方向", "判断", "搜集", "收集", "列表", "清单", "给建议", "差异化", "改进", "现有产品",
    "盘点", "是否值得", "决策", "排个序", "只",
]
_SCIENCE_VAGUE = ["分析一下", "帮我看看", "研究一下", "对比一下", "分析下", "看看这个", "研究下"]
_SCIENCE_DECIDED = ["验证", "问题", "原因", "结论", "差异", "证明", "最优", "变化", "对照", "趋势", "比较"]

_AUDIENCE_DECIDED = [
    "上级", "领导", "同事", "组内", "团队", "内部", "客户", "消费者", "总监", "经理", "老板", "主管", "家长",
    "部门", "全员", "员工", "供应商", "收件人", "对外", "同学", "给我本人", "我自己看", "评委", "董事", "读者",
    "负责人", "给搭档", "收件方", "给家人",
]
_AUDIENCE_DOCS = ["周报", "报告", "汇报", "演示", "通知", "发言", "ppt", "邮件", "月报", "总结"]

_AUTO_WORDS = ["定时", "自动化", "自动发", "自动整理", "自动回复"]
_AUTO_DECIDED = ["审批", "手动确认", "先预览", "模拟", "直接发送", "人工确认"]

_REFERENCE_WORDS = ["高级", "好看", "有质感", "科技感", "参考这个", "漂亮点"]
_REFERENCE_DECIDED = ["只参考", "只借鉴", "配色", "布局", "光影", "字体", "动效", "交互"]

_VAGUE_SHORT = ["改改", "弄一下", "看看", "整一下", "做个东西", "优化一下", "搞一下", "弄个", "帮我写", "处理下", "帮我做", "帮我弄"]
_SHORT_OK = ["什么意思", "是什么", "翻译", "改错", "几号", "几点", "多少", "谁是", "怎么读", "拼写", "解释", "定义", "英译", "计算"]

_DEEP_DECIDED_PRIORITY = ["验收", "标准", "衡量", "判定", "不能", "保留", "约束", "优先", "必须"]
_DEEP_DECIDED_CHECK = ["示例", "表格", "格式", "清单", "列表", "验收", "验证", "截图", "对照"]


def questions(request: Request) -> list[Question]:
    s = (request.input + "\n" + request.facts + ("\n" + request.correction if request.kind == "repair" else "")).strip()
    deep = request.depth in {"deep", "grill"}
    if request.depth == "fast" or not s or request.kind == "repair" or integrity.literal_task(request):
        return []

    qs: list[Question] = []

    def add(qid: str, text: str, options: list[str], why: str, dependent: str | None = None) -> None:
        qs.append(Question(qid, text, options, why, dependent))

    instruction = request.input.strip()

    files = has_any(instruction, _FILES)
    if (
        files
        and not taskfocus.writing_from_material(instruction)
        and has_any(instruction, _FILE_OPS)
        and not has_any(s, _FILE_ALREADY_DECIDED)
        and not demands_action(s)
    ):
        add(
            "fileScope",
            "这批资料，这次做到哪一步？",
            ["只列清单和差异，保留原件", "先给归类方案和示例", "给出补缺计划，写入前停下"],
            "先区分清点和实际改动，避免沿用上次的操作权限。",
        )

    if (
        has_any(s, _PREMATURE)
        and not has_any(s, _PREMATURE_OK)
        and request.active_scenario != "software"
    ):
        add(
            "evidence",
            "要验证这个判断，还是只梳理已有依据？",
            ["同时检查支持和反对证据，不预设结论", "仅梳理已有证据和局限", "设计能区分其他解释的对照"],
            "证据可能支持不止一种解释，不宜把待验证判断写成事实。",
        )

    cat = request.active_scenario
    if cat == "software":
        if has_any(s, _SLOW) and not has_any(s, _SLOW_DECIDED):
            add(
                "speed",
                "慢主要发生在哪一步？",
                ["暂时不确定，分段测量定位", "应用启动到首屏", "列表加载与搜索", "点击后到界面响应"],
                "先确定测量起止点，才知道优化有没有效果。",
            )
        action = instruction.replace("优化器", "工具")
        if (
            has_any(action, _CHANGE_WORDS)
            and not limits_scope(s)
            and not has_any(s, _CHANGE_DECIDED)
        ):
            add(
                "change",
                "需要先评估，还是直接动手？",
                ["先出诊断和建议，暂不改动", "给出可试用的小样", "在指定范围内实现并自测"],
                "明确停在哪一步，可以避免过早改动。",
            )
    elif cat == "innovation":
        if not has_any(s, _INNOVATION_DECIDED):
            add(
                "purpose",
                "看完结果，你希望做什么决定？",
                ["筛出值得进一步验证的机会", "只了解市场现状", "改进现有产品", "寻找有依据的新技术"],
                "同一份竞品资料，盘点和立项需要不同的证据。",
            )
    elif cat == "science":
        if (
            not taskfocus.specific_question(instruction)
            and has_any(s, _SCIENCE_VAGUE)
            and not has_any(s, _SCIENCE_DECIDED)
        ):
            add(
                "study",
                "最想从这份材料中知道什么？",
                ["提炼可靠结论与局限", "比较差异并列出可能的解释", "为下一步验证提出建议"],
                "先分清观察、解释和验证。",
            )
    elif cat == "office":
        if (
            not taskfocus.is_roster(instruction)
            and not taskfocus.bounded_edit(instruction)
            and not has_any(s, _AUDIENCE_DECIDED)
            and has_any(instruction, _AUDIENCE_DOCS)
        ):
            add(
                "audience",
                "这份内容主要给谁看？",
                ["内部同事，方便跟进", "负责人，方便做决定", "外部读者，去掉内部细节"],
                "受众会决定信息密度和能公开的范围。",
            )
    elif cat == "handoff":
        if has_any(s, _AUTO_WORDS) and not limits_scope(s) and not has_any(s, _AUTO_DECIDED):
            add(
                "review",
                "在哪个环节交还给你确认？",
                ["先生成草稿，本人确认后再执行", "只生成本地清单", "先模拟一轮，不接真实系统"],
                "区分草拟、试运行和真实对外操作。",
            )
    else:  # life / 其他
        if has_any(s, _REFERENCE_WORDS) and not has_any(s, _REFERENCE_DECIDED):
            add(
                "reference",
                "你想借鉴哪部分？",
                ["整体布局和信息层次", "配色与材质", "动效和交互方式"],
                "指定参考范围，避免照搬示例里的内容。",
            )

    if len(s) < 12 and not qs and not has_any(s, _SHORT_OK) and has_any(s, _VAGUE_SHORT):
        add(
            "deliverable",
            "最终希望拿到什么？",
            ["先给一份可选择的方案", "一份可直接使用的成稿", "指出问题并给修改建议"],
            "同一句描述可以对应不同的交付物。",
        )

    if deep:
        if not has_any(s, _DEEP_DECIDED_PRIORITY):
            add(
                "priority",
                "哪一项最值得优先保证？",
                ["保留已有正确内容，先解决主要问题", "结论可核对，重要判断附依据", "操作简单，能直接拿来用"],
                "明确最重要的取舍，减少无关扩展。",
            )
        if not has_any(s, _DEEP_DECIDED_CHECK):
            add(
                "check",
                "你更愿意用什么检验完成度？",
                ["一个能独立核对的实际例子", "逐项对照原目标与未完成项", "一份简短的前后差异说明"],
                "让“好用”能通过实际结果观察。",
                dependent=qs[0].id if qs else None,
            )
        if request.depth == "grill":
            add(
                "challenge",
                "有什么情况值得先停下来重新判断？",
                ["关键假设缺少证据时先标出不确定性", "范围会扩大时先让我选择", "存在成本更低的路径时先比较"],
                "提前约定遇到分歧时怎么处理。",
                dependent=qs[-1].id if qs else None,
            )

    return qs[: (8 if deep else 3)]


# ---------------------------------------------------------------- 推荐守卫

_READERS = {
    "组内", "项目组", "项目成员", "团队", "内部同事", "同事", "组员", "同学", "负责人", "内部读者",
    "技术读者", "普通读者", "非专业读者", "自己", "自己看", "其他人", "甲组", "乙组", "丙组", "A组", "B组",
}
_STYLES = {
    "简明", "简洁", "正式", "轻松", "自然", "专业", "中性", "客观", "口语化", "书面语", "简短", "精简",
    "详细", "一句话", "一段话", "分点", "短句", "短段落", "列表", "表格", "中文", "英文", "中英对照",
}
_STEM_TAIL = compile_pattern(r"[\s？?。]+$")
_DOCUMENT = (
    r"(?:这(?:篇|段|份|封|条)|该|本)?(?:诊断报告|报告|总结|说明|周报|月报|通知|文章|文案|信件|邮件|短文|内容|信息|文字|稿件)?"
)
_AUDIENCE_STEM = compile_pattern(
    r"^(?:谁(?:来|将|会|在|负责|要)?(?:看|读|阅读)" + _DOCUMENT + "|" + _DOCUMENT
    + r"(?:给谁看|写给谁|面向谁|由谁阅读|(?:的)?(?:主要)?(?:读者|受众)(?:是|有)?谁))$"
)
_STYLE_STEM = compile_pattern(
    r"^(?:(?:用|采用|选择|使用|想要|需要|希望|希望用|偏好)?(?:什么|哪种|怎样的|哪一种)?"
    r"(?:语气|文风|篇幅|详略|语言|段落|排版|呈现形式|标题风格|格式)"
    r"|(?:语气|文风|篇幅|语言|格式)(?:怎么选|如何选择|有什么要求))$"
)


def recommendation(q: Question) -> str | None:
    """只有本地问题、或明确安全的读者/文风类模型问题，才允许批量按推荐。"""
    if not q.options:
        return None
    initial = q.options[0]
    if not q.id.startswith("ai."):
        return initial
    stem = _STEM_TAIL.sub("", q.text.strip())
    if matches(stem, _AUDIENCE_STEM.pattern) and all(o.strip() in _READERS for o in q.options):
        return initial
    if matches(stem, _STYLE_STEM.pattern) and all(o.strip() in _STYLES for o in q.options):
        return initial
    return None


def pending(r: Request, all_questions: list[Question]) -> list[Question]:
    result: list[Question] = []
    for q in all_questions:
        if r.decisions.get(q.id, "").strip():
            continue
        if q.id in r.skipped:
            continue
        if q.prerequisite:
            if r.decisions.get(q.prerequisite) is None:
                continue
        result.append(q)
    return result


def answer(q: Question, value: str | None, r: Request, all_questions: list[Question]) -> None:
    trimmed = (value or "").strip()
    if trimmed and r.decisions.get(q.id) == trimmed:
        return
    if not trimmed and q.id in r.skipped:
        return
    ids = {q.id}
    for _ in range(len(all_questions)):
        for followup in all_questions:
            if followup.prerequisite and followup.prerequisite in ids:
                ids.add(followup.id)
    for key in ids:
        r.decisions.pop(key, None)
        r.skipped.discard(key)
    if trimmed:
        r.decisions[q.id] = trimmed
    else:
        r.skipped.add(q.id)
