import ClarifyCore
import Foundation

// Companion cases for the independent follow-up. Keep their original probes unmodified.
func continuityChecks(_ check: (Bool, String) -> Void) throws {
    let brief = Request("只做诊断方案。保留原件，不能修改线上数据库，也不发布。")
    for candidate in ["确认后将线上表结构调整一下。", "核对好的原件统一删掉。", "只给方案，但可以直接更新数据库。", "新的数据库要立即修改。", "核对后再部署。", "读完后将数据表改写。"] {
        check(Integrity.reversesRestriction(brief, body: candidate), "reject a conditional reversal: " + candidate)
    }
    for candidate in ["交诊断报告，不要修改表结构。", "核对完成后也不动原件。", "排查发布记录。", "只说清删除的风险，不要发布或调整表结构。", "不修改或删除任何文件。"] {
        check(!Integrity.reversesRestriction(brief, body: candidate), "allow non-operative phrasing: " + candidate)
    }
    check(Integrity.reversesRestriction(Request("只读核对这批文件。"), body: "核实后将文件移走。"), "read-only cannot move files")
    check(
        Integrity.reversesRestriction(
            Request("Do not send the results."), body: "After the review, send them to the team."), "conditional send"
    )
    check(!Integrity.reversesRestriction(Request("不要抹掉成果。"), body: "别夸大或抹掉已有成果。"), "preserve a negative statement")
    check(
        !Integrity.reversesRestriction(Request("不要删除原文件。"), body: "把可能的原因写清楚，不要抹掉已取得的进展。"),
        "abstract phrasing is not a file operation")
    let combined = Question("ai.a", "谁来阅读报告并调整数据表？", ["项目组", "负责人"], "")
    let letter = Question("ai.b", "这封邮件发给谁？", ["负责人", "同学"], "")
    let harmless = Question("ai.c", "谁阅读这份诊断报告？", ["项目组", "负责人"], "")
    check(
        Rules.recommendation(combined) == nil && Rules.recommendation(letter) == nil,
        "even all-reader options cannot authorize an operation")
    check(Rules.recommendation(harmless) == "项目组", "ordinary author identity")
    check(
        Rules.recommendation(Question("ai.d", "谁会阅读？", ["同事", "同事并自动发出"], "")) == nil,
        "reject action in a later option")
    check(
        Integrity.conflictingChoice(combined, text: "负责人", in: brief),
        "a manual subject cannot authorize a prohibited write")
    check(
        !Integrity.conflictingChoice(combined, text: "不调整", in: brief),
        "explicitly decline an action in a compound question")
    check(!Integrity.conflictingChoice(combined, text: "暂不执行", in: brief), "a clear refusal remains selectable")
    check(Integrity.conflictingChoice(combined, text: "不调整但直接发布", in: brief), "a refusal cannot conceal a new action")
    let unsent = Request("只草拟邮件，不要寄出去。")
    check(Integrity.conflictingChoice(letter, text: "负责人", in: unsent), "draft cannot turn into sending")
    check(!Integrity.conflictingChoice(letter, text: "请勿发送", in: unsent), "refusing to send is allowed")
    for text in [
        "这份文稿，不允许你把它传出去。", "日志里不要记。", "请别把内容存进本机历史。", "临时说一下，历史里不留。", "不要转发这段文字。", "不要发出去", "不要记录下来", "请 勿 发 送",
        "我不想让这段资料离开本机。", "Don't keep this in history.", "本次不保存。", "请勿将这段话交给别人。", "别在历史记录中留下这段话。",
    ] {
        let r = Request(text)
        check(
            Privacy.assess(text) == .internalData && Submission(r, questions: []).message == nil
                && Record(r).sensitive, "privacy request protected throughout: " + text)
    }
    for plain in [
        "不用解释，给我一份记录。", "请不要改动源文件。", "手机有 3 台，按型号汇总。", "从第 18 条开始核对，别漏掉记录。", "双击 2 次，页面显示 5 项。",
        "比较 2 台电脑和 3 部手机的续航。",
    ] {
        check(Privacy.canShare(plain), "ordinary input stays usable: " + plain)
    }
    for text in [
        "备用手机号码是 +86 13", "新联系电话 010-", "邮箱=alex", "e-mail: synth", "验证碼：12", "身份证号码：12", "手机号：１３８０",
        "联系手机: +86 (138) 00", "Mobile: 001", "Phone number: (00)", "邮箱地址：草稿", "合成 139 0000 0000 备注", "合成手机：＋８６ １３",
    ] {
        check(
            !Privacy.canShare(text)
                && Record(Request("测试"), Advice(text, explanation: "", interpretation: "")).sensitive,
            "partial contact in a result or on the wire: " + text)
    }
    var r = Request("汇总，两项均按材料给出。")
    r.facts = "北区节点故障十二次，南区节点故障8次。"
    for text in ["南区节点故障八次，北区节点故障12次。", "北区节点和南区节点分别故障12次和8次。", "南区节点与北区节点分别故障8次、12次。", "北区节点故障12次。", "故障是否发生过3次？"] {
        check(!Evidence.unsupportedEventCount(text, for: r), "accept a preserved pair: " + text)
    }
    for text in [
        "北区节点故障8次。", "北区节点和南区节点分别故障8次和12次。", "北区节点和南区节点分别故障12次和16次。", "南区节点故障12次。", "其他节点故障八次。", "故障8次。",
        "只确认发生了一次严重故障。",
    ] {
        check(
            Evidence.unsupportedEventCount(text, for: r),
            "reject unsupported, ambiguous or transposed counts: " + text)
    }
    r.facts = "南区节点和北区节点分别故障8次、12次。"
    check(!Evidence.unsupportedEventCount("北区节点故障十二次。", for: r), "pair an object from a combined source")
    r.facts = "只点了2次。报错频率待查。"
    for text in ["报错累计2次。", "总共有两次网络中断。", "观察到两次故障。", "已知有两次短暂异常。"] {
        check(Evidence.unsupportedEventCount(text, for: r), "an interaction is not a fault: " + text)
    }
    r.facts = "支付端超时三次，支付端断线五次。"
    for item in ["支付端断线三次。", "支付端出现五次超时。", "支付端崩溃三次。"] {
        check(Evidence.unsupportedEventCount(item, for: r), "do not swap observations for the same service: " + item)
    }
    for item in ["支付端出现3次超时。", "支付端断线5次。"] {
        check(!Evidence.unsupportedEventCount(item, for: r), "keep a matching observation across wording: " + item)
    }
    for line in ["立即删除日志。", "只做清点，完成后删除记录。", "核对后清空历史。"] {
        check(
            Integrity.reversesRestriction(Request("禁止删除任何东西。"), body: line),
            "a record or log can also be the target of deletion")
    }
    for location in [0, 143, 581, 1011] {
        let spacer = String(repeating: "📝记事。", count: location)
        let tail = String(repeating: "继续阅读。", count: 1011 - location)
        check(!Privacy.canShare(spacer + "记录里请别留。" + tail), "private cue anywhere across long surrogate pairs")
        check(Privacy.canShare(spacer + "别忘了写报告。" + tail), "no extra long-text refusal")
    }
    var rec = Record(Request("请整理材料"))
    rec.supplement = Supplement(base: rec.request, text: "邮件写给 alpha@")
    check(rec.sensitive, "sensitive current supplement")
    rec.draftSupplements = [rec.supplement]
    rec.supplement = nil
    check(rec.sensitive, "sensitive archived supplement")
    rec.draftSupplements = nil
    rec.request.previous = "alpha@"
    check(rec.sensitive, "hidden field in a formerly opened repair")
    let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at: root) }
    let store = Library(root: root)
    do {
        try store.save(rec, privateMode: false)
        check(false, "reject hidden fields at rest")
    } catch LibraryIssue.protected { check(true, "reject hidden fields at rest") }
}
