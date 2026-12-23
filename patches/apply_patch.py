from pathlib import Path
import re
import shutil
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src" / "LunaTranslator"

# 1. Lite entry redirect: main_lite.py -> main.py
MAIN_LITE = SRC_DIR / "main_lite.py"
MAIN_PY = SRC_DIR / "main.py"

# 2. Left vertical toolbar patch
PATCH_SRC = ROOT / "patches" / "left_toolbar_patch.py"
PATCH_DST = SRC_DIR / "gui" / "left_toolbar_patch.py"
TARGET_UI = SRC_DIR / "gui" / "translatorUI.py"
TARGET_BAR = SRC_DIR / "gui" / "buttonbar.py"

HOOK_MARKER = "# === LEFT_TOOLBAR_PATCH_HOOK ==="
HOOK_CODE = f"""
{HOOK_MARKER}
from gui.left_toolbar_patch import install_left_toolbar_patch
install_left_toolbar_patch(globals())
"""


def main():
    if not MAIN_LITE.exists():
        print(f"Error: {MAIN_LITE} not found", file=sys.stderr)
        sys.exit(1)
    shutil.copy2(MAIN_LITE, MAIN_PY)
    print(f"Copied {MAIN_LITE.name} -> {MAIN_PY}")

    if not PATCH_SRC.exists() or not TARGET_UI.exists():
        print("Error: patch file or translatorUI.py not found", file=sys.stderr)
        sys.exit(1)

    if TARGET_BAR.exists():
        bar_txt = TARGET_BAR.read_text(encoding="utf-8")
        fixed_bar = re.sub(
            r"(p\.setMinimumWidth\s*\(\s*self\.width\(\)\s*\*\s*1)\s*,\s*(\+\s*ui_settings\.get\()",
            r"\1 \2",
            bar_txt,
        )
        if fixed_bar != bar_txt:
            TARGET_BAR.write_text(fixed_bar, encoding="utf-8")
            print(f"Fixed comma typo in {TARGET_BAR}")

    content = TARGET_UI.read_text(encoding="utf-8")
    if "class TranslatorWindow(" not in content:
        print("Error: TranslatorWindow not found in translatorUI.py", file=sys.stderr)
        sys.exit(1)

    shutil.copy2(PATCH_SRC, PATCH_DST)
    print(f"Deployed patch module: {PATCH_DST}")

    if HOOK_MARKER not in content:
        if not content.endswith("\n"):
            content += "\n"
        content += HOOK_CODE
        TARGET_UI.write_text(content, encoding="utf-8")
        print(f"Injected hook into {TARGET_UI}")


if __name__ == "__main__":
    main()
