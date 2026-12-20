#!/usr/bin/env python3
"""OpenRouter invalid-credential HTTP response test on the disposable emulator."""
from __future__ import annotations
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE="com.onepiece.world.v253"
ACTIVITY=f"{PACKAGE}/com.onepiece.world.MainActivity"

def adb(*args: str, check: bool=True) -> str:
    p=subprocess.run(["adb",*args],capture_output=True,text=True)
    if check and p.returncode:
        raise RuntimeError(f"adb {' '.join(args)} failed: {p.stdout}\n{p.stderr}")
    return p.stdout+p.stderr

def tree() -> ET.Element:
    adb("shell","uiautomator","dump","/sdcard/opaw-openrouter.xml")
    return ET.fromstring(adb("exec-out","cat","/sdcard/opaw-openrouter.xml"))

def nodes(root):
    return [n for n in root.iter("node") if n.attrib.get("text") or n.attrib.get("content-desc")]

def vals(root):
    return [n.attrib.get("text","") or n.attrib.get("content-desc","") for n in nodes(root)]

def click(target: str, timeout: int=12):
    end=time.time()+timeout
    while time.time()<end:
        root=tree()
        found=[n for n in nodes(root) if target.lower() in (n.attrib.get("text","")+" "+n.attrib.get("content-desc","")).lower()]
        if found:
            n=next((x for x in found if x.attrib.get("clickable")=="true"),found[0])
            m=re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",n.attrib.get("bounds",""))
            if not m: raise AssertionError(f"Missing bounds for {target}: {n.attrib}")
            x1,y1,x2,y2=map(int,m.groups())
            adb("shell","input","tap",str((x1+x2)//2),str((y1+y2)//2))
            time.sleep(0.7)
            print("OPENROUTER_CLICK",target)
            return
        time.sleep(0.4)
    raise AssertionError(f"UI control not found: {target}; visible={vals(tree())}")

def edit(index: int, value: str):
    root=tree()
    es=[n for n in root.iter("node") if n.attrib.get("class")=="android.widget.EditText"]
    if len(es)<=index: raise AssertionError(f"EditText index {index} missing; count={len(es)}")
    m=re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",es[index].attrib.get("bounds",""))
    if not m: raise AssertionError("EditText bounds missing")
    x1,y1,x2,y2=map(int,m.groups())
    adb("shell","input","tap",str((x1+x2)//2),str((y1+y2)//2))
    adb("shell","input","keyevent","KEYCODE_CTRL_A",check=False)
    adb("shell","input","text",value)
    time.sleep(0.4)

adb("wait-for-device")
adb("shell","am","force-stop",PACKAGE,check=False)
adb("shell","am","start","-W","-n",ACTIVITY)
end=time.time()+20
while time.time()<end:
    if any("ONE PIECE AI WORLD 2.5.3" in x for x in vals(tree())): break
    time.sleep(0.5)
else: raise AssertionError("App did not start")
click("API 설정")
click("OpenAI")
click("OpenRouter")
edit(0,"sk-or-v1-invalid-automation")
edit(1,"openai/gpt-4o-mini")
adb("shell","input","keyevent","4",check=False)
click("현재 입력값으로 API 연결 테스트")
end=time.time()+25
result=[]
while time.time()<end:
    result=vals(tree())
    joined=" ".join(result).lower()
    if ("401" in joined or "unauthorized" in joined or "no auth credentials" in joined or "api 연결 실패" in joined):
        break
    time.sleep(0.7)
print("OPENROUTER_INVALID_KEY_RESULT",repr(result))
joined=" ".join(result).lower()
if not any(t in joined for t in ("401","unauthorized","no auth credentials","api 연결 실패","api 오류")):
    raise AssertionError("OpenRouter did not return a recognizable authentication/provider error")
log=adb("logcat","-d","-t","5000")
if "FATAL EXCEPTION" in log and PACKAGE in log:
    raise AssertionError("FATAL EXCEPTION during OpenRouter test")
print("PASS OpenRouter invalid-credential request and error UI; no app crash")
