name: Sync Upstream and Patch

on:
  schedule:
    - cron: '0 4 * * *'
  workflow_dispatch:

permissions:
  contents: write

jobs:
  sync-and-patch:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Merge upstream and re-apply patches
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "github-actions[bot]@users.noreply.github.com"

          git remote add upstream https://github.com/HIllya51/LunaTranslator.git || true
          git fetch upstream main

          # 合并上游；如果 main.py / translatorUI.py / buttonbar.py 冲突，优先用上游新版，下面脚本会重新覆盖/注入
          git merge upstream/main --no-edit || {
            git checkout upstream/main -- src/LunaTranslator/main.py src/LunaTranslator/gui/translatorUI.py src/LunaTranslator/gui/buttonbar.py
            git add src/LunaTranslator/main.py src/LunaTranslator/gui/translatorUI.py src/LunaTranslator/gui/buttonbar.py
            git commit --no-edit
          }

          python patches/apply_patch.py

          git add -A
          if git diff --cached --quiet; then
            echo "无新变更"
            exit 0
          fi
          git commit -m "chore: sync upstream and apply lite + left toolbar patch"
          git push origin main
