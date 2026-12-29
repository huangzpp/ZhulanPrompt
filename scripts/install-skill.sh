#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
src="$PWD/skills/mingyi"
dest="${CODEX_HOME:-$HOME/.codex}/skills/mingyi"
mkdir -p "$(dirname "$dest")"
if [[ -e "$dest" || -L "$dest" ]]; then
  if diff -qr "$src" "$dest" >/dev/null; then echo "明意 Skill 已是当前版本"; exit 0; fi
  if [[ "${1:-}" != "--update" || -L "$dest" ]]; then echo "已有不同版本，未覆盖。先核对内容，再以 --update 备份更新。" >&2; exit 1; fi
  backup="$HOME/Library/Application Support/ZhulanPrompt/SkillBackups/$(date +%Y%m%d%H%M%S)"
  mkdir -p "$(dirname "$backup")"; [[ ! -e "$backup" ]]
  mv "$dest" "$backup"
fi
trap 'if [[ ! -e "$dest" && -n "${backup:-}" ]]; then mv "$backup" "$dest"; fi' ERR
ditto "$src" "$dest"
diff -qr "$src" "$dest"
echo "✓ 已安装 $dest"
