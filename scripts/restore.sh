#!/bin/bash
# This receiver runs next to the generated Git bundle, not in an existing checkout.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd -P)"
dest="${1:-$HOME/Developer/ZhulanPrompt}"
case "$dest" in /*) ;; *) dest="$PWD/$dest";;esac
if [[ -e "$dest" || -L "$dest" ]]; then
  echo "目标已存在，未覆盖。请指定一个新目录，例如 ./restore.sh \"\$HOME/Developer/ZhulanPrompt-Check\"" >&2
  exit 1
fi
(cd "$here" && shasum -a 256 -c SHA256SUMS)
revision=$(sed -n 's/^commit=//p' "$here/VERSION.txt")
tree=$(sed -n 's/^tree=//p' "$here/VERSION.txt")
[[ "$revision" =~ ^[[:xdigit:]]{40}$ && "$tree" =~ ^[[:xdigit:]]{40}$ ]]
mkdir -p "$(dirname "$dest")"
mkdir "$dest"
git -c core.hooksPath=/dev/null clone --quiet --branch main --origin local-transfer "$here/ZhulanPrompt.bundle" "$dest"
cd "$dest"
test "$(git rev-parse HEAD)" = "$revision"
test "$(git rev-parse 'HEAD^{tree}')" = "$tree"
git fsck --full --no-dangling
git remote remove local-transfer
shasum -a 256 -c "$here/TRACKED.sha256" >/dev/null
test -z "$(git status --short)"
echo "恢复完成  $revision"
echo "源码位置  $dest"
echo "下一步请阅读 docs/M5.md，先运行 ./scripts/check.sh --ui"
