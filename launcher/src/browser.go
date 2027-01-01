// Which browser opens the Bible Explorer window, and the saved browser choice (config\launcher.json).
// Pure logic: file checks, environment and PATH lookups are injected, so it is unit-tested on any OS.
// Mirrored in pc\BibleExplorer.ps1 (Find-OpenBrowser) for starts that do not go through this exe.
package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

// browserChoice is the result of the browser search.
//
//	Kind: app-chromium | app-chromium-nested | path-chromium | installed-chromium | firefox | custom | default
//	Exe:  the browser program ("" for "default": the system default browser, opened plainly)
type browserChoice struct {
	Kind string
	Exe  string
}

type browserDeps struct {
	IsFile   func(string) bool
	ListDirs func(string) []string // names of the sub-folders of a folder (any order)
	Getenv   func(string) string
	LookPath func(name string) (string, error)
}

func realBrowserDeps() browserDeps {
	return browserDeps{
		IsFile: isFile,
		ListDirs: func(dir string) []string {
			ents, err := os.ReadDir(dir)
			if err != nil {
				return nil
			}
			var out []string
			for _, e := range ents {
				if e.IsDir() {
					out = append(out, e.Name())
				}
			}
			return out
		},
		Getenv:   os.Getenv,
		LookPath: lookPath,
	}
}

// ---------------------------------------------------------------- saved choice

// launcherConfig is <root>\config\launcher.json. Browser is one of:
//
//	""                    not chosen yet (the first start asks)
//	"default"             the system default browser (whatever it is, including Chrome or Edge if the user made it the default)
//	"ungoogled-chromium"  the private open-source browser in <root>\browser (or Chromium / Firefox if that is missing)
//	"firefox"             Mozilla Firefox with a profile inside the app folder
//	"<path>"              a browser program chosen by the user (chrome.exe-style app window, or firefox.exe)
type launcherConfig struct {
	Browser string `json:"browser"`
}

func configPath(root string) string { return filepath.Join(root, filepath.FromSlash(configRel)) }

func loadConfig(root string) launcherConfig {
	var c launcherConfig
	b, err := os.ReadFile(configPath(root))
	if err != nil {
		return c
	}
	b = []byte(strings.TrimPrefix(string(b), "\ufeff"))
	_ = json.Unmarshal(b, &c)
	c.Browser = strings.TrimSpace(c.Browser)
	return c
}

func saveConfig(root string, c launcherConfig) error {
	if err := os.MkdirAll(filepath.Dir(configPath(root)), 0o755); err != nil {
		return err
	}
	b, _ := json.MarshalIndent(c, "", "  ")
	tmp := configPath(root) + ".tmp"
	if err := os.WriteFile(tmp, append(b, '\n'), 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, configPath(root))
}

// ---------------------------------------------------------------- open-source browser search

func sortedDirs(dir string, d browserDeps) []string {
	subs := d.ListDirs(dir)
	sort.Slice(subs, func(i, j int) bool { return strings.ToLower(subs[i]) < strings.ToLower(subs[j]) })
	return subs
}

// appChromiumCandidates: <root>\browser\ungoogled-chromium\chrome.exe, <root>\browser\chrome.exe, then
// <root>\browser\<one subfolder>\chrome.exe (for example the zip's own top folder ungoogled-chromium_..._windows_x64).
func appChromiumCandidates(root string, d browserDeps) []browserChoice {
	base := filepath.Join(root, "browser")
	out := []browserChoice{
		{"app-chromium", filepath.Join(base, "ungoogled-chromium", "chrome.exe")},
		{"app-chromium", filepath.Join(base, "chrome.exe")},
	}
	for _, s := range sortedDirs(base, d) {
		if strings.EqualFold(s, "ungoogled-chromium") {
			continue
		}
		out = append(out, browserChoice{"app-chromium-nested", filepath.Join(base, s, "chrome.exe")})
	}
	return out
}

// installedChromiumCandidates: Chromium (not Google Chrome) on PATH and in the standard install folders.
func installedChromiumCandidates(d browserDeps) []browserChoice {
	var out []browserChoice
	if d.LookPath != nil {
		for _, n := range []string{"chromium", "chromium.exe"} {
			if p, err := d.LookPath(n); err == nil && p != "" {
				out = append(out, browserChoice{"path-chromium", p})
			}
		}
	}
	for _, env := range []string{"ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"} {
		if b := d.Getenv(env); b != "" {
			out = append(out, browserChoice{"installed-chromium", filepath.Join(b, "Chromium", "Application", "chrome.exe")})
		}
	}
	return out
}

// firefoxCandidates: Mozilla Firefox on PATH and in the standard install folders.
func firefoxCandidates(d browserDeps) []browserChoice {
	var out []browserChoice
	if d.LookPath != nil {
		for _, n := range []string{"firefox", "firefox.exe"} {
			if p, err := d.LookPath(n); err == nil && p != "" {
				out = append(out, browserChoice{"firefox", p})
			}
		}
	}
	for _, env := range []string{"ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"} {
		if b := d.Getenv(env); b != "" {
			out = append(out, browserChoice{"firefox", filepath.Join(b, "Mozilla Firefox", "firefox.exe")})
		}
	}
	return out
}

func firstPresent(d browserDeps, cands []browserChoice) (browserChoice, bool) {
	for _, c := range cands {
		if d.IsFile(c.Exe) {
			return c, true
		}
	}
	return browserChoice{}, false
}

// findAppChromium: ungoogled-chromium (or any Chromium) inside <root>\browser.
func findAppChromium(root string, d browserDeps) (browserChoice, bool) {
	return firstPresent(d, appChromiumCandidates(root, d))
}

// findOpenBrowser searches the open-source browsers in this order:
//  1. <root>\browser\ungoogled-chromium\chrome.exe, <root>\browser\chrome.exe, <root>\browser\<one subfolder>\chrome.exe
//  2. Chromium on PATH, then Chromium in Program Files, Program Files (x86), LOCALAPPDATA
//  3. Mozilla Firefox on PATH, then in Program Files, Program Files (x86), LOCALAPPDATA
//  4. the system default browser, opened plainly
//
// Google Chrome and Microsoft Edge are never searched for; they are used only if the user picks "default" and made one of them the default.
func findOpenBrowser(root string, d browserDeps) browserChoice {
	if c, ok := findAppChromium(root, d); ok {
		return c
	}
	if c, ok := firstPresent(d, installedChromiumCandidates(d)); ok {
		return c
	}
	if c, ok := firstPresent(d, firefoxCandidates(d)); ok {
		return c
	}
	return browserChoice{"default", ""}
}

func findFirefox(d browserDeps) (browserChoice, bool) { return firstPresent(d, firefoxCandidates(d)) }

// resolveChoice turns the saved preference into a browser. needInstall is true when the user wants the private
// open-source browser but no open-source browser is present: the caller offers the pinned download.
func resolveChoice(root, pref string, d browserDeps) (c browserChoice, needInstall bool) {
	switch strings.ToLower(pref) {
	case "", "default":
		return browserChoice{"default", ""}, false
	case "firefox":
		if f, ok := findFirefox(d); ok {
			return f, false
		}
		if c, ok := findAppChromium(root, d); ok {
			return c, false
		}
		if c, ok := firstPresent(d, installedChromiumCandidates(d)); ok {
			return c, false
		}
		return browserChoice{"default", ""}, true
	case "ungoogled-chromium", "private", "opensource", "open-source":
		c := findOpenBrowser(root, d)
		return c, c.Exe == ""
	}
	// a path to a browser program
	p := pref
	if !filepath.IsAbs(p) {
		p = filepath.Join(root, filepath.FromSlash(p))
	}
	if d.IsFile(p) {
		return browserChoice{"custom", p}, false
	}
	c = findOpenBrowser(root, d)
	return c, c.Exe == ""
}

func isFirefox(exe string) bool {
	return strings.EqualFold(filepath.Base(strings.ReplaceAll(exe, "\\", "/")), "firefox.exe") || strings.EqualFold(filepath.Base(exe), "firefox")
}

// browserArg is what the exe passes to the launcher as -Browser: the exe path, or "default".
func browserArg(c browserChoice) string {
	if c.Exe == "" {
		return "default"
	}
	return c.Exe
}
