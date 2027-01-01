// Downloads, verifies and extracts the pinned open-source browser (ungoogled-chromium, Windows x64 portable zip)
// into <root>\browser\ungoogled-chromium. Nothing is downloaded unless the user asked for it (choice dialog, or --install-browser).
// No admin rights, no installer, no registry or system changes: only files under <root>\browser and <root>\logs.
package main

import (
	"archive/zip"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path"
	"path/filepath"
	"strings"
	"time"
)

// Pinned release. SHA256 checked against the downloaded file and the digest published on the release page (2027-01-01).
const (
	chromiumVersion = "158.0.8127.107-1.1"
	chromiumURL     = "https://github.com/ungoogled-software/ungoogled-chromium-windows/releases/download/158.0.8127.107-1.1/ungoogled-chromium_158.0.8127.107-1.1_windows_x64.zip"
	chromiumSHA256  = "962185d5444fd0fa852b0d4ccbf1773a55c1797394621c087c85464cfc7b3cb4"
	chromiumSize    = 205493442
	maxExtractBytes = 2 << 30 // refuse absurd archives (zip bomb guard)
)

var (
	errCancelled   = errors.New("cancelled")
	errSHAMismatch = errors.New("sha256 mismatch")
)

// downloadSpec lets tests point the installer at a local server and a small file.
type downloadSpec struct {
	URL, SHA256 string
	Size        int64
}

var pinnedChromium = downloadSpec{chromiumURL, chromiumSHA256, chromiumSize}

// progressFn receives bytes done and total (-1 when unknown). Returning false cancels the download.
type progressFn func(done, total int64) bool

func fileSHA256(p string) (string, error) {
	f, err := os.Open(p)
	if err != nil {
		return "", err
	}
	defer f.Close()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

// downloadTo fetches url into dst (written as dst+".part", renamed when complete). Honours ctx cancellation.
func downloadTo(ctx context.Context, url, dst string, progress progressFn) error {
	req, err := http.NewRequestWithContext(ctx, "GET", url, nil)
	if err != nil {
		return err
	}
	req.Header.Set("User-Agent", "BibleExplorer-launcher")
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return fmt.Errorf("the download server answered HTTP %d", resp.StatusCode)
	}
	part := dst + ".part"
	f, err := os.Create(part)
	if err != nil {
		return err
	}
	buf := make([]byte, 256*1024)
	var done int64
	for {
		n, rerr := resp.Body.Read(buf)
		if n > 0 {
			if _, werr := f.Write(buf[:n]); werr != nil {
				f.Close()
				os.Remove(part)
				return werr
			}
			done += int64(n)
			if progress != nil && !progress(done, resp.ContentLength) {
				f.Close()
				os.Remove(part)
				return errCancelled
			}
		}
		if rerr == io.EOF {
			break
		}
		if rerr != nil {
			f.Close()
			os.Remove(part)
			if ctx.Err() != nil {
				return errCancelled
			}
			return rerr
		}
	}
	if err := f.Close(); err != nil {
		os.Remove(part)
		return err
	}
	os.Remove(dst)
	return os.Rename(part, dst)
}

// safeZipName rejects absolute paths, drive letters and ".." so nothing is written outside the target folder.
func safeZipName(name string) (string, bool) {
	n := strings.ReplaceAll(name, "\\", "/")
	if n == "" || strings.HasPrefix(n, "/") || strings.Contains(n, ":") {
		return "", false
	}
	c := path.Clean(n)
	if c == ".." || strings.HasPrefix(c, "../") {
		return "", false
	}
	return c, true
}

// extractZip extracts zipPath into destDir. Returns the error on any unsafe entry.
func extractZip(zipPath, destDir string, progress progressFn) error {
	zr, err := zip.OpenReader(zipPath)
	if err != nil {
		return fmt.Errorf("the downloaded file is not a readable zip: %v", err)
	}
	defer zr.Close()
	var total, done int64
	for _, f := range zr.File {
		total += int64(f.UncompressedSize64)
	}
	if total > maxExtractBytes {
		return fmt.Errorf("the archive is too large to extract (%d bytes)", total)
	}
	for _, f := range zr.File {
		name, ok := safeZipName(f.Name)
		if !ok {
			return fmt.Errorf("the archive contains an unsafe path: %q", f.Name)
		}
		target := filepath.Join(destDir, filepath.FromSlash(name))
		if f.FileInfo().IsDir() {
			if err := os.MkdirAll(target, 0o755); err != nil {
				return err
			}
			continue
		}
		if f.Mode()&os.ModeSymlink != 0 {
			return fmt.Errorf("the archive contains a link: %q", f.Name)
		}
		if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
			return err
		}
		rc, err := f.Open()
		if err != nil {
			return err
		}
		out, err := os.OpenFile(target, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0o755)
		if err != nil {
			rc.Close()
			return err
		}
		n, err := io.Copy(out, io.LimitReader(rc, maxExtractBytes))
		rc.Close()
		if cerr := out.Close(); err == nil {
			err = cerr
		}
		if err != nil {
			return err
		}
		done += n
		if progress != nil && !progress(done, total) {
			return errCancelled
		}
	}
	return nil
}

// findChromeIn finds chrome.exe directly in dir or one subfolder down, and returns its folder.
func findChromeIn(dir string) string {
	if isFile(filepath.Join(dir, "chrome.exe")) {
		return dir
	}
	ents, _ := os.ReadDir(dir)
	for _, e := range ents {
		if e.IsDir() && isFile(filepath.Join(dir, e.Name(), "chrome.exe")) {
			return filepath.Join(dir, e.Name())
		}
	}
	return ""
}

// installBrowser downloads the pinned zip into <root>\browser, checks its SHA256, extracts it and puts the browser at
// <root>\browser\ungoogled-chromium\chrome.exe. On any failure nothing half-installed is left behind.
// stage reports "download" / "verify" / "extract" progress.
func installBrowser(ctx context.Context, root string, spec downloadSpec, stage func(name string, done, total int64) bool) (string, error) {
	browserDir := filepath.Join(root, "browser")
	if err := os.MkdirAll(browserDir, 0o755); err != nil {
		return "", err
	}
	zipPath := filepath.Join(browserDir, "ungoogled-chromium-download.zip")
	staging := filepath.Join(browserDir, ".extracting")
	defer os.Remove(zipPath)
	defer os.Remove(zipPath + ".part")
	defer os.RemoveAll(staging)

	logf(root, "browser install: downloading %s", spec.URL)
	if err := downloadTo(ctx, spec.URL, zipPath, func(d, t int64) bool {
		if t <= 0 {
			t = spec.Size
		}
		return stage == nil || stage("download", d, t)
	}); err != nil {
		logf(root, "browser install: download failed: %v", err)
		return "", err
	}
	if stage != nil && !stage("verify", 0, 1) {
		return "", errCancelled
	}
	sum, err := fileSHA256(zipPath)
	if err != nil {
		return "", err
	}
	if !strings.EqualFold(sum, spec.SHA256) {
		logf(root, "browser install: SHA256 MISMATCH got %s want %s; refused, nothing installed", sum, spec.SHA256)
		return "", fmt.Errorf("%w: the downloaded file's SHA256 is %s, but the pinned SHA256 is %s. The file was deleted and nothing was installed", errSHAMismatch, sum, spec.SHA256)
	}
	logf(root, "browser install: SHA256 verified %s", sum)
	if stage != nil && !stage("verify", 1, 1) {
		return "", errCancelled
	}
	os.RemoveAll(staging)
	if err := extractZip(zipPath, staging, func(d, t int64) bool { return stage == nil || stage("extract", d, t) }); err != nil {
		logf(root, "browser install: extract failed: %v", err)
		return "", err
	}
	src := findChromeIn(staging)
	if src == "" {
		logf(root, "browser install: chrome.exe not found in the archive")
		return "", errors.New("chrome.exe was not found in the downloaded archive; nothing was installed")
	}
	final := filepath.Join(browserDir, "ungoogled-chromium")
	old := filepath.Join(browserDir, ".old-ungoogled-chromium")
	os.RemoveAll(old)
	if isDir(final) {
		if err := os.Rename(final, old); err != nil {
			return "", fmt.Errorf("cannot replace the existing browser folder (is the browser still open?): %v", err)
		}
	}
	if err := os.Rename(src, final); err != nil {
		if isDir(old) {
			os.Rename(old, final)
		}
		return "", err
	}
	os.RemoveAll(old)
	exe := filepath.Join(final, "chrome.exe")
	logf(root, "browser install: installed ungoogled-chromium %s at %s", chromiumVersion, exe)
	return exe, nil
}

var installTimeout = 60 * time.Minute
