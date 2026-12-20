#!/usr/bin/env python3
"""Wait for an Android emulator to be online and expose a usable UI hierarchy."""
from __future__ import annotations

import subprocess
import sys
import time

def run(*args: str, timeout: int = 20) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["adb", *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        check=False,
    )

def require(result: subprocess.CompletedProcess[str], label: str) -> str:
    output = (result.stdout or "").strip()
    if result.returncode != 0:
        raise RuntimeError(f"{label} failed ({result.returncode}): {output}")
    return output

def main() -> None:
    require(run("start-server", timeout=30), "adb start-server")
    require(run("wait-for-device", timeout=180), "adb wait-for-device")

    booted = False
    last = ""
    for attempt in range(120):
        try:
            p = run("shell", "getprop", "sys.boot_completed", timeout=8)
            last = (p.stdout or "").strip()
            if p.returncode == 0 and last == "1":
                booted = True
                break
        except subprocess.TimeoutExpired:
            last = "adb command timed out"
        time.sleep(1)
    if not booted:
        devices = run("devices", "-l", timeout=10).stdout
        raise RuntimeError(f"Emulator boot did not complete; last={last!r}; devices={devices}")

    # Force the launcher to the foreground and wait until UIAutomator can dump it.
    run("shell", "input", "keyevent", "KEYCODE_HOME", timeout=8)
    hierarchy_ok = False
    last_dump = ""
    for attempt in range(20):
        try:
            dumped = run("shell", "uiautomator", "dump", "/sdcard/opaw-preflight.xml", timeout=15)
            last_dump = dumped.stdout or ""
            if dumped.returncode == 0:
                xml = run("exec-out", "cat", "/sdcard/opaw-preflight.xml", timeout=10)
                if xml.returncode == 0 and "<hierarchy" in (xml.stdout or ""):
                    hierarchy_ok = True
                    break
        except subprocess.TimeoutExpired:
            last_dump = "uiautomator command timed out"
        time.sleep(2)
    if not hierarchy_ok:
        devices = run("devices", "-l", timeout=10).stdout
        logs = run("logcat", "-d", "-t", "1200", timeout=20).stdout
        raise RuntimeError(
            "UIAutomator did not return a hierarchy after boot. "
            f"last_dump={last_dump!r}; devices={devices}; logcat_tail={logs[-5000:]}"
        )
    print("PASS emulator readiness: ADB online, Android boot complete, UI hierarchy available")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"EMULATOR_PREFLIGHT_FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
