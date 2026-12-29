#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
swift build -j 3
bin=$(swift build --show-bin-path)
mkdir -p out/checks
work=$(mktemp -d "$PWD/out/checks/expanded-XXXXXXXX")
mkdir -p "$work"/{home,tmp,evidence}
echo "Evidence $work"
swiftc -j 2 -swift-version 5 -D DEBUG -parse-as-library -target arm64-apple-macosx14.0 -I "$bin/Modules" \
  Sources/Mingyi/{App,Components,Desk,Interview,Review,Selection,Sheets,Workbench}.swift \
  Tests/BoundaryTests/Probe.swift "$bin"/ClarifyCore.build/*.swift.o -o "$work/runner"
swiftc -swift-version 5 -parse-as-library -target arm64-apple-macosx14.0 -I "$bin/Modules" Tests/BoundaryTests/DecodeCases.swift "$bin"/ClarifyCore.build/*.swift.o -o "$work/decoder"
export HOME="$work/home" TMPDIR="$work/tmp/" CFFIXED_USER_HOME="$work/home"
"$work/decoder" |tee "$work/decode.log"
"$work/runner" --ui-check "$work/evidence" | tee "$work/first.log"
"$work/runner" --ui-check "$work/evidence" --restart-probe | tee "$work/restart.log"
awk '/^PASS /{if(seen[$2]++)bad=1; n++} /^FAIL /{bad=1} END{print "Independent boundary checks",n,"/ 37";exit (n!=37 || bad)}' "$work"/{decode,first,restart}.log
