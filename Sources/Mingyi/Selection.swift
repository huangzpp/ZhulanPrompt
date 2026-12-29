import AppKit
import ApplicationServices
import Carbon
import ClarifyCore

/// Only an explicitly captured selection can be replaced. No paste or synthetic keystrokes.
@MainActor
final class SelectionTicket {
    enum Problem: Error, LocalizedError {
        case unavailable, moved, readonly, changed, verify
        var errorDescription: String? {
            switch self {
            case .unavailable: return "原窗口已关闭或不可用。可复制正文。"
            case .moved: return "原来的输入位置已变化，已停止替换。请重新选择。"
            case .changed: return "原选区已有变化，为保护新内容，不会覆盖。"
            case .readonly: return "这个应用不支持直接替换选区。可复制正文。"
            case .verify: return "无法核对替换结果，请回原窗口查看，不要重复替换。"
            }
        }
    }
    let app: NSRunningApplication
    let selected: String
    private let editor: AXUIElement
    private let window: AXUIElement
    private let originalRange: CFRange
    private var used = false
    private static func property(_ obj: AXUIElement, _ key: String) -> CFTypeRef? {
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(obj, key as CFString, &value) == .success else { return nil }
        return value
    }
    private static func element(_ obj: AXUIElement, _ name: String) -> AXUIElement? {
        guard let v = property(obj, name), CFGetTypeID(v) == AXUIElementGetTypeID() else { return nil }
        return (v as! AXUIElement)
    }
    private static func selection(_ obj: AXUIElement) -> CFRange? {
        var range = CFRange()
        guard let value = property(obj, kAXSelectedTextRangeAttribute), CFGetTypeID(value) == AXValueGetTypeID(),
            AXValueGetValue(value as! AXValue, .cfRange, &range)
        else { return nil }
        return range
    }
    private init(
        _ app: NSRunningApplication, _ editor: AXUIElement, _ window: AXUIElement, _ range: CFRange, _ text: String
    ) {
        self.app = app
        self.editor = editor
        self.window = window
        originalRange = range
        selected = text
    }
    static func capture(_ app: NSRunningApplication) -> (String, SelectionTicket?)? {
        guard AXIsProcessTrusted(), app.processIdentifier != getpid(), !app.isTerminated else { return nil }
        let owner = AXUIElementCreateApplication(app.processIdentifier)
        AXUIElementSetMessagingTimeout(owner, 0.45)
        guard let ed = element(owner, kAXFocusedUIElementAttribute),
            let role = property(ed, kAXRoleAttribute) as? String,
            (property(ed, kAXSubroleAttribute) as? String) != kAXSecureTextFieldSubrole,
            let range = selection(ed), range.length > 0, range.length <= 16000,
            let s = property(ed, kAXSelectedTextAttribute) as? String, s.utf16.count == range.length,
            !s.trim.isEmpty, Privacy.assess(s) != .credential
        else { return nil }
        var settable: DarwinBoolean = false
        guard [kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole].contains(role),
            let win = element(owner, kAXFocusedWindowAttribute),
            AXUIElementIsAttributeSettable(ed, kAXSelectedTextAttribute as CFString, &settable) == .success,
            settable.boolValue
        else { return (s, nil) }
        return (s, SelectionTicket(app, ed, win, range, s))
    }
    static func unchanged(old: String, now: String, oldRange: CFRange, newRange: CFRange) -> Bool {
        old.utf16.elementsEqual(now.utf16) && oldRange.location == newRange.location
            && oldRange.length == newRange.length && oldRange.length == old.utf16.count
    }
    func replace(_ new: String) throws {
        guard !used, !app.isTerminated, AXIsProcessTrusted() else { throw Problem.unavailable }
        let owner = AXUIElementCreateApplication(app.processIdentifier)
        AXUIElementSetMessagingTimeout(owner, 0.5)
        guard let win = Self.element(owner, kAXFocusedWindowAttribute), CFEqual(win, window),
            let ed = Self.element(owner, kAXFocusedUIElementAttribute), CFEqual(ed, editor),
            (Self.property(ed, kAXSubroleAttribute) as? String) != kAXSecureTextFieldSubrole
        else { throw Problem.moved }
        guard let now = Self.property(ed, kAXSelectedTextAttribute) as? String, let range = Self.selection(ed),
            Self.unchanged(old: selected, now: now, oldRange: originalRange, newRange: range)
        else { throw Problem.changed }
        var editable: DarwinBoolean = false
        guard AXUIElementIsAttributeSettable(ed, kAXSelectedTextAttribute as CFString, &editable) == .success,
            editable.boolValue
        else { throw Problem.readonly }
        used = true
        guard AXUIElementSetAttributeValue(ed, kAXSelectedTextAttribute as CFString, new as CFString) == .success
        else { throw Problem.verify }
        app.activate(options: [])
    }
}

/// Only this chord is registered with the system. Never monitor arbitrary keyboard input.
final class Shortcut {
    private var registration: EventHotKeyRef?
    private var handler: EventHandlerRef?
    private let fire: () -> Void
    static let keys = ["M": kVK_ANSI_M, "J": kVK_ANSI_J, "K": kVK_ANSI_K, "P": kVK_ANSI_P, "U": kVK_ANSI_U]
    init(fire: @escaping () -> Void) {
        self.fire = fire
        var event = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(
            GetApplicationEventTarget(),
            { _, event, ref in
                guard let ref, let event else { return OSStatus(eventNotHandledErr) }
                var hot = EventHotKeyID()
                guard
                    GetEventParameter(
                        event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                        MemoryLayout<EventHotKeyID>.size, nil, &hot) == noErr, hot.signature == 0x434c_4659,
                    hot.id == 1
                else { return OSStatus(eventNotHandledErr) }
                let s = Unmanaged<Shortcut>.fromOpaque(ref).takeUnretainedValue()
                DispatchQueue.main.async { s.fire() }
                return noErr
            }, 1, &event, Unmanaged.passUnretained(self).toOpaque(), &handler)
    }
    func configure(enabled: Bool, key: String) -> Bool {
        if let registration {
            UnregisterEventHotKey(registration)
            self.registration = nil
        }
        guard enabled else { return true }
        guard handler != nil else { return false }
        return RegisterEventHotKey(
            UInt32(Self.keys[key] ?? kVK_ANSI_M), UInt32(controlKey | optionKey),
            EventHotKeyID(signature: 0x434c_4659, id: 1), GetApplicationEventTarget(), 0, &registration) == noErr
    }
    deinit {
        if let registration { UnregisterEventHotKey(registration) }
        if let handler { RemoveEventHandler(handler) }
    }
}
