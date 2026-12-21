#!/usr/bin/env bash
# 自動チェックの結果をリポジトリに保存し、公開ページを作り直してもらう（GitHub Actions から動く）
set -euo pipefail
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add new.json auto/state.json index.json stats.json desc
if git diff --cached --quiet; then echo "変わったところはありません"; exit 0; fi
git commit -q -m "新着動画の自動チェック"
for i in 1 2 3; do
  if git push -q; then
    # 自動の保存ではページが作り直されないので、明示的に頼む
    gh api -X POST "repos/${GITHUB_REPOSITORY}/pages/builds" --silent
    echo "反映を頼みました"; exit 0
  fi
  git pull -q --rebase   # ちょうど同時にファイルが上げられたとき
done
echo "保存できませんでした"; exit 1
