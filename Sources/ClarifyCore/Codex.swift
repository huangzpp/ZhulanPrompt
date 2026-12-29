import Darwin
import Foundation
import Security

public enum ModelProblem: Error, LocalizedError {
    case unavailable, login, unsafe, timedOut, cancelled, failed, invalid, overlimit, toolAttempt, privacy,
        unsafeReply, reversedScope, tooLong, missingPhrase
    public var errorDescription: String? {
        switch self {
        case .unavailable: return "找不到签名验证通过的 Codex 原生程序，可继续使用本机整理。"
        case .login: return "未核验到可用的 ChatGPT 登录。请在终端检查 codex login status，或继续本机整理。"
        case .unsafe: return "无法建立独立的调用环境。本次已停止，未降级为普通命令执行。"
        case .timedOut: return "这次生成超时了，原文已保留。可以稍后重试。"
        case .cancelled: return "已停止，原文和之前的成稿都还在。"
        case .failed: return "Codex 暂时不可用。请检查网络、登录和可用模型。本机整理仍可用。"
        case .invalid: return "返回内容不完整，没有覆盖之前的成稿。"
        case .overlimit: return "Codex 当前额度不足或请求过于频繁。未切换到收费接口。"
        case .toolAttempt: return "本次输出包含工具操作，已丢弃。明意只接受文本结果。"
        case .privacy: return "材料可能含敏感信息，请先移除。未发送。"
        case .reversedScope: return "精修稿可能反转了原话中的禁止事项，已拦下。请保留原话或用本机整理。"
        case .unsafeReply: return "模型回复可能包含敏感信息，结果已丢弃。"
        case .missingPhrase: return "精修稿没有逐字保留锁定原句，已保留原稿。请重试或用本机整理。"
        case .tooLong: return "内容过长，请删减后重试。"
        }
    }
}
public final class StopSignal: @unchecked Sendable {
    private let lock = NSLock()
    private var flag = false
    public init() {}
    public var cancelled: Bool {
        lock.lock()
        defer { lock.unlock() }
        return flag
    }
    public func cancel() {
        lock.lock()
        flag = true
        lock.unlock()
    }
}
public struct ModelResponse {
    public let text: String
    public let tokensIn: Int
    public let tokensOut: Int
}

/// The sole network-capable step. The application never reads the user's credentials.
/// Launch only the CLI's native executable, in a separate home with no project files.
public enum Codex {
    public static let model = "gpt-6.1-terra"
    public static let cliVersionTested = "0.180.0"
    /// Require the signed OpenAI CLI before allowing it to use its existing login.
    public static func authentic(_ url: URL) -> Bool {
        var code: SecStaticCode?
        var identity: SecRequirement?
        let policy = #"anchor apple generic and identifier "codex" and certificate leaf[subject.OU] = "2DC432GLL2""#
        let flags = SecCSFlags(rawValue: 0)
        guard SecStaticCodeCreateWithPath(url as CFURL, flags, &code) == errSecSuccess,
            let code, SecRequirementCreateWithString(policy as CFString, flags, &identity) == errSecSuccess,
            let identity
        else { return false }
        return SecStaticCodeCheckValidity(code, flags, identity) == errSecSuccess
    }
    public static var executable: URL? {
        let home = FileManager.default.homeDirectoryForCurrentUser
        var candidates = [
            home.appendingPathComponent(".local/node/bin/codex"), home.appendingPathComponent(".local/bin/codex"),
            URL(fileURLWithPath: "/opt/homebrew/bin/codex"), URL(fileURLWithPath: "/usr/local/bin/codex"),
            URL(fileURLWithPath: "/Applications/Codex.app/Contents/Resources/codex"),
        ]
        for prefix in [
            home.appendingPathComponent(".local/node"), URL(fileURLWithPath: "/opt/homebrew"),
            URL(fileURLWithPath: "/usr/local"),
        ] {
            candidates.append(
                prefix.appendingPathComponent(
                    "lib/node_modules/@openai/codex/node_modules/@openai/codex-darwin-arm64/vendor/aarch64-apple-darwin/bin/codex"
                ))
        }
        for path in Array(candidates) {
            let resolved = path.resolvingSymlinksInPath()
            if resolved.path.hasSuffix("/bin/codex.js") {
                candidates.append(
                    resolved.deletingLastPathComponent().deletingLastPathComponent()
                        .appendingPathComponent(
                            "node_modules/@openai/codex-darwin-arm64/vendor/aarch64-apple-darwin/bin/codex"))
            }
        }
        return candidates.map { $0.resolvingSymlinksInPath() }
            .first { url in
                guard url.lastPathComponent == "codex", FileManager.default.isExecutableFile(atPath: url.path),
                    let h = try? FileHandle(forReadingFrom: url)
                else { return false }
                defer { try? h.close() }
                let sig = (try? h.read(upToCount: 4)) ?? Data()
                return [[0xcf, 0xfa, 0xed, 0xfe], [0xca, 0xfe, 0xba, 0xbe], [0xca, 0xfe, 0xba, 0xbf]]
                    .contains([UInt8](sig)) && authentic(url)
            }
    }

    // Keep the CLI's compiler caches and session database out of the real home. The authentication
    // exception is for this trusted official process only. No scripts or model shell are permitted.
    public static let profile = """
        (version 1)
        (allow default)
        (deny process-fork)
        (deny process-exec)
        (allow process-exec (literal (param "BIN")))
        (deny file-read* file-write*)
        (allow file-read-metadata)
        (deny file-read* (with errno 2) (require-all (subpath "/Users") (require-not (literal (param "AUTH"))) (require-not (literal (param "BIN")))))
        (allow file-read* (literal "/") (subpath "/System/Library") (subpath "/System/Volumes/Preboot") (subpath "/usr/lib") (subpath "/usr/share") (subpath "/Library/Preferences") (subpath "/private/etc") (subpath "/private/var/db/timezone") (subpath "/dev") (literal (param "BIN")) (literal (param "AUTH")))
        (allow file-read* file-write* (subpath (param "WORK")) (literal "/dev/null"))
        """

    private final class Inbox: @unchecked Sendable {
        let group = DispatchGroup()
        var data = Data()
        var overflow = false
        func read(_ handle: FileHandle) {
            group.enter()
            DispatchQueue.global(qos: .userInitiated)
                .async {
                    defer {
                        try? handle.close()
                        self.group.leave()
                    }
                    while let d = try? handle.read(upToCount: 8192), !d.isEmpty {
                        if self.data.count + d.count < 2_000_000 { self.data.append(d) } else { self.overflow = true }
                    }
                }
        }
    }
    private static func withSandbox<T>(_ action: (URL, URL, URL) throws -> T) throws -> T {
        let fm = FileManager.default
        guard let binary = executable, fm.isExecutableFile(atPath: "/usr/bin/sandbox-exec") else {
            throw ModelProblem.unavailable
        }
        let session = URL(fileURLWithPath: "/private/tmp", isDirectory: true)
            .appendingPathComponent("com.zhulan.mingyi-" + UUID().uuidString)
        let auth = fm.homeDirectoryForCurrentUser.appendingPathComponent(".codex/auth.json")
        guard
            (try? auth.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey]))
                .map({ $0.isRegularFile == true && $0.isSymbolicLink != true }) == true
        else { throw ModelProblem.login }
        do {
            try fm.createDirectory(
                at: session, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
        } catch { throw ModelProblem.unsafe }
        defer { try? fm.removeItem(at: session) }
        let home = session.appendingPathComponent("profile")
        do {
            for dir in [home, session.appendingPathComponent("input")] {
                try fm.createDirectory(
                    at: dir, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
            }
            // Temporary read-only link for Codex's own login. No secret is duplicated or parsed.
            try fm.createSymbolicLink(at: home.appendingPathComponent("auth.json"), withDestinationURL: auth)
        } catch { throw ModelProblem.unsafe }
        return try action(session, binary, auth)
    }
    private static func launch(
        _ args: [String], work: URL, binary: URL, auth: URL, stdin: String?, cancel: StopSignal, timeout: TimeInterval
    ) throws -> (Int32, Data) {
        guard !cancel.cancelled else { throw ModelProblem.cancelled }
        let cmd = Process()
        cmd.executableURL = URL(fileURLWithPath: "/usr/bin/sandbox-exec")
        cmd.currentDirectoryURL = work.appendingPathComponent("input")
        cmd.environment = [
            "HOME": work.path, "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "en_US.UTF-8", "RUST_LOG": "error",
            "TMPDIR": work.path, "CODEX_HOME": work.appendingPathComponent("profile").path,
            "CODEX_SQLITE_HOME": work.path,
        ]
        cmd.arguments =
            [
                "-D", "BIN=" + binary.path, "-D", "WORK=" + work.path, "-D", "AUTH=" + auth.path, "-p", profile,
                binary.path,
                "-c", "sqlite_home=\"\(work.path)\"", "-c", "log_dir=\"\(work.path)\"", "-c",
                "history.persistence=\"none\"", "-c", "analytics.enabled=false",
            ] + args
        let input = Pipe()
        let output = Pipe()
        let inbox = Inbox()
        cmd.standardInput = input
        cmd.standardOutput = output
        cmd.standardError = stdin == nil ? output : FileHandle.nullDevice
        do { try cmd.run() } catch { throw ModelProblem.unsafe }
        try? input.fileHandleForReading.close()
        try? output.fileHandleForWriting.close()
        inbox.read(output.fileHandleForReading)
        let writer = input.fileHandleForWriting
        if let stdin {
            DispatchQueue.global()
                .async {
                    let yes: Int32 = 1
                    _ = fcntl(writer.fileDescriptor, F_SETNOSIGPIPE, yes)
                    try? writer.write(contentsOf: Data(stdin.utf8))
                    try? writer.close()
                }
        } else {
            try? writer.close()
        }
        let limit = ProcessInfo.processInfo.systemUptime + timeout
        var err: ModelProblem?
        while cmd.isRunning {
            if cancel.cancelled || ProcessInfo.processInfo.systemUptime >= limit {
                err = cancel.cancelled ? .cancelled : .timedOut
                cmd.terminate()
                for _ in 0..<15 where cmd.isRunning { Thread.sleep(forTimeInterval: 0.05) }
                if cmd.isRunning { _ = Darwin.kill(cmd.processIdentifier, SIGKILL) }
                break
            }
            Thread.sleep(forTimeInterval: 0.05)
        }
        cmd.waitUntilExit()
        guard inbox.group.wait(timeout: .now() + 2) == .success else { throw ModelProblem.failed }
        if let err { throw err }
        guard !inbox.overflow else { throw ModelProblem.invalid }
        return (cmd.terminationStatus, inbox.data)
    }
    private static func checkLogin(work: URL, binary: URL, auth: URL, cancel: StopSignal) throws {
        let (code, info) = try launch(
            ["login", "status"], work: work, binary: binary, auth: auth, stdin: nil, cancel: cancel, timeout: 8)
        guard code == 0,
            String(decoding: info, as: UTF8.self).lowercased()
                .hasAny(["logged in using chatgpt", "logged in with chatgpt"])
        else { throw ModelProblem.login }
    }
    public static func verifyLogin() throws {
        try withSandbox { try checkLogin(work: $0, binary: $1, auth: $2, cancel: StopSignal()) }
    }
    public static func invoke(
        _ prompt: String, schema: String? = nil, cancel: StopSignal = StopSignal(), timeout: TimeInterval = 95
    ) throws -> ModelResponse {
        guard prompt.utf8.count < 120000 else { throw ModelProblem.tooLong }
        return try withSandbox { work, bin, auth in
            try checkLogin(work: work, binary: bin, auth: auth, cancel: cancel)
            var args = [
                "exec", "--ignore-user-config", "--ephemeral", "--sandbox", "read-only", "--skip-git-repo-check",
                "--no-read-memories", "--no-subagents", "--web-search", "disabled",
                "-c", "project_doc_max_bytes=0", "-c", "forced_login_method=\"chatgpt\"", "-c",
                "approval_policy=\"never\"",
                "--effort", "low", "--model", model, "--color", "never", "--json",
            ]
            for key in [
                "shell_tool", "apps", "hooks", "plugins", "memories", "computer_use", "browser_use", "multi_agent_v2",
                "skill_mcp_dependency_install", "tool_search", "shell_snapshot", "code_mode", "unified_exec",
            ] {
                args += ["--disable", key]
            }
            if let schema {
                let path = work.appendingPathComponent("output-schema.json")
                try Data(schema.utf8).write(to: path, options: .withoutOverwriting)
                args += ["--output-schema", path.path]
            }
            let (code, d) = try launch(
                args + ["-"], work: work, binary: bin, auth: auth, stdin: prompt, cancel: cancel, timeout: timeout)
            var result = ""
            var completed = false
            var ti = 0
            var to = 0
            for line in d.split(separator: 10) {
                guard let ev = try? JSONSerialization.jsonObject(with: Data(line)) as? [String: Any] else { continue }
                if let it = ev["item"] as? [String: Any], let k = it["type"] as? String {
                    if k == "agent_message", let s = it["text"] as? String {
                        result = s
                    } else if !["reasoning", "plan", "agent_message"].contains(k) {
                        throw ModelProblem.toolAttempt
                    }
                }
                if ev["type"] as? String == "turn.completed" {
                    completed = true
                    if let usage = ev["usage"] as? [String: Any] {
                        ti = usage["input_tokens"] as? Int ?? 0
                        to = usage["output_tokens"] as? Int ?? 0
                    }
                }
                if ev["type"] as? String == "error", let m = ev["message"] as? String,
                    m.hasAny(["usage limit", "quota", "rate limit", "429"])
                {
                    throw ModelProblem.overlimit
                }
            }
            guard code == 0 && completed else { throw ModelProblem.failed }
            guard !result.trim.isEmpty else { throw ModelProblem.invalid }
            return .init(text: result.trim, tokensIn: ti, tokensOut: to)
        }
    }
}
