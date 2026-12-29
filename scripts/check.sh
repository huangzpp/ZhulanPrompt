#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
swift build -j 3
bin=$(swift build --show-bin-path)
"$bin/MingyiChecks"
"$bin/MingyiChecks" --isolation
plutil -lint Resources/Info.plist
if [[ "${1:-}" == "--ui" ]]; then
  mkdir -p out/checks
  dest=$(mktemp -d "$PWD/out/checks/windows-XXXXXXXX")
  "$bin/Mingyi" --ui-check "$dest"
  echo "合成样例窗口截图  $dest"
elif [[ "${1:-}" == "--live" ]]; then
  "$bin/MingyiChecks" --probe
  "$bin/MingyiChecks" --live-guards
elif [[ -n "${1:-}" ]]; then
  echo "请使用 check.sh、check.sh --ui 或 check.sh --live" >&2
  exit 2
fi
