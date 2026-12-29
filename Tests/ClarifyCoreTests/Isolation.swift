import ClarifyCore
import Darwin
import Foundation

/// Exercise the same Seatbelt profile with a synthetic login file and synthetic adjacent project.
/// This fixture has no credentials, no user files and makes no network requests.
func profileProbe() {
    guard CommandLine.arguments.count == 3 else { exit(4) }
    let parent = URL(fileURLWithPath: CommandLine.arguments[2], isDirectory: true)
    guard parent.lastPathComponent.hasPrefix("mingyi-scope-"), parent.path.hasPrefix("/private/tmp/") else { exit(5) }
    let work = parent.appendingPathComponent("work")
    let restricted = parent.appendingPathComponent("project.txt")
    let account = parent.appendingPathComponent("synthetic")
    let link = work.appendingPathComponent("login")
    let allowed = Data("placeholder".utf8)
    var failures = [String]()
    if (try? Data(contentsOf: link)) != allowed { failures.append("cannot read explicit placeholder") }
    if (try? Data(contentsOf: restricted)) != nil { failures.append("read adjacent file") }
    if (try? Data(contentsOf: work.appendingPathComponent("outside"))) != nil {
        failures.append("followed outside link")
    }
    if (try? Data("x".utf8).write(to: account)) != nil { failures.append("write to login") }
    if (try? Data("x".utf8).write(to: link)) != nil { failures.append("write via link") }
    if (try? Data("x".utf8).write(to: restricted)) != nil { failures.append("write adjacent file") }
    if (try? allowed.write(to: work.appendingPathComponent("test"))) == nil {
        failures.append("missing isolated workspace")
    }
    let child = Process()
    child.executableURL = URL(fileURLWithPath: "/usr/bin/true")
    do {
        try child.run()
        child.waitUntilExit()
        failures.append("spawned unexpected subprocess")
    } catch {}
    print("profile fixture:", failures.isEmpty ? "PASS" : failures.joined(separator: ", "))
    exit(failures.isEmpty ? 0 : 6)
}
func profileCheck() throws {
    let fm = FileManager.default
    let dir = URL(fileURLWithPath: "/private/tmp", isDirectory: true)
        .appendingPathComponent("mingyi-scope-" + UUID().uuidString, isDirectory: true)
    let work = dir.appendingPathComponent("work", isDirectory: true)
    let account = dir.appendingPathComponent("synthetic")
    let other = dir.appendingPathComponent("project.txt")
    try fm.createDirectory(at: dir, withIntermediateDirectories: false, attributes: [.posixPermissions: 0o700])
    defer { try? fm.removeItem(at: dir) }
    try fm.createDirectory(at: work, withIntermediateDirectories: false)
    try Data("placeholder".utf8).write(to: account)
    try Data("forbidden".utf8).write(to: other)
    try fm.createSymbolicLink(at: work.appendingPathComponent("login"), withDestinationURL: account)
    try fm.createSymbolicLink(at: work.appendingPathComponent("outside"), withDestinationURL: other)
    // Foundation abbreviates /private/tmp to /tmp, while Seatbelt compares the kernel path.
    guard let resolved = realpath(CommandLine.arguments[0], nil) else { throw ModelProblem.unsafe }
    defer { free(resolved) }
    let app = URL(fileURLWithPath: String(cString: resolved))
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/usr/bin/sandbox-exec")
    p.environment = ["HOME": work.path, "PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8", "TMPDIR": work.path]
    p.currentDirectoryURL = work
    p.arguments = [
        "-D", "BIN=" + app.path, "-D", "WORK=" + work.path, "-D", "AUTH=" + account.path,
        "-p", Codex.profile, app.path, "--profile-fixture", dir.path,
    ]
    try p.run()
    p.waitUntilExit()
    guard p.terminationStatus == 0, try Data(contentsOf: account) == Data("placeholder".utf8),
        try Data(contentsOf: other) == Data("forbidden".utf8)
    else { throw ModelProblem.unsafe }
}
