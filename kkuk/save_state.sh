#!/usr/bin/env bash
set -euo pipefail

git config user.name "kkuk-bot"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add kkuk/state.json kkuk/jobs
if [[ -f kkuk/ig_token.enc ]]; then
  git add kkuk/ig_token.enc
fi
if git diff --cached --quiet; then
  exit 0
fi
git commit -q -m "kkuk: 기록 [skip ci]"
for i in 1 2 3 4; do
  if git pull -q --rebase origin "$1" && git push -q origin "HEAD:refs/heads/$1"; then
    exit 0
  fi
  sleep "$((i * 5))"
done
exit 1
