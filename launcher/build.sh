#!/usr/bin/env bash
# Builds "Bible Explorer.exe" (Windows x64, unsigned) from launcher/src and puts it in the repository root.
#
# Pinned toolchain: Go 1.27.5 (linux-amd64 tarball, sha256 174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91).
# Optional: go-winres v0.3.3 embeds the icon and version information (winres/). Without it the exe still works, without the icon.
#
#   GO_TARBALL=/path/to/go1.27.5.linux-amd64.tar.gz GOWINRES=/path/to/go-winres launcher/build.sh
#
# If GO_TARBALL is not given and no Go 1.27.5 is on PATH, the official tarball is downloaded from https://go.dev/dl/ and its sha256 checked.
set -euo pipefail
cd "$(dirname "$0")"; L=$PWD; ROOT=$(dirname "$L")
GO_SHA=174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91
WORK=${WORK:-$L/.toolchain}; mkdir -p "$WORK"
if [ -n "${GO_TARBALL:-}" ]; then cp "$GO_TARBALL" "$WORK/go1.27.5.linux-amd64.tar.gz"; fi
if [ ! -x "$WORK/go/bin/go" ]; then
  if [ ! -f "$WORK/go1.27.5.linux-amd64.tar.gz" ] && command -v go >/dev/null && [ "$(go env GOVERSION)" = go1.27.5 ]; then
    GO=$(command -v go)
  else
    [ -f "$WORK/go1.27.5.linux-amd64.tar.gz" ] || curl -sSfL -o "$WORK/go1.27.5.linux-amd64.tar.gz" https://go.dev/dl/go1.27.5.linux-amd64.tar.gz
    echo "$GO_SHA  $WORK/go1.27.5.linux-amd64.tar.gz" | sha256sum -c -
    tar -C "$WORK" -xzf "$WORK/go1.27.5.linux-amd64.tar.gz"
  fi
fi
GO=${GO:-$WORK/go/bin/go}
export GOTOOLCHAIN=local GOFLAGS=-mod=readonly GOPATH=${GOPATH:-$WORK/gopath}
"$GO" version
cd src
"$GO" vet ./... && GOOS=windows GOARCH=amd64 "$GO" vet ./... && "$GO" test -count=1 ./...
rm -f rsrc_windows_*.syso
if [ -n "${GOWINRES:-}" ]; then (cd winres && "$GOWINRES" make --in winres.json --arch amd64 --out ../rsrc); fi
CGO_ENABLED=0 GOOS=windows GOARCH=amd64 "$GO" build -trimpath -buildvcs=false -ldflags "-H windowsgui -s -w" -o "$ROOT/Bible Explorer.exe" .
rm -f rsrc_windows_*.syso
cd "$ROOT"; sha256sum "Bible Explorer.exe"; ls -l "Bible Explorer.exe"
