import Foundation

public enum Appearance: String, Choice {
    case auto = "跟随系统"
    case light = "浅色"
    case dark = "深色"
}
public struct Preferences: Codable, Equatable {
    public var voice: Voice = .natural
    public var language: OutputLanguage = .chinese
    public var target: Target = .any
    public var depth: Depth = .smart
    public var appearance: Appearance = .auto
    public var guidance = ""
    public var saveHistory = true
    public var shortcut = true
    public var shortcutKey = "M"
    public init() {}
    public func blank(_ text: String = "") -> Request {
        var r = Request(text)
        r.voice = voice
        r.language = language
        r.depth = depth
        r.guidance = guidance
        r.target = target
        return r
    }
}

public enum LibraryIssue: Error, LocalizedError {
    case protected, unsafeLocation, unreadable
    public var errorDescription: String? {
        switch self {
        case .protected: return "这份内容可能含敏感信息，未写入历史。"
        case .unsafeLocation: return "无法验证本机资料目录，已暂停保存。"
        case .unreadable: return "读取失败，原件仍保留。"
        }
    }
}

public final class Library {
    public let root: URL
    public static var standard: URL {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("ZhulanPrompt", isDirectory: true)
    }
    private let fm = FileManager.default
    private var records: URL { root.appendingPathComponent("Records", isDirectory: true) }
    private var preferences: URL { root.appendingPathComponent("preferences.json") }
    private var encoder: JSONEncoder {
        let e = JSONEncoder()
        e.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        return e
    }
    public init(root: URL = Library.standard) { self.root = root }
    private func folder(_ dir: URL) throws {
        if (try? dir.resourceValues(forKeys: [.isSymbolicLinkKey]).isSymbolicLink) == true {
            throw LibraryIssue.unsafeLocation
        }
        if !fm.fileExists(atPath: dir.path) {
            try fm.createDirectory(at: dir, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        }
        let props = try dir.resourceValues(forKeys: [.isDirectoryKey, .isSymbolicLinkKey])
        guard props.isDirectory == true, props.isSymbolicLink != true else { throw LibraryIssue.unsafeLocation }
    }
    private func check(_ path: URL) throws {
        guard path.resolvingSymlinksInPath().standardizedFileURL == path.standardizedFileURL else {
            throw LibraryIssue.unsafeLocation
        }
    }
    private func write<T: Encodable>(_ value: T, to path: URL) throws {
        let d = try encoder.encode(value)
        try folder(root)
        try folder(path.deletingLastPathComponent())
        try check(path)
        try d.write(to: path, options: .atomic)
        try fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: path.path)
    }
    public func load() throws -> ([Record], Int) {
        guard fm.fileExists(atPath: records.path) else { return ([], 0) }
        try folder(root)
        try folder(records)
        let files = try fm.contentsOfDirectory(
            at: records, includingPropertiesForKeys: [.isRegularFileKey, .isSymbolicLinkKey],
            options: [.skipsHiddenFiles])
        var all = [Record]()
        var ignored = 0
        for item in files where item.pathExtension == "json" {
            do {
                try check(item)
                guard let id = UUID(uuidString: item.deletingPathExtension().lastPathComponent) else {
                    throw LibraryIssue.unreadable
                }
                let rec = try JSONDecoder().decode(Record.self, from: Data(contentsOf: item))
                guard rec.id == id, !rec.sensitive, !Privacy.unfinishedPrivateField(rec.request.content) else {
                    throw LibraryIssue.protected
                }
                all.append(rec)
            } catch { ignored += 1 }
        }
        return (all.sorted { $0.modified > $1.modified }, ignored)
    }
    public func loadPreferences() throws -> Preferences {
        guard fm.fileExists(atPath: preferences.path) else { return Preferences() }
        try check(preferences)
        let value = try JSONDecoder().decode(Preferences.self, from: Data(contentsOf: preferences))
        guard Privacy.canShare(value.guidance) else { throw LibraryIssue.protected }
        return value
    }
    public func save(_ value: Preferences) throws {
        guard Privacy.canShare(value.guidance) else { throw LibraryIssue.protected }
        try write(value, to: preferences)
    }
    public func save(_ rec: Record, privateMode: Bool) throws {
        guard !privateMode else { return }
        guard !rec.sensitive, !Privacy.unfinishedPrivateField(rec.request.content) else {
            throw LibraryIssue.protected
        }
        try write(rec, to: records.appendingPathComponent(rec.id.uuidString + ".json"))
    }
    public func trash(_ id: UUID) throws {
        let path = records.appendingPathComponent(id.uuidString + ".json")
        try check(path)
        try fm.trashItem(at: path, resultingItemURL: nil)
    }
}
public enum Export {
    /// Split only a recognized, complete format. When someone loses a boundary while editing,
    /// the original text can always be saved as a single document.
    public static func stages(_ source: String) -> [String] {
        let regex = try? NSRegularExpression(
            pattern: #"(?m)^(?:#{1,4}\s*)?(?:0[1-4]\s{2,}|第[一二三四1-4]阶段[ 　：:·\-]|阶段[一二三四1-4][ 　：:·\-])"#)
        let raw = source as NSString
        guard let hits = regex?.matches(in: source, range: NSRange(location: 0, length: raw.length)),
            (2...4).contains(hits.count)
        else { return [] }
        let identifiers = ["一", "二", "三", "四"]
        let prefix = raw.substring(to: hits[0].range.location).trim
        var parts = [String]()
        for (index, m) in hits.enumerated() {
            let head = raw.substring(with: m.range)
            if !head.contains(String(index + 1)) && !head.contains(identifiers[index]) { return [] }
            let end = index + 1 < hits.count ? hits[index + 1].range.location : raw.length
            let section = raw.substring(with: NSRange(location: m.range.location, length: end - m.range.location))
                .trim
            guard section.hasAny(["输入", "材料", "依据"]), section.hasAny(["交付", "产出", "输出"]), section.contains("验收")
            else { return [] }
            parts.append([prefix, section].filter { !$0.isEmpty }.joined(separator: "\n\n"))
        }
        return parts
    }
    private static func section(_ heading: String, _ content: String) -> String {
        "## " + heading + "\n\n" + content.trim
    }
    public static func handoff(_ record: Record, includeInput: Bool = false) -> String {
        let r = record.request
        var parts = [
            "# 明意 · 接续任务",
            "场景　\(r.activeScenario.rawValue)　　接手方　\(r.target.rawValue)",
        ]
        if includeInput { parts.append(section("原话", r.input)) }
        if let result = record.result, record.generatedFor == nil {
            parts.append(section("本轮指令", result.body))
            let undecided = result.questions.filter { r.decisions[$0.id] == nil }.map(\.text)
            if !undecided.isEmpty {
                parts.append(section("待确认", undecided.map { "- " + $0 }.joined(separator: "\n")))
            }
        } else {
            parts.append(section("待整理的需求", r.input))
        }
        parts.append(section("接手核对", "先核对版本、实际可用材料、权限及目标机器上的路径。缺失项保持待核，分开回报已验证结果、未决事项和下一步。"))
        return parts.joined(separator: "\n\n") + "\n"
    }
}
