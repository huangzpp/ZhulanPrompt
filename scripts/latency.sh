#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
dest=$(mktemp -d /private/tmp/mingyi-measure-XXXXXXXX)
trap 'rm -rf -- "$dest"' EXIT
xcrun swiftc -swift-version 5 -j 2 -O Sources/ClarifyCore/*.swift Tests/LatencyTests/main.swift -o "$dest/latency"
"$dest/latency" "$@"
