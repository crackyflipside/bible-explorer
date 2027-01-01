package main

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// TestRealPinnedZip runs only when BE49_REAL_BASE points at a local HTTP server holding good.zip and bad.zip copies of the pinned release.
func TestRealPinnedZip(t *testing.T) {
	base := os.Getenv("BE49_REAL_BASE")
	if base == "" {
		t.Skip("BE49_REAL_BASE not set")
	}
	root := filepath.Join(t.TempDir(), "Bible Explorer")
	var stages = map[string]int64{}
	exe, err := installBrowser(context.Background(), root, downloadSpec{base + "/good.zip", chromiumSHA256, chromiumSize}, func(s string, d, tt int64) bool { stages[s] = d; return true })
	if err != nil {
		t.Fatal(err)
	}
	st, _ := os.Stat(exe)
	t.Logf("installed %s (%d bytes); stages %v", exe, st.Size(), stages)
	if !isFile(filepath.Join(root, "browser", "ungoogled-chromium", "chrome.dll")) {
		t.Fatal("chrome.dll missing")
	}
	if c, ok := findAppChromium(root, realBrowserDeps()); !ok || c.Exe != exe {
		t.Fatalf("installed browser not found by search: %+v", c)
	}
	root2 := filepath.Join(t.TempDir(), "Bible Explorer")
	_, err = installBrowser(context.Background(), root2, downloadSpec{base + "/bad.zip", chromiumSHA256, chromiumSize}, nil)
	if !errors.Is(err, errSHAMismatch) {
		t.Fatalf("corrupted zip must be refused: %v", err)
	}
	t.Logf("corrupted: %v", err)
	if _, err := os.Stat(filepath.Join(root2, "browser", "ungoogled-chromium")); err == nil {
		t.Fatal("corrupted zip was installed")
	}
	ents, _ := os.ReadDir(filepath.Join(root2, "browser"))
	if len(ents) != 0 {
		t.Fatalf("leftovers after refusal: %v", ents)
	}
	log, _ := os.ReadFile(filepath.Join(root2, "logs", "portable-exe.log"))
	if !strings.Contains(string(log), "SHA256 MISMATCH") {
		t.Fatal("no mismatch log line")
	}
	t.Logf("log:\n%s", log)
	log, _ = os.ReadFile(filepath.Join(root, "logs", "portable-exe.log"))
	t.Logf("log:\n%s", log)
}
