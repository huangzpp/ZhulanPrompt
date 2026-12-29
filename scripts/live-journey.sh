#!/bin/bash
# One synthetic request using existing ChatGPT quota. No user material.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
swift build -j 3
bin=$(swift build --show-bin-path)
"$bin/MingyiChecks" --login
mkdir -p out/checks
dest=$(mktemp -d "$PWD/out/checks/live-XXXXXXXX")
echo "合成样例联机试用  $dest"
"$bin/Mingyi" --ui-check "$dest" --live-journey | tee "$dest/verification.log"
