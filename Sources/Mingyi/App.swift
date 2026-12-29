import SwiftUI
import ClarifyCore
@main struct ClarifyApp: App {
    var body: some Scene {
        Window(Release.name, id: "main") {
            Text("明意").frame(width: 480, height: 320)
                .onAppear {
                    if CommandLine.arguments.contains("--smoke") {
                        DispatchQueue.main.asyncAfter(deadline:.now() + 0.4) {
                            let ok = NSApp.windows.contains { $0.title == Release.name && $0.contentView != nil }
                            print("native_window: \(ok)")
                            exit(ok ? 0 : 2)
                        }
                    }
                }
        }
    }
}
