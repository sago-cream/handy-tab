import Foundation
import Testing
@testable import HandyTab

private func deliver(_ text: String, to handler: (FileHandle) -> Void) throws {
    let input = Pipe()
    try input.fileHandleForWriting.write(contentsOf: Data(text.utf8))
    try input.fileHandleForWriting.close()
    handler(input.fileHandleForReading)
}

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
    let oldPipe = try #require(first.standardOutput as? Pipe)
    let oldHandler = try #require(oldPipe.fileHandleForReading.readabilityHandler)
    try deliver("{", to: oldHandler)
    await drainCallbacks()
    // Queue an error before stop, but let the replacement start before delivery.
    try deliver("\"type\":\"error\"}\n", to: oldHandler)
    worker.stop()
    try worker.start { launched = $0 }
    let second = try #require(launched)
    defer { worker.stop() }

    let pipe = try #require(second.standardOutput as? Pipe)
    let currentHandler = try #require(pipe.fileHandleForReading.readabilityHandler)
    try deliver("{\"type\":\"trigger\"}\n", to: currentHandler)
    try deliver("{\"type\":\"error\"}\n", to: oldHandler)
    let exit = try #require(first.terminationHandler)
    exit(first)
    await drainCallbacks()
    #expect(events == ["trigger"])
    #expect(exits == 0)
    #expect(pipe.fileHandleForReading.readabilityHandler != nil)
}

private func drainCallbacks() async {
    await withCheckedContinuation { continuation in
        DispatchQueue.main.async { continuation.resume() }
    }
}
