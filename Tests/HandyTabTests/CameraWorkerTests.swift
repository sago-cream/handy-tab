import Foundation
import Testing
@testable import HandyTab

@MainActor
@Test func staleCallbacksCannotAffectReplacementWorker() async throws {
    let worker = PythonGestureWorker()
    var launched: Process?
    var events = [String]()
    var exits = 0
    worker.onEvent = { events.append($0.type) }
    worker.onExit = { exits += 1 }

    try worker.start { launched = $0 }
    let first = try #require(launched)
    worker.handleOutput(Data("{".utf8), from: first)
    worker.stop()
    try worker.start { launched = $0 }
    let second = try #require(launched)
    defer { worker.stop() }

    let trigger = Data("{\"type\":\"trigger\"}\n".utf8)
    worker.handleOutput(trigger, from: second)
    worker.handleOutput(Data("{\"type\":\"error\"}\n".utf8), from: first)
    #expect(events == ["trigger"])

    let exit = try #require(first.terminationHandler)
    exit(first)
    await withCheckedContinuation { continuation in
        DispatchQueue.main.async { continuation.resume() }
    }
    #expect(exits == 0)
    let pipe = try #require(second.standardOutput as? Pipe)
    #expect(pipe.fileHandleForReading.readabilityHandler != nil)
}
