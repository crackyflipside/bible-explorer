// The user's browser choice: asked on the first start, saved in config\launcher.json, asked again with --choose-browser
// or from the app's Settings screen (which sets "ask_again": the launcher then asks on its next start).
package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// launcherConfigFull adds the ask_again flag written by the Settings screen.
type launcherConfigFull struct {
	Browser  string `json:"browser"`
	AskAgain bool   `json:"ask_again,omitempty"`
}

func loadConfigFull(root string) launcherConfigFull {
	var c launcherConfigFull
	b, err := os.ReadFile(configPath(root))
	if err != nil {
		return c
	}
	_ = json.Unmarshal([]byte(strings.TrimPrefix(string(b), "\ufeff")), &c)
	c.Browser = strings.TrimSpace(c.Browser)
	return c
}

func saveConfigFull(root string, c launcherConfigFull) error {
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

var (
	choiceDialogFn = nativeChoiceDialog
	askYesNoFn     = nativeAskYesNo
	askRetryFn     = nativeAskRetryCancel
	progressUI     = true // tests turn the window off
)

// runInstall runs the pinned download with the progress window and Retry/Cancel on failure. Returns the installed chrome.exe.
func runInstall(root string) (string, error) {
	for {
		ctx, cancel := context.WithTimeout(context.Background(), installTimeout)
		var pw *progressWindow
		if progressUI {
			pw = startProgress()
		}
		exe, err := installBrowser(ctx, root, pinnedChromium, func(stage string, done, total int64) bool {
			if pw == nil {
				return true
			}
			pw.update(stage, done, total)
			return !pw.cancelled()
		})
		cancel()
		if pw != nil {
			pw.close()
		}
		if err == nil {
			return exe, nil
		}
		if errors.Is(err, errCancelled) {
			logf(root, "browser install: cancelled by the user")
			return "", err
		}
		msg := "The open-source browser could not be installed.\n\n" + err.Error()
		if errors.Is(err, errSHAMismatch) {
			msg = "The downloaded browser did not match its expected SHA256 fingerprint, so it was refused and deleted. Nothing was installed.\n\n" + err.Error()
		}
		logf(root, "browser install failed: %v", err)
		if !askRetryFn(msg + "\n\nRetry the download?") {
			return "", err
		}
		logf(root, "browser install: retry requested")
	}
}

// offerInstall asks whether to download the pinned browser, then installs it. Returns the chrome.exe path or "".
func offerInstall(root string) string {
	if c, ok := findAppChromium(root, realBrowserDeps()); ok {
		return c.Exe
	}
	q := fmt.Sprintf("Download the open-source browser ungoogled-chromium %s (about 196 MB)?\n\nIt is saved only inside the Bible Explorer folder:\n  %s\n\nThe download is checked against its pinned SHA256 fingerprint before it is extracted. No admin rights are needed and nothing outside the Bible Explorer folder is changed.\n\nDownload now?",
		chromiumVersion, filepath.Join(root, "browser", "ungoogled-chromium"))
	if !askYesNoFn(q) {
		logf(root, "browser install: declined by the user")
		return ""
	}
	exe, err := runInstall(root)
	if err != nil {
		return ""
	}
	return exe
}

// decideBrowser returns the browser to open. reAsk forces the choice dialog.
func decideBrowser(root string, reAsk bool) browserChoice {
	cfg := loadConfigFull(root)
	pref := cfg.Browser
	if reAsk || cfg.AskAgain || pref == "" {
		ans := choiceDialogFn()
		switch ans {
		case "default":
			pref = "default"
		case "private":
			pref = "ungoogled-chromium"
		default:
			// dialog closed: keep the saved choice; if there is none, use the default browser this time and ask again next time
			if pref == "" {
				logf(root, "browser choice: dialog closed without a choice; using the default browser this time")
				return browserChoice{"default", ""}
			}
		}
		if ans == "default" || ans == "private" {
			if err := saveConfigFull(root, launcherConfigFull{Browser: pref}); err != nil {
				logf(root, "could not save %s: %v", configPath(root), err)
			} else {
				logf(root, "browser choice saved: %s", pref)
			}
		} else if cfg.AskAgain {
			_ = saveConfigFull(root, launcherConfigFull{Browser: pref})
		}
		if ans == "private" {
			if _, ok := findAppChromium(root, realBrowserDeps()); !ok {
				if _, ok := firstPresent(realBrowserDeps(), installedChromiumCandidates(realBrowserDeps())); !ok {
					if exe := offerInstall(root); exe != "" {
						return browserChoice{"app-chromium", exe}
					}
					if f, ok := findFirefox(realBrowserDeps()); ok {
						return f
					}
					showMsg(mbInfo, "No open-source browser is available, so Bible Explorer will open in your default browser this time.\n\nYou can install the open-source browser later with \"Bible Explorer.exe\" --install-browser.")
					return browserChoice{"default", ""}
				}
			}
		}
	}
	c, need := resolveChoice(root, pref, realBrowserDeps())
	if need {
		if exe := offerInstall(root); exe != "" {
			return browserChoice{"app-chromium", exe}
		}
		if f, ok := findFirefox(realBrowserDeps()); ok {
			return f
		}
		return browserChoice{"default", ""}
	}
	return c
}

// doInstallBrowser: --install-browser. Installs (or reinstalls) the pinned browser and saves the private choice.
func doInstallBrowser(root string, o options) int {
	if exe, ok := findAppChromium(root, realBrowserDeps()); ok && !o.Quiet {
		if !askYesNoFn("The open-source browser is already installed at:\n  " + exe.Exe + "\n\nDownload and install it again?") {
			return 0
		}
	}
	if _, err := runInstall(root); err != nil {
		if !errors.Is(err, errCancelled) && o.Quiet {
			return 5
		}
		if errors.Is(err, errCancelled) {
			return 6
		}
		return 5
	}
	cfg := loadConfigFull(root)
	if cfg.Browser == "" || cfg.Browser == "default" {
		_ = saveConfigFull(root, launcherConfigFull{Browser: "ungoogled-chromium"})
	}
	if !o.Quiet {
		showMsg(mbInfo, "The open-source browser is installed in:\n  "+filepath.Join(root, "browser", "ungoogled-chromium"))
	}
	return 0
}
