import AppKit
import ClarifyCore

@MainActor final class WindowChecks {
    let store: Library
    let base: URL
    let host: AppDelegate
    init(base: URL, host: AppDelegate) {
        self.host = host
        self.base = base
        self.store = Library(root: base.appendingPathComponent("synthetic-store"))
    }
    func run() async {
        NSApp.setActivationPolicy(.accessory)
        guard let identifier = Bundle.main.bundleIdentifier, identifier.hasPrefix("com.zhulan.clarify.test.") else {
            exit(2)
        }
        host.serviceFixture = { d, board in
            guard d.quick, d.privateNow, d.usable, d.request.input == "  只回复测试📝\n", d.useService != nil else {
                print("Wrong synthetic selection or fixture.")
                fflush(stdout)
                NSApp.abortModal()
                return
            }
            d.result?.body = "合成选区已整理📝"
            d.replace()
            print("Provider verified selection and returned text")
            fflush(stdout)
            if !d.error.isEmpty { NSApp.abortModal() }
        }
        NSApp.servicesProvider = host
        try! Data("ok".utf8).write(to: base.appendingPathComponent("ready"))
        DispatchQueue.main.asyncAfter(deadline: .now() + 40) { exit(0) }
    }
}
