import AppKit

@main struct ServiceClient {
    @MainActor static func main() {
        _ = NSApplication.shared
        NSApp.setActivationPolicy(.accessory)
        let service = CommandLine.arguments[1]
        guard service.hasPrefix("MingyiProbe") else { exit(4) }
        let w = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 300, height: 140), styleMask: [.titled], backing: .buffered,
            defer: false)
        let e = NSTextView(frame: w.contentView!.bounds)
        e.isEditable = true
        e.isRichText = false
        e.allowsUndo = true
        e.isContinuousSpellCheckingEnabled = false
        e.isAutomaticTextReplacementEnabled = false
        w.contentView = e
        w.makeFirstResponder(e)
        let original = "左边保留。  只回复测试📝\n右边也保留。"
        e.string = original
        e.setSelectedRange((original as NSString).range(of: "  只回复测试📝\n"))
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        guard e.writeSelection(to: board, types: e.writablePasteboardTypes) else {
            print("cannot capture synthetic selection")
            exit(2)
        }
        print("Client captured synthetic range")
        fflush(stdout)
        NSUpdateDynamicServices()
        let ok = NSPerformService(service, board)
        guard ok, board.string(forType: .string) == "合成选区已整理📝" else {
            print("NSPerformService failed", ok)
            exit(3)
        }
        guard e.readSelection(from: board), e.string == "左边保留。合成选区已整理📝右边也保留。" else {
            print("failed to apply")
            exit(5)
        }
        print("PASS Cross-process service. Surrounding content intact.")
        e.breakUndoCoalescing()
        guard let u = e.undoManager, u.canUndo else {
            print("Missing undo")
            exit(6)
        }
        u.undo()
        guard e.string == original else {
            print("Undo mismatch")
            exit(7)
        }
        print("PASS Undo original selection, whitespace, emoji, line ending")
    }
}
