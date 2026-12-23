from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src" / "LunaTranslator"

# 1. Lite 入口重定向：main_lite.py -> main.py
MAIN_LITE = SRC_DIR / "main_lite.py"
MAIN_PY = SRC_DIR / "main.py"

# 2. 左侧竖排按钮栏补丁：left_toolbar_patch.py -> translatorUI.py
PATCH_SRC = ROOT / "patches" / "left_toolbar_patch.py"
PATCH_DST = SRC_DIR / "gui" / "left_toolbar_patch.py"
TARGET_UI = SRC_DIR / "gui" / "translatorUI.py"

HOOK_MARKER = "# === LEFT_TOOLBAR_PATCH_HOOK ==="
HOOK_CODE = f"""
{HOOK_MARKER}
from gui.left_toolbar_patch import install_left_toolbar_patch
install_left_toolbar_patch(globals())
"""


def main():
    # --- 步骤1：重定向 main.py 到 main_lite.py ---
    if not MAIN_LITE.exists():
        print(f"错误：找不到 {MAIN_LITE}", file=sys.stderr)
        sys.exit(1)
    shutil.copy2(MAIN_LITE, MAIN_PY)
    print(f"已将 {MAIN_LITE.name} 覆盖到 {MAIN_PY}")

    # --- 步骤2：部署左侧工具栏模块并注入 translatorUI.py ---
    if not PATCH_SRC.exists():
        print(f"错误：找不到 {PATCH_SRC}", file=sys.stderr)
        sys.exit(1)
    if not TARGET_UI.exists():
        print(f"错误：找不到 {TARGET_UI}", file=sys.stderr)
        sys.exit(1)

    content = TARGET_UI.read_text(encoding="utf-8")
    if "class TranslatorWindow(" not in content:
        print("错误：translatorUI.py 中未找到 TranslatorWindow", file=sys.stderr)
        sys.exit(1)

    shutil.copy2(PATCH_SRC, PATCH_DST)
    print(f"已部署补丁模块: {PATCH_DST}")

    if HOOK_MARKER not in content:
        if not content.endswith("\n"):
            content += "\n"
        content += HOOK_CODE
        TARGET_UI.write_text(content, encoding="utf-8")
        print(f"已向 {TARGET_UI} 注入重定向钩子。")


if __name__ == "__main__":
    main()
