#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 022
export LC_ALL=en_US.UTF-8
test "$(uname -s)" = Darwin || { echo "需要 macOS 14 或更高版本" >&2; exit 1; }
mkdir -p out
tmp=$(mktemp -d "$PWD/out/build-XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
name="逐岚·明意.app"
app="$tmp/$name"
swift build -c release --product Mingyi -j 3
bin=$(swift build -c release --show-bin-path)
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
install -m 755 "$bin/Mingyi" "$app/Contents/MacOS/Mingyi"
install -m 644 Resources/Info.plist "$app/Contents/Info.plist"
plutil -lint "$app/Contents/Info.plist"
swift scripts/make-icon.swift "$tmp/Mingyi.iconset"
iconutil -c icns "$tmp/Mingyi.iconset" -o "$app/Contents/Resources/Mingyi.icns"
codesign --force --sign - --identifier com.zhulan.clarify "$app"
codesign --verify --deep --strict "$app"
dest="$PWD/out/$name"
if [[ -L "$dest" ]];then echo "构建目录为链接，已停止" >&2;exit 1;fi
if [[ -e "$dest" ]];then
  [[ "$(plutil -extract CFBundleIdentifier raw -o - "$dest/Contents/Info.plist")" == "com.zhulan.clarify" ]]
  mv "$dest" "$tmp/previous.app"
fi
if ! mv "$app" "$dest"; then
  if [[ -d "$tmp/previous.app" && ! -e "$dest" ]]; then mv "$tmp/previous.app" "$dest"; fi
  exit 1
fi
echo "应用已生成  $dest"
