"""核心规则移植验收测试。

用例移植自参考实现（逐岚·明意）的 Tests/ClarifyCoreTests/Checks.swift，
用于验证 Python 移植与原实现行为一致。

运行：``python backend/tests/test_core.py``
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import (  # noqa: E402
    composer,
    delivery,
    evidence,
    export,
    integrity,
    lock_shield,
    measures,
    modelwriter,
    privacy,
    reviewguide,
    rules,
    submission,
)
from app.services.advice import Advice, Question  # noqa: E402
from app.services.ctx import Request  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def verify(ok: bool, message: str) -> None:
    global PASSED
    if ok:
        PASSED += 1
    else:
        FAILED.append(message)
        print("FAIL", message)


def run() -> None:
    # ---------------------------------------------------------------- 场景分类
    for text, scenario in [
        ("调试 Swift 代码，修复启动闪退", "software"),
        ("对比 DSC 样品峰值变化，能否证明某组最优？", "science"),
        ("调研竞品和市场，判断新品是否立项", "innovation"),
        ("把这周的工作整理成周报。新版已做完，测试发现两个问题，周五还要和设计组确认细节。", "office"),
        ("把 M1 上的项目交接给 M5 继续开发，先列交接包清单", "handoff"),
        ("制定一个带家人周末旅行的行程", "life"),
    ]:
        verify(rules.classify(text) == scenario, f"classification {scenario}")

    # ---------------------------------------------------------------- 原话已清楚
    for line in [
        "把“下周见”翻译成英文，只输出译文。",
        "什么是数据字典？",
        "只回复收到",
        "12+8",
        "用一句话解释什么是梯度。",
        "把“预览”翻译成英文。",
    ]:
        r = Request(line)
        verify(composer.compose(r).body == line and not rules.questions(r), "clear input " + line)

    # ---------------------------------------------------------------- 追问与成稿
    r = Request("把这批外盘文件整理一下，看看有没有缺的。")
    qs = rules.questions(r)
    verify(qs and qs[0].id == "fileScope", "ambiguity identified")
    verify("仍需确认" in composer.compose(r).body, "draft unsettled")
    if qs:
        rules.answer(qs[0], qs[0].options[0], r, qs)
    a = composer.compose(r)
    verify("保留原件" in a.body and "仍需确认" not in a.body, "read-only decision")
    verify(a.explanation not in a.body, "only the prompt is copied")

    for output in ("general", "agent", "transfer", "stages"):
        r.output = output
        text = composer.compose(r).body
        verify(r.input in text and "保留原件" in text, output + " preserves scope")
        if output == "stages":
            verify(text.count("验收与接续") == 3, "three connected segments")
            parts = export.stages(text)
            verify(
                len(parts) == 3 and all(r.input in p and "保留原件" in p for p in parts),
                "each stage contains full context",
            )
            verify(bool(parts) and "独立检查" not in parts[0], "single stage excludes other assignments")
            verify(not export.stages(text.replace("02  完成", "04  完成")), "no unsafe splitting after edits")

    # ---------------------------------------------------------------- 依赖追问
    r = Request("工作台打开有点慢，帮我优化一下")
    r.depth = "grill"
    qs = rules.questions(r)
    verify(all(q.prerequisite is None for q in rules.pending(r, qs)), "dependent questions wait")
    for item in qs:
        rules.answer(item, item.options[0], r, qs)
    verify(not rules.pending(r, qs), "complete interview")
    if qs:
        head = qs[0]
        before = dict(r.decisions)
        rules.answer(head, head.options[0], r, qs)
        verify(r.decisions == before, "unchanged answer keeps dependencies")
        rules.answer(head, "需要补充触发方式", r, qs)
        verify(
            "check" not in r.decisions
            and "challenge" not in r.decisions
            and r.decisions.get("change") == before.get("change"),
            "only transitive dependents reset",
        )
        rules.answer(head, None, r, qs)
        verify(head.id in r.skipped and head.id not in r.decisions, "skip is not an approval")

    r.depth = "fast"
    verify(not rules.questions(r), "fast path")

    r = Request("帮我证明 2% 最优")
    verify(rules.questions(r) and rules.questions(r)[0].id == "evidence", "challenge premature conclusion")

    r = Request("只排查为什么卡顿，别动代码，先出诊断方案。")
    verify(
        not any(q.id == "change" for q in rules.questions(r)) and "别动代码" in composer.compose(r).body,
        "diagnosis stop point",
    )

    r.kind = "repair"
    verify(not r.valid, "require repair fields")
    r.previous = "已有三组记录，建议直接发布"
    r.correction = "保留三组记录，给我只读诊断结果。"
    repair = composer.compose(r)
    verify(
        r.correction in repair.body and "仅作对照" in repair.body and repair.explanation not in repair.body,
        "repair",
    )

    r = Request("按要求起草周报")
    r.facts = "背景MARK-f"
    r.guidance = "偏好MARK-g"
    r.decisions["audience"] = "选择MARK-a"
    redacted = submission.Submission.build(r, [], material=False, preference=False, decisions=False)
    verify(
        redacted.message is not None
        and "MARK-" not in redacted.message
        and "MARK-" not in redacted.preview,
        "omitted content not transmitted",
    )
    full = submission.Submission.build(r, [])
    verify(
        all(mark in (full.message or "") and mark in full.preview for mark in ["MARK-f", "MARK-g", "MARK-a"]),
        "included material shown",
    )
    verify(
        submission.Submission.build(Request("密码=example_1234"), []).message is None,
        "credential rejected",
    )
    verify(
        submission.Submission.build(Request("这份资料仅限内部，不要上传"), []).message is None,
        "sensitive input stays local",
    )

    # ---------------------------------------------------------------- 隐私
    verify(privacy.assess('{"api_key":"synthetic"}') is privacy.Privacy.CREDENTIAL, "structured credentials rejected")
    verify(privacy.assess('{"client_secret": "synthetic"}') is privacy.Privacy.CREDENTIAL, "structured secrets rejected")
    verify(privacy.assess("me@example.net") is privacy.Privacy.INTERNAL_DATA, "email protected")
    verify(privacy.assess("联系 13800000000") is privacy.Privacy.INTERNAL_DATA, "phone protected")
    verify(privacy.assess("token 容量有多大？") is privacy.Privacy.NORMAL, "benign discussion")
    for value in [
        "邮件地址 sample@example，更多信息待定",
        "手机：1380\n后续还有一栏",
        "password:",
        "合成账号 demo@",
        "电话 13",
        "# mock token=\n继续",
    ]:
        verify(not privacy.can_share(value), "partial private field: " + value.replace("\n", "\\n"))
    composed = "书柜里有三种练习工具。" * 1100
    verify(not privacy.can_share(composed + "demo@example, 注释"), "partial contact at the end of a long input")
    verify(privacy.can_share(composed + "API 有 8 项选项，令牌计数为 25。"), "ordinary long input")
    verify(privacy.assess("-----BEGIN PRIVATE KEY-----") is privacy.Privacy.CREDENTIAL, "key block")
    try:
        modelwriter.prepare(Request("整理 sample@example 内容"))
        verify(False, "do not submit a partly typed email")
    except modelwriter.ModelError as exc:
        verify(exc.problem is modelwriter.ModelProblem.PRIVACY, "do not submit a partly typed email")

    # ---------------------------------------------------------------- 权限反转
    verify(
        integrity.reverses_restriction(Request("先列出，不要删除原件。"), "请直接删除原件。"),
        "block reversed deletion",
    )
    verify(
        integrity.reverses_restriction(Request("Do not publish this."), "Please publish this."),
        "block reversed publication",
    )
    verify(
        not integrity.reverses_restriction(Request("禁止删除。"), "只列出待核对项目，不要删除。"),
        "preserve negative guard",
    )
    readonly = Request("整理本周文件，不要删除，也不要修改数据库。")
    for s in [
        "先判断，整理好了以后把数据库修改。",
        "核实通过后由项目助理删除副本。",
        "请你把数据库修改一下。",
        "项目负责人随后直接删掉文件。",
    ]:
        verify(integrity.reverses_restriction(readonly, s), "interposed subject must not reverse scope: " + s)
    for s in [
        "请在核实后也不要修改数据库。",
        "需要说明删除风险，不允许删除文件。",
        "整理前先判断是否删除过副本。",
    ]:
        verify(not integrity.reverses_restriction(readonly, s), "negative and descriptive stay usable: " + s)

    denied = Request("整理一下资料")
    denied.decisions["范围"] = "不要删除"
    verify(integrity.reverses_restriction(denied, "先核对，再删除文件。"), "answer can explicitly deny an operation")

    repair_guard = Request("只写文案，不要发布")
    repair_guard.kind = "repair"
    repair_guard.correction = "标题缩短"
    repair_guard.previous = "建议发布。"
    verify(
        integrity.reverses_restriction(repair_guard, "发布到活动页。"),
        "old output cannot authorize publishing",
    )

    # ---------------------------------------------------------------- 推荐守卫
    verify(
        rules.recommendation(Question("ai.reader", "谁来读？", ["立刻汇款", "组内"], "")) is None,
        "unfamiliar model recommendation needs explicit choice",
    )
    verify(
        rules.recommendation(Question("ai.writer", "什么语气？", ["正式", "简洁"], "")) == "正式",
        "safe tone can be selected",
    )
    verify(
        rules.recommendation(Question("ai.scope", "是否允许写入？", ["允许", "暂不允许"], "")) is None,
        "no blanket authorization",
    )
    verify(
        rules.recommendation(Question("ai.authority", "怎么处理？", ["删除并上传", "本机清点"], "")) is None,
        "block unsafe first recommendation",
    )
    verify(
        rules.recommendation(Question("ai.audience", "给谁看？", ["组内", "同学"], "")) == "组内",
        "ordinary recommendations usable",
    )
    verify(
        not rules.questions(Request("把“周报”翻译成英文，只回复译文。")),
        "skip irrelevant audience check",
    )
    verify(
        not any(q.id == "audience" for q in rules.questions(Request("给负责人写一份周报"))),
        "do not ask for an explicit reader",
    )

    # ---------------------------------------------------------------- 精修解码
    data = json.dumps(
        {
            "body": "仅核对现有材料",
            "why": "保留边界",
            "intent": "核对材料",
            "cautions": [],
            "questions": [
                {"ask": "这次做到哪里？", "reason": "避免误操作", "options": ["只看", "先给清单"]}
            ],
        },
        ensure_ascii=False,
    )
    r = Request("一般性问题")
    decoded = modelwriter.decode(data, r, model="fixture")
    verify(decoded.body == "仅核对现有材料" and len(decoded.questions) == 1, "model wire format (json)")
    try:
        modelwriter.decode("{}", r)
        verify(False, "reject empty response")
    except modelwriter.ModelError as exc:
        verify(exc.problem is modelwriter.ModelProblem.INVALID, "reject empty response")

    xml = (
        "<intent>核对材料</intent><cautions><item>注意口径</item></cautions>"
        "<questions><q><ask>这次做到哪里？</ask><reason>避免误操作</reason>"
        "<opt>只看</opt><opt>先给清单</opt></q></questions>"
        "<body>仅核对现有材料</body><why>保留边界</why>"
    )
    decoded_xml = modelwriter.decode(xml, r, model="fixture")
    verify(
        decoded_xml.body == "仅核对现有材料"
        and decoded_xml.questions[0].options == ["只看", "先给清单"]
        and decoded_xml.notes == ["注意口径"]
        and decoded_xml.explanation == "保留边界",
        "model wire format (xml)",
    )

    # ---------------------------------------------------------------- 代拟层
    for text in [
        "请写一条返修指令，给画图助手改颜色，保留形状",
        "拟一份同事用的交接说明，教他复核库存",
        "把这几行整理成单独发给助手的任务",
        "write a prompt for another editor",
    ]:
        d = Request(text)
        verify(delivery.asks_for_instructions(d), "preserve instruction-writing layer: " + text)
        verify(
            delivery.preserve("请检查材料，回报实际结果。", d).startswith("本轮只请你代拟"),
            "protect inner task: " + text,
        )
    for text in [
        "不用写提示词，直接在这里改",
        "先做方案，不需要交接文档",
        "帮我核对这份交接文档的错字",
        "请给我写个程序生成交接单，完成后直接实施",
    ]:
        verify(not delivery.asks_for_instructions(Request(text)), "no false instruction layer: " + text)
    direct = Request("交给下一个助手写一条指令")
    direct.output = "transfer"
    verify(not delivery.asks_for_instructions(direct), "explicit transfer")
    direct.output = "general"
    direct.kind = "repair"
    verify(not delivery.asks_for_instructions(direct), "explicit repair")

    stage = Request("只要排查方案，程序启动很慢。")
    verify("暂不修改" in composer.compose(stage).body, "diagnostic restriction")

    long_request = Request("示" * 16010)
    verify(long_request.issue is not None, "limit long input")
    long_request.input = ""
    verify(not long_request.valid, "require actual input")

    # ---------------------------------------------------------------- 本机成稿细节
    performance = Request("这个软件打开有点慢，帮我优化一下。")
    choices = rules.questions(performance)
    for q in choices:
        rules.answer(q, q.options[0], performance, choices)
    direct_body = composer.compose(performance, questions=choices).body
    verify(
        "只交排查建议" in direct_body and "分段定位" in direct_body and "暂时不确定，" not in direct_body,
        "standalone local instruction without incomplete fragments",
    )

    narrow = Request("只给两个标题，不需要说明，也不要加段落。")
    verify(
        integrity.literal_task(narrow) and composer.compose(narrow).body == narrow.input,
        "closed output stays closed",
    )
    verify(not integrity.literal_task(Request("我只要一个能交接的项目。")), "bare quantity is not a complete task")

    # ---------------------------------------------------------------- 次数保真
    verify(
        not evidence.unsupported_event_count("请查明第二次请求的来源。", Request("核对日志")),
        "ordinal is not an observed count",
    )
    verify(
        not evidence.unsupported_event_count("第一次付款的状态未知。", Request("给出核对方案")),
        "ordinal does not assert the number of payments",
    )
    repeated = Request("说明下周任务")
    repeated.facts = "样例账本已经备好，仍然缺少纸张。"
    included = "请核对下周用料。" + repeated.facts + "只列出缺口。"
    verify(evidence.join(included, repeated) == included, "avoid duplicate original paragraph")

    words = Request("  请帮我写一句。\n📝\n")
    verify(reviewguide.original(words, questions=[]).body == words.input, "verbatim keeps leading spaces")

    review_request = Request("写一个工作汇报")
    review_request.facts = "日程尚未定。"
    review_request.decisions = {"audience": "组内"}
    note = reviewguide.original(review_request, questions=rules.questions(review_request))
    verify(
        note.body.startswith(review_request.input)
        and review_request.facts in note.body
        and "组内" in note.body,
        "review keeps evidence and decisions",
    )
    verify(
        "负责人" not in note.body and "外部读者" not in note.body,
        "verbatim action does not promote unconfirmed options",
    )

    verify(not reviewguide.prompts(Request("把两个数相加，答复十四。")), "review stays quiet for clear input")
    verify(
        "比例" in reviewguide.prompts(Request("名单里有30人，其中5人完成了，完成率如何？"))[0],
        "avoid turning an answerable calculation into a gate",
    )
    verify(
        "单件" in reviewguide.prompts(Request("说明合格标准，每台设备都要验收。"))[0],
        "per-unit rule and total",
    )
    verify(len(reviewguide.prompts(Request("我最喜欢哑光纸，想做书签。"))) == 1, "explicit preference")
    verify(
        "首次请求" in reviewguide.prompts(Request("请求超时，重新发送后出现两个订单，看看怎么排查。"))[0],
        "retry evidence reminder",
    )

    # ---------------------------------------------------------------- 预览与省略
    selection_source = Request("请整理本季度情况")
    selection_source.facts = "本次不要修改数据库。"
    selection_source.guidance = "保留原有小标题"
    selection_source.decisions["audience"] = "甲组"
    selected_only = submission.Submission.build(
        selection_source, [], material=False, preference=False, decisions=False
    )
    verify(
        selected_only.matches(selection_source, []) and len(selected_only.omitted) == 3,
        "original and omitted categories",
    )
    verify(
        "甲组" not in selected_only.preview and selection_source.facts not in (selected_only.message or ""),
        "hidden fields never appear in outgoing text",
    )
    brief = Advice("写一篇季度小结。", explanation="精简", interpretation="总结", model="fixture")
    reviewed = selected_only.reviewed(brief)
    verify(
        reviewed.body == brief.body and "未发送补充材料、选择记录、表达偏好" in reviewed.explanation,
        "omissions visible outside the body",
    )
    against = Advice("立即修改数据库。", explanation="模拟", interpretation="模拟")
    try:
        selected_only.reviewed(against)
        verify(False, "withholding material never grants a forbidden action")
    except modelwriter.ModelError as exc:
        verify(
            exc.problem is modelwriter.ModelProblem.REVERSED_SCOPE,
            "withholding material never grants a forbidden action",
        )
    selection_source.facts = "本次换成另一个任务。"
    verify(not selected_only.matches(selection_source, []), "a confirmation cannot be reused when the source changes")

    # ---------------------------------------------------------------- 次数与材料
    event_original = "写给值班同事的简短排查建议，不讨论修改。"
    event = Request(event_original)
    event.facts = "  只按了一次确定，记录里有两次请求。故障出现次数未知。\n备注：A\tB\n"
    changed = "已知只见过一次异常。请复盘处理步骤。"
    quoted = json.dumps(
        {"body": changed, "why": "重新叙述", "intent": "提问", "cautions": [], "questions": []},
        ensure_ascii=False,
    )
    safe = modelwriter.decode(quoted, event)
    verify(
        "见过一次" not in safe.body
        and event.facts in safe.body
        and safe.model is None
        and "次数" in safe.explanation,
        "mismatched event count rejects rewritten facts",
    )
    normal = modelwriter.decode(data, event, model="fixture")
    verify(normal.body.endswith(event.facts), "retain exact raw material with indentation and tabs")
    verify(evidence.join(normal.body, event) == normal.body, "do not duplicate attached evidence")
    projected = submission.Submission.build(event, [], material=False)
    without = modelwriter.decode(data, projected.request, model="fixture")
    verify(event.facts not in without.body, "excluded evidence must stay excluded")

    for line in ["曾发生1次。", "已经出现过两次。", "点了两次。", "付款过1次。", "已成功提交一次。"]:
        verify(evidence.unsupported_event_count(line, event), "reject unsupported count in " + line)
    for line in ["按了1次。", "请复现一次并观察。", "是否出现过两次？", "若出现两次，这两个记录是否对应？", "不要假设只发生一次。"]:
        verify(not evidence.unsupported_event_count(line, event), "do not block scope or questions " + line)

    explicit_event = Request("已经观测到两次。")
    verify(
        not evidence.unsupported_event_count("发生过2次。", explicit_event),
        "Chinese numeral corresponds to Arabic digits",
    )
    explicit_event.facts = "请求一次。"
    verify(
        evidence.unsupported_event_count("故障出现了一次。", explicit_event),
        "counts remain attached to the observation",
    )

    # ---------------------------------------------------------------- 逐字任务与导出
    exact = Request("  请原样返回“周二”\n")
    returned = modelwriter.decode(data, exact, model="fixture")
    verify(
        returned.body == exact.input and not returned.questions,
        "literal tasks are unchanged even after refinement",
    )

    saved_request = Request("准备交接")
    saved_advice = Advice("本轮指令", explanation="不跟正文", interpretation="目标")
    handoff = export.handoff(saved_request, saved_advice)
    verify(
        "本轮指令" in handoff and "不跟正文" not in handoff and "准备交接" not in handoff,
        "handoff minimal",
    )
    verify("准备交接" in export.handoff(saved_request, saved_advice, include_input=True), "explicit input inclusion")
    pending_handoff = export.handoff(saved_request, saved_advice, pending_revision=True)
    verify("本轮指令" not in pending_handoff, "never export an earlier result as an updated decision")

    # ---------------------------------------------------------------- 数字单位
    verify(
        measures.missing_measures("超时控制在 500ms 以内，3 次内完成", "超时控制在 500ms 以内") == ["3 次"],
        "missing measure detected",
    )
    verify(not measures.missing_measures("500ms", "控制在 500 ms"), "whitespace-insensitive match")
    verify(not measures.missing_measures("3 轮内完成", "3 轮内完成"), "unit outside the measure table is ignored")

    # ---------------------------------------------------------------- 内网 IP 细分与隐私分级放行（P0-1）
    verify(privacy.is_private_ip_only("排查 192.168.2.252 的 Docker 端口"), "192.168.* recognized as private IP only")
    verify(privacy.is_private_ip_only("检查 10.0.0.15 和 172.16.8.9 路由"), "10.* and 172.16-31.* recognized as private IP only")
    verify(not privacy.is_private_ip_only("排查 192.168.2.252，禁止外发"), "private IP with restriction word is not IP-only")
    verify(not privacy.is_private_ip_only("联系 13800138000，机器 192.168.2.1"), "private IP with phone is not IP-only")
    verify(not privacy.can_share("排查 192.168.2.252"), "default can_share blocks private IP")
    verify(privacy.can_share("排查 192.168.2.252", allow_private_ip=True), "local provider allows private IP only")
    verify(
        not privacy.can_share("排查 192.168.2.252，这是保密资料", allow_private_ip=True),
        "allow_private_ip does not bypass non-IP internal terms",
    )
    verify(
        privacy.can_share("排查 192.168.2.252，这是保密资料", allow_internal=True),
        "explicit allow_internal permits internal_data",
    )
    verify(
        not privacy.can_share("api_key=sk-1234567890abcdef", allow_private_ip=True, allow_internal=True),
        "credentials are always hard-blocked",
    )
    verify("内网 IP 地址" in privacy.reasons("连 192.168.2.252"), "reasons lists private IP")
    verify("凭据/密钥" in privacy.reasons("password=secret"), "reasons lists credential")

    # ---------------------------------------------------------------- 锁词还原与弱模型直出兜底（P0-2）
    masked, lmap = lock_shield.mask("必须保留[[书名、作者和阅读进度]]，不要改写。")
    rep_exact = lock_shield.restore(f"请检查{list(lmap.spans.keys())[0]}。", lmap)
    verify(rep_exact.passed and "书名、作者和阅读进度" in rep_exact.text, "exact placeholder restore passes")

    rep_loose = lock_shield.restore("请检查<< locked 01 >>。", lmap)
    verify(rep_loose.passed and "书名、作者和阅读进度" in rep_loose.text, "loose placeholder restore passes")

    rep_verbatim = lock_shield.restore("请检查书名、作者和阅读进度，确保完整。", lmap)
    verify(
        rep_verbatim.passed and any("逐字完整出现" in w for w in rep_verbatim.warnings),
        "weak model verbatim fallback passes with soft warning",
    )

    rep_missing = lock_shield.restore("请检查书名和作者。", lmap)
    verify(not rep_missing.passed, "tampered or missing locked span fails")

    # verbatim 含凭据时 prepare 必须硬拦截
    cred_req = Request("保留[[api_key=sk-1234567890abcdef]]")
    cred_masked, cred_lmap = lock_shield.mask(cred_req.input)
    cred_req.locked_spans = list(cred_lmap.spans.values())
    try:
        modelwriter.prepare(cred_req, masked_input=cred_masked, allow_private_ip=True, allow_internal=True)
        verify(False, "credential inside verbatim locked span must be blocked")
    except modelwriter.ModelError as exc:
        verify(exc.problem is modelwriter.ModelProblem.PRIVACY, "credential inside verbatim locked span is blocked")


if __name__ == "__main__":
    run()
    print(f"核心规则检查：{PASSED} 通过，{len(FAILED)} 失败")
    if FAILED:
        sys.exit(1)
