#!/usr/bin/env bash
# Verify a Tarjim release: check the minisign signature over SHA256SUMS, then
# verify every artifact's checksum. Exits non-zero on any mismatch.
#
# Usage:  scripts/verify-release.sh [DIR]
#   DIR holds the downloaded release files (SHA256SUMS, SHA256SUMS.minisig,
#   the .whl/.tar.gz, sbom.cdx.json). Default: current directory.
# Public key: $MINISIGN_PUB, else ./minisign.pub in DIR, else the one in this repo.
set -euo pipefail

dir="${1:-.}"
repo_pub="$(cd "$(dirname "$0")/.." && pwd)/minisign.pub"
pub="${MINISIGN_PUB:-}"
[ -z "$pub" ] && [ -f "$dir/minisign.pub" ] && pub="$dir/minisign.pub"
[ -z "$pub" ] && [ -f "$repo_pub" ] && pub="$repo_pub"

command -v minisign >/dev/null 2>&1 || { echo "error: install minisign first" >&2; exit 1; }
[ -n "$pub" ] && [ -f "$pub" ] || { echo "error: no minisign.pub found (set MINISIGN_PUB)" >&2; exit 1; }

cd "$dir"
[ -f SHA256SUMS ] && [ -f SHA256SUMS.minisig ] || { echo "error: SHA256SUMS(.minisig) missing in $dir" >&2; exit 1; }

minisign -V -p "$pub" -m SHA256SUMS
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum -c SHA256SUMS
else
  shasum -a 256 -c SHA256SUMS   # macOS
fi
echo "OK: signature and checksums verified"
