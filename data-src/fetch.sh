#!/usr/bin/env bash
# Pinned downloads. Each GitHub source is fetched as a tarball at a fixed commit; sha256 recorded in SHA256SUMS.
set -euo pipefail
cd "$(dirname "$0")"
gh() { local name=$1 repo=$2 sha=$3; [ -f "$name-$sha.tar.gz" ] || curl -fsSL -o "$name-$sha.tar.gz" "https://codeload.github.com/$repo/tar.gz/$sha"; }
gh morphhb openscriptures/morphhb db6c5c9b46b8f39346f10915ddb1a70dcd429901
gh stepbible-data STEPBible/STEPBible-Data 5de0a47f35f0fc13dfe1430d104e5db8a4285f9c
gh sblgnt morphgnt/sblgnt aaed91e57c8e4a8dc9a2383e129ca5e75fe6393d
gh strongs openscriptures/strongs 0acd2f251c2d35ff8db2dece4e0593979d3ac223
gh theographic robertrouse/theographic-bible-metadata 4886c5adb73e2237463cc35d3e97cb4a8614fabd
gh openbible-geocoding openbibleinfo/Bible-Geocoding-Data 7eb18a5ee62f27b9b93bd6689ea272d76dd23b8f
# Unversioned files: pinned by sha256 + fetch date in SHA256SUMS / LICENSES.md
for f in eng-kjv2006_vpl.zip eng-asv_vpl.zip eng-web_vpl.zip; do [ -f "$f" ] || curl -fsSL -o "$f" "https://ebible.org/Scriptures/$f" || echo "FAILED $f"; done
[ -f openbible-cross-references.zip ] || curl -fsSL -o openbible-cross-references.zip https://a.openbible.info/data/cross-references.zip
sha256sum *.tar.gz *.zip > SHA256SUMS
