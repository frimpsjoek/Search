import AppKit
import WebKit
import XCTest
@testable import Search

/// A space of a thousand pins, and a page loading: on every request it sends,
/// WebKit's getCurrentTab asks each tab for its view, and a tabs.query asks
/// each for its window. Each answer walked every row, and the window hung
/// for seconds while pages loaded.
@available(macOS 15.4, *)
@MainActor
final class ExtensionManyTabsLookupTests: XCTestCase {
    override class func setUp() {
        TestWorld.enter()
        super.setUp()
    }

    func testEveryTabAskedOfManyStaysQuickAndRight() async throws {
        _ = NSApplication.shared
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("ext-many-\(UUID())")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let manifest: [String: Any] = ["manifest_version": 3, "name": "Asks", "version": "1", "permissions": ["tabs"]]
        try JSONSerialization.data(withJSONObject: manifest).write(to: folder.appendingPathComponent("manifest.json"))
        let context = WKWebExtensionContext(for: try await WKWebExtension(resourceBaseURL: folder))

        let browser = Browser(record: WindowRecord())
        Browsers.register(browser)
        defer { browser.closeAll() }
        let count = 1000
        for index in 1...count {
            if index > 1 { browser.newTab() }
            browser.tabs.last?.restore(url: URL(string: "https://example.com/\(index)")!, title: "Tab \(index)")
        }
        let adapters = browser.tabs.map { Extensions.shared.adapter(for: $0) }
        XCTAssertEqual(adapters.count, count)

        // Ten requests' worth of getCurrentTab, and ten tabs.query: each
        // tab asked for its view and its window.
        let start = Date()
        for _ in 0..<10 {
            for adapter in adapters {
                _ = adapter.webView(for: context)
                _ = adapter.window(for: context)
            }
        }
        let took = Date().timeIntervalSince(start)
        print("ExtensionManyTabsLookup: \(count) tabs x 10 passes took \(Int(took * 1000)) ms")
        XCTAssertLessThan(took, 0.1, "every tab asked of a thousand, ten times over")

        // And its place in the row, as every tabs.query asks of each. Walked
        // along the row each time, this alone took most of a second.
        let placesStart = Date()
        for _ in 0..<10 {
            for (index, adapter) in adapters.enumerated() {
                XCTAssertEqual(adapter.indexInWindow(for: context), index)
            }
        }
        let placesTook = Date().timeIntervalSince(placesStart)
        print("ExtensionManyTabsLookup: places took \(Int(placesTook * 1000)) ms")
        XCTAssertLessThan(placesTook, 0.3, "every tab asked its place, ten times over")

        // Still right after the row changes: a closed tab is in no window.
        let gone = browser.tabs[5]
        browser.close(gone)
        XCTAssertNil(Extensions.shared.browser(of: gone))
        XCTAssertTrue(Extensions.shared.browser(of: browser.tabs[6]) === browser)
        XCTAssertEqual(Extensions.shared.adapter(for: browser.tabs[6]).indexInWindow(for: context), 6, "a place moved up")
    }
}
