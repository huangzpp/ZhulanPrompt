#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
swift build -j 3
bin=$(swift build --show-bin-path)
mkdir -p out/checks
work=$(mktemp -d "$PWD/out/checks/followup-XXXXXXXX")
mkdir -p "$work"/{home,tmp}
echo "Evidence $work"
swiftc -j 2 -swift-version 5 -parse-as-library -target arm64-apple-macosx14.0 -I "$bin/Modules" \
    Tests/FollowupTests/Decode.swift "$bin"/ClarifyCore.build/*.swift.o -o "$work/decoder"
"$work/decoder" | tee "$work/decode.log"
for driver in Compare Followup; do
    swiftc -j 2 -swift-version 5 -D DEBUG -parse-as-library -target arm64-apple-macosx14.0 -I "$bin/Modules" \
        Sources/Mingyi/{App,Components,Desk,Interview,Review,Selection,Sheets,Workbench}.swift \
        "Tests/FollowupTests/$driver.swift" "$bin"/ClarifyCore.build/*.swift.o -o "$work/$driver"
    folder="$work/$driver-evidence"
    mkdir "$folder"
    if [[ "$driver" == Compare ]];then
        sed -n '/let lines=\[/,/^[[:space:]]*\]/p' Tests/JourneyTests/ExtraCases.swift | sed -n 's/^[[:space:]]*"\(.*\)",*$/\1/p' > "$folder/clear.txt"
    fi
    for mode in first resume; do
        env HOME="$work/home" TMPDIR="$work/tmp/" CFFIXED_USER_HOME="$work/home" \
            "$work/$driver" --ui-check "$folder" "--$mode" | tee "$work/$driver-$mode.log"
    done
done
python3 -I - "$work" <<'PY'
from pathlib import Path
import sys
root=Path(sys.argv[1])
want={'XN1','XN4'}|{'XC%02d'%n for n in range(1,13)}
for key,limit in [('XB',5),('XE',7),('XD',3),('XA',4),('XP',6),('XT',3),('XV',2)]:
    want.update(key+str(n) for n in range(1,limit+1))
logs=[s for f in root.glob("*.log") for s in f.read_text().splitlines()]
failures=[s for s in logs if s.startswith(("FAIL ","HARNESS ERROR"))]
if failures:
    raise SystemExit("Errors in independent probes: "+str([s.split()[:2] for s in failures]))
passed=[s.split()[1] for s in logs if s.startswith("PASS ")]
assert len(want)==44 and len(passed)==len(want) and set(passed)==want, sorted(want-set(passed))
for name in ["XP1","XP2","XP3","XP4","XP5","XP6"]:
    data=[f.read_text() for f in root.glob("*-evidence/"+name+"/Records/*.json")]
    if name in ("XP1","XP2","XP3"):assert not data
    else:assert len(data)==1 and "只回复测试" in data[0] and not any(x in data[0] for x in ("recheck72","1380000"))
print("Independent follow-up checks 44 / 44. Disk snapshots checked.")
PY
