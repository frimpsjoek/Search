#!/usr/bin/env python3
"""A second copy of Search over the same data hands over and quits.

Build first (`./build.sh`), then run `python3 Tests/one_copy.py`. In a hidden
test world of its own (SEARCH_PROBE=one-copy) it starts build/Search.app, then
a copy of it from another folder: one is left, the first. Once the first is
gone, the copy starts and stays. A copy in another world stays beside it.
Names an app to test another build: `python3 Tests/one_copy.py /path/to/Search.app`.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

APP = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "build" / "Search.app")
WORLDS = ["one-copy", "one-copy-b"]
started = []


def launch(app, world):
    env = {**os.environ, "SEARCH_PROBE": world}
    run = subprocess.Popen([str(app / "Contents/MacOS/Search")], env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    started.append(run)
    return run


def check(name, good):
    print(("ok   " if good else "FAIL ") + name)
    return good


with tempfile.TemporaryDirectory() as folder:
    copy = Path(folder) / "Search.app"
    subprocess.run(["ditto", str(APP), str(copy)], check=True)
    results = []
    try:
        first = launch(APP, WORLDS[0])
        time.sleep(5)
        second, elsewhere = launch(copy, WORLDS[0]), launch(copy, WORLDS[1])
        time.sleep(8)
        results.append(check("the first stays", first.poll() is None))
        results.append(check("the second quits by itself", second.poll() == 0))
        results.append(check("another world's copy stays", elsewhere.poll() is None))
        first.kill()
        first.wait()
        third = launch(copy, WORLDS[0])
        time.sleep(6)
        results.append(check("the copy starts once the first is gone, even killed", third.poll() is None))
    finally:
        for run in started:
            if run.poll() is None:
                run.kill()
                run.wait()
        for world in WORLDS:
            shutil.rmtree(Path.home() / f"Library/Application Support/Search ({world})", ignore_errors=True)
            subprocess.run(["defaults", "delete", f"com.officecommun.search.test.{world}"],
                           stderr=subprocess.DEVNULL)
sys.exit(0 if all(results) else 1)
