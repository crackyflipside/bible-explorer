// Bible Explorer launcher: pure logic (paths, Python search, Ollama settings, pid records, argument handling, port).
// Nothing here touches the registry, services, scheduled tasks or startup entries. All state it writes lives under the app root.
package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

// Package variables (not constants) only so the tests can point them at other ports.
var (
	serverURL = "http://127.0.0.1:8796"
	ollamaURL = "http://127.0.0.1:11434"
)

const (
	appTitle      = "Bible Explorer"
	launcherRel   = "pc/BibleExplorer.ps1"
	updateZipRel  = "updates/Bible-Explorer-update.zip"
	ollamaPidRel  = "run/ollama.pid"
	ollamaLogRel  = "logs/ollama.log"
	exeLogRel     = "logs/portable-exe.log"
	configRel     = "config/launcher.json"
	defaultPort   = 8796
	minPythonCode = 311 // 3.11
)

type options struct {
	Stop, Quiet, NoBrowser, Help bool
	ChooseBrowser, InstallBrowser bool
	Bad                           string
}

func parseArgs(args []string) options {
	var o options
	for _, a := range args {
		switch strings.ToLower(a) {
		case "--stop", "-stop", "/stop":
			o.Stop = true
		case "--quiet", "-q", "/quiet":
			o.Quiet = true
		case "--no-browser", "-nobrowser", "/nobrowser":
			o.NoBrowser = true
		case "--choose-browser", "-choosebrowser", "/choosebrowser":
			o.ChooseBrowser = true
		case "--install-browser", "-installbrowser", "/installbrowser":
			o.InstallBrowser = true
		case "--help", "-h", "/?", "--version", "-v":
			o.Help = true
		default:
			if o.Bad == "" {
				o.Bad = a
			}
		}
	}
	return o
}



// appRootOf: the folder that holds the exe is the app root.
func appRootOf(exePath string) string { return filepath.Dir(filepath.Clean(exePath)) }

func normPath(p string) string {
	return strings.ToLower(strings.TrimRight(strings.ReplaceAll(p, "/", "\\"), "\\"))
}

// appPort reads "port" from <root>\app\config.json; 8796 when the file or the value is missing or invalid.
func appPort(root string) int {
	b, err := os.ReadFile(filepath.Join(root, "app", "config.json"))
	if err != nil {
		return defaultPort
	}
	var c struct {
		Port json.Number `json:"port"`
	}
	if json.Unmarshal(b, &c) != nil {
		return defaultPort
	}
	n, err := strconv.Atoi(strings.TrimSpace(c.Port.String()))
	if err != nil || n < 1 || n > 65535 {
		return defaultPort
	}
	return n
}

var serverURLFixed bool // tests only: keep serverURL as the test set it

func setServerPort(port int) {
	if !serverURLFixed {
		serverURL = fmt.Sprintf("http://127.0.0.1:%d", port)
	}
}

// ---------------------------------------------------------------- Python 3.11+

type pyDeps struct {
	Probe    func(exe string, args ...string) (string, error) // runs a program hidden, returns its stdout
	LookPath func(name string) (string, error)
	PathDirs []string
	Getenv   func(string) string
	IsFile   func(string) bool
}

func isStoreStub(p string) bool {
	return strings.Contains(strings.ToLower(strings.ReplaceAll(p, "/", "\\")), "\\microsoft\\windowsapps\\")
}

func lastLine(s string) string {
	lines := strings.Split(strings.ReplaceAll(s, "\r", ""), "\n")
	for i := len(lines) - 1; i >= 0; i-- {
		if t := strings.TrimSpace(lines[i]); t != "" {
			return t
		}
	}
	return ""
}

func versionOK(out string) bool {
	n, err := strconv.Atoi(lastLine(out))
	return err == nil && n >= minPythonCode
}

// checkPython: the file exists, is not the Microsoft Store stub, and really is Python 3.11 or newer (it is run once to say so).
func checkPython(d pyDeps, exe string) bool {
	if exe == "" || !d.IsFile(exe) || isStoreStub(exe) {
		return false
	}
	out, err := d.Probe(exe, "-c", "import sys;print(sys.version_info[0]*100+sys.version_info[1])")
	return err == nil && versionOK(out)
}

// findPython searches in this order and returns the first Python 3.11+:
//  1. a Python in the app folder:   <root>\python\python.exe, <root>\python\Python3xx\python.exe (newest first)
//  2. the py launcher:              py -3.11   (real path from sys.executable)
//  3. python on PATH (the WindowsApps Store stub is skipped)
//  4. the standard per-user install: %LOCALAPPDATA%\Programs\Python\Python3xx\python.exe (newest first)
//  5. the standard machine-wide install: %ProgramFiles%\Python3xx\python.exe (newest first)
//
// tried lists every place looked at (shown to the user when nothing is found).
func findPython(root string, d pyDeps) (exe, source string, tried []string) {
	try := func(label, p string) bool {
		tried = append(tried, label+": "+p)
		return checkPython(d, p)
	}
	versions := []string{"Python314", "Python313", "Python312", "Python311"}
	bundled := []string{filepath.Join(root, "python", "python.exe")}
	for _, v := range versions {
		bundled = append(bundled, filepath.Join(root, "python", v, "python.exe"))
	}
	for _, p := range bundled {
		if try("in the app folder", p) {
			return p, "bundled", tried
		}
	}
	if py, err := d.LookPath("py"); err == nil && py != "" {
		tried = append(tried, "py launcher: "+py+" -3.11")
		if out, err := d.Probe(py, "-3.11", "-c", "import sys;print(sys.executable)"); err == nil {
			if real := lastLine(out); real != "" && checkPython(d, real) {
				return real, "py-launcher", tried
			}
		}
	} else {
		tried = append(tried, "py launcher: not installed")
	}
	seen := map[string]bool{}
	for _, dir := range d.PathDirs {
		if dir == "" {
			continue
		}
		p := filepath.Join(dir, "python.exe")
		if seen[normPath(p)] || !d.IsFile(p) {
			continue
		}
		seen[normPath(p)] = true
		if isStoreStub(p) {
			tried = append(tried, "PATH: "+p+" (Microsoft Store stub, skipped)")
			continue
		}
		if try("PATH", p) {
			return p, "PATH", tried
		}
	}
	if la := d.Getenv("LOCALAPPDATA"); la != "" {
		for _, v := range versions {
			p := filepath.Join(la, "Programs", "Python", v, "python.exe")
			if try("per-user install", p) {
				return p, "LOCALAPPDATA", tried
			}
		}
	}
	if pf := d.Getenv("ProgramFiles"); pf != "" {
		for _, v := range versions {
			p := filepath.Join(pf, v, "python.exe")
			if try("standard install", p) {
				return p, "ProgramFiles", tried
			}
		}
	}
	return "", "", tried
}

// ---------------------------------------------------------------- Ollama

// ollamaCandidates: only <root>\ollama\ollama.exe (an Ollama already answering on 127.0.0.1:11434 is used before this).
func ollamaCandidates(root string) []string {
	return []string{filepath.Join(root, "ollama", "ollama.exe")}
}

// modelsDir: <root>\ollama\models (created when missing). Kept inside the app folder.
func modelsDir(root string) string { return filepath.Join(root, "ollama", "models") }

// ollamaEnv builds the environment of the Ollama child process ONLY (the exe never sets machine or user variables).
// It points the child's home folder and CUDA cache into the app root so Ollama's key file and GPU cache stay in the app folder.
func ollamaEnv(base []string, root, models string) []string {
	drop := map[string]bool{"OLLAMA_MODELS": true, "OLLAMA_HOST": true, "USERPROFILE": true, "HOME": true, "CUDA_CACHE_PATH": true}
	var out []string
	for _, kv := range base {
		k := kv
		if i := strings.IndexByte(kv, '='); i > 0 {
			k = kv[:i]
		}
		if drop[strings.ToUpper(k)] {
			continue
		}
		out = append(out, kv)
	}
	home := filepath.Join(root, "ollama-home")
	return append(out, "OLLAMA_MODELS="+models, "OLLAMA_HOST=127.0.0.1:11434", "USERPROFILE="+home, "HOME="+home, "CUDA_CACHE_PATH="+filepath.Join(home, "cuda-cache"))
}

// procRec is the pid record of the one Ollama this exe started (run\ollama.pid). The creation time guards against pid reuse.
type procRec struct {
	PID     int
	Exe     string
	Created uint64
	Models  string
}

func (r procRec) marshal() []byte {
	b, _ := json.MarshalIndent(map[string]any{"pid": r.PID, "exe": r.Exe, "created": strconv.FormatUint(r.Created, 10), "models": r.Models}, "", " ")
	return b
}

func parseRec(b []byte) (procRec, error) {
	var m map[string]any
	if err := json.Unmarshal(b, &m); err != nil {
		return procRec{}, err
	}
	var r procRec
	if f, ok := m["pid"].(float64); ok {
		r.PID = int(f)
	}
	r.Exe, _ = m["exe"].(string)
	r.Models, _ = m["models"].(string)
	if s, ok := m["created"].(string); ok {
		r.Created, _ = strconv.ParseUint(s, 10, 64)
	}
	if r.PID <= 0 || r.Exe == "" || r.Created == 0 {
		return r, fmt.Errorf("incomplete pid record")
	}
	return r, nil
}

// verifyRec: the live process with that pid must run the same executable AND have the same creation time as when we started it.
func verifyRec(r procRec, exe string, created uint64, running bool) bool {
	return running && r.PID > 0 && normPath(r.Exe) == normPath(exe) && r.Created == created
}

// ---------------------------------------------------------------- launcher command line

// psArgs is the PowerShell command line that runs the existing launcher: the exe adds nothing to its behaviour, it only supplies Python.
func psArgs(root, python, cmd string, noBrowser bool, waitPid int, browser string) []string {
	a := []string{"-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", filepath.Join(root, filepath.FromSlash(launcherRel)), cmd}
	if python != "" {
		a = append(a, "-Python", python)
	}
	if noBrowser {
		a = append(a, "-NoBrowser")
	}
	if waitPid > 0 {
		a = append(a, "-WaitPid", strconv.Itoa(waitPid))
	}
	if browser != "" && cmd == "start" {
		a = append(a, "-Browser", browser) // the browser the exe chose: "default", or a path to chrome.exe / firefox.exe
	}
	return a
}

func tail(s string, n int) string {
	s = strings.TrimSpace(s)
	if len(s) > n {
		return "..." + s[len(s)-n:]
	}
	return s
}
