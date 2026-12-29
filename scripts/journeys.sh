#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
swift build -j 3
bin=$(swift build --show-bin-path)
mkdir -p out/checks
base=$(mktemp -d "$PWD/out/checks/regression-XXXXXXXX")
dir="$base/independent/evidence-local"
mkdir -p "$dir" "$base/out/home" "$base/out/tmp"
cp Tests/JourneyTests/verify_evidence.py "$base/independent"
swiftc -j 2 -swift-version 5 -D DEBUG -parse-as-library -target arm64-apple-macosx14.0 -I "$bin/Modules" \
    Sources/Mingyi/{App,Components,Desk,Interview,Review,Selection,Sheets,Workbench}.swift \
    Tests/JourneyTests/*.swift "$bin"/ClarifyCore.build/*.swift.o -o "$base/runner"
export HOME="$base/out/home" TMPDIR="$base/out/tmp/" CFFIXED_USER_HOME="$base/out/home"
echo "Evidence $dir"
"$base/runner" --ui-check "$dir" | tee "$dir/checks.log"
"$base/runner" --ui-check "$dir" --review-restore | tee "$dir/restart.log"
python3 -B "$base/independent/verify_evidence.py" "$dir" | tee "$dir/scan.log"
grep -q '^Independent observations 98 pass 98 deviations 0$' "$dir/scan.log"
