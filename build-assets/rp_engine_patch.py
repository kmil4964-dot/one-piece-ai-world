#!/usr/bin/env python3
"""Apply the 2.5.3-compatible RP fidelity engine patch to the restored Android source."""
from __future__ import annotations
from pathlib import Path
import shutil
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: rp_engine_patch.py <project-root>")

root = Path(sys.argv[1]).resolve()
main = root / "app/src/main/java/com/onepiece/world/MainActivity.java"
assets = root / "app/src/main/assets"
if not main.is_file() or not assets.is_dir():
    raise SystemExit("MainActivity.java or app assets directory missing")

source = main.read_text(encoding="utf-8")

def replace_once(old: str, new: str, label: str) -> None:
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = source.replace(old, new, 1)

# The old retrieval path selected at most six NPCs and sent very short snippets.
replace_once(
    "for (int index : relevantCharacterIndexes(au, npcContext, 6)) {",
    "for (int index : relevantCharacterIndexes(au, npcContext, 10)) {",
    "guide NPC selection",
)
replace_once(
    "ArrayList<Integer> selectedIndexes = relevantCharacterIndexes(au, npcContext, 6);",
    "ArrayList<Integer> selectedIndexes = relevantCharacterIndexes(au, npcContext, 12);",
    "AU context NPC selection",
)
for old, new, label in (
    ("clipText(c.personality, 160)", "clipText(c.personality, 320)", "NPC personality"),
    ("clipText(c.speech, 110)", "clipText(c.speech, 220)", "NPC speech"),
    ("clipText(c.goals, 100)", "clipText(c.goals, 240)", "NPC goals"),
    ("clipText(c.knowledge, 120)", "clipText(c.knowledge, 260)", "NPC knowledge"),
    ("clipText(c.relationship, 100)", "clipText(c.relationship, 220)", "NPC relationship"),
):
    replace_once(old, new, label)

# Preserve more of the established history and the long-running state ledger.
replace_once(
    "clipText(continuityForPrompt(au.continuity, buildRecent(au.messages)), 6000)",
    "clipText(continuityForPrompt(au.continuity, buildRecent(au.messages)), 12000)",
    "continuity prompt budget",
)
replace_once(
    "return clipPreservingEnds(out.toString(), 18000);",
    "return clipPreservingEnds(out.toString(), 30000);",
    "AU context budget",
)
replace_once("final int maximumRecentCharacters = 10000;", "final int maximumRecentCharacters = 14000;", "recent context budget")
replace_once("final int historyLimit = 12000;", "final int historyLimit = 18000;", "API history budget")
replace_once("final int maximumCharacters = 14000;", "final int maximumCharacters = 18000;", "continuity ledger budget")
replace_once("int maximumChars = 9000;", "int maximumChars = 11000;", "relevant guide budget")
replace_once(
    "while (count < 24 && selected.length() < maximumChars) {",
    "while (count < 32 && selected.length() < maximumChars) {",
    "relevant guide paragraph budget",
)
replace_once("String recentTail = recent == null ? \"\" : tailText(recent, 6000);",
             "String recentTail = recent == null ? \"\" : tailText(recent, 8000);",
             "guide recent input")
replace_once("tailText(au.continuity, 4000)", "tailText(au.continuity, 7000)", "guide continuity input")
replace_once("tailText(au.continuity, 5000)", "tailText(au.continuity, 7000)", "NPC ranking continuity input")

# Add a deterministic canon-card retriever and a non-optional core instruction asset.
insert_marker = "    private String buildSystemInstructions(String relevantGuide) {"
helpers = r'''
    private String readAssetText(String assetName, int maximumCharacters) {
        try (InputStream stream = getAssets().open(assetName);
             java.io.ByteArrayOutputStream output = new java.io.ByteArrayOutputStream()) {
            byte[] buffer = new byte[4096];
            int count;
            int total = 0;
            while ((count = stream.read(buffer)) != -1) {
                total += count;
                if (total > maximumCharacters) throw new IllegalStateException("RP reference asset exceeds its safe size.");
                output.write(buffer, 0, count);
            }
            return new String(output.toByteArray(), StandardCharsets.UTF_8).trim();
        } catch (Exception error) {
            return "";
        }
    }

    private String readRpEngineCore() {
        return readAssetText("rp_engine_core.txt", 40000);
    }

    private String buildRelevantCanonReferences(AuProfile au, String recent) {
        String source = readAssetText("one_piece_canon_cards.txt", 100000);
        if (source.isEmpty()) return "";
        String recentText = recent == null ? "" : recent.toLowerCase(Locale.ROOT);
        String latest = au == null ? "" : latestUserInput(au.messages).toLowerCase(Locale.ROOT);
        String[] blocks = source.split("(?m)(?=^## )");
        ArrayList<String> selected = new ArrayList<>();
        ArrayList<Integer> scores = new ArrayList<>();
        for (String block : blocks) {
            String trimmed = block.trim();
            if (!trimmed.startsWith("## ")) continue;
            int lineEnd = trimmed.indexOf('\\n');
            if (lineEnd < 0) continue;
            String[] aliases = trimmed.substring(3, lineEnd).split("\\|");
            boolean currentMatch = false;
            boolean historyMatch = false;
            for (String alias : aliases) {
                String key = alias.trim().toLowerCase(Locale.ROOT);
                if (key.isEmpty()) continue;
                if (latest.contains(key)) currentMatch = true;
                else if (recentText.contains(key)) historyMatch = true;
            }
            boolean commonCard = aliases.length > 0 && aliases[0].contains("공통");
            if (!currentMatch && !historyMatch && !commonCard) continue;
            selected.add(trimmed);
            scores.add(currentMatch ? 100 : (commonCard ? 50 : 10));
        }
        ArrayList<Integer> order = new ArrayList<>();
        for (int i = 0; i < selected.size(); i++) order.add(i);
        Collections.sort(order, (a, b) -> {
            int byCurrentTurn = Integer.compare(scores.get(b), scores.get(a));
            return byCurrentTurn != 0 ? byCurrentTurn : Integer.compare(a, b);
        });
        StringBuilder out = new StringBuilder("[현재 장면에 실제로 관련된 원작 캐릭터 참고 카드 — AU 변경은 활성 AU 데이터 우선]\n");
        int appended = 0;
        for (int index : order) {
            if (appended >= 10 || out.length() >= 8500) break;
            String card = selected.get(index);
            if (out.length() + card.length() + 2 > 8500) continue;
            out.append("\n").append(card).append("\n");
            appended++;
        }
        return appended == 0 ? "" : out.toString();
    }

'''
if source.count(insert_marker) != 1:
    raise SystemExit("system instruction insertion point missing or duplicated")
source = source.replace(insert_marker, helpers + insert_marker, 1)

# Attach only the cards relevant to this scene, and keep the core rules always on.
replace_once(
    "String relevantGuide = buildRelevantGuide(requestProfile, recent);\n                String systemInstructions = buildSystemInstructions(relevantGuide);",
    "String relevantGuide = buildRelevantGuide(requestProfile, recent);\n"
    "                String relevantCanon = buildRelevantCanonReferences(requestProfile, recent);\n"
    "                String systemInstructions = buildSystemInstructions(relevantGuide + (relevantCanon.isEmpty() ? \"\" : \"\\n\\n\" + relevantCanon));",
    "system prompt assembly",
)
old_return = '''        if (relevantGuide != null && !relevantGuide.trim().isEmpty()) {
            instructions.append("\\n").append(relevantGuide);
        }
        return instructions.toString();
'''
new_return = '''        if (relevantGuide != null && !relevantGuide.trim().isEmpty()) {
            instructions.append("\\n").append(relevantGuide);
        }
        String rpCore = readRpEngineCore();
        if (!rpCore.isEmpty()) {
            instructions.append("\\n\\n[항상 적용되는 원작고증 실행 엔진 — 장면별 발췌보다 우선]\\n")
                .append(rpCore);
        } else {
            instructions.append("\\n\\n[경고] 원작고증 실행 엔진 리소스를 읽지 못했다. 캐릭터별 세부를 추측으로 확정하지 말고, 미확정 정보는 미정으로 유지한다.\\n");
        }
        return instructions.toString();
'''
replace_once(old_return, new_return, "always-on RP engine attachment")

main.write_text(source, encoding="utf-8")

# Assets are repository-managed files and are copied into the Android APK on every build.
repo_assets = Path(__file__).resolve().parent
for name in ("rp_engine_core.txt", "one_piece_canon_cards.txt"):
    candidate = repo_assets / name
    if not candidate.is_file():
        raise SystemExit(f"Missing repository RP asset: {candidate}")
    shutil.copyfile(candidate, assets / name)

# Increment the Android versionCode without changing applicationId or versionName.
gradle = root / "app/build.gradle.kts"
gradle_text = gradle.read_text(encoding="utf-8")
if 'applicationId = "com.onepiece.world.v253"' not in gradle_text:
    raise SystemExit("Unexpected applicationId; refusing to break upgrade compatibility")
if "versionCode = 31" in gradle_text:
    gradle_text = gradle_text.replace("versionCode = 31", "versionCode = 32", 1)
elif "versionCode = 32" not in gradle_text:
    raise SystemExit("Unexpected app versionCode")
gradle.write_text(gradle_text, encoding="utf-8")

print("PASS RP fidelity patch: always-on core, scene-matched canon cards, expanded NPC/continuity context")
print("PASS package compatibility: com.onepiece.world.v253 / versionCode 32 / versionName 2.5.3")
