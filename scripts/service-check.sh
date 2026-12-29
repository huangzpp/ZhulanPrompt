#!/bin/bash
set -euo pipefail
# Explicitly requested integration test. Only a uniquely named, ephemeral provider
# accepts a fixed synthetic selection, from a private pasteboard. Never activate other apps.
umask 077
cd "$(dirname "$0")/.."
pbs=/System/Library/CoreServices/pbs
reg=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister
[[ -x "$reg" && -x "$pbs" ]] || { echo "BLOCKED macOS Services tools unavailable";exit 2; }
swift build -j 3 >/dev/null
bin=$(swift build --show-bin-path)
service="MingyiProbe$(uuidgen | tr -d '-')"
work=$(mktemp -d /private/tmp/mingyi-native-XXXXXXXX)
app="$work/$service.app"
pid=""
registered=false
cleanup() {
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then kill -TERM "$pid" || true;wait "$pid" 2>/dev/null || true;fi
    if [[ "$registered" == true ]]; then "$reg" -u "$app" >/dev/null 2>&1 || true;fi
    cat "$work/provider.log" 2>/dev/null || true
    rm -rf -- "$work"
    if [[ "$registered" == true ]]; then "$pbs" -update >/dev/null 2>&1 || true;fi
}
trap cleanup EXIT
mkdir -p "$app/Contents/MacOS" "$work/home" "$work/tmp"
python3 - "$app" "$service" <<'PY'
from pathlib import Path
import sys,plistlib
root=Path(sys.argv[1]); n=sys.argv[2]
pl=plistlib.loads(Path("Resources/Info.plist").read_bytes())
pl.update(CFBundleIdentifier="com.zhulan.clarify.test."+n,CFBundleName=n,CFBundleDisplayName=n,CFBundleExecutable=n,LSUIElement=True)
pl["NSServices"][0].update(NSMenuItem={"default":n},NSPortName=n,NSTimeout="9500")
(root/"Contents"/"Info.plist").write_bytes(plistlib.dumps(pl))
PY
swiftc -swift-version 5 -parse-as-library -target arm64-apple-macosx14.0 Tests/ServiceTests/Client.swift -o "$work/client"
swiftc -j 2 -swift-version 5 -D DEBUG -D SERVICE_FIXTURE -parse-as-library -target arm64-apple-macosx14.0 -I "$bin/Modules" \
  Sources/Mingyi/{App,Components,Desk,Interview,Review,Selection,Sheets,Workbench}.swift \
  Tests/ServiceTests/Provider.swift "$bin"/ClarifyCore.build/*.swift.o -o "$app/Contents/MacOS/$service"
codesign --force --sign - "$app"
codesign --verify --strict "$app"
"$reg" -f "$app"
registered=true
HOME="$work/home" TMPDIR="$work/tmp/" CFFIXED_USER_HOME="$work/home" "$app/Contents/MacOS/$service" --ui-check "$work" >"$work/provider.log" 2>&1 &
pid=$!
for x in {1..75};do
   [[ ! -e "$work/ready" ]] || break
   kill -0 "$pid"
   sleep 0.1
done
[[ -e "$work/ready" ]]
"$pbs" -update
for n in {1..20};do
  "$pbs" -dump 2>/dev/null |grep -F "$service" >"$work/discovered" && break
  sleep 0.1
done
[[ -s "$work/discovered" ]] || { echo "Service not discovered";exit 9; }
"$work/client" "$service"
grep -q "Provider verified" "$work/provider.log"
test ! -e "$work/synthetic-store/Records"

