#if DEBUG
    import AppKit
    import SwiftUI
    import ClarifyCore

    /// Debug-only smoke and regression checks. Only renders windows created by this instance,
    /// using a separate store and synthetic requests. Never reads from other applications.
    @MainActor
    final class WindowChecks {
        let base: URL
        let host: AppDelegate
        let store: Library
        var errors = [String]()
        var passed = 0
        init(base: URL, host: AppDelegate) {
            self.base = base
            self.host = host
            self.store = Library(root: base.appendingPathComponent(UUID().uuidString, isDirectory: true))
        }
        func check(_ condition: Bool, _ message: String) {
            if condition {
                passed += 1
            } else {
                errors.append(message)
                print("FAIL", message)
            }
        }
        private func settle(_ ms: UInt64 = 220) async {
            try? await Task.sleep(nanoseconds: ms * 1_000_000)
        }
        func shot(_ w: NSWindow, _ name: String) async {
            await settle()
            guard let v = w.contentView else {
                check(false, name + " missing view")
                return
            }
            v.layoutSubtreeIfNeeded()
            w.displayIfNeeded()
            let frame = v.bounds
            guard let bitmap = v.bitmapImageRepForCachingDisplay(in: frame) else {
                check(false, name + " bitmap")
                return
            }
            v.cacheDisplay(in: frame, to: bitmap)
            let scaled = NSBitmapImageRep(
                bitmapDataPlanes: nil, pixelsWide: Int(frame.width), pixelsHigh: Int(frame.height), bitsPerSample: 8,
                samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0,
                bitsPerPixel: 0)!
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: scaled)
            bitmap.draw(in: frame)
            NSGraphicsContext.restoreGraphicsState()
            do {
                guard let data = scaled.representation(using: .png, properties: [:]) else {
                    throw LibraryIssue.unreadable
                }
                try data.write(to: base.appendingPathComponent(name + ".png"), options: .atomic)
                check(data.count > 4400, name + " blank")
            } catch { check(false, "writing screenshot " + name) }
        }
        func run() async {
            NSApp.setActivationPolicy(.accessory)
            do { try FileManager.default.createDirectory(at: base, withIntermediateDirectories: true) } catch {
                print("Invalid output")
                exit(3)
            }
            let desk = Desk(store: store)
            let main = host.window(for: desk)
            main.orderBack(nil)
            await shot(main, "home")
            check(main.isVisible, "window opened")
            check((main.firstResponder as? NSTextView)?.isEditable == true, "text editor focused")
            if let editor = main.firstResponder as? NSTextView {
                editor.insertText("测试第一行\n测试第二行", replacementRange: NSRange(location: 0, length: 0))
                await settle()
                check(desk.request.input == "测试第一行\n测试第二行", "multiline input bound to source")
                editor.selectAll(nil)
                editor.insertText("替换后的需求", replacementRange: editor.selectedRange())
                check(desk.request.input == "替换后的需求", "editing existing content")
            }
            desk.reset()
            desk.prefs.appearance = .light
            await shot(main, "home-light")
            check(main.appearance?.name == .aqua, "forced light theme")
            desk.request.input = "只回复收到"
            if let e = NSEvent.keyEvent(
                with: .keyDown, location: .zero, modifierFlags: .command, timestamp: 0,
                windowNumber: main.windowNumber, context: nil, characters: "\r", charactersIgnoringModifiers: "\r",
                isARepeat: false, keyCode: 36)
            {
                check(
                    main.performKeyEquivalent(with: e) && desk.phase == .review,
                    "command return submits in owned window")
            } else {
                check(false, "command return event")
            }
            let plain = NSPasteboard.withUniqueName()
            defer { plain.releaseGlobally() }
            check(
                desk.copy(desk.result?.body ?? "", board: plain) && plain.string(forType: .string) == "只回复收到",
                "copy exact body to private test board")
            check(plain.types?.contains(.rtf) == false, "copy plain text only")
            desk.loading = true
            if let e = NSEvent.keyEvent(
                with: .keyDown, location: .zero, modifierFlags: [], timestamp: 0, windowNumber: main.windowNumber,
                context: nil, characters: "\u{1b}", charactersIgnoringModifiers: "\u{1b}", isARepeat: false,
                keyCode: 53)
            {
                main.sendEvent(e)
                check(!desk.loading, "escape cancels even inside native editor")
            }
            desk.useSample(.software)
            desk.notice = ""
            desk.local()
            check(desk.phase == .ask && !desk.questions.isEmpty, "ambiguous software opens questionnaire")
            await shot(main, "interview")
            desk.recommended()
            check(desk.outstanding.isEmpty && desk.phase == .review, "recommendations finish without extra click")
            desk.finishLocal()
            check(desk.usable && desk.phase == .review, "usable result")
            await shot(main, "review")
            desk.reformat(.agent)
            check(desk.previousBodies.count == 1, "keeps previous draft")
            desk.previous()
            check(!desk.result!.body.contains("本轮任务"), "previous version restored")
            desk.phase = .write
            let savedID = desk.current
            desk.request.input = "新的问题"
            desk.changedInput()
            desk.save()
            check(
                savedID != desk.current && desk.history.contains { $0.id == savedID && $0.result != nil },
                "historical result preserved while editing a new request")
            check(!desk.usable, "no submission of stale generation")
            desk.useSample(.fix)
            desk.notice = ""
            await shot(main, "repair")
            desk.local()
            check(desk.result?.body.contains("同名不一定") == true, "repair keeps correction")
            main.setContentSize(NSSize(width: 855, height: 570))
            desk.prefs.appearance = .dark
            desk.reset()
            await shot(main, "small-dark")
            check(main.appearance?.name == .darkAqua, "forced dark theme")
            desk.useSample(.brief)
            desk.notice = ""
            desk.local()
            check(
                desk.phase == .ask && desk.questions.first?.id == "audience", "office deliverable outranks background"
            )
            await shot(main, "small-ask")
            desk.recommended()
            desk.finishLocal()
            await shot(main, "small-review")
            main.setContentSize(NSSize(width: 1080, height: 733))
            desk.reset()
            desk.prefs.appearance = .light
            let m1 = Desk(store: store)
            check(m1.history.count > 0 && m1.history.contains { $0.result != nil }, "fresh desk recovers results")
            let privateToken = "PRIVATE-" + UUID().uuidString
            desk.togglePrivate()
            desk.request.input = privateToken
            desk.local()
            desk.save()
            desk.endSession()
            check(desk.request.input.isEmpty && desk.result == nil, "closing private clears visible content")
            check(
                !(Desk(store: store).history.contains { $0.request.input.contains(privateToken) }),
                "no private data on reopen")
            let quick = Desk(store: store, quick: true)
            let panel = host.window(for: quick)
            panel.orderBack(nil)
            await shot(panel, "quick")
            quick.useSample(.transfer)
            quick.notice = ""
            quick.local()
            quick.useService = { _ in }
            await shot(panel, "quick-result")
            check(quick.privateNow && quick.history.isEmpty, "quick is separate")
            let text = "选区📝"
            let range = CFRange(location: 12, length: text.utf16.count)
            check(
                SelectionTicket.unchanged(old: text, now: text, oldRange: range, newRange: range),
                "matched UTF16 selection")
            check(
                !SelectionTicket.unchanged(old: text, now: text + "2", oldRange: range, newRange: range),
                "changed content rejected")
            check(
                !SelectionTicket.unchanged(
                    old: text, now: text, oldRange: range, newRange: CFRange(location: 13, length: range.length)),
                "moved range rejected")
            panel.close()
            func captureSheet<V: View>(_ name: String, _ content: V) async {
                let view = NSHostingView(rootView: content)
                let w = NSWindow(
                    contentRect: NSRect(origin: .zero, size: view.fittingSize), styleMask: [.titled],
                    backing: .buffered, defer: false)
                w.isReleasedWhenClosed = false
                w.contentView = view
                w.orderBack(nil)
                await shot(w, name)
                w.close()
            }
            desk.useSample(.software)
            await captureSheet("preview", CloudSheet(desk: desk))
            await captureSheet("preferences", PreferencesView(desk: desk, settings: desk.prefs))
            await captureSheet("help", HelpView(desk: desk))
            desk.finishLocal()
            await captureSheet("export", ExportView(desk: desk))
            desk.reset(Request("整理后交接"))
            let ask = Question("ai.读者", "谁会阅读？", ["项目组", "其他人"], "受众影响格式")
            desk.publish(Advice("已有精修稿", explanation: "测试", interpretation: "交接", model: "Fixture", questions: [ask]))
            desk.beginAnswers()
            desk.answer(ask, "项目组")
            desk.finishLocal()
            check(
                desk.result?.body.contains("已有精修稿") == true && desk.result?.body.contains("项目组") == true,
                "local follow-up keeps refined result")
            desk.reset(Request("为下一步做好准备"))
            let scope = Question("ai.权限", "是否同意部署？", ["立即部署", "先预览"], "需要确认")
            desk.publish(
                Advice("草案", explanation: "核对", interpretation: "目标", model: "Fixture", questions: [scope, ask]))
            desk.beginAnswers()
            desk.recommended()
            check(
                desk.request.decisions[scope.id] == nil && desk.phase == .ask
                    && desk.request.decisions[ask.id] == "项目组", "bulk never authorizes operation")
            check(
                host.responds(to: NSSelectorFromString("clarifySelection:userData:error:")),
                "exported Services selector")
            serviceChecks()
            main.close()
            print("Native UI checks: \(passed) passed, \(errors.count) failed")
            exit(errors.isEmpty ? 0 : 2)
        }
        private func serviceChecks() {
            let board = NSPasteboard.withUniqueName()
            defer {
                board.releaseGlobally()
                host.serviceFixture = nil
            }
            let source = "请把下面一句话翻译成英文。"
            board.clearContents()
            board.setString(source, forType: .string)
            var reason: NSString?
            host.serviceFixture = { d, _ in
                self.check(
                    d.quick && d.incognito && d.request.input == source && d.phase == .review,
                    "selected service input")
                d.finishLocal()
                d.result?.body = "经过人工核对的正文"
                d.replace()
                if d.error != "" { NSApp.abortModal() }
            }
            host.clarifySelection(board, userData: nil, error: &reason)
            check(
                reason == nil && board.string(forType: .string) == "经过人工核对的正文",
                "only explicit replacement returned to service")
            board.clearContents()
            board.setString(source, forType: .string)
            host.serviceFixture = { d, _ in NSApp.abortModal() }
            host.clarifySelection(board, userData: nil, error: &reason)
            check(
                reason != nil && board.string(forType: .string) == source, "cancelling a service preserves original")
            reason = nil
            host.serviceFixture = { d, pb in
                d.finishLocal()
                pb.clearContents()
                pb.setString("原位置已改变", forType: .string)
                d.replace()
                self.check(!d.error.isEmpty, "changed service selection rejected")
                NSApp.abortModal()
            }
            host.clarifySelection(board, userData: nil, error: &reason)
            check(reason != nil && board.string(forType: .string) == "原位置已改变", "stale service reply discarded")
        }
    }
#endif
