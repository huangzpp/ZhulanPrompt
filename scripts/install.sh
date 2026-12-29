#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ "${1:-}" == "--built" ]] || ./scripts/build.sh
name="逐岚·明意.app"
sourceApp="$PWD/out/$name"
dest="$HOME/Applications/$name"
mkdir -p "$HOME/Applications"
codesign --verify --deep --strict "$sourceApp"
[[ ! -L "$dest" ]] || { echo "目标为链接，停止" >&2; exit 1; }
temp=$(mktemp -d "$HOME/Applications/.mingyi-install-XXXXXXXX")
trap 'rm -rf -- "$temp"' EXIT
ditto "$sourceApp" "$temp/$name"
codesign --verify --deep --strict "$temp/$name"
backup=""
if [[ -e "$dest" ]]; then
  [[ "$(plutil -extract CFBundleIdentifier raw -o - "$dest/Contents/Info.plist")" == "com.zhulan.clarify" ]] || { echo "已有其他应用，未覆盖" >&2; exit 1; }
  if diff -qr "$temp/$name" "$dest" >/dev/null; then echo "明意已是当前版本"; exit 0; fi
  if pgrep -x Mingyi >/dev/null 2>&1; then echo "请先退出正在运行的明意再更新，保留原版本" >&2; exit 1; fi
  bdir="$HOME/Library/Application Support/ZhulanPrompt/AppBackups"
  mkdir -p "$bdir"
  backup="$bdir/$(date +%Y%m%d-%H%M%S).app.backup"
  [[ ! -e "$backup" ]]
  mv "$dest" "$backup"
  echo "保留旧版  $backup"
fi
if ! mv "$temp/$name" "$dest";then
  if [[ -n "$backup" && ! -e "$dest" ]];then mv "$backup" "$dest";fi
  exit 1
fi
codesign --verify --deep --strict "$dest"
echo "已安装  $dest"
