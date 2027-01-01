package main

import (
	"archive/zip"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// ---------------------------------------------------------------- paths and Python

func TestAppRootAndPort(t *testing.T) {
	if got := appRootOf(filepath.Join("a", "b c", "Bible Explorer.exe")); got != filepath.Join("a", "b c") {
		t.Fatal(got)
	}
	root := t.TempDir()
	if appPort(root) != 8796 {
		t.Fatal("missing config must give 8796")
	}
	os.MkdirAll(filepath.Join(root, "app"), 0o755)
	for _, c := range []struct {
		body string
		want int
	}{{"{\"port\": 8801}", 8801}, {"{\"port\": \"8802\"}", 8802}, {"{\"port\": 0}", 8796}, {"{\"port\": 70000}", 8796}, {"not json", 8796}, {"{}", 8796}} {
		os.WriteFile(filepath.Join(root, "app", "config.json"), []byte(c.body), 0o644)
		if got := appPort(root); got != c.want {
			t.Errorf("%s: port %d, want %d", c.body, got, c.want)
		}
	}
}

func TestParseArgs(t *testing.T) {
	if o := parseArgs([]string{"--stop", "--quiet"}); !o.Stop || !o.Quiet || o.Bad != "" {
		t.Fatalf("%+v", o)
	}
	if o := parseArgs([]string{"--choose-browser"}); !o.ChooseBrowser {
		t.Fatal("choose")
	}
	if o := parseArgs([]string{"--install-browser"}); !o.InstallBrowser {
		t.Fatal("install")
	}
	if o := parseArgs([]string{"--bogus"}); o.Bad != "--bogus" {
		t.Fatalf("%+v", o)
	}
}

func TestOllamaPathsInsideAppFolder(t *testing.T) {
	root := filepath.Join(t.TempDir(), "Bible Explorer")
	c := ollamaCandidates(root)
	if len(c) != 1 || c[0] != filepath.Join(root, "ollama", "ollama.exe") {
		t.Fatal(c)
	}
	if modelsDir(root) != filepath.Join(root, "ollama", "models") {
		t.Fatal(modelsDir(root))
	}
}

func TestOllamaEnvOnlyForChild(t *testing.T) {
	before := os.Getenv("OLLAMA_MODELS")
	env := ollamaEnv([]string{"PATH=/x", "ollama_models=/old", "USERPROFILE=/users/someone", "=C:=C:\\", "OLLAMA_HOST=0.0.0.0:1"}, "/r/Bible Explorer", "/r/Bible Explorer/ollama/models")
	joined := "\n" + strings.Join(env, "\n") + "\n"
	for _, bad := range []string{"/old", "/users/someone", "0.0.0.0:1"} {
		if strings.Contains(joined, bad) {
			t.Errorf("old value %q leaked into child env", bad)
		}
	}
	for _, want := range []string{"\nOLLAMA_MODELS=/r/Bible Explorer/ollama/models\n", "\nOLLAMA_HOST=127.0.0.1:11434\n", "\nPATH=/x\n", "\nUSERPROFILE=/r/Bible Explorer/ollama-home\n"} {
		if !strings.Contains(joined, want) {
			t.Errorf("missing %q in %q", want, joined)
		}
	}
	if os.Getenv("OLLAMA_MODELS") != before {
		t.Error("this process's own environment was changed")
	}
}

func TestPsArgs(t *testing.T) {
	a := psArgs("/x/Bible Explorer", "/x/Bible Explorer/python/python.exe", "start", true, 77, "default")
	want := []string{"-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", filepath.Join("/x/Bible Explorer", "pc", "BibleExplorer.ps1"), "start", "-Python", "/x/Bible Explorer/python/python.exe", "-NoBrowser", "-WaitPid", "77", "-Browser", "default"}
	if strings.Join(a, "|") != strings.Join(want, "|") {
		t.Fatalf("%v", a)
	}
	if b := psArgs("r", "", "stop", false, 0, "default"); strings.Contains(strings.Join(b, "|"), "-Browser") || len(b) != 7 {
		t.Fatalf("stop must not get -Browser: %v", b)
	}
}

func TestRecVerify(t *testing.T) {
	r := procRec{PID: 10, Exe: "X:\\Apps\\Bible Explorer\\ollama\\ollama.exe", Created: 12345, Models: "m"}
	r2, err := parseRec(r.marshal())
	if err != nil || r2 != r {
		t.Fatal(err, r2)
	}
	if !verifyRec(r, "x:/apps/bible explorer/ollama/OLLAMA.EXE", 12345, true) {
		t.Error("same exe and creation time must verify (case and slash insensitive)")
	}
	if verifyRec(r, "C:\\Windows\\notepad.exe", 12345, true) || verifyRec(r, r.Exe, 99999, true) || verifyRec(r, r.Exe, 12345, false) {
		t.Error("different exe, reused pid or dead process must not verify")
	}
}

func script(t *testing.T, path, body string) {
	t.Helper()
	os.MkdirAll(filepath.Dir(path), 0o755)
	if err := os.WriteFile(path, []byte("#!/bin/sh\n"+body+"\n"), 0o755); err != nil {
		t.Fatal(err)
	}
}
func fakePy(t *testing.T, path, code string) {
	script(t, path, "case \"$*\" in *version_info*) echo "+code+";; *sys.executable*) echo '"+path+"';; esac")
}

func TestFindPythonOrder(t *testing.T) {
	base := t.TempDir()
	root := filepath.Join(base, "Apps", "Bible Explorer") // path with spaces
	mk := func() pyDeps {
		return pyDeps{Probe: probeRun, LookPath: func(string) (string, error) { return "", fmt.Errorf("no") }, Getenv: func(string) string { return "" }, IsFile: isFile}
	}
	if exe, _, tried := findPython(root, mk()); exe != "" || len(tried) == 0 {
		t.Fatalf("expected none, got %q", exe)
	}
	la := filepath.Join(base, "Users", "any one", "AppData", "Local")
	fakePy(t, filepath.Join(la, "Programs", "Python", "Python311", "python.exe"), "311")
	d := mk()
	d.Getenv = func(k string) string {
		if k == "LOCALAPPDATA" {
			return la
		}
		return ""
	}
	if exe, src, _ := findPython(root, d); src != "LOCALAPPDATA" || !strings.Contains(exe, "any one") {
		t.Fatalf("per-user: %q %q", exe, src)
	}
	stub := filepath.Join(base, "Users", "x", "AppData", "Local", "Microsoft", "WindowsApps")
	old := filepath.Join(base, "py310")
	good := filepath.Join(base, "py312")
	fakePy(t, filepath.Join(stub, "python.exe"), "312")
	fakePy(t, filepath.Join(old, "python.exe"), "310")
	fakePy(t, filepath.Join(good, "python.exe"), "312")
	d.PathDirs = []string{stub, old, good}
	if exe, src, tried := findPython(root, d); src != "PATH" || exe != filepath.Join(good, "python.exe") {
		t.Fatalf("PATH: %q %q %v", exe, src, tried)
	} else if !strings.Contains(strings.Join(tried, "\n"), "Microsoft Store stub, skipped") {
		t.Fatal("stub not reported as skipped")
	}
	pyl := filepath.Join(base, "pylauncher", "py")
	real311 := filepath.Join(base, "real311", "python.exe")
	fakePy(t, real311, "311")
	script(t, pyl, "if [ \"$1\" = \"-3.11\" ]; then echo '"+real311+"'; exit 0; fi; exit 103")
	d.LookPath = func(string) (string, error) { return pyl, nil }
	if exe, src, _ := findPython(root, d); src != "py-launcher" || exe != real311 {
		t.Fatalf("py: %q %q", exe, src)
	}
	script(t, pyl, "exit 103")
	if _, src, _ := findPython(root, d); src != "PATH" {
		t.Fatalf("py without 3.11: %q", src)
	}
	b2 := filepath.Join(root, "python", "Python311", "python.exe")
	fakePy(t, b2, "311")
	if exe, src, _ := findPython(root, d); src != "bundled" || exe != b2 {
		t.Fatalf("bundled2: %q %q", exe, src)
	}
	b1 := filepath.Join(root, "python", "python.exe")
	fakePy(t, b1, "313")
	if exe, src, _ := findPython(root, d); src != "bundled" || exe != b1 {
		t.Fatalf("bundled1: %q %q", exe, src)
	}
	fakePy(t, b1, "309")
	os.Remove(b2)
	if _, src, _ := findPython(root, d); src != "PATH" {
		t.Fatalf("old bundled should be skipped: %q", src)
	}
	// no search outside the app folder on the drive root
	for _, tr := range func() []string { _, _, tr := findPython(root, d); return tr }() {
		if strings.Contains(tr, "Applications") {
			t.Errorf("drive-wide search left in: %s", tr)
		}
	}
}

// ---------------------------------------------------------------- browser order and saved choice

type fakeFS struct {
	files map[string]bool
	dirs  map[string][]string
	env   map[string]string
	path  map[string]string
}

func (f *fakeFS) deps() browserDeps {
	return browserDeps{
		IsFile:   func(p string) bool { return f.files[p] },
		ListDirs: func(p string) []string { return f.dirs[p] },
		Getenv:   func(k string) string { return f.env[k] },
		LookPath: func(n string) (string, error) {
			if p, ok := f.path[n]; ok {
				return p, nil
			}
			return "", errors.New("not found")
		},
	}
}

func TestOpenBrowserOrder(t *testing.T) {
	root := filepath.Join("/apps", "Bible Explorer")
	pf := "/Program Files"
	f := &fakeFS{files: map[string]bool{}, dirs: map[string][]string{}, env: map[string]string{"ProgramFiles": pf}, path: map[string]string{}}
	j := func(p ...string) string { return filepath.Join(p...) }
	// nothing: default
	if c := findOpenBrowser(root, f.deps()); c.Kind != "default" || c.Exe != "" {
		t.Fatalf("nothing: %+v", c)
	}
	// Chrome and Edge installed are never picked
	f.files[j(pf, "Google", "Chrome", "Application", "chrome.exe")] = true
	f.files[j(pf, "Microsoft", "Edge", "Application", "msedge.exe")] = true
	if c := findOpenBrowser(root, f.deps()); c.Kind != "default" {
		t.Fatalf("Chrome/Edge must not be searched: %+v", c)
	}
	ff := j(pf, "Mozilla Firefox", "firefox.exe")
	f.files[ff] = true
	if c := findOpenBrowser(root, f.deps()); c.Kind != "firefox" || c.Exe != ff {
		t.Fatalf("firefox: %+v", c)
	}
	cr := j(pf, "Chromium", "Application", "chrome.exe")
	f.files[cr] = true
	if c := findOpenBrowser(root, f.deps()); c.Exe != cr {
		t.Fatalf("installed Chromium beats Firefox: %+v", c)
	}
	pc := "/tools/chromium.exe"
	f.path["chromium.exe"] = pc
	f.files[pc] = true
	if c := findOpenBrowser(root, f.deps()); c.Kind != "path-chromium" || c.Exe != pc {
		t.Fatalf("PATH Chromium: %+v", c)
	}
	nested := j(root, "browser", "ungoogled-chromium_158.0.8127.107-1.1_windows_x64", "chrome.exe")
	f.dirs[j(root, "browser")] = []string{"ungoogled-chromium_158.0.8127.107-1.1_windows_x64"}
	f.files[nested] = true
	if c := findOpenBrowser(root, f.deps()); c.Kind != "app-chromium-nested" || c.Exe != nested {
		t.Fatalf("nested app chromium: %+v", c)
	}
	flat := j(root, "browser", "chrome.exe")
	f.files[flat] = true
	if c := findOpenBrowser(root, f.deps()); c.Exe != flat {
		t.Fatalf("browser/chrome.exe: %+v", c)
	}
	named := j(root, "browser", "ungoogled-chromium", "chrome.exe")
	f.files[named] = true
	if c := findOpenBrowser(root, f.deps()); c.Kind != "app-chromium" || c.Exe != named {
		t.Fatalf("browser/ungoogled-chromium: %+v", c)
	}
	deep := j(root, "browser", "a", "b", "chrome.exe")
	f2 := &fakeFS{files: map[string]bool{deep: true}, dirs: map[string][]string{j(root, "browser"): {"a"}}, env: map[string]string{}, path: map[string]string{}}
	if c := findOpenBrowser(root, f2.deps()); c.Kind != "default" {
		t.Fatalf("two levels deep must not count: %+v", c)
	}
}

func TestResolveChoice(t *testing.T) {
	root := filepath.Join("/apps", "Bible Explorer")
	j := func(p ...string) string { return filepath.Join(p...) }
	f := &fakeFS{files: map[string]bool{}, dirs: map[string][]string{}, env: map[string]string{"ProgramFiles": "/pf"}, path: map[string]string{}}
	if c, need := resolveChoice(root, "default", f.deps()); c.Kind != "default" || need {
		t.Fatalf("default: %+v %v", c, need)
	}
	if c, need := resolveChoice(root, "ungoogled-chromium", f.deps()); !need || c.Exe != "" {
		t.Fatalf("private with nothing: %+v %v", c, need)
	}
	ff := j("/pf", "Mozilla Firefox", "firefox.exe")
	f.files[ff] = true
	if c, need := resolveChoice(root, "ungoogled-chromium", f.deps()); need || c.Exe != ff {
		t.Fatalf("private falls back to Firefox: %+v %v", c, need)
	}
	if c, _ := resolveChoice(root, "firefox", f.deps()); c.Exe != ff {
		t.Fatalf("firefox pref: %+v", c)
	}
	custom := "/elsewhere/mybrowser.exe"
	f.files[custom] = true
	if c, _ := resolveChoice(root, custom, f.deps()); c.Kind != "custom" || c.Exe != custom {
		t.Fatalf("custom: %+v", c)
	}
	if c, _ := resolveChoice(root, "/gone/browser.exe", f.deps()); c.Exe != ff {
		t.Fatalf("missing custom path falls back to open-source search: %+v", c)
	}
}

func TestConfigRoundTrip(t *testing.T) {
	root := t.TempDir()
	if loadConfigFull(root).Browser != "" {
		t.Fatal("no config means no choice")
	}
	if err := saveConfigFull(root, launcherConfigFull{Browser: "ungoogled-chromium"}); err != nil {
		t.Fatal(err)
	}
	if c := loadConfig(root); c.Browser != "ungoogled-chromium" {
		t.Fatal(c)
	}
	os.WriteFile(configPath(root), []byte("\ufeff{\"browser\": \"default\", \"ask_again\": true}"), 0o644)
	if c := loadConfigFull(root); c.Browser != "default" || !c.AskAgain {
		t.Fatalf("%+v", c)
	}
	if filepath.Base(filepath.Dir(configPath(root))) != "config" {
		t.Fatal(configPath(root))
	}
}

// ---------------------------------------------------------------- download, verify, extract

func makeZip(t *testing.T, p string, files map[string]string) {
	t.Helper()
	f, _ := os.Create(p)
	zw := zip.NewWriter(f)
	for n, body := range files {
		w, _ := zw.Create(n)
		w.Write([]byte(body))
	}
	zw.Close()
	f.Close()
}

func sha(t *testing.T, p string) string {
	b, _ := os.ReadFile(p)
	s := sha256.Sum256(b)
	return hex.EncodeToString(s[:])
}

func TestInstallVerifyExtractAndCorrupt(t *testing.T) {
	dir := t.TempDir()
	zp := filepath.Join(dir, "b.zip")
	makeZip(t, zp, map[string]string{"ungoogled-chromium_x_windows_x64/chrome.exe": "MZ", "ungoogled-chromium_x_windows_x64/locales/en.pak": "p"})
	data, _ := os.ReadFile(zp)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.Write(data) }))
	defer srv.Close()
	root := filepath.Join(dir, "Bible Explorer")
	exe, err := installBrowser(context.Background(), root, downloadSpec{srv.URL, sha(t, zp), int64(len(data))}, nil)
	if err != nil {
		t.Fatal(err)
	}
	if exe != filepath.Join(root, "browser", "ungoogled-chromium", "chrome.exe") || !isFile(exe) || !isFile(filepath.Join(root, "browser", "ungoogled-chromium", "locales", "en.pak")) {
		t.Fatalf("installed at %s", exe)
	}
	for _, left := range []string{"ungoogled-chromium-download.zip", ".extracting"} {
		if _, err := os.Stat(filepath.Join(root, "browser", left)); err == nil {
			t.Errorf("%s left behind", left)
		}
	}
	// corrupted download: refused, nothing installed, existing install kept
	bad := append([]byte{}, data...)
	bad[len(bad)/2] ^= 0xff
	srv2 := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.Write(bad) }))
	defer srv2.Close()
	_, err = installBrowser(context.Background(), root, downloadSpec{srv2.URL, sha(t, zp), int64(len(data))}, nil)
	if !errors.Is(err, errSHAMismatch) {
		t.Fatalf("corrupt file must be refused: %v", err)
	}
	if !isFile(exe) {
		t.Fatal("previous install was removed by a refused download")
	}
	log, _ := os.ReadFile(filepath.Join(root, "logs", "portable-exe.log"))
	if !strings.Contains(string(log), "SHA256 MISMATCH") || !strings.Contains(string(log), "SHA256 verified") {
		t.Fatalf("log lines missing:\n%s", log)
	}
	// cancel during download
	root2 := filepath.Join(dir, "cancel")
	_, err = installBrowser(context.Background(), root2, downloadSpec{srv.URL, sha(t, zp), int64(len(data))}, func(string, int64, int64) bool { return false })
	if !errors.Is(err, errCancelled) {
		t.Fatalf("cancel: %v", err)
	}
	if _, err := os.Stat(filepath.Join(root2, "browser", "ungoogled-chromium")); err == nil {
		t.Fatal("cancelled install left a browser")
	}
}

func TestZipSlipRefused(t *testing.T) {
	dir := t.TempDir()
	zp := filepath.Join(dir, "evil.zip")
	makeZip(t, zp, map[string]string{"../escape.txt": "x"})
	if err := extractZip(zp, filepath.Join(dir, "out"), nil); err == nil {
		t.Fatal("zip slip accepted")
	}
	if _, err := os.Stat(filepath.Join(dir, "escape.txt")); err == nil {
		t.Fatal("file written outside target")
	}
	for _, n := range []string{"/abs", "C:/x", "..\\y", "a/../../b"} {
		if _, ok := safeZipName(n); ok {
			t.Errorf("unsafe name accepted: %q", n)
		}
	}
}

// ---------------------------------------------------------------- whole flow with fake PowerShell and fake Ollama

func TestMain(m *testing.M) {
	if len(os.Args) > 1 && strings.HasPrefix(filepath.Base(os.Args[0]), "ollama") && os.Args[1] == "serve" {
		cwd, _ := os.Getwd()
		os.WriteFile(filepath.Join(cwd, "fake-ollama-env.txt"), []byte(fmt.Sprintf("OLLAMA_MODELS=%s\nUSERPROFILE=%s\n", os.Getenv("OLLAMA_MODELS"), os.Getenv("USERPROFILE"))), 0o644)
		ln, err := net.Listen("tcp", os.Getenv("OLLAMA_HOST"))
		if err != nil {
			os.Exit(3)
		}
		http.Serve(ln, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.Write([]byte("{}")) }))
		return
	}
	os.Exit(m.Run())
}

func setupApp(t *testing.T) string {
	root := filepath.Join(t.TempDir(), "Apps", "Bible Explorer")
	os.MkdirAll(filepath.Join(root, "pc"), 0o755)
	os.WriteFile(filepath.Join(root, "pc", "BibleExplorer.ps1"), []byte("# fake"), 0o644)
	return root
}

func freeAddr(t *testing.T) string {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer ln.Close()
	return ln.Addr().String()
}

func TestStartStopAndBrowserChoice(t *testing.T) {
	root := setupApp(t)
	progressUI = false
	serverURLFixed = true
	fakePy(t, filepath.Join(root, "python", "python.exe"), "311")
	flag := filepath.Join(root, "server-is-up")
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if _, err := os.Stat(flag); err != nil {
			http.Error(w, "down", 503)
			return
		}
		w.Write([]byte("{}"))
	}))
	defer srv.Close()
	serverURL = srv.URL
	ollamaURL = srv.URL // pretend an Ollama already answers
	rec := filepath.Join(root, "ps-args.txt")
	psx := filepath.Join(t.TempDir(), "fakeps")
	script(t, psx, "touch '"+flag+"'; printf '%s\\n' \"$@\" > '"+rec+"'; echo started")
	psExeOverride = psx
	var boxes []string
	msgBoxFn = func(title, text string, kind uint32) { boxes = append(boxes, text) }
	asked := 0
	choiceDialogFn = func() string { asked++; return "default" }
	defer func() { psExeOverride = ""; msgBoxFn = nativeMsgBox; choiceDialogFn = nativeChoiceDialog; ollamaURL = "http://127.0.0.1:11434" }()

	exePath := filepath.Join(root, "Bible Explorer.exe")
	if code := run(nil, exePath); code != 0 {
		t.Fatalf("start exit %d %v", code, boxes)
	}
	args, _ := os.ReadFile(rec)
	if asked != 1 || !strings.Contains(string(args), "-Browser\ndefault") {
		t.Fatalf("first start should ask once and use default: asked=%d\n%s", asked, args)
	}
	if loadConfig(root).Browser != "default" {
		t.Fatal("choice not saved")
	}
	run(nil, exePath)
	if asked != 1 {
		t.Fatalf("second start asked again (%d)", asked)
	}
	choiceDialogFn = func() string { asked++; return "private" }
	os.MkdirAll(filepath.Join(root, "browser", "ungoogled-chromium"), 0o755)
	os.WriteFile(filepath.Join(root, "browser", "ungoogled-chromium", "chrome.exe"), []byte("MZ"), 0o644)
	run([]string{"--choose-browser"}, exePath)
	args, _ = os.ReadFile(rec)
	if asked != 2 || !strings.Contains(string(args), filepath.Join(root, "browser", "ungoogled-chromium", "chrome.exe")) || loadConfig(root).Browser != "ungoogled-chromium" {
		t.Fatalf("--choose-browser: asked=%d cfg=%+v\n%s", asked, loadConfig(root), args)
	}
	// Settings screen asks for a new choice on the next start
	saveConfigFull(root, launcherConfigFull{Browser: "ungoogled-chromium", AskAgain: true})
	choiceDialogFn = func() string { asked++; return "default" }
	run(nil, exePath)
	if asked != 3 || loadConfigFull(root).AskAgain || loadConfig(root).Browser != "default" {
		t.Fatalf("ask_again: asked=%d cfg=%+v", asked, loadConfigFull(root))
	}
	boxes = nil
	if code := run([]string{"--stop"}, exePath); code != 0 || len(boxes) != 1 {
		t.Fatalf("stop %d %v", code, boxes)
	}
	if code := run([]string{"--stop", "--quiet"}, exePath); code != 0 {
		t.Fatal(code)
	}
}

func TestNoPythonAndMissingLauncher(t *testing.T) {
	root := setupApp(t)
	t.Setenv("PATH", t.TempDir())
	t.Setenv("LOCALAPPDATA", "")
	t.Setenv("ProgramFiles", "")
	serverURL = "http://" + freeAddr(t)
	var boxes []string
	msgBoxFn = func(title, text string, kind uint32) { boxes = append(boxes, text) }
	defer func() { msgBoxFn = nativeMsgBox }()
	if code := run(nil, filepath.Join(root, "Bible Explorer.exe")); code != exitNoPython || len(boxes) != 1 || !strings.Contains(boxes[0], "Python 3.11") {
		t.Fatalf("exit %d %v", code, boxes)
	}
	if code := run(nil, filepath.Join(t.TempDir(), "Bible Explorer.exe")); code != exitNoLauncher {
		t.Fatal(code)
	}
}
