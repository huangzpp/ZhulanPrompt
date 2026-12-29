import Foundation
import ClarifyCore
do {
    try Codex.verifyLogin()
    print("Codex ChatGPT login verified in temporary profile")
    if CommandLine.arguments.contains("--probe") {
        let req=Request("我想看看工作台为什么打开慢，别动我的代码，先给我排查方案。")
        let result=try ModelWriter.run(req)
        print(result.body, result.explanation,result.questions.count)
    }
} catch {print(error.localizedDescription);exit(1)}
