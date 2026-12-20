#!/usr/bin/env python3
"""Static and structural regression checks for the One Piece AI World RP fidelity engine."""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
main_path = root / "app/src/main/java/com/onepiece/world/MainActivity.java"
gradle_path = root / "app/build.gradle.kts"
assets = root / "app/src/main/assets"
main = main_path.read_text(encoding="utf-8")
gradle = gradle_path.read_text(encoding="utf-8")
core = (assets / "rp_engine_core.txt").read_text(encoding="utf-8")
cards = (assets / "one_piece_canon_cards.txt").read_text(encoding="utf-8")

required_main = [
    "buildRelevantCanonReferences",
    "readRpEngineCore",
    "readAssetText",
    "relevantCharacterIndexes(au, npcContext, 12)",
    "clipText(c.personality, 320)",
    "clipText(c.speech, 220)",
    "clipText(c.goals, 240)",
    "clipText(c.knowledge, 260)",
    "clipText(c.relationship, 220)",
    "clipText(continuityForPrompt(au.continuity, buildRecent(au.messages)), 12000)",
    "return clipPreservingEnds(out.toString(), 30000);",
    "buildSystemInstructions(relevantGuide +",
    "latestUserInput(au.messages)",
]
for needle in required_main:
    if needle not in main:
        raise SystemExit(f"FAIL MainActivity missing RP engine integration: {needle}")

required_core = [
    "[RP ENGINE CORE v2",
    "원작 캐릭터 재현",
    "NPC 독립 판단과 정보 한계",
    "렌의 통제권과 사건 판정",
    "장기 연속성: S / M / P / O",
    "매 응답 직전 내부 점검",
]
for needle in required_core:
    if needle not in core:
        raise SystemExit(f"FAIL always-on RP core missing section: {needle}")

required_cards = [
    "## 카이도|Kaido",
    "## 야마토|Yamato",
    "## 울티|Ulti",
    "## 페이지원|Page One",
    "## 히요리|Kozuki Hiyori",
    "## 덴지로|쿄시로",
    "## 킹|King",
    "## 퀸|Queen",
    "## 사사키|Sasaki",
    "## 후즈 후|Who's Who",
    "## 루피|Monkey D. Luffy",
    "## 잭|Jack",
    "## 블랙마리아|Black Maria",
    "## 빅 맘|Charlotte Linlin",
    "## 오로치|Kurozumi Orochi",
    "## 모모노스케|Kozuki Momonosuke",
    "## 킨에몬|Kin'emon",
    "## 조로|Roronoa Zoro",
    "## 나미|Nami",
]
for needle in required_cards:
    if needle not in cards:
        raise SystemExit(f"FAIL canon card missing: {needle}")

# These AU-specific guardrails prevent a canon card from overwriting confirmed user settings.
for needle in (
    "활성 AU가 비능력자라고 확정하면 해당 AU에서만 열매",
    "활성 AU가 현재 직책·소속·패배·합류 여부를 다르게 정하면",
    "미성년 설정에서는 비성적인 미성숙한 호감",
    "활성 AU 시간축",
    "다른 AU",
):
    if needle not in core + cards:
        raise SystemExit(f"FAIL AU/canon override guard missing: {needle}")

if 'split("\\\\|")' not in main:
    raise SystemExit("FAIL canon-card alias delimiter parsing")
for forbidden in ("현재 AU에서 11세이며 이스트블루", "현재 AU에서는 비성적인", "현재 AU의 첫사랑"):
    if forbidden in cards:
        raise SystemExit(f"FAIL canon cards hardcode a specific AU: {forbidden}")

if 'applicationId = "com.onepiece.world.v253"' not in gradle:
    raise SystemExit("FAIL applicationId changed; this would isolate existing app data")
if "versionCode = 32" not in gradle or 'versionName = "2.5.3"' not in gradle:
    raise SystemExit("FAIL expected 2.5.3 compatible upgrade versionCode 32")

# Ensure core rules are inserted into every system prompt, not selected probabilistically.
if main.count('readRpEngineCore()') < 2:
    raise SystemExit("FAIL RP core asset is not always attached to the system prompt")
if 'app/src/main/assets/rp_engine_core.txt' in str(main_path):
    raise SystemExit("FAIL test fixture path unexpectedly embedded into app source")

print("PASS RP engine static tests: always-on core, scene-matched canon cards, expanded NPC/continuity budget")
print("PASS active AU guardrails: Kaido no-fruit AU, Shinuchi rank, ages, Ren control, independent NPCs")
print("PASS update compatibility: com.onepiece.world.v253 / versionCode 32 / versionName 2.5.3")
