import Foundation
import Testing
@testable import HandyTab

@MainActor
@Test func rapidTriggersAndShutdown() throws {
    let opener = TargetOpener(executable: URL(fileURLWithPath: "/bin/sleep"))
    defer { opener.stop() }
    let first = try #require(opener.openTargetURL("5", now: 1))
    for _ in 0..<100 {
        #expect(opener.openTargetURL("5", now: (1.2).nextDown) == nil)
    }
    let second = try #require(opener.openTargetURL("5", now: 1.2))
    #expect(first.isRunning && second.isRunning)
    #expect(first.processIdentifier != second.processIdentifier)
    opener.stop()
    opener.stop()
    #expect(opener.openTargetURL("5", now: 2) == nil)
    for child in [first, second] {
        child.waitUntilExit()
        #expect(child.terminationReason == .uncaughtSignal)
        #expect(child.terminationStatus == SIGTERM)
    }
}

@MainActor
@Test func helperTimesOutWithoutBlockingCaller() async throws {
    let opener = TargetOpener(executable: URL(fileURLWithPath: "/bin/sleep"))
    defer { opener.stop() }
    let child = try #require(opener.openTargetURL("5"))
    #expect(child.isRunning)
    // Let the main queue deliver the timeout. A missed timeout exits normally after 5s.
    await Task.detached { child.waitUntilExit() }.value
    #expect(child.terminationReason == .uncaughtSignal)
    #expect(child.terminationStatus == SIGTERM)
}

@MainActor
@Test func failedHelperDoesNotRetryOrPreventLaterLaunches() throws {
    let opener = TargetOpener(executable: URL(fileURLWithPath: "/bin/sleep"))
    defer { opener.stop() }
    let child = try #require(opener.openTargetURL("", now: 1))
    child.waitUntilExit()
    #expect(child.terminationStatus != 0)
    #expect(opener.openTargetURL("0", now: 1.1) == nil)
    let next = try #require(opener.openTargetURL("0", now: 2))
    next.waitUntilExit()
    #expect(next.terminationStatus == 0)
}

@MainActor
@Test func missingExecutableDoesNotConsumeCooldown() throws {
    let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false)
    defer { try? FileManager.default.removeItem(at: directory) }
    let helper = directory.appendingPathComponent("helper")
    let opener = TargetOpener(executable: helper)
    defer { opener.stop() }
    #expect(opener.openTargetURL("0", now: 1) == nil)
    try FileManager.default.createSymbolicLink(at: helper, withDestinationURL: URL(fileURLWithPath: "/bin/sleep"))
    let child = try #require(opener.openTargetURL("0", now: 1))
    child.waitUntilExit()
    #expect(child.terminationStatus == 0)
}
