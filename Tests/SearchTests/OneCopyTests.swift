import XCTest
@testable import Search

/// Two Searches never share a folder of data (OneCopy.swift), and a build
/// that isn't Office Commun's is never offered Office Commun's update.
final class OneCopyTests: XCTestCase {
    private var folder: URL!

    override func setUp() {
        folder = FileManager.default.temporaryDirectory.appendingPathComponent("one-copy-\(UUID().uuidString)")
    }

    override func tearDown() { try? FileManager.default.removeItem(at: folder) }

    func testSecondIsToldWhoHasTheFolder() throws {
        guard case .kept(let lock) = OneCopy.claim(in: folder) else { return XCTFail("the first keeps it") }
        XCTAssertEqual(OneCopy.claim(in: folder), .taken(getpid()))
        close(lock)
        guard case .kept(let again) = OneCopy.claim(in: folder) else { return XCTFail("free once the first is gone") }
        close(again)
    }

    func testFoldersDontMeet() {
        let other = folder.appendingPathComponent("other")
        guard case .kept(let one) = OneCopy.claim(in: folder), case .kept(let two) = OneCopy.claim(in: other)
        else { return XCTFail("each world keeps its own") }
        close(one)
        close(two)
    }

    func testOnlyOfficeCommunsBuildTakesItsUpdates() {
        XCTAssertTrue(Updater.takesUpdates(team: Updater.team))
        XCTAssertFalse(Updater.takesUpdates(team: "YL5X4FHRB5"))
        XCTAssertFalse(Updater.takesUpdates(team: nil))
    }
}
