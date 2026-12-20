#!/usr/bin/env python3
"""Verify the OpenRouter provider is truly selected before sending an invalid-key request."""
from __future__ import annotations
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = "com.onepiece.world.v253"
ACTIVITY = f"{PACKAGE}/com.onepiece.world.MainActivity"

def adb(*args: str, check: bool = True) -> str:
    p = subprocess.run(["adb", *args], capture_output=True, text=True)
    if check and p.returncode:
        raise RuntimeError(f"adb {' '.join(args)} failed: {p.stdout}\n{p.stderr}")
    return p.stdout + p.stderr

def tree() -> ET.Element:
    adb("shell", "uiautomator", "dump", "/sdcard/opaw-openrouter.xml")
    return ET.fromstring(adb("exec-out", "cat", "/sdcard/opaw-openrouter.xml"))

def nodes(root: ET.Element):
    return [n for n in root.iter("node") if n.attrib.get("text") or n.attrib.get("content-desc")]

def text_of(node: ET.Element) -> str:
    return (node.attrib.get("text", "") or node.attrib.get("content-desc", "")).strip()

def visible(root: ET.Element) -> list[str]:
    return [text_of(n) for n in nodes(root)]

def bounds(node: ET.Element):
    m = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.attrib.get("bounds", ""))
    if not m:
        raise AssertionError(f"Control has no bounds: {node.attrib}")
    return tuple(map(int, m.groups()))

def clickable_ancestor(root: ET.Element, target: ET.Element):
    def walk(parent: ET.Element, ancestors: list[ET.Element]):
        if parent is target:
            for candidate in reversed(ancestors + [parent]):
                if candidate.tag == "node" and candidate.attrib.get("clickable") == "true":
                    return candidate
            return None
        for child in list(parent):
            found = walk(child, ancestors + [parent])
            if found is not None:
                return found
        return None
    return walk(root, [])

def tap(node: ET.Element):
    x1, y1, x2, y2 = bounds(node)
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))
    time.sleep(0.7)

def click_contains(target: str, timeout: int = 12):
    end = time.time() + timeout
    while time.time() < end:
        root = tree()
        found = [n for n in nodes(root) if target.lower() in text_of(n).lower()]
        if found:
            n = next((x for x in found if x.attrib.get("clickable") == "true"), found[0])
            tap(n)
            print("OPENROUTER_CLICK", target, n.attrib)
            return
        time.sleep(0.4)
    raise AssertionError(f"UI control not found: {target}; visible={visible(tree())}")

def click_exact(target: str, timeout: int = 8, allow_ancestor: bool = True):
    end = time.time() + timeout
    while time.time() < end:
        root = tree()
        found = [n for n in nodes(root) if text_of(n) == target]
        for item in found:
            candidate = item if item.attrib.get("clickable") == "true" else (
                clickable_ancestor(root, item) if allow_ancestor else None
            )
            if candidate is not None:
                tap(candidate)
                print("OPENROUTER_EXACT_CLICK", target, candidate.attrib)
                return
        time.sleep(0.35)
    raise AssertionError(f"Exact clickable control not found: {target}; visible={visible(tree())}")

def wait_exact(target: str, timeout: int = 8, require_clickable: bool = False):
    end = time.time() + timeout
    while time.time() < end:
        root = tree()
        for item in nodes(root):
            if text_of(item) == target and (
                not require_clickable or item.attrib.get("clickable") == "true"
            ):
                return root, item
        time.sleep(0.35)
    raise AssertionError(f"Exact UI text did not appear: {target}; visible={visible(tree())}")

def select_openrouter():
    root = tree()
    exact_openai = [n for n in nodes(root) if text_of(n) == "OpenAI"]
    if not exact_openai:
        raise AssertionError(f"OpenAI provider spinner value not found: {visible(root)}")
    spinner = next((clickable_ancestor(root, n) for n in exact_openai
                    if clickable_ancestor(root, n) is not None), exact_openai[0])
    tap(spinner)
    print("OPENROUTER_PROVIDER_DROPDOWN_OPEN", spinner.attrib)

    # Android's Spinner popup renders the option text but may expose it without
    # clickable=true. Tap the actual rendered option bounds, then verify the
    # selected value inside the Spinner's own bounds after the popup closes.
    end = time.time() + 10
    selected = False
    while time.time() < end:
        root = tree()
        option = next((n for n in nodes(root) if text_of(n) == "OpenRouter"), None)
        if option is not None:
            print("OPENROUTER_PROVIDER_OPTION_NODE", option.attrib)
            tap(option)
            time.sleep(0.9)
            root = tree()
            spinner_nodes = [n for n in root.iter("node")
                             if n.attrib.get("class") == "android.widget.Spinner"]
            if not spinner_nodes:
                raise AssertionError("Provider Spinner disappeared after selection")
            x1, y1, x2, y2 = bounds(spinner_nodes[0])
            in_spinner = []
            for n in nodes(root):
                if text_of(n) not in ("OpenAI", "OpenRouter"):
                    continue
                nx1, ny1, nx2, ny2 = bounds(n)
                if x1 <= nx1 and y1 <= ny1 and nx2 <= x2 and ny2 <= y2:
                    in_spinner.append(text_of(n))
            print("OPENROUTER_SPINNER_SELECTION", in_spinner)
            if in_spinner == ["OpenRouter"] or "OpenRouter" in in_spinner and "OpenAI" not in in_spinner:
                print("PASS provider selection: OpenRouter visibly selected in Spinner")
                selected = True
                break
        time.sleep(0.4)
    if not selected:
        raise AssertionError(f"OpenRouter selection did not persist in provider Spinner; visible={visible(tree())}")

def edit(index: int, value: str):
    root = tree()
    fields = [n for n in root.iter("node") if n.attrib.get("class") == "android.widget.EditText"]
    if len(fields) <= index:
        raise AssertionError(f"EditText index {index} missing; count={len(fields)}")
    tap(fields[index])
    adb("shell", "input", "keyevent", "KEYCODE_CTRL_A", check=False)
    adb("shell", "input", "text", value)
    time.sleep(0.5)

adb("wait-for-device")
adb("shell", "am", "force-stop", PACKAGE, check=False)
adb("shell", "am", "start", "-W", "-n", ACTIVITY)
end = time.time() + 20
while time.time() < end:
    if any("ONE PIECE AI WORLD 2.5.3" in x for x in visible(tree())):
        break
    time.sleep(0.5)
else:
    raise AssertionError("App did not start")

click_contains("API 설정")
select_openrouter()
edit(0, "sk-or-v1-invalid-automation")
edit(1, "openai/gpt-4o-mini")
adb("shell", "input", "keyevent", "4", check=False)
# Confirm the selected provider is still OpenRouter after text entry and before the request.
root = tree()
provider_values = [text_of(n) for n in nodes(root) if text_of(n) in ("OpenAI", "OpenRouter")]
print("OPENROUTER_PROVIDER_BEFORE_TEST", provider_values)
if "OpenRouter" not in provider_values or "OpenAI" in provider_values:
    raise AssertionError(f"Provider reverted before request: {provider_values}")

click_contains("현재 입력값으로 API 연결 테스트")
end = time.time() + 30
result = []
while time.time() < end:
    result = visible(tree())
    joined = " ".join(result).lower()
    if ("401" in joined or "unauthorized" in joined or "no auth credentials" in joined
            or "api 연결 실패" in joined or "api 오류" in joined):
        break
    time.sleep(0.7)
print("OPENROUTER_INVALID_KEY_RESULT", repr(result))
joined = " ".join(result).lower()
if not any(t in joined for t in ("401", "unauthorized", "no auth credentials", "api 연결 실패", "api 오류")):
    raise AssertionError("OpenRouter did not return a recognizable authentication/provider error")
if "platform.openai.com" in joined or "incorrect api key provided" in joined:
    raise AssertionError("Provider returned OpenAI-specific auth text; refusing to count this as an OpenRouter test")
log = adb("logcat", "-d", "-t", "5000")
if "FATAL EXCEPTION" in log and PACKAGE in log:
    raise AssertionError("FATAL EXCEPTION during OpenRouter test")
print("PASS OpenRouter invalid-credential request and provider-specific error UI; no app crash")
