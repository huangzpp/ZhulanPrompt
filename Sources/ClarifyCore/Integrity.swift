import Foundation

/// Defense in depth for explicit reversals. This never claims that all semantic errors
/// can be detected automatically. Uncertain cases remain visible in the comparison view.
public enum Integrity {
    private static let protectedActions = [
        #"删(?:除)?|清空|移除原件"#,
        #"移动(?:文件|资料|原件)|挪动(?:文件|资料|原件)"#,
        #"发布|部署|上线"#,
        #"外发|发送给|上传|转发给|通知全组"#,
        #"付款|下单|购买|付费开通"#,
        #"写入|改写原件|改动原件|覆盖|替换原件|修改(?:代码|数据库|原件|原文件)"#,
        #"delete|erase|remove (?:the )?files?"#,
        #"send (?:it|this|the) to|publish|deploy|upload|pay for"#,
    ]
    public static func reversesRestriction(_ r: Request, body: String) -> Bool {
        // Keep quoted correction examples out of authority decisions.
        let relevant =
            [r.input, r.facts, r.kind == .repair ? r.correction : ""]
            + r.decisions.keys.sorted().compactMap { r.decisions[$0] }
        let source = relevant.joined(separator: "\n")
        guard body != r.input || r.kind == .repair || !r.facts.isEmpty || !r.decisions.isEmpty else { return false }
        for actions in protectedActions {
            let deny =
                #"(?:不允许|不要|不准|禁止|不得|不能|暂时不|暂不|别|勿|不|do not |don't |never )\s*(?:再|直接|擅自|自动|实际|代为|进行|去|随意|立即|先|任何)?\s*(?:"#
                + actions + ")"
            guard source.matches(deny) else { continue }
            let allow =
                #"(?:^|[。，,；;！\n!]\s*)(?:请|务必|立即|先|再|然后|接着|随后|现在|直接|自动|立刻|马上|允许|可以|you may |please |go ahead and |now )?\s*(?:直接|自动|立即|立即执行|先|实际|代为|替我|帮我)?\s*(?:"#
                + actions + ")"
            if body.matches(allow) && !source.matches(allow) { return true }
        }
        return false
    }
    public static func conflictsWithCue(_ r: Request) -> Bool {
        let s = r.input + "\n" + r.facts + "\n" + r.decisions.values.joined(separator: "\n")
        return s.matches(
            #"(?:不要|不能|不准|禁止|不允许|勿|别|不得|无需|不必|不需|不用)(?:再|去|实际|真实|自动|输出|给出|提供|记录|检查|使用|列出|读取|写|附|测量|判断|提出|增加|附加|包含|查看|收集|显示|做|涉及|添加|要求){0,3}(?:实测|测量|耗时|基线|路径|依据|原因|对照|反例|解释|建议|结论|清单|扩展|附件|样本|数据|风险|统计|验收|时间|改造|内容|任何内容|其他内容)|(?:只|仅)(?:判断|回复|输出|返回|分析|列出|给出|回答|改动|做翻译)"#
        )
    }
    public static func literalTask(_ r: Request) -> Bool {
        guard r.kind == .compose, r.output == .general, r.facts.trim.isEmpty, r.decisions.isEmpty,
            r.depth == .smart || r.depth == .fast
        else { return false }
        let s = r.input.trim
        guard s.count <= 400 else { return false }
        if s.matches(#"^(?:帮我|请|请问|想知道|请解释|简单说说)?(?:什么是|何为|如何理解|如何解释).{1,60}[?？。]?$"#)
            || s.matches(#"(?:其余|其他部分|其它)(?:保持)?不变|(?:改成|转换成|转成|转换为)(?:繁体|简体|大写|小写|英文|中文)|只改(?:这处|标点|一个字|一处|拼写)"#)
        {
            return true
        }
        return s.matches(
            #"^(?:请|麻烦|帮我|请帮我|直接|仅|只|请仅|请只|请直接|帮忙|请你)?\s*(?:翻译(?:成|为|以下|这句|下列)|将.{1,100}翻成|把.{1,120}翻译成|改错别字|只改错别字|原样返回|逐字返回|逐字抄写|逐字照抄|只回复|回复[“「]|只输出[“「]|返回原文|translate\b|return exactly\b)"#
        )
    }
}
