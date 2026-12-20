#!/usr/bin/env python3
"""End-to-end SAF backup export/import round-trip test for One Piece AI World."""
from __future__ import annotations
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = "com.onepiece.world.v253"
BACKUP_NAME = "OnePieceAIWorld_Backup_2.5.3.json"

def adb(*args: str, check: bool = True) -> str:
    p = subprocess.run(["adb", *args], capture_output=True, text=True)
    if check and p.returncode:
        raise RuntimeError(f"adb {' '.join(args)} failed: {p.stdout}\n{p.stderr}")
    return p.stdout + p.stderr

def ui_tree() -> ET.Element:
    adb("shell", "uiautomator", "dump", "/sdcard/opaw-backup-window.xml")
    return ET.fromstring(adb("exec-out", "cat", "/sdcard/opaw-backup-window.xml"))

def nodes(root: ET.Element):
    return [n for n in root.iter("node") if n.attrib.get("text") or n.attrib.get("content-desc")]

def visible(root: ET.Element) -> list[str]:
    return [n.attrib.get("text", "") or n.attrib.get("content-desc", "") for n in nodes(root)]

def click_node(node: ET.Element) -> None:
    b = node.attrib.get("bounds", "")
    m = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", b)
    if not m:
        raise AssertionError(f"Control has no bounds: {node.attrib}")
    x1,y1,x2,y2 = map(int,m.groups())
    adb("shell","input","tap",str((x1+x2)//2),str((y1+y2)//2))
    time.sleep(0.8)

def click_part(target: str, timeout: int = 10) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        root = ui_tree()
        found = [n for n in nodes(root) if target.lower() in (n.attrib.get("text","")+" "+n.attrib.get("content-desc","")).lower()]
        if found:
            n = next((x for x in found if x.attrib.get("clickable") == "true"), found[0])
            click_node(n)
            print(f"BACKUP_UI_CLICK {target!r} -> {n.attrib.get('text','')!r}")
            return True
        time.sleep(0.5)
    return False

def wait_part(targets: tuple[str, ...], timeout: int = 25) -> list[str]:
    end = time.time() + timeout
    last=[]
    while time.time() < end:
        last=visible(ui_tree())
        joined="\n".join(last).lower()
        if any(t.lower() in joined for t in targets):
            print("BACKUP_UI_WAIT", repr(targets), "VISIBLE")
            return last
        time.sleep(0.5)
    print("BACKUP_UI_TIMEOUT", repr(targets), repr(last))
    raise AssertionError(f"Timed out waiting for any of {targets}")

def scroll_click(target: str, attempts: int = 12) -> None:
    for _ in range(attempts):
        root=ui_tree()
        found=[n for n in nodes(root) if target.lower() in (n.attrib.get("text","")+" "+n.attrib.get("content-desc","")).lower()]
        if found:
            n=next((x for x in found if x.attrib.get("clickable")=="true"),found[0])
            click_node(n)
            print(f"PASS backup UI control: {target}")
            return
        adb("shell","input","swipe","540","2050","540","650","350")
        time.sleep(0.4)
    root=ui_tree()
    print("BACKUP_SETTINGS_VISIBLE", repr(visible(root)))
    raise AssertionError(f"Could not find scrollable backup control: {target}")

def locate_backup() -> str:
    for path in (
        f"/sdcard/Download/{BACKUP_NAME}",
        f"/sdcard/Downloads/{BACKUP_NAME}",
        f"/sdcard/Documents/{BACKUP_NAME}",
        f"/storage/emulated/0/Download/{BACKUP_NAME}",
        f"/storage/emulated/0/Documents/{BACKUP_NAME}",
    ):
        if adb("shell","test","-s",path,check=False) == "":
            # test exits zero when the file exists; stdout/stderr are empty either way.
            rc=subprocess.run(["adb","shell","test","-s",path]).returncode
            if rc==0:
                return path
    out=adb("shell","find","/sdcard","-maxdepth","4","-type","f","-name",BACKUP_NAME,check=False)
    for line in out.splitlines():
        candidate=line.strip()
        if candidate.startswith("/"):
            return candidate
    raise AssertionError("Exported backup file not found in shared storage; inspect SAVE picker controls")

def main() -> None:
    adb("wait-for-device")
    adb("shell","am","force-stop",PACKAGE,check=False)
    adb("shell","am","start","-W","-n",f"{PACKAGE}/com.onepiece.world.MainActivity")
    wait_part(("ONE PIECE AI WORLD 2.5.3",),20)
    if not click_part("AU 설정"):
        raise AssertionError("AU settings tab not found")

    scroll_click("전체 AU 데이터 백업 내보내기")
    save_ui=wait_part(("Save","저장",BACKUP_NAME),25)
    print("BACKUP_SAVE_PICKER", repr(save_ui))
    if BACKUP_NAME not in "\n".join(save_ui):
        # Some DocumentsUI versions show the suggested name only in an EditText.
        pass
    if not click_part("Save",8) and not click_part("저장",8):
        raise AssertionError("Save action not found in Android document picker")
    path=None
    end=time.time()+25
    while time.time()<end:
        try:
            path=locate_backup()
            break
        except AssertionError:
            time.sleep(0.5)
    if not path:
        raise AssertionError("Backup export did not create a file")
    raw=adb("exec-out","cat",path)
    payload=json.loads(raw)
    if not isinstance(payload,dict):
        raise AssertionError("Backup JSON root must be an object")
    if "청룡 렌 AU" not in raw:
        raise AssertionError("Exported backup did not contain the active Azure Dragon AU")
    for secret_marker in ("sk-invalid-test-automation", "sk-or-v1-invalid-automation"):
        if secret_marker in raw:
            raise AssertionError("API test credential leaked into the backup")
    print("PASS backup export: valid JSON, active AU present, API test credential absent")
    print("BACKUP_JSON_TOP_LEVEL_KEYS", sorted(payload.keys()))

    # Import the exact file just written through the Android Storage Access Framework.
    if not click_part("AU 설정"):
        raise AssertionError("Could not return to AU settings")
    scroll_click("백업에서 AU 데이터 가져오기")
    picker=wait_part((BACKUP_NAME,"Downloads","Download","다운로드"),25)
    print("BACKUP_OPEN_PICKER", repr(picker))
    # Navigate into Downloads if the picker opens at a different provider location.
    if BACKUP_NAME not in "\n".join(picker):
        click_part("Downloads",4) or click_part("Download",4) or click_part("다운로드",4)
    wait_part((BACKUP_NAME,),20)
    # DocumentsUI exposes the preview icon and title separately. The preview
    # icon opens a preview rather than selecting the document; tap the file row
    # (the clickable ancestor of the title) and then its Open action.
    root = ui_tree()
    title_node = next((n for n in root.iter("node")
                       if n.attrib.get("resource-id") == "android:id/title"
                       and n.attrib.get("text") == BACKUP_NAME), None)
    if title_node is None:
        raise AssertionError("Backup title node not found in Android document picker")
    def find_path(parent, target, ancestors=None):
        ancestors = ancestors or []
        if parent is target:
            return ancestors
        for child in list(parent):
            result = find_path(child, target, ancestors + [parent])
            if result is not None:
                return result
        return None
    ancestors = find_path(root, title_node) or []
    clickable_rows = [n for n in reversed(ancestors)
                      if n.tag == "node" and n.attrib.get("clickable") == "true"]
    print("BACKUP_TITLE_NODE", title_node.attrib)
    print("BACKUP_TITLE_ANCESTORS", [n.attrib for n in ancestors[-6:]])
    candidate = clickable_rows[0] if clickable_rows else title_node
    click_node(candidate)
    print("BACKUP_FILE_ROW_TAPPED", candidate.attrib)
    time.sleep(1.5)
    root = ui_tree()
    print("BACKUP_PICKER_AFTER_ROW_TAP", repr(visible(root)))
    # Some DocumentsUI versions show Open only after selecting the row.
    opened = click_part("Open",5) or click_part("열기",5) or click_part("Select",4) or click_part("선택",4)
    if not opened:
        adb("shell","input","keyevent","KEYCODE_ENTER",check=False)
        time.sleep(1.5)
    root = ui_tree()
    print("BACKUP_PICKER_AFTER_OPEN", repr(visible(root)))
    confirmation = wait_part(("백업 안의 AU들을 현재 데이터에 추가할까?", "가져온 AU는", "복원까지 완료했어", "가져온 AU"), 25)
    if any("백업 안의 AU들을 현재 데이터에 추가할까?" in item for item in confirmation):
        if not click_part("가져오기", 8):
            raise AssertionError("Import confirmation dialog did not expose its import action")
    imported_ui=wait_part(("가져온 AU는","복원까지 완료했어","가져온 AU","백업 저장"),35)
    print("BACKUP_IMPORT_RESULT", repr(imported_ui))
    print("PASS backup round-trip: exported JSON was selected and app reported restored AU data")

if __name__ == "__main__":
    main()
