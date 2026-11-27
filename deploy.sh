#!/usr/bin/env bash
# Build the website and publish it on https://marcinplodzien.github.io/
#
# Usage:  ./deploy.sh                      build, commit with a default message, push
#         ./deploy.sh "Add new paper"      same, with your own commit message
#         ./deploy.sh --offline [message]  build without fetching abstracts/BibTeX
#
# GitHub Pages serves the docs/ folder of the main branch; the site updates
# about a minute after the push (Ctrl+Shift+R in the browser if it looks old).
set -euo pipefail
cd "$(dirname "$0")"

BUILD_ARGS=()
if [[ "${1:-}" == "--offline" ]]; then
    BUILD_ARGS+=(--offline)
    shift
fi
MSG="${1:-Update site $(date +%Y-%m-%d)}"

echo "== Building"
python3 build.py "${BUILD_ARGS[@]}"

if [[ -z "$(git status --porcelain)" ]]; then
    echo "== Nothing changed since the last deployment; nothing to push."
    exit 0
fi

echo "== Changes"
git status --short
git add -A
git commit -q -m "$MSG"

echo "== Pushing"
git push -q origin main

echo "== Done: https://marcinplodzien.github.io/ updates in about a minute."
