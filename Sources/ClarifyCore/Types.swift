import Foundation

public protocol Choice: Sendable, RawRepresentable, CaseIterable, Identifiable, Codable, Hashable
where RawValue == String {}
extension Choice { public var id: String { rawValue } }

public enum Depth: String, Choice {
    case fast = "极速"
    case smart = "智能"
    case deep = "深度"
    case grill = "Grill Me"
    public var summary: String {
        switch self {
        case .fast: return "无需访谈，保留原意"
        case .smart: return "只问会改变结果的事"
        case .deep: return "分轮核对目标和证据"
        case .grill: return "追问取舍，确认后出稿"
        }
    }
}
public enum Scenario: String, Choice {
    case automatic = "自动识别"
    case software = "软件开发"
    case science = "专业研究"
    case innovation = "创新决策"
    case office = "办公汇报"
    case handoff = "协作交接"
    case life = "生活创意"
    public var icon: String {
        switch self {
        case .automatic: return "scope"
        case .software: return "chevron.left.forwardslash.chevron.right"
        case .science: return "magnifyingglass"
        case .innovation: return "lightbulb"
        case .office: return "doc.text"
        case .handoff: return "arrow.triangle.branch"
        case .life: return "sparkles"
        }
    }
}
public enum Output: String, Choice {
    case general = "普通"
    case agent = "Agent 执行"
    case transfer = "交接"
    case stages = "分阶段"
}
public enum Voice: String, Choice {
    case natural = "自然"
    case professional = "专业严谨"
    case concise = "极简"
    case engineering = "工程指令"
}
public enum OutputLanguage: String, Choice {
    case chinese = "中文"
    case english = "English"
    case both = "中英对照"
}
public enum Target: String, Choice {
    case any = "通用"
    case codex = "Codex"
    case chatgpt = "ChatGPT"
    case claude = "Claude"
    case gemini = "Gemini"
    case deepseek = "DeepSeek"
    case qoder = "QoderWork"
}
public enum Kind: String, Choice {
    case compose = "新需求"
    case repair = "纠偏"
}

public struct Request: Sendable, Equatable, Codable {
    public var kind: Kind = .compose
    public var input = ""
    public var previous = ""
    public var correction = ""
    public var facts = ""
    public var depth: Depth = .smart
    public var output: Output = .general
    public var scenario: Scenario = .automatic
    public var voice: Voice = .natural
    public var target: Target = .any
    public var language: OutputLanguage = .chinese
    public var decisions: [String: String] = [:]
    public var skipped = Set<String>()
    public var guidance = ""
    public init(_ input: String = "") { self.input = input }
    public var content: String {
        ([input, facts] + (kind == .repair ? [previous, correction] : [])
            + decisions.sorted(by: { $0.key < $1.key }).map(\.value) + [guidance])
            .filter { !$0.isEmpty }.joined(separator: "\n")
    }
    public var valid: Bool {
        !input.trim.isEmpty && (kind == .compose || (!correction.trim.isEmpty && !previous.trim.isEmpty))
    }
    public var issue: String? {
        if !valid { return kind == .compose ? "先写下想做的事。" : "请补齐原需求、上次结果和希望修正的地方。" }
        if content.count > 16000 { return "这段材料较长。请先截取与本轮有关的 16,000 字以内内容。" }
        return nil
    }
    public var title: String {
        String(input.trim.split(whereSeparator: \.isNewline).first.map(String.init)?.prefix(48) ?? "")
    }
    public var activeScenario: Scenario { scenario == .automatic ? Rules.classify(input + "\n" + facts) : scenario }
}
extension String {
    public var trim: String { trimmingCharacters(in: .whitespacesAndNewlines) }
    public func hasAny(_ terms: [String]) -> Bool {
        if utf8.count < 360 { return terms.contains { localizedCaseInsensitiveContains($0) } }
        let data = Data(lowercased().utf8)
        return terms.contains { data.range(of: Data($0.lowercased().utf8)) != nil }
    }
    public func matches(_ pattern: String) -> Bool {
        range(of: pattern, options: [.caseInsensitive, .regularExpression]) != nil
    }
}
public struct Question: Sendable, Identifiable, Equatable, Codable {
    public let id: String
    public let text: String
    public let options: [String]
    public let reason: String
    public let prerequisite: String?
    public init(
        _ id: String, _ text: String, _ options: [String], _ reason: String, after prerequisite: String? = nil
    ) {
        self.id = id
        self.text = text
        self.options = options
        self.reason = reason
        self.prerequisite = prerequisite
    }
}
public struct Usage: Sendable, Codable, Equatable {
    public let input: Int
    public let output: Int
    public init(_ input: Int, _ output: Int) {
        self.input = input
        self.output = output
    }
}
public struct Advice: Sendable, Codable, Equatable {
    public var body: String
    public var explanation: String
    public var interpretation: String
    public var notes: [String]
    public var model: String?
    public var usage: Usage?
    public var questions: [Question] = []
    public init(
        _ body: String, explanation: String, interpretation: String, notes: [String] = [], model: String? = nil,
        questions: [Question] = []
    ) {
        self.body = body
        self.explanation = explanation
        self.interpretation = interpretation
        self.notes = notes
        self.model = model
        self.questions = questions
    }
}
/// A version never carries a different source document. Store only settings and the
/// choices that accompanied the body, so a restore never mixes old and new decisions.
public struct DraftContext: Codable, Equatable {
    public let output: Output, depth: Depth, voice: Voice, target: Target, language: OutputLanguage
    public let decisions: [String: String], skipped: Set<String>
    public var questions: [Question]?
    public init(_ r: Request) {
        output = r.output
        depth = r.depth
        voice = r.voice
        target = r.target
        language = r.language
        decisions = r.decisions
        skipped = r.skipped
    }
    public func applying(to r: Request) -> Request {
        var next = r
        next.output = output
        next.depth = depth
        next.voice = voice
        next.target = target
        next.language = language
        next.decisions = decisions
        next.skipped = skipped
        return next
    }
    public var sensitive: Bool {
        var fields = Array(decisions.keys) + Array(decisions.values) + Array(skipped)
        if let questions {
            fields += questions.flatMap { [$0.id, $0.text, $0.prerequisite ?? "", $0.reason] + $0.options }
        }
        return fields.contains { Privacy.assess($0) != .normal || Privacy.unfinishedPrivateField($0) }
    }
}
public struct Supplement: Codable, Equatable {
    public let base: DraftContext
    public let text: String
    public init(base: Request, text: String) {
        self.base = DraftContext(base)
        self.text = text
    }
}
public struct Record: Identifiable, Codable, Equatable {
    public var id = UUID()
    public var modified = Date()
    public var request: Request
    public var result: Advice?
    /// The last finished draft may belong to earlier choices during a pending revision.
    public var generatedFor: Request?
    public var draftContexts: [DraftContext?]?
    public var draftSupplements: [Supplement?]?
    public var supplement: Supplement?
    public var starred = false
    public var drafts: [String] = []
    public init(_ r: Request, _ a: Advice? = nil) {
        request = r
        result = a
    }
    public var sensitive: Bool { currentSensitive || versionsSensitive }
    public var versionsSensitive: Bool {
        if draftContexts?.contains(where: { $0?.sensitive == true }) == true { return true }
        if draftSupplements?.compactMap({ $0 })
            .contains(where: { $0.base.sensitive || Privacy.assess($0.text) != .normal }) == true
        {
            return true
        }
        var seen = Set<String>()
        return drafts.contains {
            !$0.isEmpty && seen.insert($0).inserted
                && (Privacy.assess($0) != .normal || Privacy.unfinishedPrivateField($0))
        }
    }
    public var currentSensitive: Bool {
        if supplement?.base.sensitive == true { return true }
        var texts = [request.content, request.previous, request.correction]
        if let supplement { texts.append(supplement.text) }
        if let old = generatedFor {
            texts += [old.content, old.previous, old.correction] + Array(old.skipped) + Array(old.decisions.keys)
        }
        texts += Array(request.skipped) + Array(request.decisions.keys)
        if let a = result {
            if Privacy.unfinishedPrivateField(a.body) { return true }
            texts +=
                [a.body, a.interpretation, a.explanation] + a.notes
                + a.questions.flatMap { [$0.text, $0.reason, $0.id, $0.prerequisite ?? ""] + $0.options }
        }
        var seen = Set<String>()
        return texts.contains { !$0.isEmpty && seen.insert($0).inserted && Privacy.assess($0) != .normal }
    }
}
public enum Privacy: String {
    case normal, internalData, credential
    // Pattern definitions are static. A regex on a long Swift String may otherwise cross
    // the NSString bridge for every candidate word boundary, especially in Chinese text.
    private static let credentials = try! NSRegularExpression(
        pattern:
            #"(?i)(?:api[_-]?(?:key|token)|\btoken|password|passwd|client[_-]?secret|access[_-]?token|refresh[_-]?token|private[_-]?key|authorization|口令|密码|秘钥|密钥|验证码)["']?\s*[:：=]\s*["']?[^,\s"'}]+|(?:^|\s)(?:AKIA|ASIA)[A-Z0-9]{16}\b"#,
        options: .caseInsensitive)
    private static let secrets = try! NSRegularExpression(
        pattern:
            #"(?:-----BEGIN (?:[A-Z]+ )?PRIVATE KEY|(?:sk|ghp|gho|xox[baprs]|github_pat)[_-][a-z0-9_-]{10,}|(?:password|secret|access[_ -]?token|api[_ -]?key|authorization|口令|密码|密钥|验证码)\s*(?:[：:=]|为|是)\s*\S+|bearer\s+\S{8,}|https?://[^/\s:]+:[^/\s]+@)"#,
        options: .caseInsensitive)
    private static let restrictions = try! NSRegularExpression(
        pattern:
            #"(?:请勿|不要|不准|不许|不允许|禁止|严禁|不能|不可|不得|不必|切勿|勿|别|不)\s*(?:再|自动|将本次内容|把内容|向外|对外|传到|发送到|提交给)?\s*(?:上传|联网|上网|外传|外发|传给模型|传给大模型|发给模型|发到云端|发送到云端|保存到历史|保存历史|留记录|存入历史|记录历史|留存|留痕|保存|写入历史)|(?:仅限|只在|仅在|限于|只限)(?:本地|本机|离线)|(?:本地|本机|离线)处理|不出本地|无痕(?:模式|处理)|do not (?:upload|save|retain|send to the cloud)|local only"#,
        options: .caseInsensitive)
    private static let noTransfer = try! NSRegularExpression(
        pattern:
            #"(?:不得|严禁|禁止|不能|避免|不准|不要|不可|不许|不同意|不允许|切勿|不希望|不应|无需|请勿|不对外|勿|别|不要再|不必|拒绝|不再|别再|不向|不传)[^。；，,;！!？?\n]{0,28}(?:上[传云]|外[发传]|发往|联网|上网|传到|传给|同步到|传至|发至|提供给|交给|(?:发|传|送|提交|提供|同步|交|交由)[^。；，,;！!？?\n]{0,10}(?:模型|第三方|云|外部|平台|ai\b|服务器|网络)|(?:记|存|写|留|保存|加入|进|添加)[^。；，,;！!？?\n]{0,8}(?:历史|记录|磁盘|硬盘|日志|档案|记忆)|落盘|留存|留痕|保存)|(?:不要|别|不|免)(?:记|存|写|留)(?:到|入|进)?(?:本地)?(?:历史|记录|日志)|(?:do not|don't|never|must not|no)\s+(?:[a-z-]+\s+){0,3}(?:send|upload|store|log|retain|transmit|share|save|forward|sync|record)\b"#,
        options: .caseInsensitive)
    private static let localTerms = try! NSRegularExpression(
        pattern: [
            "保密", "客户名单", "内部资料", "公司内部", "不得外传", "内部文件", "不外传", "仅限内部", "底价", "商业机密", "内部配方", "未公开配方", "身份证", "内部报价",
            "真实配方", "病历", "confidential", "/Users/", "仅本机", "只在本机", "不要外传", "不许外传", "不可外传", "商业秘密", "个人资料", "私人信息",
            "内部数据", "涉密", "隐私", "不要上传", "禁止上传", "不要联网", "不出本机", "不发云端",
        ]
        .map(NSRegularExpression.escapedPattern(for:)).joined(separator: "|"),
        options: .caseInsensitive)
    private static let numbered = try! NSRegularExpression(
        pattern: #"(?:\b\d{17}[\dx]\b|(?<!\d)1[3-9]\d{9}(?!\d)|(?:\b10\.|192\.168\.)\d+\.\d+)"#,
        options: .caseInsensitive)
    // Existence only. The last character before @ is enough for the original unanchored test.
    private static let email = try! NSRegularExpression(
        pattern: #"[\w.+-]@[\w.-]+\.\w{2,}"#, options: .caseInsensitive)
    private static let partialEmail = try! NSRegularExpression(pattern: #"[\w.+-]@[\w.-]*(?=$|[^\w.-])"#)
    private static let partialSecret = try! NSRegularExpression(
        pattern:
            #"(?:手机|联系电话|电话|身份证号|验证[码碼])\s*[：:=]?\s*[\d -]{2,}(?=$|[^\d -])|(?:api[_-]?(?:key|token)|\btoken|password|passwd|client[_-]?secret|access[_-]?token|refresh[_-]?token|private[_-]?key|authorization|口令|密码|密钥|验证码)["']?\s*[:：=]\s*["']?\s*(?=$|[\n，。；、,;])"#,
        options: [.caseInsensitive, .anchorsMatchLines])
    /// Stop retaining edits as soon as an address, phone or credential assignment is underway.
    public static func unfinishedPrivateField(_ text: String) -> Bool {
        guard !text.isEmpty else { return false }
        let hasAt = text.utf8.contains(64)
        guard
            hasAt || text.utf8.contains(58) || text.utf8.contains(61)
                || (text.utf8.contains(239) && text.contains("："))
                || text.rangeOfCharacter(from: .decimalDigits) != nil
        else { return false }
        let n = text.utf16.count
        let source = n < 384 ? text : NSString(characters: Array(text.utf16), length: n) as String
        let range = NSRange(location: 0, length: n)
        if hasAt && partialEmail.firstMatch(in: source, range: range) != nil { return true }
        return partialSecret.firstMatch(in: source, range: range) != nil
    }
    /// Stronger than the typing-time check. No unfinished private fields cross this boundary.
    public static func canShare(_ text: String) -> Bool {
        assess(text) == .normal && !unfinishedPrivateField(text)
    }
    public static func assess(_ s: String) -> Self {
        guard !s.isEmpty else { return .normal }
        let len = s.utf16.count
        let text = len < 384 ? s : NSString(characters: Array(s.utf16), length: len) as String
        let bounds = NSRange(location: 0, length: len)
        func hit(_ re: NSRegularExpression) -> Bool { re.firstMatch(in: text, range: bounds) != nil }
        if hit(credentials) || hit(secrets) { return .credential }
        if hit(restrictions) || hit(localTerms) || hit(noTransfer) { return .internalData }
        if s.utf8.contains(64) && hit(email) { return .internalData }
        if s.rangeOfCharacter(from: .decimalDigits) != nil && hit(numbered) { return .internalData }
        return .normal
    }
    public var message: String {
        switch self {
        case .normal: return ""
        case .internalData: return "材料可能敏感或要求本地处理。本次不外发、不写新历史，已有记录不变。"
        case .credential: return "疑似包含密钥或口令。请移除后再继续，不留历史。"
        }
    }
}
