import Foundation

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
            #"(?:不得|严禁|禁止|不能|避免|不准|不要|不可|不许|不同意|不允许|切勿|不希望|不应|无需|请勿|不对外|勿|别|不要再|不必|拒绝|不再|别再|不向|不传)[^。；，,;！!？?\n]{0,28}(?:上[传云]|外[发传]|发往|联网|上网|传到|传给|同步到|传至|发至|提供给|交给|(?:发|传|送|提交|提供|同步|交|交由)[^。；，,;！!？?\n]{0,10}(?:模型|第三方|云|外部|平台|ai\b|服务器|网络)|(?:记|存|写|留|保存|加入|进|添加)[^。；，,;！!？?\n]{0,8}(?:历史|记录|磁盘|硬盘|日志|档案|记忆)|落盘|留存|留痕|保存)|(?:不要|别|不|免)(?:记|存|写|留)(?:到|入|进)?(?:本地)?(?:历史|记录|日志)|(?:do not|don['’]t|never|must not|no)\s+(?:[\w-]+\s+){0,4}(?:send|upload|store|log|retain|transmit|share|save|forward|sync|record|keep)\b"#,
        options: .caseInsensitive)
    // Match the instruction in either word order. Restrict the match to the same
    // clause so a writing request such as "不用解释，给我一份记录" remains editable.
    private static let handlingIntent: NSRegularExpression = {
        let negative =
            #"(?:不用|不要|不想|不应|不准|不可以|不许|不要再|请勿|不能|不得|不可|不希望|不同意|不同意再|不允许|禁止|严禁|切勿|避免|无需|拒绝|不必|甭|莫|勿|别|不再|绝不|不愿意|不(?=存|发|传|留|写|记|对外|向外))"#
        let scope = #"(?:历史(?:记录)?|记录里|日志|本地文件|档案|记忆库?|硬盘|磁盘|聊天记录|云(?:端|上)|外网|网络|外面|外部|服务器|平台|模型|第三方|其他(?:人|应用)|别人)"#
        let handling =
            #"(?:发(?:送|出|给|到|往|出去|上|向|走|过去)|外发|转发|外传|公开|分享给|泄露|传(?:输|到|出|送|给|走|播|上)|上传|联网|同步|上云|保存|留存|留底|保留副本|留档|存(?:下|入|到|档|盘|储|放|在|进)|保存|落盘|留痕|归档|写入(?:磁盘|记忆|文件|历史)|记录(?:下来|在|到|进|入)|记(?:住|下|入|到|进)|缓存|备份到云|离开(?:本机|本地|电脑|这台|当前)|留下(?:底稿|任何|记录|副本|痕迹)|留下来)"#
        let gap = #"[^。；，,;！!？?\n]{0,40}"#
        let local =
            #"(?:只|仅|限)(?:能|允许|要|留|许|需|可以|用|保留|在|放在){0,3}(?:本地|本机|本次|离线|这台(?:机器|电脑)|当前设备)(?:处理|使用|可见|保存|保留|运行|对话|会话|内|看|上|$)|阅后即焚|阅后即删|不要外流|别让.{0,8}(?:别人看|别人知道|离开本机|离开电脑)"#
        let verb = #"(?:发|传|寄|存|留|放|写|记|交|上|送|进|给|看|共享|同步|连接|使用|调用)"#
        return try! NSRegularExpression(
            pattern: [
                negative + gap + "(?:" + handling + "|" + verb + #"[^。；，,;！!？?\n]{0,10}"# + scope + "|" + scope
                    + #".{0,8}(?:留|存|记|写))"#,
                scope + gap + negative + #"(?:再|往外|给我|把它|被|给人|给别人|向外|去|自动|做|有|继续){0,3}"# + verb,
                #"(?:请勿|不要|别|不得|勿|禁止|不许|不准|严禁|甭)(?:再|自动|把它|往外|给我|帮我|向外){0,3}(?:发|传|存|留|记|保存|外泄)(?=$|[了下啊哦吧，。；、,;！!\s])"#,
                local,
            ]
            .joined(separator: "|"))
    }()
    // Each Chinese alternative above includes a negation or a local-only marker.
    // The longest clause has at most 40 intervening characters (80 UTF-16 units),
    // another 10 for a destination, and short particles. Widen both ways to cover
    // the reversed word order. Keep real anchors and adjacent characters visible.
    private static let handlingCue = try! NSRegularExpression(pattern: #"[不禁勿避无拒甭莫别只仅限阅]"#)
    private static func handlingRestriction(_ text: String, range: NSRange) -> Bool {
        if range.length <= 512 { return handlingIntent.firstMatch(in: text, range: range) != nil }
        var window: NSRange?
        func found(_ interval: NSRange) -> Bool {
            handlingIntent.firstMatch(
                in: text, options: [.withoutAnchoringBounds, .withTransparentBounds], range: interval) != nil
        }
        var match = false
        handlingCue.enumerateMatches(in: text, range: range) { result, _, stop in
            guard let hit = result?.range else { return }
            let next = NSIntersectionRange(NSRange(location: max(hit.location - 160, 0), length: 321), range)
            if let last = window {
                if next.location <= NSMaxRange(last) {
                    window = NSUnionRange(last, next)
                    return
                }
                if found(last) {
                    match = true
                    stop.pointee = true
                    return
                }
            }
            window = next
        }
        return match || window.map(found) == true
    }
    private static let localTerms = try! NSRegularExpression(
        pattern: [
            "保密", "客户名单", "内部资料", "公司内部", "不得外传", "内部文件", "不外传", "仅限内部", "底价", "商业机密", "内部配方", "未公开配方", "身份证", "内部报价",
            "真实配方", "病历", "confidential", "/Users/", "仅本机", "只在本机", "不要外传", "不许外传", "不可外传", "商业秘密", "个人资料", "私人信息",
            "内部数据", "涉密", "隐私", "不要上传", "禁止上传", "不要联网", "不出本机", "不发云端",
        ]
        .map(NSRegularExpression.escapedPattern(for:)).joined(separator: "|"),
        options: .caseInsensitive)
    private static let numbered = try! NSRegularExpression(
        pattern: #"(?:\b\d{17}[\dx]\b|(?<!\d)[1１][3-9３-９](?:[ \-‐‑–—]?\d){9}(?!\d)|(?:\b10\.|192\.168\.)\d+\.\d+)"#,
        options: .caseInsensitive)
    // Existence only. The last character before @ is enough for the original unanchored test.
    private static let email = try! NSRegularExpression(
        pattern: #"[\w.+-]@[\w.-]+\.\w{2,}"#, options: .caseInsensitive)
    // Labels are matched independently of word endings ("电话", "手机号码",
    // "备用联系电话"). Numbers may be pasted with spaces or country prefixes.
    private static let partialContact = try! NSRegularExpression(
        pattern:
            #"(?:(?:手机|座机|联系(?:电话|人|方式|号码)|电话|证件|身份证|护照|银行卡|信用卡|社保卡|验证[码碼]|手机短信|移动电话)(?:联系|手机|座机|电话|号|码|编号|尾号|前缀|是|为|改为|开头|如下){0,5}|(?:tel(?:ephone)?|phone|mobile|cell)\b(?:[ \t]+(?:phone|number|no\.?)){0,2})[\s+＋(（:：=“"'\-]*\d|(?:邮箱|电子邮件|e-?mail\b)(?:地址|账号|帐号|是|为)?\s*[:：=]\s*[\w.+-]+|(?<!\d)[1１][3-9３-９](?:[ \-]?\d){5,9}(?=$|[\s，。；、,;！!])"#,
        options: .caseInsensitive)
    private static let partialEmail = try! NSRegularExpression(pattern: #"[\w.+-]@[\w.-]*(?=$|[^\w.-])"#)
    private static let partialSecret = try! NSRegularExpression(
        pattern:
            #"(?:手机|联系电话|电话|身份证号|验证[码碼])\s*[：:=]?\s*[\d -]{2,}(?=$|[^\d -])|(?:api[_-]?(?:key|token)|\btoken|password|passwd|client[_-]?secret|access[_-]?token|refresh[_-]?token|private[_-]?key|authorization|口令|密码|密钥|验证码)["']?\s*[:：=]\s*["']?\s*(?=$|[\n，。；、,;])"#,
        options: [.caseInsensitive, .anchorsMatchLines])
    private static let hasSpacing = try! NSRegularExpression(pattern: #"[\p{Zs}\t\u200b-\u200d\ufeff\u2060]"#)
    private static let spacing = try! NSRegularExpression(
        pattern: #"(?:[\u200b-\u200d\ufeff\u2060]+|(?<=\p{Han})[\p{Zs}\t]+(?=\p{Han}))"#)
    private static func forScanning(_ input: String) -> String {
        let n = input.utf16.count
        let text = n < 384 ? input : NSString(characters: Array(input.utf16), length: n) as String
        let bounds = NSRange(location: 0, length: n)
        guard hasSpacing.firstMatch(in: text, range: bounds) != nil,
            spacing.firstMatch(in: text, range: bounds) != nil
        else { return text }
        return spacing.stringByReplacingMatches(in: text, range: bounds, withTemplate: "")
    }
    /// Stop retaining edits as soon as an address, phone or credential assignment is underway.
    public static func unfinishedPrivateField(_ text: String) -> Bool {
        guard !text.isEmpty else { return false }
        let hasAt = text.utf8.contains(64)
        guard
            hasAt || text.utf8.contains(58) || text.utf8.contains(61)
                || (text.utf8.contains(239) && text.contains("："))
                || text.rangeOfCharacter(from: .decimalDigits) != nil
        else { return false }
        let source = forScanning(text)
        let range = NSRange(location: 0, length: source.utf16.count)
        if hasAt && partialEmail.firstMatch(in: source, range: range) != nil { return true }
        return partialContact.firstMatch(in: source, range: range) != nil
            || partialSecret.firstMatch(in: source, range: range) != nil
    }
    /// Stronger than the typing-time check. No unfinished private fields cross this boundary.
    public static func canShare(_ text: String) -> Bool {
        assess(text) == .normal && !unfinishedPrivateField(text)
    }
    public static func assess(_ s: String) -> Self {
        guard !s.isEmpty else { return .normal }
        let text = forScanning(s)
        let bounds = NSRange(location: 0, length: text.utf16.count)
        func hit(_ re: NSRegularExpression) -> Bool { re.firstMatch(in: text, range: bounds) != nil }
        if hit(credentials) || hit(secrets) { return .credential }
        if hit(restrictions) || hit(localTerms) || hit(noTransfer) || handlingRestriction(text, range: bounds) {
            return .internalData
        }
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
