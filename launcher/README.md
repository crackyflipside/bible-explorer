# Bible Explorer.exe launcher (Windows)

Source of the Windows launcher `Bible Explorer.exe` in the repository root. It is written in Go and uses only the Go standard library plus `golang.org/x/sys`.

## What it does

- Finds its own folder (the app root), so the folder can be anywhere.
- Finds Python 3.11 or newer: `python\` in the app root, the `py` launcher (`py -3.11`), `python` on PATH (the Microsoft Store stub is skipped), the standard per-user install, then the standard Program Files install.
- Starts the server through `pc\BibleExplorer.ps1`, passing the Python it found and the browser to open (`-Browser`).
- Uses an Ollama that already answers on 127.0.0.1:11434, or starts `ollama\ollama.exe` from the app root. `--stop` stops only the Ollama it started (checked by pid, program path and creation time).
- Reads the port from `app\config.json` (default 8796).
- Asks on the first start which browser to use and saves the answer in `config\launcher.json`.
- Writes only inside the app root.

## Browser choice

| Saved value | What opens |
|---|---|
| `default` | The system default browser, opened plainly. |
| `ungoogled-chromium` | `browser\ungoogled-chromium\chrome.exe`, `browser\chrome.exe`, or `browser\<one subfolder>\chrome.exe`; then Chromium on PATH or in the standard install folders; then Mozilla Firefox (PATH or standard install folders, with its own profile in `browser-profile-firefox\`); then the default browser. |
| `firefox` | Mozilla Firefox if installed, otherwise the same search. |
| a path | That browser program. |

If the private open-source browser is chosen and none is found, the launcher offers the pinned download:

- URL: `https://github.com/ungoogled-software/ungoogled-chromium-windows/releases/download/158.0.8127.107-1.1/ungoogled-chromium_158.0.8127.107-1.1_windows_x64.zip`
- SHA256: `962185d5444fd0fa852b0d4ccbf1773a55c1797394621c087c85464cfc7b3cb4`

A progress window shows the download and lets you cancel. The SHA256 is checked before extraction; a mismatch is refused, the file is deleted, and the reason is shown. You can retry or cancel. The archive is extracted into `browser\` and placed at `browser\ungoogled-chromium\`. Unsafe paths inside the archive are refused. `--install-browser` does the same on demand.

Flags: `--stop`, `--quiet`, `--no-browser`, `--choose-browser`, `--install-browser`, `--help`.

## Build

Pinned toolchain: Go 1.27.5, linux-amd64 tarball sha256 `174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91`. Optional: go-winres v0.3.3 for the icon and version information.

    GOWINRES=/path/to/go-winres launcher/build.sh

The script runs `go vet` and `go test`, embeds the resources, and builds with:

    CGO_ENABLED=0 GOOS=windows GOARCH=amd64 go build -trimpath -buildvcs=false -ldflags "-H windowsgui -s -w" -o "Bible Explorer.exe" .

Result: 7,385,600 bytes, SHA256 `917a8391934480e66a3ff42c9e4448b49e28e31469856e3bc5952fe438297f68`.

## Tests

`go test ./...` in `launcher/src` covers Python search order, port from config, Ollama paths inside the app folder, pid-record checks, browser search order (Chrome and Edge are never picked), saved choices, config round trip, download + SHA256 check + extract, a corrupted download, cancel, and zip-slip refusal. `realzip_test.go` runs the same install path against the real pinned zip when `BE49_REAL_BASE` points at a local HTTP server that serves it as `good.zip` and a corrupted copy as `bad.zip`.
