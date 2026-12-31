import Foundation

@MainActor
final class TargetOpener {
    private let executable: URL
    private var nextOpenTime: TimeInterval = 0
    private var pending = Set<Process>()
    private var stopped = false

    init(executable: URL = URL(fileURLWithPath: "/usr/bin/open")) {
        self.executable = executable
    }

    @discardableResult
    func openTargetURL(
        _ target: @autoclosure () -> String,
        now: TimeInterval = ProcessInfo.processInfo.systemUptime
    ) -> Process? {
        guard !stopped, now >= nextOpenTime else { return nil }

        let process = Process()
        process.executableURL = executable
        process.arguments = [target()]
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice

        do {
            try process.run()
        } catch {
            return nil
        }
        nextOpenTime = now + 0.2
        pending.insert(process)

        // Keep each launch independent, even when a helper outlives the cooldown.
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { [self] in
            guard pending.remove(process) != nil else { return }
            if process.isRunning {
                process.terminate()
            }
        }
        return process
    }

    func stop() {
        stopped = true
        for process in pending where process.isRunning {
            process.terminate()
        }
        pending.removeAll()
    }
}
