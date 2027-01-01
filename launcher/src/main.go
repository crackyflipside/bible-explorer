// Bible Explorer.exe: portable launcher. Runs Bible Explorer from the folder this file is in (the app root), on any drive letter.
//
//	"Bible Explorer.exe"           start (or just open the window if it is already running)
//	"Bible Explorer.exe" --stop    stop the server (verified pid) and the Ollama this exe started (verified pid)
//	options: --quiet (no message box on --stop), --no-browser
//	         --choose-browser (ask again which browser to use), --install-browser (download and install ungoogled-chromium into browser\)
//
// It sets no machine or user environment variable and creates no service, registry key, scheduled task or startup entry.
// Everything it writes is under the app root: logs\portable-exe.log, logs\ollama.log, run\ollama.pid, ollama-home\.
package main

import (
	"bytes"
	"context"
	"fmt"
	"hash/fnv"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

var (
	msgBoxFn       = nativeMsgBox
	psExeOverride  string // tests only
	serverWait     = 25 * time.Second
	ollamaWait     = 25 * time.Second
	launcherWait   = 240 * time.Second
	exitNoPython   = 2
	exitNoLauncher = 3
	exitStartFail  = 4
)

func logf(root, format string, a ...any) {
	_ = os.MkdirAll(filepath.Join(root, "logs"), 0o755)
	f, err := os.OpenFile(filepath.Join(root, filepath.FromSlash(exeLogRel)), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644)
	if err != nil {
		return
	}
	defer f.Close()
	fmt.Fprintf(f, "%s  %s\n", time.Now().Format("2006-01-02 15:04:05 -07:00"), fmt.Sprintf(format, a...))
}

func isFile(p string) bool { st, err := os.Stat(p); return err == nil && !st.IsDir() }
func isDir(p string) bool  { st, err := os.Stat(p); return err == nil && st.IsDir() }

func httpUp(url string, d time.Duration) bool {
	c := &http.Client{Timeout: d, Transport: &http.Transport{Proxy: nil}}
	r, err := c.Get(url)
	if err != nil {
		return false
	}
	defer r.Body.Close()
	io.Copy(io.Discard, r.Body)
	return r.StatusCode == 200
}

func serverUp() bool { return httpUp(serverURL+"/api/books", 1500*time.Millisecond) }
func ollamaUp() bool { return httpUp(ollamaURL+"/api/version", 1500*time.Millisecond) }

func waitFor(f func() bool, max time.Duration) bool {
	end := time.Now().Add(max)
	for {
		if f() {
			return true
		}
		if time.Now().After(end) {
			return false
		}
		time.Sleep(300 * time.Millisecond)
	}
}

func probeRun(exe string, args ...string) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, exe, args...)
	hideCmd(cmd)
	var out bytes.Buffer
	cmd.Stdout = &out
	err := cmd.Run()
	return out.String(), err
}

func realPyDeps() pyDeps {
	return pyDeps{Probe: probeRun, LookPath: exec.LookPath, PathDirs: filepath.SplitList(os.Getenv("PATH")), Getenv: os.Getenv, IsFile: isFile}
}

func findPowerShell() string {
	if psExeOverride != "" {
		return psExeOverride
	}
	if sr := os.Getenv("SystemRoot"); sr != "" {
		p := filepath.Join(sr, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
		if isFile(p) {
			return p
		}
	}
	if p, err := exec.LookPath("powershell"); err == nil {
		return p
	}
	return ""
}

func showMsg(kind uint32, text string) { msgBoxFn(appTitle, text, kind) }

func updatePending(root string) bool {
	return isFile(filepath.Join(root, filepath.FromSlash(updateZipRel)))
}

// runLauncher runs pc\BibleExplorer.ps1 <cmd> hidden and waits for it. Output goes to logs\portable-exe.log.
func runLauncher(root, python, cmd string, noBrowser bool, browser string) (string, int) {
	ps := findPowerShell()
	if ps == "" {
		return "Windows PowerShell was not found.", 1
	}
	ctx, cancel := context.WithTimeout(context.Background(), launcherWait)
	defer cancel()
	c := exec.CommandContext(ctx, ps, psArgs(root, python, cmd, noBrowser, 0, browser)...)
	c.Dir = root
	hideCmd(c)
	var out bytes.Buffer
	c.Stdout, c.Stderr = &out, &out
	err := c.Run()
	code := 0
	if err != nil {
		code = 1
		if ee, ok := err.(*exec.ExitError); ok {
			code = ee.ExitCode()
		}
	}
	logf(root, "launcher %s exit %d: %s", cmd, code, strings.TrimSpace(out.String()))
	return strings.TrimSpace(out.String()), code
}

// spawnLauncherAndExit is used when a signed update is waiting: this exe must not be running while the updater replaces files
// (Windows cannot overwrite a running exe, and on exFAT it cannot rename it either), so the launcher is started detached
// and told to wait for this process to end first.
func spawnLauncherDetached(root, python, browser string, noBrowser bool) error {
	ps := findPowerShell()
	if ps == "" {
		return fmt.Errorf("Windows PowerShell was not found")
	}
	c := exec.Command(ps, psArgs(root, python, "start", noBrowser, os.Getpid(), browser)...)
	c.Dir = root
	hideCmd(c)
	if err := c.Start(); err != nil {
		return err
	}
	logf(root, "update waiting: launcher started detached (pid %d), waiting for this exe (pid %d) to exit", c.Process.Pid, os.Getpid())
	return c.Process.Release()
}

// ---------------------------------------------------------------- Ollama

// ensureOllama returns status "already", "started", "missing" or "failed" and a message for the user (empty when all is well).
func ensureOllama(root string) (string, string) {
	if ollamaUp() {
		logf(root, "Ollama already answers at %s; using it", ollamaURL)
		return "already", ""
	}
	exe := ""
	for _, c := range ollamaCandidates(root) {
		if isFile(c) {
			exe = c
		}
	}
	if exe == "" {
		logf(root, "Ollama not running and not found at %s", ollamaCandidates(root)[0])
		return "missing", fmt.Sprintf("Ollama (the local AI) is not running and was not found, so Bible Explorer will open without AI answers.\n\nTo turn the AI on, start Ollama, or put a portable Ollama at:\n  %s\nwith its models in:\n  %s",
			ollamaCandidates(root)[0], modelsDir(root))
	}
	models := modelsDir(root)
	for _, d := range []string{filepath.Join(root, "run"), filepath.Join(root, "logs"), filepath.Join(root, "ollama-home", "cuda-cache"), models} {
		_ = os.MkdirAll(d, 0o755)
	}
	lf, err := os.OpenFile(filepath.Join(root, filepath.FromSlash(ollamaLogRel)), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644)
	if err != nil {
		return "failed", "Could not open the Ollama log under " + root + ": " + err.Error()
	}
	defer lf.Close()
	cmd := exec.Command(exe, "serve")
	cmd.Dir = filepath.Dir(exe)
	cmd.Env = ollamaEnv(os.Environ(), root, models)
	cmd.Stdout, cmd.Stderr = lf, lf
	hideCmd(cmd)
	if err := cmd.Start(); err != nil {
		logf(root, "Ollama start failed: %v", err)
		return "failed", "Ollama was found at " + exe + " but could not be started: " + err.Error() + "\nBible Explorer will open without AI answers."
	}
	pid := cmd.Process.Pid
	pexe, created, ok := procInfo(pid)
	if !ok {
		pexe, created = exe, uint64(time.Now().UnixNano())
	}
	if err := os.WriteFile(filepath.Join(root, filepath.FromSlash(ollamaPidRel)), procRec{PID: pid, Exe: pexe, Created: created, Models: models}.marshal(), 0o644); err != nil {
		logf(root, "could not write the Ollama pid file: %v", err)
	}
	_ = cmd.Process.Release()
	logf(root, "started Ollama pid %d: %s serve (OLLAMA_MODELS=%s)", pid, exe, models)
	if !waitFor(ollamaUp, ollamaWait) {
		return "failed", "Ollama was started but is not answering yet (see logs\\ollama.log). Bible Explorer will open; AI answers may need a minute."
	}
	return "started", ""
}

func descendants(pid int, exe string, created uint64) []int {
	var out []int
	for _, k := range childPIDs(pid) {
		kexe, kc, ok := procInfo(k)
		if !ok || normPath(kexe) != normPath(exe) || kc < created {
			continue
		}
		out = append(out, descendants(k, exe, kc)...)
		out = append(out, k)
	}
	return out
}

// stopOllama stops only the Ollama this exe started: the pid in run\ollama.pid, and only if that pid still runs the same ollama.exe with the same creation time.
func stopOllama(root string) string {
	pf := filepath.Join(root, filepath.FromSlash(ollamaPidRel))
	b, err := os.ReadFile(pf)
	if err != nil {
		return "No Ollama was started by Bible Explorer (no pid file), so Ollama was left alone."
	}
	rec, err := parseRec(b)
	if err != nil {
		return "The Ollama pid file is unreadable; nothing was stopped (" + pf + " kept)."
	}
	exe, created, running := procInfo(rec.PID)
	if !running {
		os.Remove(pf)
		return "The Ollama that Bible Explorer started is no longer running."
	}
	if !verifyRec(rec, exe, created, running) {
		return fmt.Sprintf("pid %d is not the Ollama that Bible Explorer started; nothing was stopped (pid file kept).", rec.PID)
	}
	for _, k := range descendants(rec.PID, rec.Exe, rec.Created) {
		_ = killPID(k)
	}
	if err := killPID(rec.PID); err != nil {
		return fmt.Sprintf("Could not stop Ollama pid %d: %v", rec.PID, err)
	}
	os.Remove(pf)
	logf(root, "stopped Ollama pid %d", rec.PID)
	return fmt.Sprintf("Ollama (started by Bible Explorer, pid %d) stopped.", rec.PID)
}

// ---------------------------------------------------------------- commands

func noPythonText(root string, tried []string) string {
	return "Bible Explorer needs Python 3.11 or newer, and none was found.\n\nLooked in:\n  " + strings.Join(tried, "\n  ") +
		"\n\nInstall Python 3.11 or newer from https://www.python.org/downloads/ (the per-user install is enough), or put a Python folder at " + filepath.Join(root, "python") + ", then start Bible Explorer again."
}

// chooseBrowserArg: the browser for the launcher's -Browser, logged. "" when no window is wanted.
func chooseBrowserArg(root string, o options) string {
	if o.NoBrowser && !o.ChooseBrowser {
		return ""
	}
	c := decideBrowser(root, o.ChooseBrowser)
	logf(root, "browser: %s %s", c.Kind, c.Exe)
	return browserArg(c)
}

func doStart(root string, o options) int {
	ps1 := filepath.Join(root, filepath.FromSlash(launcherRel))
	if !isFile(ps1) {
		showMsg(mbError, "The launcher script was not found:\n"+ps1+"\n\nBible Explorer.exe must sit in the Bible Explorer folder, next to the app and pc folders.")
		return exitNoLauncher
	}
	pending := updatePending(root)
	up := serverUp()
	python := ""
	if !up || pending {
		py, src, tried := findPython(root, realPyDeps())
		if py == "" {
			logf(root, "no Python 3.11+ found: %s", strings.Join(tried, " | "))
			showMsg(mbError, noPythonText(root, tried))
			return exitNoPython
		}
		python = py
		logf(root, "Python: %s (%s)", py, src)
	}
	status, warn := ensureOllama(root)
	if pending {
		if warn != "" {
			showMsg(mbWarn, warn) // before the hand-over: this exe must be gone when the updater runs
			warn = ""
		}
		if err := spawnLauncherDetached(root, python, chooseBrowserArg(root, o), o.NoBrowser); err != nil {
			showMsg(mbError, "Could not start the launcher: "+err.Error())
			return exitStartFail
		}
		return 0
	}
	out, code := runLauncher(root, python, "start", o.NoBrowser, chooseBrowserArg(root, o))
	if code != 0 {
		showMsg(mbError, fmt.Sprintf("Bible Explorer could not be started (launcher exit code %d).\n\n%s\n\nDetails: logs\\portable-exe.log", code, tail(out, 1500)))
		return exitStartFail
	}
	if !waitFor(serverUp, serverWait) {
		showMsg(mbError, "The Bible Explorer server did not answer at "+serverURL+".\nSee logs\\server.err.log and logs\\portable-exe.log in the app folder.")
		return exitStartFail
	}
	logf(root, "started; Ollama: %s", status)
	if warn != "" {
		showMsg(mbWarn, warn)
	}
	return 0
}

func doStop(root string, o options) int {
	ps1 := filepath.Join(root, filepath.FromSlash(launcherRel))
	var lines []string
	code := 0
	if isFile(ps1) {
		out, c := runLauncher(root, "", "stop", false, "")
		code = c
		if out == "" {
			out = "Launcher finished."
		}
		lines = append(lines, out)
	} else {
		lines = append(lines, "The launcher script was not found ("+ps1+"); the server was not touched.")
		code = exitNoLauncher
	}
	lines = append(lines, stopOllama(root))
	text := strings.Join(lines, "\n")
	logf(root, "stop: %s", strings.ReplaceAll(text, "\n", " | "))
	if !o.Quiet {
		kind := uint32(mbInfo)
		if code != 0 {
			kind = mbWarn
		}
		showMsg(kind, text)
	}
	return code
}

func run(args []string, exePath string) int {
	o := parseArgs(args)
	root := appRootOf(exePath)
	setServerPort(appPort(root))
	if o.Help || o.Bad != "" {
		pre := ""
		if o.Bad != "" {
			pre = "Unknown option: " + o.Bad + "\n\n"
		}
		showMsg(mbInfo, pre+"Bible Explorer (portable)\n\nRuns Bible Explorer from this folder:\n  "+root+"\n\nBible Explorer.exe           start, or open the window\nBible Explorer.exe --stop    stop the server and the Ollama this program started\n  --quiet                    no message box\n  --no-browser               do not open the window\n  --choose-browser           ask again which browser to use\n  --install-browser          download and install the open-source browser (ungoogled-chromium) into browser\\")
		if o.Bad != "" {
			return 1
		}
		return 0
	}
	h := fnv.New32a()
	h.Write([]byte(normPath(root)))
	if !singleInstance(fmt.Sprintf("Local\\BibleExplorerPortable-%08x", h.Sum32())) {
		logf(root, "another start/stop is already in progress; exiting")
		return 0
	}
	if o.Stop {
		return doStop(root, o)
	}
	if o.InstallBrowser {
		return doInstallBrowser(root, o)
	}
	return doStart(root, o)
}

func main() {
	exe, err := os.Executable()
	if err != nil {
		showMsg(mbError, "Cannot find where Bible Explorer.exe is: "+err.Error())
		os.Exit(1)
	}
	if real, err := filepath.EvalSymlinks(exe); err == nil {
		exe = real
	}
	os.Exit(run(os.Args[1:], exe))
}
