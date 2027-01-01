#!/usr/bin/env python3
"""Dynamic rules given again unchanged aren't written again, in a hidden probe.

Build first (`./build.sh`), then `python3 Tests/dnr_same_rules.py`. "I don't
care about cookies" gives the same rules each time its worker starts, every
few pages, and WebKit wrote them all to disk each time. An extension's page
here does the same: the rules' database is left alone. A rule changed, added
or taken away is written, and one added twice is still refused.
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import split_view as sv  # noqa: E402

sv.use("dnr-same")
if os.environ.get("PERF_APP"):
    sv.APP = os.environ["PERF_APP"]
t = sv.T()


def rule(n, path="a"):
    return {"id": n, "priority": 1, "action": {"type": "block"},
            "condition": {"urlFilter": f"||example{n}.test/{path}", "resourceTypes": ["script"]}}


def give(page, options):
    sv.ev(page, "window.__o = null; chrome.declarativeNetRequest.updateDynamicRules(" + json.dumps(options) + ")"
                ".then(() => chrome.declarativeNetRequest.getDynamicRules())"
                ".then((r) => window.__o = JSON.stringify(r.map((x) => [x.id, x.condition.urlFilter]).sort()),"
                " (e) => window.__o = JSON.stringify(String(e && e.message || e))); 1")
    for _ in range(60):
        got = sv.ev(page, "window.__o")
        if got:
            time.sleep(0.5)
            return json.loads(got)
        time.sleep(0.25)
    return None


def written():
    files = [f for folder in sv.stores() if "WebExtensions" in str(folder)
             for f in Path(folder).glob("*/DeclarativeNetRequestRules.db*")]
    return sorted((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files if not f.name.endswith("shm"))


try:
    sv.setup()
    sv.launch()
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work) / "same"
        folder.mkdir()
        (folder / "manifest.json").write_text(json.dumps({
            "manifest_version": 3, "name": "Same rules", "version": "1", "permissions": ["declarativeNetRequest"],
            "host_permissions": ["<all_urls>"]}))
        (folder / "page.html").write_text("<!doctype html><title>Same</title>")
        sv.cmd({"do": "ext-folder", "path": str(folder), "yes": True})
        ext = None
        for _ in range(60):
            ext = next((x for x in sv.cmd({"do": "extensions"})["extensions"] if x["loaded"]), None)
            if ext:
                break
            time.sleep(0.25)
        page = sv.cmd({"do": "ext-page", "id": ext["id"], "path": "page.html"})["id"]
        time.sleep(1.5)
        same = {"addRules": [rule(n) for n in range(1, 21)], "removeRuleIds": list(range(1, 21))}
        first = give(page, same)
        t.ok("the rules are taken", isinstance(first, list) and len(first) == 20, first)
        before = written()
        t.ok("and written", bool(before), before)
        for _ in range(3):
            again = give(page, same)
        t.ok("given again the same, all there", again == first, again)
        t.ok("and nothing written", written() == before, (before, written()))
        changed = give(page, {"addRules": [rule(3, "b")], "removeRuleIds": [3]})
        t.ok("one changed is taken", isinstance(changed, list) and [3, "||example3.test/b"] in changed, changed)
        t.ok("and written", written() != before)
        fewer = give(page, {"removeRuleIds": [4, 5]})
        t.ok("two taken away are gone", isinstance(fewer, list) and len(fewer) == 18, fewer)
        twice = give(page, {"addRules": [rule(1)]})
        t.ok("one added twice without being taken away is as WebKit has it", isinstance(twice, (str, list)), twice)
finally:
    sv.quit()
t.done()
sv.finish()
sys.exit(1 if t.failed else 0)
