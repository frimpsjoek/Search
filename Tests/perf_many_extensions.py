#!/usr/bin/env python3
"""Search with many tabs and many extensions: how long each holds the window.

Build first (`./build.sh`), then
`python3 Tests/perf_many_extensions.py [--tabs 1000] [--extensions 15]`.
PERF_APP names another build to time beside it, as for perf_many_tabs.py,
whose pages and spaces these are.

Every extension has a worker that hears tabs and requests and asks
tabs.query({}) at each tab's change, as YouTube helpers do. Timed: the main
thread's longest pass and busy time for a space switch, a tab picked, one
opened and closed, a new window, and ten tabs.query({}) from one page.
Nothing here shows a window. Prints one JSON line.
"""
import json
import socket
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_many_tabs as many  # noqa: E402
sv = many.sv

WORKER = """
const ask = () => chrome.tabs.query({}).then((t) => { self.last = t.length; });
chrome.tabs.onActivated.addListener(ask); chrome.tabs.onUpdated.addListener(ask);
chrome.webRequest.onCompleted.addListener(() => {}, { urls: ["<all_urls>"] });
chrome.runtime.onMessage.addListener(() => {});
"""


def option(name, usual):
    return int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else usual


def cmd(req, within=150):
    """sv.cmd, for a window that may be held longer than its 30 seconds."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
        c.settimeout(within)
        c.connect(f"{sv.SUPPORT}/bench.sock")
        c.sendall(json.dumps(req).encode() + b"\n")
        data = b""
        while chunk := c.recv(65536):
            data += chunk
    answer = json.loads(data.split(b"\n", 1)[0] or b"{}")
    if "error" in answer:
        raise RuntimeError(f"{req}: {answer['error']}")
    return answer


def timed(inner, seconds=2.5):
    return cmd({"do": "perftimed", "seconds": seconds, "inner": inner})


def space(index):
    ms = [p["ms"] for p in cmd({"do": "spacetime", "index": index})["passes"]]
    return {"longestMs": max(ms), "busyMs": sum(ms)}


def brief(rs):
    return {"longestMs": round(statistics.median(r["longestMs"] for r in rs)),
            "worstMs": round(max(r["longestMs"] for r in rs)),
            "busyMs": round(statistics.median(r["busyMs"] for r in rs))}


def main():
    tabs, count = option("--tabs", 1000), option("--extensions", 15)
    out = {"tabs": tabs, "extensions": count, "app": sv.APP}
    sv.setup(sidebar=True, spaces=True, **{"tabs.groups": True})
    many.world(tabs)
    many.launch()
    try:
        with tempfile.TemporaryDirectory() as work:
            for n in range(count):
                folder = Path(work) / f"many-{n}"
                folder.mkdir()
                (folder / "manifest.json").write_text(json.dumps({
                    "manifest_version": 3, "name": f"Many {n}", "version": "1",
                    "permissions": ["tabs", "webRequest"], "host_permissions": ["<all_urls>"],
                    "background": {"service_worker": "w.js"}}))
                (folder / "w.js").write_text(WORKER)
                (folder / "page.html").write_text("<!doctype html><title>Many</title>")
                sv.cmd({"do": "ext-folder", "path": str(folder), "yes": True})
            loaded = []
            end = time.time() + 40
            while time.time() < end and len(loaded) < count:
                loaded = [x for x in sv.cmd({"do": "extensions"})["extensions"] if x["loaded"]]
                time.sleep(0.5)
            out["loaded"] = len(loaded)
            time.sleep(4)
            out["space"] = brief([space(2 if j % 2 == 0 else 1) for j in range(4)][1:])
            print("space", out["space"], file=sys.stderr, flush=True)
            out["select"] = brief([cmd({"do": "perfselect", "index": i, "seconds": 2}) for i in (20, 120, 60)])
            print("select", out["select"], file=sys.stderr, flush=True)
            opened = [timed({"do": "open", "url": f"{many.BASE}/p/new/{j}"}) for j in range(3)]
            out["newtab"] = brief(opened)
            print("newtab", out["newtab"], file=sys.stderr, flush=True)
            out["close"] = brief([timed({"do": "close", "id": r["reply"]["id"]}) for r in opened])
            print("close", out["close"], file=sys.stderr, flush=True)
            page = sv.cmd({"do": "ext-page", "id": loaded[0]["id"], "path": "page.html"})["id"]
            time.sleep(2)
            sv.ev(page, "window.__o = null; (async () => { const t = performance.now(); let n = 0;"
                        "for (let i = 0; i < 10; i++) n = (await chrome.tabs.query({})).length;"
                        "window.__o = JSON.stringify([n, (performance.now() - t) / 10]); })(); 1")
            got = None
            for _ in range(240):
                got = sv.ev(page, "window.__o")
                if got:
                    break
                time.sleep(0.25)
            out["query"] = dict(zip(("tabs", "msEach"), json.loads(got))) if got else None
            print("query", out["query"], file=sys.stderr, flush=True)
            out["window"] = brief([timed({"do": "windows", "action": "new"})])
            print("window", out["window"], file=sys.stderr, flush=True)
    finally:
        sv.quit()
        sv.finish()
    print(json.dumps(out))


main()
