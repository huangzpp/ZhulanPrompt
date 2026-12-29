import ClarifyCore
import Foundation

func dailyUseChecks(_ verify: (Bool, String) -> Void) throws {
    let cases: [(String, String, String)] = [
        ("这个工作台找东西太麻烦了，给两个首屏简化方案，别改代码。", "常用操作", "改好后"),
        ("帮我看看这两条曲线，能不能说 B 比 A 更稳定？只用附件里的数据。", "对照条件", "最想从"),
        ("先列出上月没有提交周报的名单，按小组分开。补交的单独标一下，先不用提醒任何人。", "仍未交", "进展、风险"),
        ("自己用一遍这个提示词优化器，找出别扭的地方，修好后再试一次。", "同一份输入", "出诊断"),
        ("把下面这段话改成一封 80 字以内的邮件，保留周五 15:00，不要添加称呼。", "15:00", "承诺"),
        ("用第二个，其他都不变。", "用第二个", "新对话"),
    ]
    for (input, required, forbidden) in cases {
        let r = Request(input)
        let a = Composer.compose(r)
        verify(Rules.questions(r).isEmpty, "do not ask for an already specified goal · " + input)
        verify(
            a.body.hasPrefix(input) && a.body.contains(required) && !a.body.contains(forbidden),
            "local intent · " + input)
    }
    verify(Composer.compose(Request("用第二个，其他都不变。")).explanation.contains("上文"), "context cue outside copy")
    verify(Rules.questions(Request("写个周报")).first?.id == "audience", "ordinary report still asks audience")
    verify(Rules.questions(Request("帮我看看这组实验数据")).first?.id == "study", "open research still asks goal")
    verify(!Delivery.asksForInstructions(Request("帮我做一个提示词优化器，自己试用一遍。")), "app is not a draft")
    verify(Delivery.asksForInstructions(Request("给这个提示词优化器写一条测试指令")), "draft for app remains draft")
    verify(!Composer.compose(Request("只给出软件试用方案，别改代码。")).body.contains("修好后"), "no new permission")
    for (a, b) in [
        ("甲乙丙", "甲丁丙"), ("", ""), ("A🙂B", "A👩🏽‍💻B"), ("A\r\n甲", "A\r\n甲\n新"), ("重试", "不重试"),
        (String(repeating: "甲", count: 16000), String(repeating: "乙", count: 16000)),
    ] {
        let d = RevisionDiff(a, b)
        verify(
            d.before.map(\.text).joined() == a && d.after.map(\.text).joined() == b,
            "comparison reconstructs originals")
        verify(b.count - a.count == d.inserted - d.removed, "diff balance")
    }
    verify(RevisionDiff("甲乙丙", "甲丁丙").before.filter(\.changed).map(\.text) == ["乙"], "nonzero starting offset")
    verify(
        RevisionDiff.missingMeasures(in: "周五 15:00，80 字，0.5%，20℃", comparedWith: "15：00，180字，0.5％，20°C") == ["80 字"],
        "time, units and exact numbers")
    verify(
        RevisionDiff.missingMeasures(in: "至少4张，-5℃，0.5 g样品", comparedWith: "最多4张，5°C，0.5g样品") == ["至少4张", "-5℃"],
        "thresholds and signs")
    let altered = #"{"body":"请写一封180字的邮件","why":"缩短","intent":"写邮件","cautions":[],"questions":[]}"#
    let checked = try ModelWriter.decode(altered, for: Request("写一封80字的邮件，时间为15:00。"))
    verify(checked.notes.first?.contains("80字、15:00") == true, "missing hard constraints flagged")

    let report = Request("把附件里的项目资料整理成一份给同事的周报。")
    verify(
        Rules.questions(report).isEmpty && !Composer.compose(report).body.contains("同名"),
        "writing is not file cleanup")
    var locked = Request("请复核 2.00 g 的称样记录，第一行\n\n第二行。")
    verify(!locked.lock("2.0 g") && !locked.lock("  "), "reject non-source and empty locks")
    verify(locked.lock("2.00 g"), "lock a precise unit")
    let plan = Submission(locked, questions: [])
    verify(plan.message?.contains("verbatim") == true && plan.preview.contains("逐字保留的原句"), "visible lock in payload")
    let saved = try JSONDecoder().decode(Request.self, from: JSONEncoder().encode(locked))
    verify(saved.lockedPhrase == "2.00 g", "save/load lock")
    let old = try JSONDecoder().decode(Request.self, from: JSONEncoder().encode(Request("普通稿")))
    verify(old.lockedPhrase == nil, "legacy record without lock")
    do {
        _ = try ModelWriter.decode(altered, for: locked)
        verify(false, "model must not drop a locked phrase")
    } catch ModelProblem.missingPhrase { verify(true, "reject dropped lock") }
    let context = DraftContext(locked)
    locked.lock(nil)
    verify(
        !plan.matches(locked, questions: []) && context.applying(to: locked).lockedPhrase == "2.00 g",
        "preview freshness and restored lock")
    locked.voice = .concise
    verify(locked.lock("第一行\n\n第二行") && locked.respectsLock(Composer.compose(locked).body), "keep locked line breaks")
    locked.input = "下一条"
    verify(locked.lockedPhrase == nil && !ModelWriter.payload(locked).contains("第一行"), "no cross-request leakage")
}
