from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
PATCH_SRC = ROOT / "patches" / "left_toolbar_patch.py"
PATCH_DST = ROOT / "src" / "LunaTranslator" / "gui" / "left_toolbar_patch.py"
TARGET_UI = ROOT / "src" / "LunaTranslator" / "gui" / "translatorUI.py"

HOOK_MARKER = "# === LEFT_TOOLBAR_PATCH_HOOK ==="
HOOK_CODE = f"""
{HOOK_MARKER}
from gui.left_toolbar_patch import install_left_toolbar_patch
install_left_toolbar_patch(globals())
"""


def main():
    if not PATCH_SRC.exists():
        print(f"错误：找不到 {PATCH_SRC}", file=sys.stderr)
        sys.exit(1)
    if not TARGET_UI.exists():
        print(f"错误：找不到 {TARGET_UI}", file=sys.stderr)
        sys.exit(1)

    content = TARGET_UI.read_text(encoding="utf-8")
    if "class TranslatorWindow(" not in content:
        print(
            "错误：translatorUI.py 中未找到 TranslatorWindow 定义，请检查上游是否重构。",
            file=sys.stderr,
        )
        sys.exit(1)

    shutil.copy2(PATCH_SRC, PATCH_DST)
    print(f"已部署补丁模块: {PATCH_DST}")

    if HOOK_MARKER in content:
        print("translatorUI.py 已包含重定向钩子，跳过注入。")
        return

    if not content.endswith("\n"):
        content += "\n"
    content += HOOK_CODE
    TARGET_UI.write_text(content, encoding="utf-8")
    print(f"已向 {TARGET_UI} 注入重定向钩子。")


if __name__ == "__main__":
    main()
