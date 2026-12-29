import Foundation

/// Review aids only. No extra request and no inferred instruction enters the copied text.
public enum ReviewGuide {
    public static func prompts(_ r: Request) -> [String] {
        guard r.kind == .compose, !Integrity.literalTask(r) else { return [] }
        let s = r.input + "\n" + r.facts
        var points = [String]()
        if s.hasAny(["重试", "重发", "重提", "再次提交", "重复提交", "再次导入", "重新发送", "重复写入", "重复扣款", "等待超时", "请求超时"])
            && s.hasAny(["写入", "提交", "请求", "导入", "回执", "扣款", "发出", "超时"])
        {
            points.append("复现时记下版本和操作入口。先查操作前已有的记录，再分别核对首次请求是否生效、重试是否又写入。界面超时不能证明操作失败。")
        }
        if s.hasAny(["通过", "合格", "入围", "达标", "及格", "验收", "淘汰", "判定", "晋级"])
            && s.matches(#"(?:每|各|单个|逐个|每个|至少|最多|方可|才算|必须|本轮|任一|任意)"#)
        {
            points.append("短结论也要让人能照着判断。单件怎样算合格、整体按什么规则决定，适用时都要写明。")
        }
        if s.hasAny(["占比", "百分比", "比例", "增长率", "完成率", "通过率", "领取率", "转化率", "同比", "环比", "怎么算", "下降了", "上升了"])
            && s.matches(#"[0-9０-９]"#)
        {
            points.append("先用已给数字回答，分清总量和比例。若口径存在歧义，说明假设并给出能算的结果。确实缺数字时再问。")
        }
        if !s.hasAny(["不喜欢", "不偏好", "没有偏好", "不太喜欢", "谈不上喜欢", "不怎么喜欢"]),
            s.hasAny(["偏爱", "更希望", "喜欢", "最希望", "我倾向", "最想保留", "偏好"])
        {
            points.append("核对明说的喜好是否落在具体选择上。没说必须时，保留为偏好。")
        }
        return Array(points.prefix(3))
    }

    /// Preserve the exact source, with material and confirmed decisions attached separately.
    /// When there are no additions the original bytes and whitespace stay untouched.
    public static func original(_ r: Request, questions: [Question]) -> Advice {
        var parts = [r.input]
        if !r.facts.trim.isEmpty { parts.append("本次材料（仅作参考）\n" + r.facts) }
        if !r.decisions.isEmpty {
            let choices = r.decisions.keys.sorted()
                .compactMap { key -> String? in
                    guard let value = r.decisions[key] else { return nil }
                    guard let q = questions.first(where: { $0.id == key }) else { return "- " + value }
                    return "- " + q.text + "\n  " + value
                }
            parts.append("本次已确认\n" + choices.joined(separator: "\n"))
        }
        var notes = [String]()
        if !r.skipped.isEmpty || !Rules.pending(r, in: questions).isEmpty {
            parts.append("仍未确认的事项不代为决定。")
            notes.append("只附上已确认的选择，未采用建议答案。")
        }
        if r.language != .chinese { notes.append("沿用原话会保留原语言。") }
        return Advice(
            parts.joined(separator: "\n\n"),
            explanation: parts.count == 1 ? "沿用原话，上一版仍可从时钟图标找回。" : "只保留原话、已有材料和本次决定。可以切回上一版。",
            interpretation: r.input, notes: notes, questions: questions)
    }
}
