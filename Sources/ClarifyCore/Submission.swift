import Foundation

/// The same projection is used by the review sheet and the transport.
public struct Submission {
    public let request: Request
    public let custom: [Question]
    public init(
        _ source: Request, questions: [Question], material: Bool = true, preference: Bool = true,
        decisions: Bool = true
    ) {
        var r = source
        if !material { r.facts = "" }
        if !preference { r.guidance = "" }
        if !decisions {
            r.decisions = [:]
            r.skipped = []
        }
        request = r
        custom = decisions ? questions.filter { $0.id.hasPrefix("ai.") } : []
    }
    public var message: String? { try? ModelWriter.prepare(request, custom: custom) }
    public var preview: String {
        let r = request
        var rows = ["原话\n" + r.input.trim]
        if r.kind == .repair { rows += ["上一版\n" + r.previous.trim, "本次纠正\n" + r.correction.trim] }
        if !r.facts.trim.isEmpty { rows.append("补充材料\n" + r.facts.trim) }
        if !r.decisions.isEmpty || !r.skipped.isEmpty {
            let all = Rules.questions(r) + custom
            var lines = [String]()
            for (id, value) in r.decisions.sorted(by: { $0.key < $1.key }) {
                if let q = all.first(where: { $0.id == id })?.text { lines.append(q) }
                lines.append("· " + value)
            }
            lines += all.filter { r.skipped.contains($0.id) }.map { "跳过 · " + $0.text }
            if !lines.isEmpty { rows.append("选择记录\n" + lines.joined(separator: "\n")) }
        }
        if !r.guidance.trim.isEmpty { rows.append("表达偏好\n" + r.guidance.trim) }
        rows.append(
            "本次设置\n"
                + [
                    r.activeScenario.rawValue, r.depth.rawValue, r.output.rawValue, r.target.rawValue,
                    r.voice.rawValue, r.language.rawValue,
                ]
                .joined(separator: " · "))
        return rows.joined(separator: "\n\n")
    }
}
