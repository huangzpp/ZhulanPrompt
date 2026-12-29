#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export COPYFILE_DISABLE=1
[[ "$(git branch --show-current)" == "main" ]]
if [[ -n "$(git status --porcelain)" ]];then echo "请先核对并提交待交付的源码。" >&2;exit 1;fi
git fsck --full --no-dangling
if git rev-list --objects HEAD | cut -d ' ' -f2- | grep -Ei '(^|/)(\.env(\..+)?|\.private|out|\.build|\.codex|auth\.json|Records|\.DS_Store|frozen\.json|controls\.json|preferences\.json|.*\.(pem|p12|key|sqlite|db|trace|log))(/|$)' >/dev/null;then
  echo "发现不应进入历史包的路径，已停下。" >&2;exit 1
fi
rev=$(git rev-parse HEAD)
version=$(plutil -extract CFBundleShortVersionString raw -o - Resources/Info.plist)
label="Mingyi-M5-$version-$(git rev-parse --short=10 HEAD)"
mkdir -p out
stage=$(mktemp -d "$PWD/out/stage-XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
dest="$stage/$label"
mkdir "$dest"
git bundle create "$dest/ZhulanPrompt.bundle" refs/heads/main
git bundle verify "$dest/ZhulanPrompt.bundle"
git ls-files -z | xargs -0 shasum -a 256 > "$dest/TRACKED.sha256"
{
  echo "application=ZhulanPrompt"
  echo "version=$version"
  echo "commit=$rev"
  echo "tree=$(git rev-parse HEAD^{tree})"
  echo "created_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "built_on=$(uname -m) macOS $(sw_vers -productVersion)"
  swift --version
} > "$dest/VERSION.txt"
cp docs/M5.md "$dest/START-HERE.md"
cp README.md "$dest/USAGE.md"
cp scripts/restore.sh "$dest/restore.sh"
(
  cd "$dest"
  shasum -a 256 START-HERE.md USAGE.md VERSION.txt TRACKED.sha256 ZhulanPrompt.bundle restore.sh > SHA256SUMS
  shasum -a 256 -c SHA256SUMS
)
(
  cd "$stage"
  tar -czf "$label.tar.gz" "$label"
  shasum -a 256 "$label.tar.gz" > "$label.tar.gz.sha256"
)
for output in "$label.tar.gz" "$label.tar.gz.sha256";do
  [[ ! -L "out/$output" && ! -e "out/$output" ]] || { echo "同版交接包已存在，未覆盖。" >&2;exit 1; }
done
mv "$stage/$label.tar.gz" "$stage/$label.tar.gz.sha256" out/
echo "交接包  $PWD/out/$label.tar.gz"
