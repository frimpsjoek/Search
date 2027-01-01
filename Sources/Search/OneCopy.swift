import AppKit

// One Search per folder of data. macOS brings a running app forward instead
// of starting it twice, but only the same bundle: a second Search.app in
// another folder, or a build of your own beside the one installed, started
// as well, over the same session, pins, history and bookmarks. Each wrote
// them as it had them, so the last to save undid what the other had done.
//
// The first to start holds a lock on a file in the folder, for as long as it
// runs: the system lets go of it however the process ends. One that finds it
// held hands over what it was opened with, brings the first forward and
// goes. A test world is a folder of its own, so it never meets the real one.

enum OneCopy {
    /// Kept open for as long as the app runs; closing it lets the lock go.
    private static var held: Int32 = -1

    /// Before anything of the app is read: this run keeps the folder, or
    /// doesn't come back from here.
    static func claimOrHandOver() {
        // A Search that is quitting (a relaunch, an update) gets its moment.
        let limit = Date().addingTimeInterval(3)
        while true {
            switch claim(in: Store.folder) {
            case .kept(let lock):
                held = lock
                return
            case .unavailable:
                // No lock to be had there, on a network home say: as it was.
                return
            case .taken(let owner):
                if Date() < limit, owner.flatMap({ NSRunningApplication(processIdentifier: $0) }) == nil {
                    usleep(100_000)
                    continue
                }
                HandOver.run(to: owner)
            }
        }
    }

    enum Claim: Equatable {
        case kept(Int32)
        /// Somebody has it, and who, when the file says.
        case taken(pid_t?)
        case unavailable
    }

    static func claim(in folder: URL) -> Claim {
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        // Not for a child to inherit: a helper that outlived Search would
        // keep the lock, and Search from starting.
        let lock = open(folder.appendingPathComponent("running.lock").path, O_RDWR | O_CREAT | O_CLOEXEC, 0o600)
        guard lock >= 0 else { return .unavailable }
        guard flock(lock, LOCK_EX | LOCK_NB) == 0 else {
            let busy = errno == EWOULDBLOCK
            defer { close(lock) }
            guard busy else { return .unavailable }
            var bytes = [UInt8](repeating: 0, count: 32)
            let count = pread(lock, &bytes, bytes.count, 0)
            return .taken(count > 0 ? pid_t(String(decoding: bytes.prefix(count), as: UTF8.self)) : nil)
        }
        let pid = Array(String(getpid()).utf8)
        ftruncate(lock, 0)
        pwrite(lock, pid, pid.count, 0)
        return .kept(lock)
    }
}

/// The few moments of a copy that isn't staying: long enough to be given the
/// link or the file it was started for, which comes as an Apple Event.
private final class HandOver: NSObject, NSApplicationDelegate {
    private let owner: NSRunningApplication?
    private var addresses: [URL] = []

    private init(owner: NSRunningApplication?) { self.owner = owner }

    static func run(to pid: pid_t?) -> Never {
        let app = NSApplication.shared
        let hand = HandOver(owner: pid.flatMap { NSRunningApplication(processIdentifier: $0) })
        app.setActivationPolicy(.prohibited)
        app.delegate = hand
        withExtendedLifetime(hand) { app.run() }
        exit(0)
    }

    func application(_ application: NSApplication, open urls: [URL]) { addresses += urls }

    func applicationDidFinishLaunching(_ notification: Notification) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [self] in
            guard let owner, let bundle = owner.bundleURL else { exit(0) }
            owner.activate()
            // By its bundle, as a click in the Dock: a window comes back if
            // it had none. The same bundle started twice is this one too,
            // and is only brought forward.
            guard bundle.standardizedFileURL != Bundle.main.bundleURL.standardizedFileURL else { exit(0) }
            let done: (NSRunningApplication?, Error?) -> Void = { _, _ in exit(0) }
            let how = NSWorkspace.OpenConfiguration()
            if addresses.isEmpty {
                NSWorkspace.shared.openApplication(at: bundle, configuration: how, completionHandler: done)
            } else {
                NSWorkspace.shared.open(addresses, withApplicationAt: bundle, configuration: how, completionHandler: done)
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 5) { exit(0) }
        }
    }
}
